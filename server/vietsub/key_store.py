"""Kho key của các dịch vụ AI (design D108, D117).

`KeyStore` là interface; phần còn lại của server (API, job, tra từ) chỉ phụ thuộc vào nó. Bản cài đặt
thật duy nhất là `OsKeyStore` (kho của hệ điều hành qua `keyring`, service `vietsub`); `MemoryKeyStore`
chỉ dùng cho test. Đây là module duy nhất được import `keyring`.

Chỉ nhận kho do hệ điều hành bảo vệ (D140): macOS Keychain, Windows Credential Manager, Secret Service,
KWallet. Không có kho nào như vậy thì mọi thao tác ném `KeyStoreUnavailable`, không bao giờ ghi key ra file.

Thứ tự nguồn key (D117): kho key trước, rồi `server/.env` (`Settings`). Key luôn là `SecretStr`
và không bao giờ đi vào log, lỗi hay phản hồi; `status()` chỉ trả dạng che.
"""

from __future__ import annotations

import logging
import re
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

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
    "google": "google_tts_api_key",
}
# Tên biến trong `server/.env`, để thông báo lỗi chỉ đúng chỗ.
ENV_NAMES: dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "deepgram": "DEEPGRAM_API_KEY",
    "revai": "REVAI_ACCESS_TOKEN",
    "assemblyai": "ASSEMBLYAI_API_KEY",
    "google": "GOOGLE_TTS_API_KEY",
}

MASK_PREFIX = 6


class KeyStoreError(RuntimeError):
    """Kho key bị khoá, từ chối hoặc báo lỗi. Thông báo không bao giờ chứa key hay lỗi gốc (D139)."""

    code = "key_store_error"


class KeyStoreUnavailable(KeyStoreError):
    """Máy không có kho key nào thuộc danh sách được phép (D140)."""

    code = "key_store_unavailable"


class KeyStore(Protocol):
    @property
    def label(self) -> str | None: ...

    @property
    def available(self) -> bool: ...

    def get(self, provider: str) -> SecretStr | None: ...

    def set(self, provider: str, value: SecretStr, updated_at: str) -> None: ...

    def delete(self, provider: str) -> bool: ...

    def updated_at(self, provider: str) -> str | None: ...

    def delete_blob(self, name: str) -> bool: ...


class KeyringBackend(Protocol):
    """Phần của `keyring.backend.KeyringBackend` mà `OsKeyStore` dùng."""

    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


def _check_provider(provider: str) -> None:
    if provider not in PROVIDERS:
        raise ValueError(f"Dịch vụ không hỗ trợ: {provider!r}")


# Kho do hệ điều hành bảo vệ (D140), nhận diện theo (module, tên lớp) của lớp hoặc lớp cha → tên hiện cho người dùng.
ALLOWED_BACKENDS: dict[tuple[str, str], str] = {
    ("keyring.backends.macOS", "Keyring"): "macOS Keychain",
    ("keyring.backends.Windows", "WinVaultKeyring"): "Windows Credential Manager",
    ("keyring.backends.SecretService", "Keyring"): "Secret Service",
    ("keyring.backends.libsecret", "Keyring"): "Secret Service",
    ("keyring.backends.kwallet", "DBusKeyring"): "KWallet",
}
CHAINER_BACKEND = ("keyring.backends.chainer", "ChainerBackend")


def _identities(backend: object) -> list[tuple[str, str]]:
    return [(cls.__module__, cls.__qualname__) for cls in type(backend).__mro__]


def backend_label(backend: object) -> str | None:
    """Tên kho nếu `backend` thuộc danh sách được phép, ngược lại `None`. Chỉ xem loại, không đọc mục nào."""
    return next((ALLOWED_BACKENDS[i] for i in _identities(backend) if i in ALLOWED_BACKENDS), None)


