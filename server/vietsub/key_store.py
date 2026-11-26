"""Kho key của các dịch vụ AI (design D108, D117).

`KeyStore` là interface; phần còn lại của server (API, job, tra từ, `transport_crypto.py`) chỉ phụ
thuộc vào nó. Bản cài đặt thật duy nhất là `KeychainKeyStore` (macOS Keychain qua `keyring`, service
`vietsub`); `MemoryKeyStore` chỉ dùng cho test. Đây là module duy nhất được import `keyring`.

Thứ tự nguồn key (D117): Keychain trước, rồi `server/.env` (`Settings`). Key luôn là `SecretStr`
và không bao giờ đi vào log, lỗi hay phản hồi; `status()` chỉ trả dạng che.
"""

from __future__ import annotations

import logging
import re
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, SecretStr

from vietsub.config import Settings
from vietsub.providers import PROVIDER_IDS, label

log = logging.getLogger(__name__)

PROVIDERS: tuple[str, ...] = PROVIDER_IDS
KEYCHAIN_SERVICE = "vietsub"
KEYCHAIN_META_SERVICE = "vietsub-meta"  # thời điểm lưu của từng key (D108), không ghi ra file

# Dịch vụ → trường key trong `Settings` (nguồn `server/.env`).
ENV_FIELDS: dict[str, str] = {
    "openai": "openai_api_key",
    "deepgram": "deepgram_api_key",
    "revai": "revai_access_token",
    "assemblyai": "assemblyai_api_key",
}
# Tên biến trong `server/.env`, để thông báo lỗi chỉ đúng chỗ.
ENV_NAMES: dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "deepgram": "DEEPGRAM_API_KEY",
    "revai": "REVAI_ACCESS_TOKEN",
    "assemblyai": "ASSEMBLYAI_API_KEY",
}

MASK_PREFIX = 6


class KeyStoreError(RuntimeError):
    """Không đọc/ghi được kho key. Thông báo không bao giờ chứa key."""


class KeyStore(Protocol):
    def get(self, provider: str) -> SecretStr | None: ...

    def set(self, provider: str, value: SecretStr, updated_at: str) -> None: ...

    def delete(self, provider: str) -> bool: ...

    def updated_at(self, provider: str) -> str | None: ...

    def get_blob(self, name: str) -> str | None: ...

    def set_blob(self, name: str, value: str) -> None: ...


def _check_provider(provider: str) -> None:
    if provider not in PROVIDERS:
        raise ValueError(f"Dịch vụ không hỗ trợ: {provider!r}")


class KeychainKeyStore:
    """macOS Keychain qua `keyring`: service `vietsub`, username là id dịch vụ (hoặc tên blob)."""

    def __init__(self, service: str = KEYCHAIN_SERVICE, meta_service: str = KEYCHAIN_META_SERVICE) -> None:
        import keyring
        import keyring.errors

        self._keyring = keyring
        self._errors = keyring.errors
        self.service = service
        self.meta_service = meta_service

    def _read(self, service: str, name: str) -> str | None:
        try:
            return self._keyring.get_password(service, name)
        except self._errors.KeyringError as exc:
            raise KeyStoreError(f"Không đọc được Keychain ({type(exc).__name__}).") from None

    def _write(self, service: str, name: str, value: str) -> None:
        try:
            self._keyring.set_password(service, name, value)
        except self._errors.KeyringError as exc:
            raise KeyStoreError(f"Không ghi được Keychain ({type(exc).__name__}).") from None

    def _remove(self, service: str, name: str) -> bool:
        try:
            self._keyring.delete_password(service, name)
        except self._errors.PasswordDeleteError:
            return False
        except self._errors.KeyringError as exc:
            raise KeyStoreError(f"Không xoá được mục Keychain ({type(exc).__name__}).") from None
        return True

    def get(self, provider: str) -> SecretStr | None:
        _check_provider(provider)
        value = self._read(self.service, provider)
        return SecretStr(value) if value else None

    def set(self, provider: str, value: SecretStr, updated_at: str) -> None:
        _check_provider(provider)
        self._write(self.service, provider, value.get_secret_value())
        self._write(self.meta_service, provider, updated_at)

    def delete(self, provider: str) -> bool:
        _check_provider(provider)
        removed = self._remove(self.service, provider)
        self._remove(self.meta_service, provider)
        return removed

    def updated_at(self, provider: str) -> str | None:
        _check_provider(provider)
        return self._read(self.meta_service, provider)

    def get_blob(self, name: str) -> str | None:
        return self._read(self.service, name)

    def set_blob(self, name: str, value: str) -> None:
        self._write(self.service, name, value)


class MemoryKeyStore:
    """Kho key trong bộ nhớ, chỉ dùng cho test (D108)."""

    def __init__(self) -> None:
        self._keys: dict[str, SecretStr] = {}
        self._times: dict[str, str] = {}
        self._blobs: dict[str, str] = {}

    def get(self, provider: str) -> SecretStr | None:
        _check_provider(provider)
        return self._keys.get(provider)

    def set(self, provider: str, value: SecretStr, updated_at: str) -> None:
        _check_provider(provider)
        self._keys[provider] = value
        self._times[provider] = updated_at

    def delete(self, provider: str) -> bool:
        _check_provider(provider)
        self._times.pop(provider, None)
        return self._keys.pop(provider, None) is not None

    def updated_at(self, provider: str) -> str | None:
        _check_provider(provider)
        return self._times.get(provider)

    def get_blob(self, name: str) -> str | None:
        return self._blobs.get(name)

    def set_blob(self, name: str, value: str) -> None:
        self._blobs[name] = value


