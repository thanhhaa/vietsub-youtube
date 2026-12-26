"""Kho key (design D108, D117, D138–D141): `OsKeyStore` qua `keyring` giả và `MemoryKeyStore`."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from tests.conftest import FakeKeyring, SettingsFactory
from vietsub import key_store as ks
from vietsub.key_store import KeyStore, MemoryKeyStore, OsKeyStore

SERVER_DIR = Path(__file__).resolve().parent.parent

STORES: dict[str, Callable[[], KeyStore]] = {
    "os": lambda: OsKeyStore(FakeKeyring()),
    "memory": MemoryKeyStore,
}


@pytest.fixture(params=list(STORES))
def store(request: pytest.FixtureRequest) -> KeyStore:
    return STORES[request.param]()


# --- hợp đồng chung của mọi KeyStore -------------------------------------------


def test_contract_set_get_delete(store: KeyStore) -> None:
    assert store.get("openai") is None
    store.set("openai", SecretStr("sk-proj-AbCdEf123456"), "2026-11-26T10:00:00Z")
    got = store.get("openai")
    assert got is not None and got.get_secret_value() == "sk-proj-AbCdEf123456"
    assert store.updated_at("openai") == "2026-11-26T10:00:00Z"
    assert store.delete("openai") is True
    assert store.get("openai") is None and store.updated_at("openai") is None
    assert store.delete("openai") is False


def test_contract_providers_are_independent(store: KeyStore) -> None:
    store.set("deepgram", SecretStr("dg-1"), "t1")
    store.set("revai", SecretStr("rv-2"), "t2")
    store.delete("deepgram")
    assert store.get("deepgram") is None
    assert store.get("revai") is not None


def test_contract_delete_blob() -> None:
    fake = FakeKeyring()
    fake.data[("vietsub", "transport-private-key")] = "PEM"
    memory = MemoryKeyStore()
    memory.blobs["transport-private-key"] = "PEM"
    for store in (OsKeyStore(fake), memory):
        assert store.delete_blob("transport-private-key") is True
        assert store.delete_blob("transport-private-key") is False
    assert fake.data == {} and memory.blobs == {}


def test_contract_unknown_provider_rejected(store: KeyStore) -> None:
    with pytest.raises(ValueError):
        store.get("gemini")
    with pytest.raises(ValueError):
        store.set("whisper", SecretStr("x"), "t")


# --- kho key của hệ điều hành qua backend giả ------------------------------------------


def test_os_store_uses_vietsub_service(fake_keyring: FakeKeyring) -> None:
    OsKeyStore(fake_keyring).set("openai", SecretStr("sk-abc"), "t")
    assert fake_keyring.data[("vietsub", "openai")] == "sk-abc"
    assert fake_keyring.data[("vietsub-meta", "openai")] == "t"


class WeirdOsError(Exception):
    """Như `pywintypes.error` hay lỗi D-Bus: không kế thừa `KeyringError`."""


class BrokenKeyring(FakeKeyring):
    error: type[Exception] = WeirdOsError

    def _boom(self, *args: object) -> Any:
        raise self.error("sk-proj-" + "SECRET" + " in message")  # tách chuỗi: traceback in cả dòng mã nguồn

    get_password = set_password = delete_password = _boom  # type: ignore[assignment]


@pytest.mark.parametrize("error_is_keyring", [False, True])
@pytest.mark.parametrize("call", [
    lambda s: s.get("openai"),
    lambda s: s.updated_at("openai"),
    lambda s: s.set("openai", SecretStr("sk-proj-" + "SECRET"), "t"),
    lambda s: s.delete("openai"),
    lambda s: s.delete_blob("transport-private-key"),
], ids=["get", "updated_at", "set", "delete", "delete_blob"])
def test_backend_error_does_not_leak(call: Callable[[KeyStore], object], error_is_keyring: bool) -> None:
    """Scenario "Hệ điều hành báo lỗi khi ghi": lỗi lạ đổi thành `KeyStoreError`, không chứa lỗi gốc."""
    import traceback

    import keyring.errors

    backend = BrokenKeyring()
    if error_is_keyring:
        backend.error = keyring.errors.KeyringError
    with pytest.raises(ks.KeyStoreError) as info:
        call(OsKeyStore(backend))
    assert info.value.code == "key_store_error"
    assert "SECRET" not in str(info.value) and "macOS Keychain" in str(info.value)
    assert "SECRET in message" not in "".join(traceback.format_exception(info.value))


@pytest.mark.parametrize("still_readable", [True, False])
def test_denied_delete_is_not_reported_as_missing(still_readable: bool) -> None:
    """macOS ném `PasswordDeleteError` cả khi bị từ chối: không được trả `False` ("không có mục")."""
    import keyring.errors

    class Denied(FakeKeyring):
        def delete_password(self, service: str, username: str) -> None:
            raise keyring.errors.PasswordDeleteError("denied SECRET")

        def get_password(self, service: str, username: str) -> str | None:
            if not still_readable:
                raise keyring.errors.KeyringLocked("locked SECRET")
            return super().get_password(service, username)

    fake = Denied()
    fake.data[("vietsub", "openai")] = "sk-proj-SECRET"
    with pytest.raises(ks.KeyStoreError) as info:
        OsKeyStore(fake).delete("openai")
    assert "SECRET" not in str(info.value) and "khoá" in str(info.value)
    assert fake.data[("vietsub", "openai")] == "sk-proj-SECRET"


# --- danh sách kho được phép (D140) ---------------------------------------------------


def backend_class(module: str, name: str, base: type = FakeKeyring) -> type:
    return type(name, (base,), {"__module__": module, "__qualname__": name})


class PlainBase:
    """Backend giả không mang danh tính của kho được phép nào (FakeKeyring mang danh macOS)."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_password(self, service: str, username: str) -> str | None:
        self.calls.append("get")
        return None

    def set_password(self, service: str, username: str, password: str) -> None:
        self.calls.append("set")

    def delete_password(self, service: str, username: str) -> None:
        self.calls.append("delete")


