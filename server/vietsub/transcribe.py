"""Transcription khi không có phụ đề tác giả (task 6.4, design D2, D3, D12).

    tải audio → ffmpeg chuẩn hoá (mono 16 kHz Opus/.ogg) → chọn điểm cắt tại khoảng lặng gần mốc
    ~10 phút (không đủ khoảng lặng → gửi nguyên file) → ffprobe độ dài thực từng đoạn
    → gọi API từng đoạn, `prompt` = câu mẫu + tiêu đề + đuôi transcript đoạn trước (cache `part_NN.json`)
    → cộng offset = tổng độ dài thực các đoạn trước

Spike 6.1: dùng `whisper-1` + `verbose_json` + timestamp segment (`gpt-transcribe` không trả timestamp).
align-cue-timing: xin thêm timestamp từng từ (D69) và ghép từ vào mảnh theo token (D66).
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vietsub.asr_base import PROVIDER_FILES, TranscriptionError
from vietsub.cache import atomic_write_json, read_json
from vietsub.models import Segment, Word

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
# Nằm trong `params` của manifest (D69): `--force=source` chép lại kèm thời gian từ; không nằm
# trong khoá bước `source` nên cache cũ không bị coi là cũ.
WORD_TIMESTAMPS = True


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


def ffmpeg_install_hint() -> str:
    """Lệnh cài ffmpeg theo hệ điều hành của server (ffprobe nằm trong cùng gói)."""
    if sys.platform == "darwin":
        return "cài bằng `brew install ffmpeg`"
    if sys.platform == "win32":
        return "cài bằng `winget install --id=Gyan.FFmpeg -e` rồi mở lại terminal"
    return "cài bằng trình quản lý gói, vd. `sudo apt install ffmpeg`"


def _run(cmd: list[str], *, want_stderr: bool = False) -> str:
    try:
        # ffmpeg ghi UTF-8 trên mọi hệ điều hành; bảng mã mặc định của Windows không phải UTF-8 (D144)
        done = subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except FileNotFoundError as exc:
        raise TranscriptionError(f"Không tìm thấy `{cmd[0]}` — {ffmpeg_install_hint()}.") from exc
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


# Câu mẫu có dấu phẩy, dấu chấm, chữ hoa đầu câu ở đầu prompt — whisper bắt chước văn phong của
# prompt, nên giữ dấu câu cả khi đuôi transcript đoạn trước là chữ thường không dấu (D74).
PUNCTUATION_PRIMER = "Hello, and welcome. Today, we'll talk about it."


def _fit_words(text: str, budget: int, *, keep_tail: bool) -> str:
    """Cắt `text` theo từ cho vừa `budget` ký tự, giữ phần đầu (hoặc phần cuối nếu `keep_tail`)."""
    words = text.split()
    if keep_tail:
        words.reverse()
    picked: list[str] = []
    size = 0
    for w in words:
        extra = len(w) + (1 if picked else 0)
        if size + extra > budget:
            break
        picked.append(w)
        size += extra
    if keep_tail:
        picked.reverse()
    return " ".join(picked)


def build_prompt(title: str | None, previous_text: str, max_chars: int = PROMPT_MAX_CHARS) -> str:
    """Câu mẫu + tiêu đề + đuôi transcript đoạn trước (D74), tổng không quá `max_chars`.

    Thiếu chỗ thì cắt đuôi transcript trước, rồi mới cắt tiêu đề; câu mẫu luôn được giữ.
    """
    head = PUNCTUATION_PRIMER
    budget = max_chars - len(head)
    parts = [head]
    title = (title or "").strip()
    if title and budget > 1:
        fitted = _fit_words(title, budget - 1, keep_tail=False)
        if fitted:
            parts.append(fitted)
            budget -= len(fitted) + 1
    if previous_text and budget > 1:
        tail = _fit_words(previous_text, budget - 1, keep_tail=True)
        if tail:
            parts.append(tail)
    return "\n".join(parts)


class FfmpegTools:
    """Cài đặt thật bằng ffmpeg/ffprobe của hệ thống."""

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


# ---------------------------------------------------------------------------
# Ghép từ của dịch vụ vào mảnh (D66)
# ---------------------------------------------------------------------------

_NORM_DROP = re.compile(r"[^\w]|_", re.UNICODE)


def _norm(token: str) -> str:
    """Chữ thường, bỏ dấu câu và dấu nháy — so sánh token của mảnh với từ của dịch vụ."""
    return _NORM_DROP.sub("", token.lower())


def attach_words(seg: Segment, words: list[tuple[str, float, float]]) -> Segment:
    """Gắn `words` cho mảnh nếu khớp hết token của `seg.text`; không khớp → mảnh giữ nguyên.

    `words`: từ của dịch vụ (không dấu câu) có điểm giữa nằm trong mảnh, theo thứ tự. Mỗi token
    (tách theo khoảng trắng) ứng với một hoặc nhiều từ liên tiếp có chữ (đã chuẩn hoá) nối lại bằng
    token. Token chỉ có dấu câu (vd. "—") dính vào token trước (đầu mảnh thì token sau). `Word.text` lấy token của mảnh để
    giữ dấu câu và chữ hoa; thời gian lấy của dịch vụ.
    """
    tokens: list[str] = []
    lead = ""  # token chỉ có dấu câu ở đầu mảnh → dính vào token có chữ đầu tiên
    for tok in seg.text.split():
        if _norm(tok):
            tokens.append(f"{lead} {tok}" if lead else tok)
            lead = ""
        elif tokens:
            tokens[-1] = f"{tokens[-1]} {tok}"
        else:
            lead = f"{lead} {tok}" if lead else tok
    out: list[Word] = []
    i = 0
    for tok in tokens:
        target = _norm(tok)
        acc, j = "", i
        while j < len(words) and len(acc) < len(target):
            acc += _norm(words[j][0])
            j += 1
        if acc != target:
            return seg
        out.append(Word(text=tok, start=words[i][1], end=words[j - 1][2]))
        i = j
    if i != len(words) or not out:
        return seg
    return seg.model_copy(update={"words": out})


def bucket_words(
    segments: list[Segment], words: list[tuple[str, float, float]]
) -> list[list[tuple[str, float, float]]]:
    """Từ của dịch vụ chia theo mảnh: từ có điểm giữa nằm trong [start, end] của mảnh."""
    buckets: list[list[tuple[str, float, float]]] = [[] for _ in segments]
    k = 0
    for w in words:
        mid = (w[1] + w[2]) / 2
        while k < len(segments) - 1 and mid > segments[k].end:
            k += 1
        if segments and segments[k].start <= mid <= segments[k].end:
            buckets[k].append(w)
    return buckets


def attach_all_words(
    segments: list[Segment], words: list[tuple[str, float, float]]
) -> tuple[list[Segment], list[int]]:
    """Chia từ vào mảnh theo điểm giữa rồi `attach_words`; trả mảnh và chỉ số mảnh không khớp."""
    buckets = bucket_words(segments, words)
    result: list[Segment] = []
    failed: list[int] = []
    for idx, (seg, bucket) in enumerate(zip(segments, buckets)):
        attached = attach_words(seg, bucket)
        if attached.words is None:
            failed.append(idx)
        result.append(attached)
    return result, failed


class OpenAITranscriber:
    """`whisper-1` + `verbose_json` + `timestamp_granularities=["word", "segment"]` (D69)."""

    def __init__(self, api_key: str, model: str, *, max_retries: int | None = None,
                 timeout: float | None = None) -> None:
        from openai import DefaultHttpxClient, OpenAI

        # `max_retries=0`: gọi lại do `with_retries` đảm nhận theo D98, không chồng retry của SDK.
        # Không đi theo chuyển hướng (SDK mặc định có): key và audio chỉ được tới đúng dịch vụ.
        extra: dict[str, object] = {"http_client": DefaultHttpxClient(follow_redirects=False)}
        if max_retries is not None:
            extra["max_retries"] = max_retries
        if timeout is not None:
            extra["timeout"] = timeout
        self._client = OpenAI(api_key=api_key, **extra)  # type: ignore[arg-type]
        self.model = model

    def transcribe(self, path: Path, prompt: str | None) -> PartTranscript:
        extra = {"prompt": prompt} if prompt else {}
        with path.open("rb") as f:
            r = self._client.audio.transcriptions.create(
                model=self.model, file=f, response_format="verbose_json",
                timestamp_granularities=["word", "segment"], **extra,
            )
        segments = [
            Segment(start=float(s.start), end=float(s.end), text=s.text.strip())
            for s in (r.segments or [])
            if s.text.strip()
        ]
        words = [(str(w.word), float(w.start), float(w.end)) for w in (getattr(r, "words", None) or [])]
        buckets = bucket_words(segments, words)
        segments, failed = attach_all_words(segments, words)
        if failed:
            log.warning("%s: %d/%d mảnh không ghép được thời gian từ (mảnh %s) → ước lượng.",
                        path.name, len(failed), len(segments), failed[:20])
            for i in failed[:10]:  # đủ để nhận ra kiểu token lệch (số, gạch nối…) mà không ngập log
                log.warning("  mảnh %d: %r ↔ từ %r", i, segments[i].text, [w[0] for w in buckets[i]])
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


def _shift_words(raw: list[dict] | None, offset: float, length: float) -> list[Word] | None:
    """Kẹp thời gian từ vào [0, length], giữ tăng dần, rồi cộng offset — như với mảnh."""
    if not raw:
        return None
    out: list[Word] = []
    prev = 0.0
    for w in raw:
        start = min(max(float(w["start"]), prev, 0.0), length)
        end = min(max(float(w["end"]), start), length)
        out.append(Word(text=w["text"], start=round(offset + start, 3), end=round(offset + end, 3),
                        timed=bool(w.get("timed", True))))
        prev = start
    return out


def reset_whisper_parts(audio_dir: Path) -> None:
    """Bỏ đoạn đã cắt và kết quả từng đoạn của Whisper (giữ `full.ogg`)."""
    for p in [*audio_dir.glob(PART_GLOB), *audio_dir.glob("part_*.json"), audio_dir / MANIFEST]:
        p.unlink(missing_ok=True)


def reset_audio_cache(audio_dir: Path) -> None:
    """Bỏ đoạn đã cắt, kết quả từng đoạn, kết quả và mã job của các dịch vụ khác (D99);
    giữ `full.ogg` để khỏi tải lại."""
    reset_whisper_parts(audio_dir)
    for name in PROVIDER_FILES:
        (audio_dir / name).unlink(missing_ok=True)


def ensure_full_audio(audio_dir: Path, *, download: Callable[[Path], Path], tools: AudioTools) -> Path:
    """`audio/full.ogg` (mono 16 kHz Opus); chưa có thì tải và chuẩn hoá. Dùng chung cho mọi dịch vụ."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    full = audio_dir / FULL_NAME
    if not full.exists():
        src = download(audio_dir)
        tools.normalize(src, full)
        if src != full:
            src.unlink(missing_ok=True)
    return full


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
        "word_timestamps": WORD_TIMESTAMPS,
    }
    manifest_path = audio_dir / MANIFEST
    if manifest_path.exists() and read_json(manifest_path).get("params") != params:
        reset_whisper_parts(audio_dir)  # đổi model/kế hoạch cắt → kết quả từng đoạn không còn đúng

    ensure_full_audio(audio_dir, download=download, tools=tools)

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
                "segments": [s.model_dump(mode="json") for s in result.segments],
            }
            atomic_write_json(cache_path, data)
            called.append(k)
        length = float(data["duration"])
        for s in data["segments"]:
            # whisper có thể trả `end` vượt độ dài thực của đoạn → kẹp lại để không chồng đoạn sau
            start = min(float(s["start"]), length)
            end = min(max(float(s["end"]), start), length)
            segments.append(Segment(
                start=round(offset + start, 3), end=round(offset + end, 3), text=s["text"],
                words=_shift_words(s.get("words"), offset, length),
            ))
        offset += length
        billed += float(data["billed_seconds"])
        if on_progress:
            on_progress((k + 1) / len(parts))
    return TranscriptionOutcome(segments=segments, audio_minutes=billed / 60, called_parts=called)

