"""Thư mục xuất (add-export-dir, design D52–D54).

Sao `cues.json`, `en.srt`, `vi.srt` của một video từ cache (ẩn, `~/.vietsub/cache/<id>/`) ra
`<export_dir>/<video_id>/` — thư mục dễ thấy để mang sang máy không chạy server.

- Ghi nguyên tử từng file (tệp tạm trong thư mục đích + `os.replace`) để ứng dụng đồng bộ
  (Google Drive, OneDrive…) không bao giờ thấy file ghi dở.
- Chỉ ghi đè đúng ba file; không đụng file nào khác trong thư mục.
- Lỗi hệ thống tệp chỉ ghi cảnh báo vào log và trả `False` — không bao giờ làm hỏng job hay cache.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

from vietsub.cache import VideoCache
from vietsub.models import VideoResult
from vietsub.srt import to_srt

log = logging.getLogger(__name__)

EXPORT_FILES = ("cues.json", "en.srt", "vi.srt")


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def file_bytes(cache: VideoCache, name: str, max_chars: int) -> bytes:
    """Nội dung file trong cache; `.srt` thiếu (cache rất cũ) thì sinh lại từ `cues.json`.

    Chỉ đọc. Dùng cho bản xuất và cho endpoint tải file của dashboard (add-video-dashboard D84).
    """
    path = cache.path(name)
    if path.exists() or name == "cues.json":
        return path.read_bytes()
    result = VideoResult.model_validate_json(cache.step_path("cues").read_bytes())
    lang = "en" if name == "en.srt" else "vi"
    return to_srt(result.cues, lang, max_chars=max_chars, glossary=result.glossary).encode("utf-8")


def export_video(cache: VideoCache, export_dir: Path | None, *, max_chars: int = 42) -> bool:
    """Ghi bản xuất của video vào `<export_dir>/<video_id>/`.

    `export_dir is None` (đang tắt) → không làm gì, trả `False`. Lỗi đọc/ghi → cảnh báo, trả `False`.
    """
    if export_dir is None:
        return False
    target = export_dir / cache.video_id
    try:
        contents = {name: file_bytes(cache, name, max_chars) for name in EXPORT_FILES}
        target.mkdir(parents=True, exist_ok=True)
        for name, data in contents.items():
            _atomic_write_bytes(target / name, data)
    except (OSError, ValueError) as exc:
        log.warning("Không xuất được phụ đề video %s vào %s: %s", cache.video_id, target, exc)
        return False
    return True