ALLOWED = [
    ("keyring.backends.macOS", "Keyring", "macOS Keychain"),
    ("keyring.backends.Windows", "WinVaultKeyring", "Windows Credential Manager"),
    ("keyring.backends.SecretService", "Keyring", "Secret Service"),
    ("keyring.backends.libsecret", "Keyring", "Secret Service"),
    ("keyring.backends.kwallet", "DBusKeyring", "KWallet"),
]
REJECTED = [
    ("keyring.backends.fail", "Keyring"),
    ("keyring.backends.null", "Keyring"),
    ("keyrings.alt.file", "PlaintextKeyring"),
    ("keyrings.alt.file", "EncryptedKeyring"),
]


def use_backend(monkeypatch: pytest.MonkeyPatch, backend: object) -> None:
    import keyring

    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)


@pytest.mark.parametrize(("module", "name", "label"), ALLOWED)
def test_allowed_backends(module: str, name: str, label: str, monkeypatch: pytest.MonkeyPatch,
                          settings_factory: SettingsFactory) -> None:
    parent = backend_class(module, name, PlainBase)
    for cls in (parent, backend_class("somewhere", "Child", parent)):  # lớp con, vd. KWallet 4
        use_backend(monkeypatch, cls())
        store = ks.make_key_store(settings_factory())
        assert store.available is True and store.label == label


def test_allowed_names_exist_in_keyring() -> None:
    """Tên lớp trong danh sách khớp mã nguồn `keyring` đang cài (đổi tên ở bản mới → test đỏ)."""
    from importlib.util import find_spec

    for module, name in [*ks.ALLOWED_BACKENDS, ks.CHAINER_BACKEND]:
        spec = find_spec(module)
        assert spec is not None and spec.origin is not None
        assert f"class {name}(" in Path(spec.origin).read_text(encoding="utf-8")


@pytest.mark.parametrize(("module", "name"), REJECTED)
def test_other_backends_are_unavailable(module: str, name: str, monkeypatch: pytest.MonkeyPatch,
                                        settings_factory: SettingsFactory) -> None:
    """Scenario "Cấu hình chỉ tới kho chữ thường": không gọi kho đó, kể cả để đọc."""
    backend: Any = backend_class(module, name, PlainBase)()
    use_backend(monkeypatch, backend)
    store = ks.make_key_store(settings_factory())
    assert store.available is False and store.label is None
    for call in (lambda: store.get("openai"), lambda: store.set("openai", SecretStr("sk-x"), "t"),
                 lambda: store.delete("openai"), lambda: store.updated_at("openai")):
        with pytest.raises(ks.KeyStoreUnavailable) as info:
            call()
        assert info.value.code == "key_store_unavailable" and "server/.env" in str(info.value)
    assert backend.calls == []