# Python riêng cho vietsub (D108): Keychain tin theo binary Python, nên server chạy bằng bản ở đây.
DEDICATED_PYTHON_DIR = Path("~/.vietsub/python")
SETUP_PYTHON_SCRIPT = "server/scripts/setup-python.sh"
_python_warning = threading.Event()


def is_dedicated_python(executable: str | None = None, root: Path | None = None) -> bool:
    """`executable` (mặc định `sys.executable`, đã giải symlink của `.venv`) có nằm trong thư mục riêng."""
    exe = Path(executable or sys.executable).resolve()
    base = (root or DEDICATED_PYTHON_DIR).expanduser().resolve()
    return exe.is_relative_to(base)


def warn_if_shared_python(executable: str | None = None, root: Path | None = None) -> bool:
    """Log cảnh báo một lần cho cả process khi server không chạy bằng Python riêng. Trả `True` nếu đã cảnh báo."""
    if is_dedicated_python(executable, root) or _python_warning.is_set():
        return False
    _python_warning.set()
    log.warning(
        "Server đang chạy bằng %s, không phải Python riêng của vietsub: script khác chạy bằng cùng Python "
        "này đọc được key trong Keychain mà không bị hỏi. Chạy %s để tạo Python riêng (design D108).",
        Path(executable or sys.executable).resolve(), SETUP_PYTHON_SCRIPT,
    )
    return True


def make_key_store(settings: Settings) -> KeyStore:
    """Chọn bản cài đặt theo `settings.key_store` (D108). Thêm bản cloud = thêm một nhánh ở đây."""
    if settings.key_store == "keychain":
        warn_if_shared_python()
        return KeychainKeyStore()
    raise ValueError(f"key_store không hỗ trợ: {settings.key_store!r}")  # pragma: no cover


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def env_key(settings: Settings, provider: str) -> SecretStr | None:
    _check_provider(provider)
    secret: SecretStr | None = getattr(settings, ENV_FIELDS[provider])
    if secret is None or not secret.get_secret_value().strip():
        return None
    return SecretStr(secret.get_secret_value().strip())


def _store_key(store: KeyStore, provider: str) -> SecretStr | None:
    try:
        value = store.get(provider)
    except KeyStoreError as exc:
        log.warning("Bỏ qua Keychain cho %s: %s", provider, exc)
        return None
    if value is None or not value.get_secret_value().strip():
        return None
    return SecretStr(value.get_secret_value().strip())


Source = Literal["keychain", "env"]


def resolve_with_source(store: KeyStore, settings: Settings, provider: str) -> tuple[SecretStr | None, Source | None]:
    """Key đang dùng của dịch vụ và nguồn của nó: Keychain trước, rồi `server/.env` (D117)."""
    stored = _store_key(store, provider)
    if stored is not None:
        return stored, "keychain"
    from_env = env_key(settings, provider)
    if from_env is not None:
        return from_env, "env"
    return None, None


def resolve(store: KeyStore, settings: Settings, provider: str) -> SecretStr | None:
    return resolve_with_source(store, settings, provider)[0]


def resolved_settings(store: KeyStore, settings: Settings) -> Settings:
    """Bản `Settings` riêng cho một job, chụp key của mọi dịch vụ một lần (D117).

    Dịch vụ không có key ở đâu cả giữ `None`, để lỗi thiếu key báo đúng như trước.
    """
    update = {ENV_FIELDS[p]: resolve(store, settings, p) for p in PROVIDERS}
    return settings.model_copy(update=update)


def mask(value: str) -> str:
    """Tối đa 6 ký tự đầu + `****`; key ngắn chỉ lộ nửa đầu để không bao giờ hiện đủ key."""
    shown = min(MASK_PREFIX, len(value) // 2)
    return value[:shown] + "****"


class KeyStatus(BaseModel):
    provider: str
    present: bool
    source: Source | None
    mask: str | None
    updated_at: str | None


def status(store: KeyStore, settings: Settings, provider: str) -> KeyStatus:
    value, source = resolve_with_source(store, settings, provider)
    updated: str | None = None
    if source == "keychain":
        try:
            updated = store.updated_at(provider)
        except KeyStoreError:
            updated = None
    return KeyStatus(
        provider=provider,
        present=value is not None,
        source=source,
        mask=mask(value.get_secret_value()) if value is not None else None,
        updated_at=updated,
    )


def status_all(store: KeyStore, settings: Settings) -> list[KeyStatus]:
    return [status(store, settings, p) for p in PROVIDERS]


def missing_key_message(provider: str) -> str:
    """Thông báo thiếu key (scenario "Không có key ở đâu cả"): chỉ cả tab và `server/.env`."""
    return (f"Chưa có key {label(provider)}: nhập ở tab \"Dịch vụ AI\" trong popup "
            f"hoặc đặt {ENV_NAMES[provider]} trong server/.env.")


# Dạng key hay gặp trong thông báo lỗi của SDK (OpenAI in một phần key khi key sai).
_KEYLIKE = re.compile(r"\b(sk-[A-Za-z0-9_\-*]{4,}|[A-Za-z0-9]{32,})")


def redact(text: str, settings: Settings | None = None) -> str:
    """Bỏ mọi key (của `settings`) và chuỗi trông giống key khỏi thông báo lỗi trước khi lưu/log."""
    if settings is not None:
        for field in ENV_FIELDS.values():
            secret: SecretStr | None = getattr(settings, field)
            value = secret.get_secret_value().strip() if secret is not None else ""
            if len(value) >= 4:
                text = text.replace(value, "****")
    return _KEYLIKE.sub("****", text)