def find_backend() -> KeyringBackend | None:
    """Kho key mà `keyring` chọn, nếu thuộc danh sách được phép (D140).

    `PYTHON_KEYRING_BACKEND`/`keyringrc.cfg` có thể chỉ tới kho ghi file chữ thường, hoặc tới module không có thật:
    cả hai đều coi như không có kho.
    """
    try:
        import keyring

        current: Any = keyring.get_keyring()
        candidates = list(current.backends) if CHAINER_BACKEND in _identities(current) else [current]
    except Exception as exc:  # noqa: BLE001 — mỗi backend ném loại riêng khi dò (D139)
        log.debug("Không dò được kho key (%s).", type(exc).__name__)
        return None
    return next((b for b in candidates if backend_label(b) is not None), None)


class OsKeyStore:
    """Kho key của hệ điều hành: service `vietsub`, username là id dịch vụ (hoặc tên blob).

    `backend` là `None` → không có kho, mọi thao tác ném `KeyStoreUnavailable`. Mọi lỗi của backend (gồm
    `pywintypes.error`, lỗi D-Bus, không kế thừa `KeyringError`) được đổi ở ba hàm `_read`/`_write`/`_remove` (D139).
    """

    def __init__(self, backend: KeyringBackend | None, service: str = KEYCHAIN_SERVICE,
                 meta_service: str = KEYCHAIN_META_SERVICE) -> None:
        import keyring.errors

        self._backend = backend
        self._delete_error = keyring.errors.PasswordDeleteError
        self.service = service
        self.meta_service = meta_service

    @property
    def available(self) -> bool:
        return self._backend is not None

    @property
    def label(self) -> str | None:
        return backend_label(self._backend) if self._backend is not None else None

    def _require(self) -> KeyringBackend:
        if self._backend is None:
            raise KeyStoreUnavailable(no_key_store_message())
        return self._backend

    def _error(self, action: str, exc: Exception) -> KeyStoreError:
        return KeyStoreError(f"{self.label or 'Kho key của hệ điều hành'}: {action}, kho key bị khoá, từ chối hoặc "
                             f"báo lỗi ({type(exc).__name__}).")

    def _read(self, service: str, name: str) -> str | None:
        backend = self._require()
        try:
            return backend.get_password(service, name)
        except Exception as exc:  # noqa: BLE001 — ranh giới kho key (D139)
            raise self._error("không đọc được key", exc) from None

    def _write(self, service: str, name: str, value: str) -> None:
        backend = self._require()
        try:
            backend.set_password(service, name, value)
        except Exception as exc:  # noqa: BLE001 — ranh giới kho key (D139)
            raise self._error("không ghi được key", exc) from None

    def _remove(self, service: str, name: str) -> bool:
        backend = self._require()
        try:
            backend.delete_password(service, name)
            return True
        except self._delete_error as exc:
            failed: Exception = exc
        except Exception as exc:  # noqa: BLE001 — ranh giới kho key (D139)
            raise self._error("không xoá được key", exc) from None
        # macOS và KWallet dùng `PasswordDeleteError` cho cả "không có mục" lẫn "bị từ chối": đọc lại để phân biệt.
        try:
            gone = self._read(service, name) is None
        except KeyStoreError:
            gone = False
        if gone:
            return False
        raise self._error("không xoá được key", failed)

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

    def delete_blob(self, name: str) -> bool:
        return self._remove(self.service, name)


class MemoryKeyStore:
    """Kho key trong bộ nhớ, chỉ dùng cho test (D108)."""

    label: str | None = "Kho trong bộ nhớ"
    available = True

    def __init__(self) -> None:
        self._keys: dict[str, SecretStr] = {}
        self._times: dict[str, str] = {}
        self.blobs: dict[str, str] = {}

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

    def delete_blob(self, name: str) -> bool:
        return self.blobs.pop(name, None) is not None


# Phiên bản trước cất khoá RSA vận chuyển ở đây; nay khoá chỉ nằm trong bộ nhớ (D138).
LEGACY_TRANSPORT_BLOB = "transport-private-key"


def drop_legacy_transport_key(store: KeyStore) -> None:
    """Xoá khoá vận chuyển cũ khỏi kho key. Không xoá được thì bỏ qua, server vẫn khởi động."""
    try:
        store.delete_blob(LEGACY_TRANSPORT_BLOB)
    except KeyStoreUnavailable:
        pass
    except KeyStoreError as exc:
        log.warning("Không dọn được khoá vận chuyển cũ trong kho key: %s", exc)