def test_real_fail_and_null_backends_rejected() -> None:
    from keyring.backends import fail, null

    assert ks.backend_label(fail.Keyring()) is None and ks.backend_label(null.Keyring()) is None


def test_broken_keyring_configuration_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """`PYTHON_KEYRING_BACKEND` trỏ tới module không có thật → `get_keyring()` ném lỗi."""
    import keyring

    def boom() -> Any:
        raise ModuleNotFoundError("keyrings.nowhere")

    monkeypatch.setattr(keyring, "get_keyring", boom)
    assert ks.find_backend() is None


def chainer(*backends: object) -> Any:
    obj = backend_class(*ks.CHAINER_BACKEND, PlainBase)()
    obj.backends = list(backends)
    return obj


def test_chainer_uses_only_allowed_backend(monkeypatch: pytest.MonkeyPatch, settings_factory: SettingsFactory) -> None:
    plain: Any = backend_class("keyrings.alt.file", "PlaintextKeyring", PlainBase)()
    secret: Any = backend_class("keyring.backends.SecretService", "Keyring", PlainBase)()
    chain = chainer(plain, secret)
    use_backend(monkeypatch, chain)
    store = ks.make_key_store(settings_factory())
    assert store.label == "Secret Service"
    store.set("openai", SecretStr("sk-x"), "t")
    store.get("openai")
    assert plain.calls == [] and chain.calls == [] and secret.calls == ["set", "set", "get"]


def test_chainer_without_allowed_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    use_backend(monkeypatch, chainer(backend_class("keyrings.alt.file", "PlaintextKeyring", PlainBase)()))
    assert ks.find_backend() is None


# --- cảnh báo thiếu kho (D141) ---------------------------------------------------------


@pytest.mark.parametrize(("platform", "hint"), [("linux", "gnome-keyring"), ("win32", "PYTHON_KEYRING_BACKEND"),
                                                ("darwin", "PYTHON_KEYRING_BACKEND")])
def test_missing_store_warns_once(platform: str, hint: str, monkeypatch: pytest.MonkeyPatch,
                                  settings_factory: SettingsFactory, caplog: pytest.LogCaptureFixture) -> None:
    """Scenario "Cảnh báo không lặp" và "Máy không có kho key": key trong `.env` vẫn dùng được."""
    monkeypatch.setattr(ks, "_no_store_warning", threading.Event())
    monkeypatch.setattr(ks, "sys", SimpleNamespace(platform=platform, executable=sys.executable))
    use_backend(monkeypatch, PlainBase())
    settings = settings_factory(openai_api_key=SecretStr("sk-env-A"))
    store = ks.make_key_store(settings)
    for _ in range(3):
        job = ks.resolved_settings(store, settings)
        assert job.openai_api_key is not None and job.openai_api_key.get_secret_value() == "sk-env-A"
    warnings = [r.getMessage() for r in caplog.records if "kho key" in r.getMessage()]
    assert len(warnings) == 1 and hint in warnings[0] and "server/.env" in warnings[0]


