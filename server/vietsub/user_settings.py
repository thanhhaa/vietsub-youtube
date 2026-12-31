"""Dịch vụ chép lời ưu tiên của người dùng, lưu trong `settings.json` cạnh thư mục cache (add-transcriber-picker D208–D212).

- Nội dung: `{"transcriber": "revai"}`; chưa chọn thì không có trường này. Trường lạ được giữ nguyên khi ghi.
- `VIETSUB_TRANSCRIBE_PROVIDERS` quyết định dịch vụ nào được phép; lựa chọn chỉ đưa một dịch vụ trong đó lên đầu.
- Đọc không bao giờ ném lỗi: file hỏng hoặc tên không được phép → cảnh báo, dùng thứ tự cấu hình.
- Ghi lỗi → `SettingsWriteError`.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from vietsub.cache import atomic_write_json, read_json
from vietsub.config import Settings

log = logging.getLogger(__name__)

FIELD = "transcriber"


class SettingsWriteError(RuntimeError):
    """Không lưu được `settings.json`; thông báo có đường dẫn file."""

    def __init__(self, path: Path, cause: Exception) -> None:
        reason = cause.strerror if isinstance(cause, OSError) and cause.strerror else type(cause).__name__
        super().__init__(f"Không lưu được cài đặt vào {path}: {reason}")


class _BadContent(ValueError):
    """Nội dung file không dùng được (khác với lỗi của hệ thống file)."""


def settings_path(settings: Settings) -> Path:
    return settings.cache_dir.parent / "settings.json"


def _read(path: Path) -> dict[str, Any]:
    """Chưa có file → rỗng. Nội dung sai → `_BadContent`; lỗi hệ thống file → `OSError`."""
    try:
        data = read_json(path)
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError) as exc:  # gồm cả UnicodeDecodeError và JSONDecodeError
        raise _BadContent(f"không phải JSON UTF-8 hợp lệ ({type(exc).__name__})") from exc
    if not isinstance(data, dict):
        raise _BadContent(f"nội dung phải là object JSON, không phải {type(data).__name__}")
    return data


def load_transcriber(settings: Settings) -> str | None:
    """Dịch vụ đã chọn, hoặc `None` khi chưa chọn hay lựa chọn không dùng được (D212)."""
    path = settings_path(settings)
    try:
        name = _read(path).get(FIELD)
        if name is None:
            return None
        if not isinstance(name, str):
            raise _BadContent(f"`{FIELD}` phải là chuỗi, không phải {type(name).__name__}")
        if name not in settings.transcribe_providers:
            raise _BadContent(f"dịch vụ {name!r} không có trong VIETSUB_TRANSCRIBE_PROVIDERS "
                              f"({', '.join(settings.transcribe_providers)})")
    except (OSError, _BadContent) as exc:
        log.warning("Bỏ qua dịch vụ chép lời đã chọn trong %s: %s. Dùng thứ tự cấu hình.", path, exc)
        return None
    return name


def save_transcriber(settings: Settings, name: str | None) -> None:
    """Lưu lựa chọn; `None` = bỏ chọn. Tên không được phép → `ValueError`, file không đổi."""
    if name is not None and name not in settings.transcribe_providers:
        raise ValueError("Dịch vụ không có trong VIETSUB_TRANSCRIBE_PROVIDERS "
                         f"(chỉ nhận {', '.join(settings.transcribe_providers)})")
    path = settings_path(settings)
    try:
        try:
            data = _read(path)
        except _BadContent:
            data = {}  # file đang hỏng: ghi lại từ đầu
        data.pop(FIELD, None)
        if name is not None:
            data[FIELD] = name
        atomic_write_json(path, data)
    except (OSError, ValueError) as exc:
        raise SettingsWriteError(path, exc) from exc


def effective_order(providers: Sequence[str], selected: str | None) -> list[str]:
    """Dịch vụ được chọn đứng đầu, phần còn lại giữ thứ tự cấu hình (D208). Luôn trả list mới."""
    if selected is None:
        return list(providers)
    return [selected, *(name for name in providers if name != selected)]


def with_user_choice(settings: Settings) -> Settings:
    """Bản `Settings` có thứ tự đã áp lựa chọn. `Settings` truyền vào không bị sửa (D211)."""
    selected = load_transcriber(settings)
    if selected is None:
        return settings
    # `model_copy` không chạy validator: `selected` đã được đối chiếu với danh sách trong `load_transcriber`
    return settings.model_copy(
        update={"transcribe_providers": effective_order(settings.transcribe_providers, selected)})
