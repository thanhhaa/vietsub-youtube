"""Kho key THẬT của hệ điều hành, key giả (add-cross-platform-key-store D143). Chỉ chạy trong CI hoặc Docker.

Không thuộc `testpaths` và không dùng `tests/conftest.py` (fixture ở đó thay `keyring` và chặn D-Bus).

- `VIETSUB_TEST_REAL_KEYRING=1`: bật. Thiếu thì skip, để `uv run pytest` trên máy người dùng không đụng kho key.
- thêm `VIETSUB_TEST_NO_KEYRING=1`: máy được dựng không có kho key (Ubuntu không có D-Bus). Không đặt biến này mà
  máy không có kho thì test **hỏng**, không skip.

Chạy: `VIETSUB_TEST_REAL_KEYRING=1 uv run pytest tests_real -v -s`
"""

from __future__ import annotations

import contextlib
import os
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import SERVER_URL
from tests.test_transport_crypto import encrypt_like_webcrypto
from vietsub import key_store as ks
from vietsub.api import create_app
from vietsub.config import Settings
from vietsub.jobs import JobManager
from vietsub.key_store import OsKeyStore

ENABLED = os.environ.get("VIETSUB_TEST_REAL_KEYRING") == "1"
NO_KEYRING = os.environ.get("VIETSUB_TEST_NO_KEYRING") == "1"

pytestmark = pytest.mark.skipif(not ENABLED, reason="cần VIETSUB_TEST_REAL_KEYRING=1 (đụng kho key thật)")
with_store = pytest.mark.skipif(NO_KEYRING, reason="lần chạy này dựng máy không có kho key")
without_store = pytest.mark.skipif(not NO_KEYRING, reason="lần chạy này dựng máy có kho key")

EXT = "abcdefghijklmnopabcdefghijklmnop"
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}
# key giả; một key dài 200 ký tự (400 byte UTF-16 trên Windows)
KEYS = {
    "openai": "sk-proj-FAKE" + "A1b2C3d4" * 23 + "Zz9y",
    "deepgram": "dg-fake-0123456789abcdef",
    "revai": "rv-fake-9876543210",
    "assemblyai": "aai-fake-5555666677",
    "google": "google-fake-1212343456",
}
assert len(KEYS["openai"]) == 200


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    for name in ks.ENV_NAMES.values():
        monkeypatch.delenv(name, raising=False)
    return Settings(_env_file=None, extension_id=EXT, cache_dir=tmp_path / "cache", export_dir=None,
                    allowlist_path=tmp_path / "allowlist.yaml")


@pytest.fixture
def real_store() -> Iterator[OsKeyStore]:
    """Kho thật với tên service ngẫu nhiên, không trùng mục `vietsub` thật; dọn kể cả khi test lỗi."""
    backend = ks.find_backend()
    print(f"\nREAL KEYRING: {type(backend).__module__}.{type(backend).__qualname__} ({ks.backend_label(backend)})")
    assert backend is not None, "máy không có kho key được phép"
    service = f"vietsub-test-{uuid.uuid4()}"
    store = OsKeyStore(backend, service=service, meta_service=f"{service}-meta")
    names = [*KEYS, ks.LEGACY_TRANSPORT_BLOB]
    try:
        yield store
    finally:
        for svc in (store.service, store.meta_service):
            for name in names:
                with contextlib.suppress(Exception):
                    backend.delete_password(svc, name)
        left = [(svc, n) for svc in (store.service, store.meta_service) for n in names
                if backend.get_password(svc, n) is not None]
        assert left == []


Opener = Callable[[ks.KeyStore], TestClient]


@pytest.fixture
def open_client(settings: Settings) -> Iterator[Opener]:
    with contextlib.ExitStack() as stack:
        def make(store: ks.KeyStore) -> TestClient:
            app = create_app(settings, JobManager(settings, runner=lambda *a: 0.0), key_store=store)
            return stack.enter_context(TestClient(app, base_url=SERVER_URL))

        yield make


def put(client: TestClient, provider: str, key: str):  # type: ignore[no-untyped-def]
    """Đúng đường của popup: lấy public key, mã hoá như Web Crypto, `PUT`."""
    resp = client.get("/keys/public-key", headers=ORIGIN)
    assert resp.status_code == 200, resp.text
    body = encrypt_like_webcrypto(resp.json()["public_key"],
                                  {"provider": provider, "key": key, "ts": int(time.time() * 1000)})
    return client.put(f"/keys/{provider}", json=body.model_dump(), headers=ORIGIN)


