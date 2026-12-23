"""Cache theo video và theo bước (design D12, task 5.1).

    <cache_dir>/<video_id>/
      meta.json, source.json, sentences.json, summary.json, translation.json,
      cues.json, en.srt, vi.srt, review.md, audio/
      review_state.json   — mục đã bỏ qua (D28), không thuộc khoá bước nào

`step_key` của mỗi bước = sha256(pipeline_version + cấu hình của bước + hash nội dung file đầu vào),
cộng `step_version` với bước có trong `STEP_VERSIONS` (align-cue-timing D68).
File danh sách cho phép KHÔNG nằm trong khoá nào (D115).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from vietsub.config import Settings
from vietsub.models import PIPELINE_VERSION, Meta

log = logging.getLogger(__name__)

STEPS: tuple[str, ...] = ("source", "sentences", "summary", "translation", "cues")
# Bước của phiên bản trước (bị thay bằng `summary`, D114): bỏ khoá và token khi tạo lại tóm tắt.
LEGACY_STEPS: tuple[str, ...] = ("glossary_llm",)

STEP_OUTPUTS: dict[str, str] = {
    "source": "source.json",
    "sentences": "sentences.json",
    "summary": "summary.json",
    "translation": "translation.json",
    "cues": "cues.json",
}


# Phiên bản thuật toán riêng theo bước (D68). Chỉ bước có trong dict mới thêm `step_version` vào
# blob, nên khoá của bước chưa từng đổi phiên bản giữ nguyên giá trị cũ. Tăng khi đổi thuật toán
# của bước mà cấu hình không bắt được; `PIPELINE_VERSION` chỉ tăng khi muốn làm mới mọi bước.
# sentences 2: ghép câu trên luồng từ + bám khoảng lặng (align-cue-timing D70, D71).
# cues 2: ranh giới cue theo thời gian từ + giữ cue cuối của câu (D72, D73).
STEP_VERSIONS: dict[str, int] = {"sentences": 2, "cues": 2}


# Tên bước bên ngoài (API `stale_from`, `force`, nhãn tiến độ job) — D75. Bước nội bộ `summary`
# thuộc về `translation` ở bên ngoài (D114).
EXTERNAL_STEP_NAMES: dict[str, str] = {"summary": "translation"}


def external_step_name(step: str) -> str:
    return EXTERNAL_STEP_NAMES.get(step, step)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def step_configs(
    settings: Settings, *, summary_prompt: str, translate_prompt: str
) -> dict[str, dict[str, Any]]:
    """Cấu hình ảnh hưởng tới từng bước (bảng trong D12)."""
    return {
        "source": {
            "allow_auto_captions": settings.allow_auto_captions,
            "sub_lang_priority": list(settings.sub_lang_priority),
            "transcribe_model": settings.transcribe_model,
            "audio_chunk_seconds": settings.audio_chunk_seconds,
        },
        "sentences": {
            "silence_gap_seconds": settings.silence_gap_seconds,
            "sentence_max_words": settings.sentence_max_words,
            "sentence_max_seconds": settings.sentence_max_seconds,
            "split_transcribed_segments": settings.split_transcribed_segments,
            "snap_window_seconds": settings.snap_window_seconds,
            "snap_min_silence_seconds": settings.snap_min_silence_seconds,
        },
        "summary": {
            "translate_model": settings.translate_model,
            "reasoning_effort": settings.reasoning_effort,
            "summary_prompt_sha256": sha256_text(summary_prompt),
        },
        "translation": {
            "translate_model": settings.translate_model,
            "reasoning_effort": settings.reasoning_effort,
            "chunk_size": settings.chunk_size,
            "context_before": settings.context_before,
            "context_after": settings.context_after,
            "translate_prompt_sha256": sha256_text(translate_prompt),
        },
        "cues": {
            "cue_max_lines": settings.cue_max_lines,
            "cue_max_chars_per_line": settings.cue_max_chars_per_line,
            "cue_min_seconds": settings.cue_min_seconds,
            "cue_linger_seconds": settings.cue_linger_seconds,
        },
    }


# File đầu vào của từng bước — nội dung của chúng nằm trong khoá (D12, sửa sau Phase 1).
STEP_INPUTS: dict[str, tuple[str, ...]] = {
    "source": (),
    "sentences": ("source",),
    "summary": ("sentences",),
    "translation": ("sentences", "summary"),
    "cues": ("sentences", "translation"),
}


def step_key(
    step: str,
    settings: Settings,
    input_hashes: Mapping[str, str],
    *,
    summary_prompt: str,
    translate_prompt: str,
    pipeline_version: int = PIPELINE_VERSION,
    step_versions: Mapping[str, int] | None = None,
) -> str:
    """sha256(pipeline_version + cấu hình của bước + sha256 nội dung các file đầu vào
    [+ step_version nếu bước có trong `STEP_VERSIONS`])."""
    configs = step_configs(settings, summary_prompt=summary_prompt, translate_prompt=translate_prompt)
    missing = [dep for dep in STEP_INPUTS[step] if dep not in input_hashes]
    if missing:
        raise KeyError(f"thiếu hash đầu vào {missing} cho bước {step}")
    payload: dict[str, Any] = {
        "pipeline_version": pipeline_version,
        "config": configs[step],
        "inputs": {dep: input_hashes[dep] for dep in STEP_INPUTS[step]},
    }
    versions = STEP_VERSIONS if step_versions is None else step_versions
    if step in versions:
        payload["step_version"] = versions[step]
    blob = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
    )
    return sha256_text(blob)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class StepKeys(Mapping[str, str]):
    """Khoá tính lười: `keys[step]` đọc hash file đầu vào tại thời điểm truy cập (đầu vào đã chốt)."""

    def __init__(
        self,
        settings: Settings,
        cache: VideoCache,
        *,
        summary_prompt: str | None = None,
        translate_prompt: str | None = None,
        pipeline_version: int = PIPELINE_VERSION,
    ) -> None:
        if summary_prompt is None or translate_prompt is None:
            from vietsub.summary import summary_prompt_text
            from vietsub.translate import translate_prompt_text

            summary_prompt = summary_prompt if summary_prompt is not None else summary_prompt_text()
            translate_prompt = (
                translate_prompt if translate_prompt is not None else translate_prompt_text()
            )
        self._settings = settings
        self._cache = cache
        self._prompts = {"summary_prompt": summary_prompt, "translate_prompt": translate_prompt}
        self._version = pipeline_version
        self._memo: dict[str, str] = {}

    def __getitem__(self, step: str) -> str:
        if step not in self._memo:
            hashes = {dep: file_sha256(self._cache.step_path(dep)) for dep in STEP_INPUTS[step]}
            self._memo[step] = step_key(
                step, self._settings, hashes, pipeline_version=self._version, **self._prompts
            )
        return self._memo[step]

    def __iter__(self) -> Iterator[str]:
        return iter(STEPS)

    def __len__(self) -> int:
        return len(STEPS)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        # LF trên mọi hệ điều hành: Windows mặc định đổi "\n" thành "\r\n" (add-cross-platform-key-store D144)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, data: Any) -> None:
    if isinstance(data, BaseModel):
        data = data.model_dump(mode="json")
    elif isinstance(data, list) and data and isinstance(data[0], BaseModel):
        data = [item.model_dump(mode="json") for item in data]
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class VideoCache:
    def __init__(self, cache_dir: Path, video_id: str) -> None:
        self.video_id = video_id
        self.dir = cache_dir / video_id

    def path(self, name: str) -> Path:
        return self.dir / name

    def step_path(self, step: str) -> Path:
        return self.dir / STEP_OUTPUTS[step]

    @property
    def meta_path(self) -> Path:
        return self.dir / "meta.json"

    @property
    def review_path(self) -> Path:
        return self.dir / "review.md"

    @property
    def review_state_path(self) -> Path:
        return self.dir / "review_state.json"

    def load_ignored(self) -> set[str]:
        """Khoá vấn đề đã bỏ qua (D28). Không có file → rỗng."""
        if not self.review_state_path.exists():
            return set()
        data = read_json(self.review_state_path)
        return {str(k) for k in data.get("ignored", [])}

    def set_ignored(self, key: str, ignored: bool) -> None:
        """Bỏ qua (`True`) hoặc khôi phục một vấn đề; ghi nguyên tử."""
        keys = self.load_ignored()
        if ignored:
            keys.add(key)
        else:
            keys.discard(key)
        atomic_write_json(self.review_state_path, {"ignored": sorted(keys)})

    def exists(self) -> bool:
        return self.dir.is_dir()

    def load_meta(self) -> Meta:
        if self.meta_path.exists():
            return Meta.model_validate(read_json(self.meta_path))
        return Meta()

    def save_meta(self, meta: Meta) -> None:
        atomic_write_json(self.meta_path, meta)

    def is_fresh(self, step: str, keys: Mapping[str, str], meta: Meta | None = None) -> bool:
        """Bước được bỏ qua khi file đầu ra tồn tại và `step_key` đã lưu khớp."""
        meta = meta if meta is not None else self.load_meta()
        return self.step_path(step).exists() and meta.step_keys.get(step) == keys[step]

    def stale_from(
        self,
        settings: Settings,
        *,
        summary_prompt: str | None = None,
        translate_prompt: str | None = None,
    ) -> str | None:
        """Bước sớm nhất (tên bên ngoài) có kết quả không còn khớp code và cấu hình hiện tại (D75).

        So khoá tính lại từ cấu hình và file trong cache với `meta.step_keys` theo thứ tự `STEPS`;
        thiếu file đầu ra cũng tính là cũ. Chỉ đọc. Lỗi (file hỏng…) → `None` kèm log, để không đẩy
        người dùng vào một lần chép lại tốn phí chỉ vì lỗi đọc file.

        Cache của phiên bản trước D114 không có `summary.json` → `translation` (D121).

        `summary_prompt`/`translate_prompt`: prompt đã đọc sẵn, để khi tính cho nhiều video không
        phải đọc lại file prompt mỗi lần (D81). `None` → `StepKeys` tự đọc file prompt.
        """
        try:
            meta = self.load_meta()
            keys = StepKeys(
                settings, self, summary_prompt=summary_prompt, translate_prompt=translate_prompt
            )
            for step in STEPS:
                if not self.is_fresh(step, keys, meta):
                    return external_step_name(step)
        except Exception:
            log.exception("Không tính được stale_from cho video %s", self.video_id)
            return None
        return None

    def read_step(self, step: str) -> Any:
        return read_json(self.step_path(step))

    def write_step(self, step: str, data: Any) -> None:
        atomic_write_json(self.step_path(step), data)
