"""Tên file và header tải về của `en.srt` / `vi.srt` / `cues.json` (add-video-dashboard D84).

Dùng chung cho endpoint `GET /videos/{video_id}/files/{name}` (`api.py`) và cho bản đồng bộ
lên Cloudflare R2 (`cloud.py`, add-cloud-dashboard D89), để hai nơi luôn trả cùng header.
"""

from __future__ import annotations

from urllib.parse import quote

DOWNLOAD_MEDIA_TYPES = {
    "en.srt": "application/x-subrip; charset=utf-8",
    "vi.srt": "application/x-subrip; charset=utf-8",
    "cues.json": "application/json",
}


def download_filename(title: str | None, video_id: str, name: str) -> str:
    """`<tiêu đề> [<id>].<name>` — tiêu đề làm sạch như tên file mặc định của yt-dlp (D84)."""
    from yt_dlp.utils import sanitize_filename

    clean = sanitize_filename(title).strip() if title else ""
    return f"{clean} [{video_id}].{name}" if clean else f"{video_id}.{name}"


def content_disposition(filename: str) -> str:
    """`attachment` kèm `filename` ASCII dự phòng và `filename*` UTF-8 (RFC 6266/5987)."""
    fallback = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in filename)
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"