def test_job_without_make_key_store_also_warns_once(monkeypatch: pytest.MonkeyPatch, settings_factory: SettingsFactory,
                                                    caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(ks, "_no_store_warning", threading.Event())
    for _ in range(3):
        ks.resolved_settings(OsKeyStore(None), settings_factory())
    assert len([r for r in caplog.records if "kho key" in r.getMessage()]) == 1


# --- dọn khoá vận chuyển cũ (D138) ------------------------------------------------------


def test_legacy_transport_key_is_dropped(settings_factory: SettingsFactory) -> None:
    """Scenario "Dọn khoá cũ": xoá mục cũ, key dịch vụ còn nguyên."""
    from vietsub.api import create_app

    fake = FakeKeyring()
    fake.data = {("vietsub", "transport-private-key"): "PEM", ("vietsub", "openai"): "sk-1",
                 ("vietsub-meta", "openai"): "t"}
    create_app(settings_factory(), key_store=OsKeyStore(fake))
    assert fake.data == {("vietsub", "openai"): "sk-1", ("vietsub-meta", "openai"): "t"}


@pytest.mark.parametrize("store", [OsKeyStore(BrokenKeyring()), OsKeyStore(None)], ids=["broken", "no-store"])
def test_app_starts_when_legacy_key_cannot_be_dropped(store: KeyStore, settings_factory: SettingsFactory,
                                                      caplog: pytest.LogCaptureFixture) -> None:
    from vietsub.api import create_app

    assert create_app(settings_factory(), key_store=store) is not None
    assert "SECRET" not in caplog.text


# --- khác ------------------------------------------------------------------------------


def test_only_key_store_imports_keyring() -> None:
    hits = [p.name for p in (SERVER_DIR / "vietsub").rglob("*.py")
            if "import keyring" in p.read_text(encoding="utf-8")]
    assert hits == ["key_store.py"]


def test_make_key_store_uses_os_store(settings_factory: SettingsFactory, fake_keyring: FakeKeyring) -> None:
    store = ks.make_key_store(settings_factory())
    assert isinstance(store, OsKeyStore) and store.available
    store.set("openai", SecretStr("sk-1"), "t")
    assert fake_keyring.data[("vietsub", "openai")] == "sk-1"


# --- nguồn key: kho key → .env (D117) ----------------------------------------------


def test_keychain_wins_over_env(settings_factory: SettingsFactory) -> None:
    """Scenario "Keychain ưu tiên hơn .env"."""
    settings = settings_factory(openai_api_key=SecretStr("sk-env-A"))
    store = MemoryKeyStore()
    store.set("openai", SecretStr("sk-chain-B"), "t")
    key, source = ks.resolve_with_source(store, settings, "openai")
    assert key is not None and key.get_secret_value() == "sk-chain-B" and source == "keychain"
    job = ks.resolved_settings(store, settings)
    assert job.openai_api_key is not None and job.openai_api_key.get_secret_value() == "sk-chain-B"
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "sk-env-A"  # bản gốc không đổi


def test_delete_falls_back_to_env(settings_factory: SettingsFactory) -> None:
    """Scenario "Xoá key": còn `.env` thì nguồn chuyển sang `env`."""
    settings = settings_factory(deepgram_api_key=SecretStr("dg-env-123456789"))
    store = MemoryKeyStore()
    store.set("deepgram", SecretStr("dg-chain-987654321"), "t")
    assert ks.status(store, settings, "deepgram").source == "keychain"
    store.delete("deepgram")
    st = ks.status(store, settings, "deepgram")
    assert st.present and st.source == "env" and st.mask == "dg-env****" and st.updated_at is None


def test_no_key_anywhere(settings_factory: SettingsFactory) -> None:
    settings = settings_factory()
    st = ks.status(MemoryKeyStore(), settings, "assemblyai")
    assert (st.present, st.source, st.mask) == (False, None, None)
    msg = ks.missing_key_message("assemblyai")
    assert "Dịch vụ AI" in msg and "server/.env" in msg and "ASSEMBLYAI_API_KEY" in msg


def test_read_error_falls_back_to_env(settings_factory: SettingsFactory, caplog: pytest.LogCaptureFixture) -> None:
    settings = settings_factory(openai_api_key=SecretStr("sk-env-A1234567"))
    key, source = ks.resolve_with_source(OsKeyStore(BrokenKeyring()), settings, "openai")
    assert key is not None and source == "env"
    assert "SECRET" not in caplog.text


def test_mask() -> None:
    assert ks.mask("sk-proj-AbCdEf123456") == "sk-pro****"
    assert ks.mask("abcd") == "ab****"  # key ngắn không bao giờ hiện đủ


def test_status_all_lists_five_providers(settings_factory: SettingsFactory) -> None:
    store = MemoryKeyStore()
    store.set("openai", SecretStr("sk-proj-AbCdEf123456"), "2026-11-26T10:00:00Z")
    rows = ks.status_all(store, settings_factory(openai_api_key=None))
    assert [r.provider for r in rows] == ["openai", "deepgram", "revai", "assemblyai", "google"]
    assert rows[0].mask == "sk-pro****" and rows[0].updated_at == "2026-11-26T10:00:00Z"
    assert "AbCdEf" not in str([r.model_dump() for r in rows])


# --- Google Cloud (add-voice-sub 1.2, 1.4, D160) ---------------------------------------

GOOGLE_KEY = "test-google-SECRET123"


def test_google_key_from_store_then_env(settings_factory: SettingsFactory) -> None:
    settings = settings_factory(google_tts_api_key=SecretStr("test-google-env-000"))
    store = MemoryKeyStore()
    key, source = ks.resolve_with_source(store, settings, "google")
    assert key is not None and (key.get_secret_value(), source) == ("test-google-env-000", "env")
    store.set("google", SecretStr(GOOGLE_KEY), "t")
    key, source = ks.resolve_with_source(store, settings, "google")
    assert key is not None and (key.get_secret_value(), source) == (GOOGLE_KEY, "keychain")
    snapshot = ks.resolved_settings(store, settings).google_tts_api_key
    assert snapshot is not None and snapshot.get_secret_value() == GOOGLE_KEY


def test_missing_google_key_message() -> None:
    msg = ks.missing_key_message("google")
    assert "Google Cloud" in msg and "Dịch vụ AI" in msg and "GOOGLE_TTS_API_KEY" in msg


def test_redact_google_key_from_settings(settings_factory: SettingsFactory) -> None:
    settings = settings_factory(google_tts_api_key=SecretStr(GOOGLE_KEY))
    text = ks.redact(f"Google từ chối key {GOOGLE_KEY} (HTTP 400)", settings)
    assert text == "Google từ chối key **** (HTTP 400)"


def test_redact_google_key_by_pattern() -> None:
    """Key không có trong cấu hình vẫn bị che theo mẫu. Ghép lúc chạy để repo không có chuỗi giống key thật."""
    fake = "AI" + "za" + "Sy-" + "aB3_" * 8
    text = ks.redact(f"API key not valid: {fake}, url=https://example.com/v1?key={fake}&x=1")
    assert text == "API key not valid: ****, url=https://example.com/v1?key=****&x=1"


# --- Python riêng cho vietsub (task 4.8, D108) ---------------------------------------


POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="symlink của .venv, bash và bit quyền chạy chỉ có trên POSIX")


