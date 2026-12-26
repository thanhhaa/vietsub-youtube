"""Lấy metadata và phụ đề tác giả bằng yt-dlp, parse json3/vtt → Segment[] (task 2.2, D2)."""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from vietsub.models import Segment, TranscriptSource


class SourceError(RuntimeError):
    """Không lấy được transcript; thông điệp nêu nguyên nhân."""


class VideoUnavailable(SourceError):
    pass


class YouTubeBlocked(SourceError):
    """YouTube tạm chặn mạng này: 429 hoặc đòi xác nhận không phải bot (fix-job-failure-handling D167)."""


class VideoSource(Protocol):
    """Ranh giới mạng tới YouTube — test thay bằng bản giả."""

    def extract_info(self, video_id: str) -> dict[str, Any]: ...

    def fetch_text(self, url: str) -> str: ...

    def download_audio(self, video_id: str, dest_dir: Path) -> Path: ...


_UNAVAILABLE_HINTS = (
    "private video", "video unavailable", "this video is unavailable", "has been removed",
    "not available", "sign in to confirm your age", "members-only", "does not exist",
    "incomplete youtube id",
)
# `yt-dlp` không có lớp lỗi riêng cho việc bị chặn. Câu gốc dùng dấu nháy cong: "confirm you’re not a bot".
_BLOCKED_HINTS = ("not a bot", "http error 429", "too many requests")


def _check_blocked(exc: BaseException, video_id: str | None = None) -> None:
    """Ném `YouTubeBlocked` nếu `exc` là lỗi bị chặn; không thì trả về để người gọi xử lý như cũ."""
    if any(h in str(exc).lower() for h in _BLOCKED_HINTS):
        what = f" (video {video_id})" if video_id else ""
        raise YouTubeBlocked(
            f"YouTube đang tạm chặn mạng này{what}: gọi quá nhiều hoặc bị đòi xác nhận không phải bot. Chờ một lúc rồi "
            "thử lại, hoặc đổi sang mạng khác. Đừng thử lại liên tục, có thể bị chặn lâu hơn."
        ) from exc


class YtDlpSource:
    """Cài đặt thật bằng yt-dlp (chỉ metadata + phụ đề, không tải video)."""

    def __init__(self) -> None:
        import yt_dlp

        self._ydl = yt_dlp.YoutubeDL(
            {"skip_download": True, "quiet": True, "no_warnings": True, "noplaylist": True}
        )

    def extract_info(self, video_id: str) -> dict[str, Any]:
        from yt_dlp.utils import DownloadError

        try:
            info = self._ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}", download=False
            )
        except DownloadError as exc:
            _check_blocked(exc, video_id)
            text = str(exc)
            if any(h in text.lower() for h in _UNAVAILABLE_HINTS):
                raise VideoUnavailable(
                    f"Không truy cập được video {video_id} (không tồn tại hoặc riêng tư): {text}"
                ) from exc
            raise SourceError(
                f"yt-dlp lỗi khi lấy thông tin video {video_id}: {text}. "
                "Nếu YouTube vừa thay đổi, thử `uv lock --upgrade-package yt-dlp`."
            ) from exc
        return dict(info or {})

    def fetch_text(self, url: str) -> str:
        try:
            with self._ydl.urlopen(url) as resp:
                data: bytes = resp.read()
        except Exception as exc:
            _check_blocked(exc)
            raise
        return data.decode("utf-8")

    def download_audio(self, video_id: str, dest_dir: Path) -> Path:
        """Tải luồng audio tốt nhất (không chuyển mã) vào `dest_dir/source.<ext>`."""
        import yt_dlp
        from yt_dlp.utils import DownloadError

        dest_dir.mkdir(parents=True, exist_ok=True)
        opts = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "format": "bestaudio/best", "outtmpl": str(dest_dir / "source.%(ext)s"),
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
                path = Path(ydl.prepare_filename(info))
        except DownloadError as exc:
            _check_blocked(exc, video_id)
            raise SourceError(f"Không tải được audio của video {video_id}: {exc}") from exc
        if not path.exists():
            raise SourceError(f"Không tìm thấy file audio đã tải: {path}")
        return path


# ---------------------------------------------------------------------------
# Chọn biến thể phụ đề
# ---------------------------------------------------------------------------


def choose_subtitle_lang(available: Sequence[str], priority: Sequence[str]) -> str | None:
    """Theo `priority`; nếu không có thì biến thể `en-*` đầu tiên theo chữ cái (D2)."""
    langs = set(available)
    for lang in priority:
        if lang in langs:
            return lang
    variants = sorted(lang for lang in langs if lang.lower().startswith("en-"))
    return variants[0] if variants else None


def _pick_format(tracks: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    for ext in ("json3", "vtt"):
        for t in tracks:
            if t.get("ext") == ext and t.get("url"):
                return t
    return None


# ---------------------------------------------------------------------------
# Parse phụ đề
# ---------------------------------------------------------------------------


_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str) -> str:
    return " ".join(html.unescape(_TAG_RE.sub("", text)).split())


