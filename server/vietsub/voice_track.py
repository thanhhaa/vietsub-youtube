"""File giọng Việt trọn video: ghép giọng từng câu thành một file Ogg Opus (add-voice-audio-file D188–D191).

    <cache_dir>/<video_id>/voice/
      track.ogg   — một kênh, 48 kHz, trục thời gian trùng với video; tag `VIETSUB` chứa mốc từng câu
      track.json  — {"v", "key", "bytes", "duration"}; `key` cho biết file còn khớp `cues.json` hay không
      pushed.json — {"key", "target"}: bản `track.ogg` đang có trên R2; do `cloud.py` ghi (D202)

Module này chỉ đọc giọng đã có trong cache (`voice.audio_path`), không gọi dịch vụ đọc.

Mỗi câu được giải mã, xếp lịch rồi ghi ngay vào ffmpeg đang mã hoá, nên bộ nhớ chỉ giữ một câu. Mốc trong tag lấy từ số
mẫu đã ghi thật, vì vậy chỉ biết đủ sau câu cuối: tag được gắn ở bước sau bằng cách chép nguyên luồng Opus (`-c copy`,
không mã hoá lại).
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from vietsub.cache import VideoCache, atomic_write_json, read_json, sha256_text
from vietsub.resegment import with_sentence_ids
from vietsub.transcribe import ffmpeg_install_hint
from vietsub.voice import CACHE_VERSION, VOICE_NAME, SentenceNotFound, audio_path, spoken_text, voice_dir

log = logging.getLogger(__name__)

TRACK_VERSION = 1  # `v` của tag và của track.json; extension từ chối số khác (D188)
TRACK_NAME = "track.ogg"
TRACK_INFO_NAME = "track.json"
TAG_NAME = "VIETSUB"
SAMPLE_RATE = 48_000
BITRATE = "32k"
MAX_CATCH_UP = 1.3  # cùng giá trị với `MAX_CATCH_UP` của extension/voice-sub.js (D189)

_SAMPLE_BYTES = 2  # s16le, một kênh
_SILENCE = bytes(SAMPLE_RATE * _SAMPLE_BYTES)  # im lặng ghi từng giây một: khoảng trống có thể dài nhiều phút
_FFMPEG: tuple[str, ...] = ("ffmpeg",)
_PCM_ARGS = ("-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1")


TrackState = Literal["none", "stale", "ready"]


class VoiceTrackError(RuntimeError):
    """Không ghép được file giọng; `track.ogg` có sẵn (nếu có) không bị thay."""


class TrackInfo(BaseModel):
    """Nội dung `track.json`."""

    v: int
    key: str
    bytes: int
    duration: float  # giây


# --- Câu và khoá nội dung (D191) -------------------------------------------------------------------------


@dataclass(frozen=True)
class TrackSentence:
    sid: int
    start: float
    end: float
    text: str | None  # chữ được đọc; `None` khi câu không có lời


def track_sentences(cache: VideoCache) -> list[TrackSentence]:
    """Mọi câu của `cues.json` theo thứ tự; chữ được đọc giống hệt `VoiceService.speak`.

    `SentenceNotFound` khi chưa có phụ đề, không đọc được, hoặc phụ đề cũ không biết cue nào thuộc câu nào.
    """
    try:
        data = read_json(cache.step_path("cues"))
    except FileNotFoundError:
        raise SentenceNotFound("Video chưa có phụ đề") from None
    except (OSError, ValueError) as exc:
        log.warning("Không đọc được cues.json của %s: %s", cache.video_id, type(exc).__name__)
        raise SentenceNotFound("Không đọc được phụ đề của video") from None
    cues = with_sentence_ids(cache, data.get("cues") if isinstance(data, dict) else None)
    grouped: dict[int, list[dict[str, Any]]] = {}
    try:
        for cue in cues:
            grouped.setdefault(int(cue["sid"]), []).append(cue)
        return [
            TrackSentence(sid, float(group[0]["start"]), float(group[-1]["end"]),
                          spoken_text(" ".join(str(c.get("vi") or "") for c in group)))
            for sid, group in grouped.items()
        ]
    except (KeyError, TypeError, ValueError):
        raise SentenceNotFound("Phụ đề không ghi câu của từng dòng, cần làm mới phụ đề") from None


def missing_voices(cache: VideoCache, sentences: Sequence[TrackSentence]) -> dict[str, int]:
    """Chữ chưa có giọng → `sid` của câu đầu tiên đọc chữ đó.

    Hai câu trùng chữ dùng chung một file giọng nên chỉ tính một lần: tổng độ dài các khoá đúng bằng số ký tự mà
    `VoiceService.speak` sẽ gửi và cộng vào `usage.json`.
    """
    first: dict[str, int] = {}
    for s in sentences:
        if s.text is not None:
            first.setdefault(s.text, s.sid)
    return {text: sid for text, sid in first.items() if not _has_voice(audio_path(cache, text))}


def _has_voice(path: Path) -> bool:
    """File giọng 0 byte tính là chưa có, như `VoiceService.speak`."""
    return path.is_file() and path.stat().st_size > 0


def track_key(sentences: Sequence[TrackSentence]) -> str:
    """Khoá nội dung: đổi khi chữ được đọc hoặc thời gian của bất kỳ câu nào đổi.

    Có `CACHE_VERSION` của giọng từng câu: tăng số đó để bỏ giọng cũ thì file đã ghép cũng thành cũ.
    """
    return sha256_text(json.dumps(
        [TRACK_VERSION, CACHE_VERSION, VOICE_NAME, [[s.sid, s.start, s.end, s.text] for s in sentences]],
        ensure_ascii=False, separators=(",", ":"),
    ))


def track_path(cache: VideoCache) -> Path:
    return voice_dir(cache) / TRACK_NAME


def _info_path(cache: VideoCache) -> Path:
    return voice_dir(cache) / TRACK_INFO_NAME


def fresh_track(cache: VideoCache) -> TrackInfo | None:
    """Thông tin `track.ogg` khi file còn khớp phụ đề hiện tại, không thì `None`. Chỉ đọc.

    Không có `track.json` thì trả lời ngay, không đọc `cues.json`.
    """
    try:
        info = TrackInfo.model_validate(read_json(_info_path(cache)))
        if track_path(cache).stat().st_size != info.bytes:
            return None
        return info if info.key == track_key(track_sentences(cache)) else None
    except (OSError, ValueError, ValidationError, SentenceNotFound):
        return None


def track_state(cache: VideoCache) -> TrackState:
    """`none`: chưa tạo file; `stale`: file không còn khớp phụ đề; `ready`: tải được. Chỉ đọc."""
    if fresh_track(cache) is not None:
        return "ready"
    return "stale" if track_path(cache).is_file() else "none"


def read_track(cache: VideoCache) -> bytes | None:
    """Nội dung `track.ogg` khi file còn khớp phụ đề hiện tại, không thì `None`. Chỉ đọc."""
    info = fresh_track(cache)
    if info is None:
        return None
    try:
        data = track_path(cache).read_bytes()
    except OSError as exc:
        log.warning("Không đọc được file giọng của video %s: %s", cache.video_id, exc)
        return None
    return data if len(data) == info.bytes else None  # file vừa bị thay giữa hai lần đọc


# --- Lịch đọc (D189) -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Clip:
    """Giọng một câu đã xếp chỗ; `start` tính bằng số mẫu từ đầu track."""

    sid: int
    start: int
    pcm: bytes

    @property
    def end(self) -> int:
        return self.start + len(self.pcm) // _SAMPLE_BYTES


def catch_up_rate(length: int, start: int, next_start: int | None) -> float:
    """Tốc độ đọc 1–1,3 để giọng dài `length` bắt đầu ở `start` xong trước `next_start` (`None`: câu cuối)."""
    if next_start is None:
        return 1.0
    room = next_start - start
    if room <= 0:
        return MAX_CATCH_UP
    return min(MAX_CATCH_UP, max(1.0, length / room))


def lay_out(sentences: Sequence[TrackSentence], voice: Callable[[TrackSentence, float], bytes]) -> Iterator[Clip]:
    """Xếp lần lượt các câu có lời. `voice(câu, tốc độ)` trả PCM s16le 48 kHz một kênh.

    Câu bắt đầu ở đầu câu trong video, hoặc ngay sau câu trước nếu câu trước chưa xong. `atempo` cho độ dài lệch dự
    tính tới khoảng 0,02 giây, nên chỗ kết thúc lấy từ PCM thật: hai câu không bao giờ chồng nhau. Câu đọc xong sớm thì
    câu sau vẫn đúng giờ; xong muộn thì câu sau tự tính lại khoảng trống từ lúc bắt đầu thật. Sai số không cộng dồn.
    """
    spoken = [s for s in sentences if s.text is not None]
    starts = [round(s.start * SAMPLE_RATE) for s in spoken]
    free_at = 0
    for i, sentence in enumerate(spoken):
        start = max(starts[i], free_at)
        pcm = voice(sentence, 1.0)
        rate = catch_up_rate(len(pcm) // _SAMPLE_BYTES, start, starts[i + 1] if i + 1 < len(starts) else None)
        if rate > 1:
            pcm = voice(sentence, rate)
        clip = Clip(sentence.sid, start, pcm)
        free_at = clip.end
        yield clip


# --- ffmpeg (D190) ---------------------------------------------------------------------------------------


def _command(*args: str) -> list[str]:
    return [*_FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args]


def _missing_ffmpeg() -> VoiceTrackError:
    return VoiceTrackError(f"Không tìm thấy `ffmpeg` — {ffmpeg_install_hint()}.")


def require_ffmpeg() -> None:
    """`VoiceTrackError` kèm lệnh cài khi máy không có ffmpeg; gọi trước khi tốn phí đọc."""
    if shutil.which(_FFMPEG[0]) is None:
        raise _missing_ffmpeg()


def _ffmpeg_failed(what: str, stderr: bytes) -> VoiceTrackError:
    # ffmpeg ghi UTF-8 trên mọi hệ điều hành (D144)
    detail = stderr.decode("utf-8", errors="replace").strip()[-500:]
    return VoiceTrackError(f"{what}: {detail or 'ffmpeg dừng mà không báo lý do'}")


def _run(what: str, *args: str) -> bytes:
    """Chạy ffmpeg tới khi xong, trả stdout."""
    try:
        done = subprocess.run(_command(*args), stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except FileNotFoundError:
        raise _missing_ffmpeg() from None
    if done.returncode != 0:
        raise _ffmpeg_failed(what, done.stderr)
    return done.stdout


def _decode(path: Path, sid: int, rate: float) -> bytes:
    """PCM của một câu, đọc nhanh `rate` lần và giữ nguyên cao độ."""
    speed = ("-af", f"atempo={rate:.6f}") if rate != 1 else ()
    pcm = _run(f"Không đọc được giọng câu {sid}", "-i", str(path), *speed, *_PCM_ARGS, "pipe:1")
    if not pcm:
        raise VoiceTrackError(f"Giọng câu {sid} không có âm thanh")
    return pcm


class _Encoder:
    """Tiến trình ffmpeg mã hoá Opus từ PCM ghi dần vào stdin; ra khỏi `with` thì tiến trình chắc chắn đã dừng.

    stderr ghi vào tệp tạm thay vì ống: không ai phải đọc song song nên không deadlock dù ffmpeg in nhiều lỗi.
    """

    def __init__(self, out: Path) -> None:
        self._stderr = tempfile.TemporaryFile()
        try:
            self._proc = subprocess.Popen(
                _command(*_PCM_ARGS, "-i", "pipe:0", "-c:a", "libopus", "-b:a", BITRATE, "-f", "ogg", str(out)),
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self._stderr,
            )
        except BaseException as exc:
            self._stderr.close()
            if isinstance(exc, FileNotFoundError):
                raise _missing_ffmpeg() from None
            raise

    def __enter__(self) -> _Encoder:
        return self

    def __exit__(self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        if self._proc.poll() is None:
            self._proc.kill()
        self._proc.wait()
        self._close_stdin()
        self._stderr.close()

    def write(self, pcm: bytes) -> None:
        assert self._proc.stdin is not None
        try:
            self._proc.stdin.write(pcm)
        except OSError:  # BrokenPipeError; Windows có thể báo EINVAL
            raise self._failure() from None

    def write_silence(self, samples: int) -> None:
        left = samples * _SAMPLE_BYTES
        while left > 0:
            self.write(_SILENCE[:left])
            left -= len(_SILENCE)

    def finish(self) -> None:
        """Báo hết dữ liệu và chờ ffmpeg ghi xong file."""
        if not self._close_stdin() or self._proc.wait() != 0:
            raise self._failure()

    def _close_stdin(self) -> bool:
        assert self._proc.stdin is not None
        try:
            self._proc.stdin.close()  # còn đẩy nốt phần đệm nên cũng gặp lỗi ống đứt
        except OSError:
            return False
        return True

    def _failure(self) -> VoiceTrackError:
        try:
            self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._stderr.seek(0)
        return _ffmpeg_failed("ffmpeg mã hoá file giọng bị lỗi", self._stderr.read())


def _write_tagged(encoded: Path, out: Path, tag: str) -> None:
    """Chép `encoded` sang `out` kèm tag `VIETSUB`.

    Tag đi qua file `ffmetadata`: video dài cho tag trên 19 KB, còn dòng lệnh Windows tối đa 32.767 ký tự.
    """
    meta = encoded.with_suffix(".txt")
    escaped = re.sub(r"([=;#\\\n])", r"\\\1", tag)
    meta.write_text(f";FFMETADATA1\n{TAG_NAME}={escaped}\n", encoding="utf-8", newline="\n")
    _run("Không ghi được mốc câu vào file giọng", "-i", str(encoded), "-f", "ffmetadata", "-i", str(meta),
         "-map", "0:a", "-map_metadata:s:a:0", "1:g", "-c", "copy", "-f", "ogg", str(out))


# --- Tạo file --------------------------------------------------------------------------------------------


def build_track(cache: VideoCache, on_progress: Callable[[int, int], None] | None = None) -> TrackInfo:
    """Ghép `track.ogg` từ giọng đã có trong cache rồi ghi `track.json`.

    `on_progress(số câu đã ghép, tổng số câu có lời)` được gọi sau mỗi câu. `SentenceNotFound` như `track_sentences`;
    `VoiceTrackError` khi còn câu chưa có giọng, không câu nào có lời, thiếu ffmpeg hoặc ffmpeg lỗi.
    """
    sentences = track_sentences(cache)
    voices = {s.sid: audio_path(cache, s.text) for s in sentences if s.text is not None}
    if not voices:
        raise VoiceTrackError("Phụ đề không có câu nào có lời để đọc")
    for sid, path in voices.items():
        if not _has_voice(path):
            raise VoiceTrackError(f"Câu {sid} chưa có giọng")

    segments: list[tuple[int, float, float]] = []
    position = 0
    with tempfile.TemporaryDirectory(dir=voice_dir(cache), prefix=".track-") as work:
        encoded, tagged = Path(work) / "encoded.ogg", Path(work) / "tagged.ogg"
        with _Encoder(encoded) as encoder:
            for clip in lay_out(sentences, lambda s, rate: _decode(voices[s.sid], s.sid, rate)):
                encoder.write_silence(clip.start - position)
                encoder.write(clip.pcm)
                position = clip.end
                segments.append((clip.sid, round(clip.start / SAMPLE_RATE, 2), round(clip.end / SAMPLE_RATE, 2)))
                if on_progress:
                    on_progress(len(segments), len(voices))
            encoder.finish()
        _write_tagged(encoded, tagged, json.dumps(
            {"v": TRACK_VERSION, "video_id": cache.video_id, "segments": segments}, separators=(",", ":")))
        info = TrackInfo(v=TRACK_VERSION, key=track_key(sentences), bytes=tagged.stat().st_size,
                         duration=round(position / SAMPLE_RATE, 2))
        # Bỏ track.json cũ trước khi thay file: dừng giữa hai bước thì file không có khoá (phải tạo lại), chứ không bao
        # giờ có khoá của bản này đi với âm thanh của bản kia.
        _info_path(cache).unlink(missing_ok=True)
        os.replace(tagged, track_path(cache))
    atomic_write_json(_info_path(cache), info)
    return info