_no_store_warning = threading.Event()


def no_key_store_message() -> str:
    if sys.platform == "darwin" or sys.platform == "win32":
        fix = "bỏ cấu hình PYTHON_KEYRING_BACKEND hoặc keyringrc.cfg đang chọn kho khác"
    else:
        fix = ("cài và mở khoá Secret Service (vd. `sudo apt install gnome-keyring`) hoặc KWallet, và bỏ cấu hình "
               "PYTHON_KEYRING_BACKEND hoặc keyringrc.cfg nếu có")
    return (f"Máy này không có kho key mà vietsub dùng được: {fix}, rồi khởi động lại server. "
            "Hoặc đặt key trong server/.env.")


def warn_if_no_key_store(store: KeyStore) -> bool:
    """Log cảnh báo một lần cho cả process khi không có kho key (D141). Trả `True` nếu đã cảnh báo."""
    if store.available or _no_store_warning.is_set():
        return False
    _no_store_warning.set()
    log.warning("%s", no_key_store_message())
    return True


# Python riêng cho vietsub (D108): macOS Keychain tin theo binary Python, nên server chạy bằng bản ở đây.
DEDICATED_PYTHON_DIR = Path("~/.vietsub/python")
SETUP_PYTHON_SCRIPT = "server/scripts/setup-python.sh"
_python_warning = threading.Event()


def is_dedicated_python(executable: str | None = None, root: Path | None = None) -> bool:
    """`executable` (mặc định `sys.executable`, đã giải symlink của `.venv`) có nằm trong thư mục riêng."""
    exe = Path(executable or sys.executable).resolve()
    base = (root or DEDICATED_PYTHON_DIR).expanduser().resolve()
    return exe.is_relative_to(base)


def dedicated_python_status() -> bool | None:
    """`None` ngoài macOS: chỉ Keychain tin theo chương trình, nơi khác Python riêng không thêm bảo vệ (D141)."""
    return is_dedicated_python() if sys.platform == "darwin" else None


def warn_if_shared_python(executable: str | None = None, root: Path | None = None) -> bool:
    """Log cảnh báo một lần cho cả process khi server không chạy bằng Python riêng (chỉ macOS).

    Trả `True` nếu đã cảnh báo.
    """
    if sys.platform != "darwin":
        return False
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
        store = OsKeyStore(find_backend())
        warn_if_no_key_store(store)
        return store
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
    except KeyStoreUnavailable:
        warn_if_no_key_store(store)
        return None
    except KeyStoreError as exc:
        log.warning("Bỏ qua kho key cho %s: %s", provider, exc)
        return None
    if value is None or not value.get_secret_value().strip():
        return None
    return SecretStr(value.get_secret_value().strip())


Source = Literal["keychain", "env"]  # "keychain" = kho key của hệ điều hành; giữ tên để không phá popup cũ (D141)


def resolve_with_source(store: KeyStore, settings: Settings, provider: str) -> tuple[SecretStr | None, Source | None]:
    """Key đang dùng của dịch vụ và nguồn của nó: kho key trước, rồi `server/.env` (D117)."""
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


# Dạng key hay gặp trong thông báo lỗi của SDK (OpenAI in một phần key khi key sai). Key Google (`AIza…`) có thể
# chứa `-` và `_` nên cần mẫu riêng.
_KEYLIKE = re.compile(r"\b(sk-[A-Za-z0-9_\-*]{4,}|AIza[A-Za-z0-9_\-*]{4,}|[A-Za-z0-9]{32,})")


def redact(text: str, settings: Settings | None = None) -> str:
    """Bỏ mọi key (của `settings`) và chuỗi trông giống key khỏi thông báo lỗi trước khi lưu/log."""
    if settings is not None:
        for field in ENV_FIELDS.values():
            secret: SecretStr | None = getattr(settings, field)
            value = secret.get_secret_value().strip() if secret is not None else ""
            if len(value) >= 4:
                text = text.replace(value, "****")
    return _KEYLIKE.sub("****", text)
