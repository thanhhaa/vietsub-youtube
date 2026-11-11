"""Transcription khi không có phụ đề tác giả (task 6.4, design D2, D3, D12).

    tải audio → ffmpeg chuẩn hoá (mono 16 kHz Opus/.ogg) → chọn điểm cắt tại khoảng lặng gần mốc
    ~10 phút (không đủ khoảng lặng → gửi nguyên file) → ffprobe độ dài thực từng đoạn
    → gọi API từng đoạn, `prompt` = tiêu đề + đuôi transcript đoạn trước (cache `part_NN.json`)
    → cộng offset = tổng độ dài thực các đoạn trước

Spike 6.1: dùng `whisper-1` + `verbose_json` + timestamp segment (`gpt-transcribe` không trả timestamp).
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vietsub.cache import atomic_write_json, read_json
from vietsub.models import Segment

log = logging.getLogger(__name__)

FULL_NAME = "full.ogg"
PART_GLOB = "part_*.ogg"
MANIFEST = "manifest.json"

# Chọn điểm cắt (D3, chốt sau test 6.4) — hiệu chỉnh ở task 11.1.
SILENCE_DB = -30.0              # ngưỡng coi là im lặng
SILENCE_MIN_SECONDS = 0.5       # độ dài khoảng lặng tối thiểu
SPLIT_WINDOW_SECONDS = 60.0     # tìm khoảng lặng trong ±cửa sổ quanh mốc danh nghĩa
MAX_UPLOAD_BYTES = 24 * 1024 * 1024  # dưới giới hạn 25 MB của API
PROMPT_MAX_CHARS = 800          # ≈ dưới 224 token của whisper-1
SPLIT_PLAN_VERSION = 2


class TranscriptionError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Ranh giới: công cụ audio và dịch vụ transcription
# ---------------------------------------------------------------------------


class AudioTools(Protocol):
    def normalize(self, src: Path, dst: Path) -> None: ...

    def silences(self, path: Path, noise_db: float, min_seconds: float) -> list[tuple[float, float]]: ...

    def split_at(self, src: Path, out_dir: Path, cuts: list[float]) -> list[Path]: ...

    def duration(self, path: Path) -> float: ...


@dataclass
class PartTranscript:
    segments: list[Segment]  # timestamp tương đối so với đầu đoạn
    billed_seconds: float


class Transcriber(Protocol):
    def transcribe(self, path: Path, prompt: str | None) -> PartTranscript: ...


def _run(cmd: list[str], *, want_stderr: bool = False) -> str:
    try:
        done = subprocess.run(cmd, check=True, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise TranscriptionError(
            f"Không tìm thấy `{cmd[0]}` — cài bằng `brew install ffmpeg`."
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise TranscriptionError(f"`{cmd[0]}` lỗi: {exc.stderr.strip()[-500:]}") from exc
    return done.stderr if want_stderr else done.stdout


_SIL_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SIL_END = re.compile(r"silence_end:\s*(-?[\d.]+)")


def parse_silencedetect(log_text: str) -> list[tuple[float, float]]:
    """Cặp (start, end) từ log `silencedetect` của ffmpeg; khoảng lặng chưa đóng ở cuối bị bỏ."""
    result: list[tuple[float, float]] = []
    start: float | None = None
    for line in log_text.splitlines():
        if m := _SIL_START.search(line):
            start = max(0.0, float(m.group(1)))
        elif (m := _SIL_END.search(line)) and start is not None:
            result.append((start, float(m.group(1))))
            start = None
    return result


def plan_cuts(
    duration: float,
    silences: list[tuple[float, float]],
    chunk_seconds: float,
    window: float | None = None,
) -> tuple[list[float], list[float]]:
    """Điểm cắt tại khoảng lặng gần mỗi mốc k × chunk_seconds.

    Trả `(cuts, missing)`: `cuts` là điểm giữa của khoảng lặng dài nhất trong cửa sổ quanh mỗi
    mốc tìm được; `missing` là các mốc không có khoảng lặng nào trong cửa sổ.
    """
    win = SPLIT_WINDOW_SECONDS if window is None else window
    min_part = chunk_seconds / 2  # không sinh đoạn quá ngắn ở đầu, giữa hay cuối file
    cuts: list[float] = []
    missing: list[float] = []
    k = 1
    # Mốc mà phần đuôi phía sau ngắn hơn nửa đoạn thì bỏ — đuôi gộp vào đoạn trước.
    while k * chunk_seconds <= duration - min_part:
        nominal = k * chunk_seconds
        prev = cuts[-1] if cuts else 0.0
        lo = max(nominal - win, prev + min_part)
        hi = min(nominal + win, duration - min_part)
        candidates = [(s, e) for s, e in silences if lo <= (s + e) / 2 <= hi]
        if candidates:
            s, e = max(candidates, key=lambda se: (se[1] - se[0], -abs((se[0] + se[1]) / 2 - nominal)))
            cuts.append(round((s + e) / 2, 3))
        else:
            missing.append(nominal)
        k += 1
    return cuts, missing


def build_prompt(title: str | None, previous_text: str, max_chars: int = PROMPT_MAX_CHARS) -> str | None:
    """Tiêu đề + đuôi transcript đoạn trước (cắt theo từ) để nối ngữ cảnh giữa các đoạn."""
    head = (title or "").strip()
    budget = max_chars - len(head) - 1
    tail = ""
    if previous_text and budget > 0:
        words = previous_text.split()
        picked: list[str] = []
        size = 0
        for w in reversed(words):
            if size + len(w) + 1 > budget:
                break
            picked.append(w)
            size += len(w) + 1
        tail = " ".join(reversed(picked))
    text = "\n".join(p for p in (head, tail) if p)
    return text or None


class FfmpegTools:
    """Cài đặt thật bằng ffmpeg/ffprobe (Homebrew)."""

    def normalize(self, src: Path, dst: Path) -> None:
        tmp = dst.with_name(f".{dst.name}.tmp.ogg")
        _run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-vn",
              "-ac", "1", "-ar", "16000", "-c:a", "libopus", "-b:a", "24k", str(tmp)])
        tmp.replace(dst)

    def silences(self, path: Path, noise_db: float, min_seconds: float) -> list[tuple[float, float]]:
        out = _run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path),
                    "-af", f"silencedetect=noise={noise_db}dB:d={min_seconds}", "-f", "null", "-"],
                   want_stderr=True)
        return parse_silencedetect(out)

    def split_at(self, src: Path, out_dir: Path, cuts: list[float]) -> list[Path]:
        # Cắt vào thư mục tạm rồi chuyển sang — lỗi giữa chừng không để lại bộ đoạn dở dang.
        tmp_dir = out_dir / ".split_tmp"
        shutil.rmtree(tmp_dir, ignore_errors=True)
        tmp_dir.mkdir(parents=True)
        if not cuts:
            shutil.copyfile(src, tmp_dir / "part_00.ogg")
        else:
            _run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-f", "segment",
                  "-segment_times", ",".join(f"{c:.3f}" for c in cuts), "-reset_timestamps", "1",
                  "-c", "copy", str(tmp_dir / "part_%02d.ogg")])
        parts = []
        for p in sorted(tmp_dir.glob(PART_GLOB)):
            target = out_dir / p.name
            p.replace(target)
            parts.append(target)
        tmp_dir.rmdir()
        return parts

    def duration(self, path: Path) -> float:
        out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
        return float(out.strip())


class OpenAITranscriber:
    """`whisper-1` + `verbose_json` + `timestamp_granularities=["segment"]`."""

    def __init__(self, api_key: str, model: str) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key)
        self.model = model

    def transcribe(self, path: Path, prompt: str | None) -> PartTranscript:
        extra = {"prompt": prompt} if prompt else {}
        with path.open("rb") as f:
            r = self._client.audio.transcriptions.create(
                model=self.model, file=f, response_format="verbose_json",
                timestamp_granularities=["segment"], **extra,
            )
        segments = [
            Segment(start=float(s.start), end=float(s.end), text=s.text.strip())
            for s in (r.segments or [])
            if s.text.strip()
        ]
        usage = getattr(r, "usage", None)
        billed = getattr(usage, "seconds", None) if usage is not None else None
        return PartTranscript(segments=segments, billed_seconds=float(billed or r.duration or 0))


# ---------------------------------------------------------------------------
# Điều phối
# ---------------------------------------------------------------------------


@dataclass
class TranscriptionOutcome:
    segments: list[Segment]  # timestamp tuyệt đối
    audio_minutes: float     # tổng phút đã tính phí của mọi đoạn trong cache
    called_parts: list[int]  # chỉ số đoạn gọi API ở lần chạy này


def choose_cuts(full: Path, tools: AudioTools, chunk_seconds: int) -> list[float]:
    """Điểm cắt cho `full` theo D3: khoảng lặng gần mốc; thiếu khoảng lặng → nguyên file."""
    total = tools.duration(full)
    if total <= chunk_seconds:
        return []
    cuts, missing = plan_cuts(total, tools.silences(full, SILENCE_DB, SILENCE_MIN_SECONDS), chunk_seconds)
    if not missing:
        return cuts
    size = full.stat().st_size
    if size <= MAX_UPLOAD_BYTES:
        log.info("Không tìm được khoảng lặng gần mốc %s s → gửi nguyên file (%.1f MB).",
                 [round(m) for m in missing], size / 1e6)
        return []
    log.warning("File %.1f MB vượt giới hạn và thiếu khoảng lặng gần mốc %s s → cắt cứng tại các mốc đó.",
                size / 1e6, [round(m) for m in missing])
    return sorted([*cuts, *missing])


def reset_audio_cache(audio_dir: Path) -> None:
    """Bỏ đoạn đã cắt và kết quả từng đoạn (giữ `full.ogg` để khỏi tải lại)."""
    for p in [*audio_dir.glob(PART_GLOB), *audio_dir.glob("part_*.json"), audio_dir / MANIFEST]:
        p.unlink(missing_ok=True)


def transcribe_audio(
    audio_dir: Path,
    *,
    download: Callable[[Path], Path],
    tools: AudioTools,
    transcriber: Transcriber,
    model: str,
    chunk_seconds: int,
    prompt: str | None,
    on_progress: Callable[[float], None] | None = None,
) -> TranscriptionOutcome:
    audio_dir.mkdir(parents=True, exist_ok=True)
    full = audio_dir / FULL_NAME
    params = {
        "model": model, "chunk_seconds": chunk_seconds, "plan_version": SPLIT_PLAN_VERSION,
        "silence_db": SILENCE_DB, "silence_min_seconds": SILENCE_MIN_SECONDS,
        "window_seconds": SPLIT_WINDOW_SECONDS, "max_upload_bytes": MAX_UPLOAD_BYTES,
    }
    manifest_path = audio_dir / MANIFEST
    if manifest_path.exists() and read_json(manifest_path).get("params") != params:
        reset_audio_cache(audio_dir)  # đổi model/kế hoạch cắt → kết quả từng đoạn không còn đúng

    if not full.exists():
        src = download(audio_dir)
        tools.normalize(src, full)
        if src != full:
            src.unlink(missing_ok=True)

    parts = sorted(audio_dir.glob(PART_GLOB))
    if not parts:
        cuts = choose_cuts(full, tools, chunk_seconds)
        parts = tools.split_at(full, audio_dir, cuts)
        if not parts:
            raise TranscriptionError("ffmpeg không cắt ra đoạn audio nào.")
        atomic_write_json(manifest_path, {"params": params, "cuts": cuts})

    segments: list[Segment] = []
    offset = 0.0
    billed = 0.0
    called: list[int] = []
    for k, part in enumerate(parts):
        cache_path = part.with_suffix(".json")
        if cache_path.exists():
            data = read_json(cache_path)
        else:
            length = tools.duration(part)
            previous = " ".join(s.text for s in segments[-40:])
            result = transcriber.transcribe(part, build_prompt(prompt, previous))
            data = {
                "duration": length,
                "billed_seconds": result.billed_seconds,
                "segments": [s.model_dump() for s in result.segments],
            }
            atomic_write_json(cache_path, data)
            called.append(k)
        length = float(data["duration"])
        for s in data["segments"]:
            # whisper có thể trả `end` vượt độ dài thực của đoạn → kẹp lại để không chồng đoạn sau
            start = min(float(s["start"]), length)
            end = min(max(float(s["end"]), start), length)
            segments.append(
                Segment(start=round(offset + start, 3), end=round(offset + end, 3), text=s["text"])
            )
        offset += length
        billed += float(data["billed_seconds"])
        if on_progress:
            on_progress((k + 1) / len(parts))
    return TranscriptionOutcome(segments=segments, audio_minutes=billed / 60, called_parts=called)