def parse_json3(text: str) -> list[Segment]:
    data = json.loads(text)
    segments: list[Segment] = []
    for event in data.get("events", []):
        segs = event.get("segs")
        if not segs or "tStartMs" not in event:
            continue
        content = _clean("".join(s.get("utf8", "") for s in segs))
        if not content:
            continue
        start = event["tStartMs"] / 1000
        end = start + event.get("dDurationMs", 0) / 1000
        segments.append(Segment(start=round(start, 3), end=round(end, 3), text=content))
    return segments


_VTT_TIME = r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})"
_VTT_CUE_RE = re.compile(rf"^{_VTT_TIME}\s+-->\s+{_VTT_TIME}")


def _vtt_seconds(h: str | None, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_vtt(text: str) -> list[Segment]:
    segments: list[Segment] = []
    blocks = re.split(r"\r?\n\s*\r?\n", text.replace("﻿", ""))
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        for i, line in enumerate(lines):
            m = _VTT_CUE_RE.match(line.strip())
            if not m:
                continue
            g = m.groups()
            start, end = _vtt_seconds(*g[:4]), _vtt_seconds(*g[4:])
            content = _clean(" ".join(lines[i + 1 :]))
            if content:
                segments.append(Segment(start=start, end=end, text=content))
            break
    return segments


def clip_overlaps(segments: list[Segment]) -> list[Segment]:
    """Cắt `end` của mảnh về `start` của mảnh kế nếu chồng nhau.

    Phụ đề tự sinh hiển thị cuộn 2 dòng nên event chồng thời gian; không cắt thì khoảng
    lặng giữa các mảnh luôn âm và quy tắc ngắt câu theo khoảng lặng (D4) không bao giờ chạy.
    """
    result: list[Segment] = []
    for cur, nxt in zip(segments, [*segments[1:], None]):
        end = cur.end
        if nxt is not None and cur.start <= nxt.start < end:
            end = nxt.start
        result.append(Segment(start=cur.start, end=end, text=cur.text))
    return result


def parse_subtitle(text: str, ext: str) -> list[Segment]:
    if ext == "json3":
        return clip_overlaps(parse_json3(text))
    if ext == "vtt":
        return clip_overlaps(parse_vtt(text))
    raise SourceError(f"Định dạng phụ đề không hỗ trợ: {ext}")


# ---------------------------------------------------------------------------
# Chọn nguồn transcript (task 6.3, design D2)
# ---------------------------------------------------------------------------


@dataclass
class FetchedTranscript:
    segments: list[Segment]
    source: TranscriptSource
    source_lang: str | None  # biến thể phụ đề đã chọn; None khi transcribed
    title: str | None
    duration: float | None


# (video_id, title) → Segment[] với timestamp tuyệt đối theo toàn video
Transcribe = Callable[[str, str | None], list[Segment]]

AUTO_LANG_PRIORITY = ("en-orig", "en")


def _english(tracks: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    return {k: v for k, v in tracks.items() if k == "en" or k.lower().startswith("en-")}


def _load_track(
    source: VideoSource, video_id: str, lang: str, tracks: list[dict[str, Any]]
) -> list[Segment]:
    track = _pick_format(tracks)
    if track is None:
        raise SourceError(f"Phụ đề {lang} của video {video_id} không có định dạng json3/vtt.")
    segments = parse_subtitle(source.fetch_text(track["url"]), track["ext"])
    if not segments:
        raise SourceError(f"Phụ đề {lang} của video {video_id} rỗng.")
    return segments


def fetch_transcript(
    source: VideoSource,
    video_id: str,
    *,
    priority: Sequence[str],
    allow_auto_captions: bool,
    transcribe: Transcribe,
) -> FetchedTranscript:
    """Phụ đề tác giả → (nếu bật) phụ đề tự sinh → transcription.

    Phụ đề tự sinh chỉ được dùng khi `allow_auto_captions` bật (spec transcript-source);
    khi tắt, video không có phụ đề tác giả luôn đi nhánh transcription.
    """
    info = source.extract_info(video_id)
    title = info.get("title")
    raw_duration = info.get("duration")
    duration = float(raw_duration) if raw_duration is not None else None

    manual = _english(info.get("subtitles") or {})
    lang = choose_subtitle_lang(list(manual), priority)
    if lang is not None:
        segments = _load_track(source, video_id, lang, manual[lang])
        return FetchedTranscript(segments, "manual_subs", lang, title, duration)

    if allow_auto_captions:
        auto = _english(info.get("automatic_captions") or {})
        auto_lang = choose_subtitle_lang(list(auto), AUTO_LANG_PRIORITY)
        if auto_lang is not None:
            segments = _load_track(source, video_id, auto_lang, auto[auto_lang])
            return FetchedTranscript(segments, "auto_captions", auto_lang, title, duration)

    segments = transcribe(video_id, title)
    if not segments:
        raise SourceError(f"Transcription của video {video_id} không có nội dung.")
    return FetchedTranscript(segments, "transcribed", None, title, duration)