@pytest.fixture
def python_dirs(tmp_path: Path) -> tuple[Path, Path, Path]:
    root = tmp_path / "vietsub-python"
    exe = root / "cpython-3.14.4-macos-x86_64-none" / "bin" / "python3.14"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    venv = tmp_path / "server" / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").symlink_to(exe)
    other = tmp_path / "homebrew" / "python3.14"
    other.parent.mkdir()
    other.write_text("")
    return root, venv / "python", other


@POSIX_ONLY
def test_dedicated_python_detected_through_venv_symlink(python_dirs: tuple[Path, Path, Path]) -> None:
    root, venv_python, other = python_dirs
    assert ks.is_dedicated_python(str(venv_python), root) is True
    assert ks.is_dedicated_python(str(other), root) is False


@POSIX_ONLY
def test_shared_python_warns_once(python_dirs: tuple[Path, Path, Path], caplog: pytest.LogCaptureFixture,
                                  monkeypatch: pytest.MonkeyPatch) -> None:
    root, venv_python, other = python_dirs
    monkeypatch.setattr(ks, "_python_warning", threading.Event())
    monkeypatch.setattr(ks, "sys", SimpleNamespace(platform="darwin", executable=sys.executable))
    assert ks.warn_if_shared_python(str(venv_python), root) is False
    assert ks.warn_if_shared_python(str(other), root) is True
    assert ks.warn_if_shared_python(str(other), root) is False
    warnings = [r for r in caplog.records if "setup-python.sh" in r.getMessage()]
    assert len(warnings) == 1 and str(other.resolve()) in warnings[0].getMessage()


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_shared_python_not_warned_outside_macos(platform: str, tmp_path: Path, caplog: pytest.LogCaptureFixture,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "Không nhắc Python riêng ngoài macOS"."""
    monkeypatch.setattr(ks, "_python_warning", threading.Event())
    monkeypatch.setattr(ks, "sys", SimpleNamespace(platform=platform, executable=sys.executable))
    assert ks.warn_if_shared_python(str(tmp_path / "python"), tmp_path / "root") is False
    assert ks.dedicated_python_status() is None and caplog.records == []


def test_make_key_store_checks_python(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[bool] = []
    monkeypatch.setattr(ks, "warn_if_shared_python", lambda *a, **k: calls.append(True) or False)
    ks.make_key_store(settings_factory())
    assert calls == [True]


@POSIX_ONLY
def test_setup_script_is_valid_bash() -> None:
    import shutil
    import subprocess

    script = SERVER_DIR / "scripts" / "setup-python.sh"
    assert script.stat().st_mode & 0o111, "script phải có quyền chạy"
    subprocess.run(["bash", "-n", str(script)], check=True)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    assert '"${HOME}/.vietsub/python"' in text and "--identifier" in text and "uv sync" in text
    assert "--no-bin" in text  # không đưa Python riêng lên PATH (~/.local/bin)
