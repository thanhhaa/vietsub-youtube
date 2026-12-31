"""File tải được của một video: danh sách, nội dung, tên và header (add-video-dashboard D84).

`en.srt`, `vi.srt`, `cues.json` có khi video đã dịch; `vi.ogg` là file giọng Việt trọn video, chỉ có khi còn khớp bản
dịch hiện tại (add-voice-audio-file D191).

Dùng chung cho endpoint `GET /videos/{video_id}/files/{name}` (`api.py`) và cho bản đồng bộ
lên Cloudflare R2 (`cloud.py`, add-cloud-dashboard D89), để hai nơi luôn trả cùng header.
"""

from __future__ import annotations

from urllib.parse import quote

from vietsub.cache import VideoCache
from vietsub.export import file_bytes
from vietsub.voice_track import fresh_track, read_track

VOICE_FILE = "vi.ogg"

# Thứ tự ở đây là thứ tự của `files` trong `GET /videos`.
DOWNLOAD_MEDIA_TYPES = {
    "en.srt": "application/x-subrip; charset=utf-8",
    "vi.srt": "application/x-subrip; charset=utf-8",
    "cues.json": "application/json",
    VOICE_FILE: "audio/ogg",
}


def available_files(cache: VideoCache) -> list[str]:
    """Tên file tải được của video đã có `cues.json`. Chỉ đọc."""
    return [name for name in DOWNLOAD_MEDIA_TYPES if name != VOICE_FILE or fresh_track(cache) is not None]


def download_bytes(cache: VideoCache, name: str, max_chars: int) -> bytes | None:
    """Nội dung file `name` của video đã có `cues.json`; `None` khi file giọng chưa có hoặc đã cũ. Chỉ đọc."""
    return read_track(cache) if name == VOICE_FILE else file_bytes(cache, name, max_chars)


def download_filename(title: str | None, video_id: str, name: str) -> str:
    """`<tiêu đề> [<id>].<name>` — tiêu đề làm sạch như tên file mặc định của yt-dlp (D84)."""
    from yt_dlp.utils import sanitize_filename

    clean = sanitize_filename(title).strip() if title else ""
    return f"{clean} [{video_id}].{name}" if clean else f"{video_id}.{name}"


def content_disposition(filename: str) -> str:
    """`attachment` kèm `filename` ASCII dự phòng và `filename*` UTF-8 (RFC 6266/5987)."""
    fallback = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in filename)
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"