def fresh(store: OsKeyStore) -> OsKeyStore:
    """Kho mở lại từ đầu, như server khởi động lại."""
    return OsKeyStore(ks.find_backend(), service=store.service, meta_service=store.meta_service)


def stored(store: OsKeyStore) -> dict[str, str | None]:
    values = {p: store.get(p) for p in KEYS}
    return {p: v.get_secret_value() if v is not None else None for p, v in values.items()}


@with_store
def test_backend_is_the_one_expected_for_this_os() -> None:
    label = {"darwin": "macOS Keychain", "win32": "Windows Credential Manager"}.get(sys.platform, "Secret Service")
    store = OsKeyStore(ks.find_backend())
    assert (store.available, store.label) == (True, label)


@with_store
def test_save_read_delete_five_providers(real_store: OsKeyStore, open_client: Opener) -> None:
    """Scenario "Lưu và đọc lại trên từng hệ điều hành"."""
    assert tuple(KEYS) == ks.PROVIDERS
    client = open_client(real_store)
    for provider, key in KEYS.items():
        resp = put(client, provider, key)
        assert resp.status_code == 200, resp.text
        assert key not in resp.text
    assert stored(fresh(real_store)) == KEYS

    listing = open_client(fresh(real_store)).get("/keys", headers=ORIGIN).json()
    assert [r["source"] for r in listing["keys"]] == ["keychain"] * 5
    assert all(r["updated_at"] for r in listing["keys"])
    assert listing["key_store"] == {"label": real_store.label, "available": True}

    resp = client.delete("/keys/deepgram", headers=ORIGIN)
    assert resp.status_code == 200 and resp.json()["present"] is False
    assert stored(fresh(real_store)) == {**KEYS, "deepgram": None}

    assert put(client, "revai", "rv-fake-replaced-1").status_code == 200  # thay key
    assert stored(fresh(real_store)) == {**KEYS, "deepgram": None, "revai": "rv-fake-replaced-1"}


@with_store
def test_delete_missing_entry_is_not_an_error(real_store: OsKeyStore, open_client: Opener) -> None:
    assert real_store.delete("openai") is False
    assert open_client(real_store).delete("/keys/openai", headers=ORIGIN).status_code == 200


@with_store
def test_public_key_writes_nothing_and_legacy_key_is_dropped(real_store: OsKeyStore, open_client: Opener) -> None:
    """Scenario "Dọn khoá cũ" và "Lấy public key không ghi vào kho key"."""
    backend = ks.find_backend()
    assert backend is not None
    put(open_client(real_store), "revai", KEYS["revai"])
    backend.set_password(real_store.service, ks.LEGACY_TRANSPORT_BLOB, "PEM giả")
    client = open_client(fresh(real_store))
    assert client.get("/keys/public-key", headers=ORIGIN).status_code == 200
    assert backend.get_password(real_store.service, ks.LEGACY_TRANSPORT_BLOB) is None
    assert stored(real_store) == {**dict.fromkeys(KEYS), "revai": KEYS["revai"]}


@with_store
@pytest.mark.skipif(sys.platform != "win32", reason="giới hạn 2.560 byte chỉ có ở Windows Credential Manager")
def test_os_limit_is_reported_without_leaking(real_store: OsKeyStore, open_client: Opener,
                                              caplog: pytest.LogCaptureFixture) -> None:
    """Lỗi thật của Windows (không phải `KeyringError`) thành 503 có mã, không lộ key."""
    key = "sk-proj-TOOLONG" + "x" * 2000
    resp = put(open_client(real_store), "openai", key)
    assert resp.status_code == 503 and resp.json()["error"] == "key_store_error"
    assert "TOOLONG" not in resp.text and "TOOLONG" not in caplog.text
    assert real_store.get("openai") is None


@without_store
def test_machine_without_key_store(settings: Settings, open_client: Opener, tmp_path: Path,
                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "Ubuntu không có kho key": public key vẫn lấy được, lưu bị từ chối, không file nào chứa key."""
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    store = ks.make_key_store(settings)
    assert (store.available, store.label) == (False, None)
    client = open_client(store)
    resp = put(client, "openai", KEYS["openai"])
    assert resp.status_code == 503 and resp.json()["error"] == "key_store_unavailable"
    assert client.delete("/keys/openai", headers=ORIGIN).json()["error"] == "key_store_unavailable"
    assert client.get("/keys", headers=ORIGIN).json()["key_store"] == {"label": None, "available": False}
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert [p for p in files if b"FAKE" in p.read_bytes()] == []
