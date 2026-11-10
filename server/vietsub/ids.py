"""Tách và kiểm tra ID video YouTube (task 2.1)."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_SHORT_HOSTS = {"youtu.be", "www.youtu.be"}


class InvalidVideoId(ValueError):
    """Chuỗi đầu vào không phải URL/ID video YouTube hợp lệ."""


def is_valid_video_id(value: str) -> bool:
    return bool(_ID_RE.fullmatch(value))


def parse_video_id(value: str) -> str:
    """Nhận URL (`watch?v=`, `youtu.be/`, `/embed/`, `/live/`) hoặc ID trần, trả ID 11 ký tự."""
    text = value.strip()
    if is_valid_video_id(text):
        return text

    url = text if "://" in text else f"https://{text}"
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()

    candidate: str | None = None
    if host in _SHORT_HOSTS:
        candidate = parsed.path.lstrip("/").split("/", 1)[0]
    elif host in _YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            candidate = (parse_qs(parsed.query).get("v") or [None])[0]
        else:
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in {"embed", "live", "v"}:
                candidate = parts[1]

    if candidate is None or not is_valid_video_id(candidate):
        raise InvalidVideoId(f"Không nhận ra ID video YouTube trong: {value!r}")
    return candidate
