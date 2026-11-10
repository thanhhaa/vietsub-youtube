"""Lấy metadata và phụ đề tác giả bằng yt-dlp, parse json3/vtt → Segment[] (task 2.2, D2)."""

from __future__ import annotations

import html
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from vietsub.models import Segment


class SourceError(RuntimeError):
    """Không lấy được transcript; thông điệp nêu nguyên nhân."""


class VideoUnavailable(SourceError):
    pass


class NoManualSubtitles(SourceError):
    pass


class VideoSource(Protocol):
    """Ranh giới mạng tới YouTube — test thay bằng bản giả."""

    def extract_info(self, video_id: str) -> dict[str, Any]: ...

    def fetch_text(self, url: str) -> str: ...


_UNAVAILABLE_HINTS = (
    "private video", "video unavailable", "this video is unavailable", "has been removed",
    "not available", "sign in to confirm your age", "members-only", "does not exist",
    "incomplete youtube id",
)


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
        with self._ydl.urlopen(url) as resp:
            data: bytes = resp.read()
        return data.decode("utf-8")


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


def parse_subtitle(text: str, ext: str) -> list[Segment]:
    if ext == "json3":
        return parse_json3(text)
    if ext == "vtt":
        return parse_vtt(text)
    raise SourceError(f"Định dạng phụ đề không hỗ trợ: {ext}")


# ---------------------------------------------------------------------------
# Lấy transcript từ phụ đề tác giả
# ---------------------------------------------------------------------------


@dataclass
class FetchedTranscript:
    segments: list[Segment]
    source: str  # "manual_subs"
    source_lang: str
    title: str | None
    duration: float | None


def fetch_manual_transcript(
    source: VideoSource, video_id: str, priority: Sequence[str]
) -> FetchedTranscript:
    info = source.extract_info(video_id)
    subs: dict[str, list[dict[str, Any]]] = info.get("subtitles") or {}
    english = {k: v for k, v in subs.items() if k == "en" or k.lower().startswith("en-")}
    lang = choose_subtitle_lang(list(english), priority)
    if lang is None:
        raise NoManualSubtitles(
            f"Video {video_id} không có phụ đề tiếng Anh do tác giả upload — "
            "chưa hỗ trợ video không có phụ đề tác giả (Phase 1)."
        )
    track = _pick_format(english[lang])
    if track is None:
        raise SourceError(f"Phụ đề {lang} của video {video_id} không có định dạng json3/vtt.")
    segments = parse_subtitle(source.fetch_text(track["url"]), track["ext"])
    if not segments:
        raise SourceError(f"Phụ đề {lang} của video {video_id} rỗng.")
    duration = info.get("duration")
    return FetchedTranscript(
        segments=segments,
        source="manual_subs",
        source_lang=lang,
        title=info.get("title"),
        duration=float(duration) if duration is not None else None,
    )
