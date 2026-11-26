"""Kho key (task 4.1, design D108, D117): Keychain qua `keyring` giả và `MemoryKeyStore`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import SecretStr

from tests.conftest import FakeKeyring, SettingsFactory
from vietsub import key_store as ks
from vietsub.key_store import KeychainKeyStore, KeyStore, MemoryKeyStore

SERVER_DIR = Path(__file__).resolve().parent.parent

STORES: dict[str, Callable[[], KeyStore]] = {
    "keychain": KeychainKeyStore,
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


def test_contract_blob(store: KeyStore) -> None:
    assert store.get_blob("transport-private-key") is None
    store.set_blob("transport-private-key", "PEM")
    assert store.get_blob("transport-private-key") == "PEM"


def test_contract_unknown_provider_rejected(store: KeyStore) -> None:
    with pytest.raises(ValueError):
        store.get("gemini")
    with pytest.raises(ValueError):
        store.set("whisper", SecretStr("x"), "t")


# --- Keychain qua backend giả ------------------------------------------------------


def test_keychain_uses_vietsub_service(fake_keyring: FakeKeyring) -> None:
    KeychainKeyStore().set("openai", SecretStr("sk-abc"), "t")
    assert fake_keyring.data[("vietsub", "openai")] == "sk-abc"
    assert fake_keyring.data[("vietsub-meta", "openai")] == "t"


def test_keychain_error_does_not_leak(monkeypatch: pytest.MonkeyPatch) -> None:
    import keyring
    import keyring.errors

    def boom(*args: object) -> None:
        raise keyring.errors.KeyringError("sk-proj-SECRET in message")

    monkeypatch.setattr(keyring, "set_password", boom)
    with pytest.raises(ks.KeyStoreError) as info:
        KeychainKeyStore().set("openai", SecretStr("sk-proj-SECRET"), "t")
    assert "SECRET" not in str(info.value)


def test_only_key_store_imports_keyring() -> None:
    hits = [p.name for p in (SERVER_DIR / "vietsub").rglob("*.py")
            if "import keyring" in p.read_text(encoding="utf-8")]
    assert hits == ["key_store.py"]


def test_make_key_store_default_is_keychain(settings_factory: SettingsFactory) -> None:
    assert isinstance(ks.make_key_store(settings_factory()), KeychainKeyStore)


# --- nguồn key: Keychain → .env (D117) ----------------------------------------------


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


def test_keychain_read_error_falls_back_to_env(settings_factory: SettingsFactory,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    import keyring
    import keyring.errors

    def locked(*args: object) -> None:
        raise keyring.errors.KeyringLocked("locked")

    monkeypatch.setattr(keyring, "get_password", locked)
    settings = settings_factory(openai_api_key=SecretStr("sk-env-A1234567"))
    key, source = ks.resolve_with_source(KeychainKeyStore(), settings, "openai")
    assert key is not None and source == "env"


def test_mask() -> None:
    assert ks.mask("sk-proj-AbCdEf123456") == "sk-pro****"
    assert ks.mask("abcd") == "ab****"  # key ngắn không bao giờ hiện đủ


def test_status_all_lists_four_providers(settings_factory: SettingsFactory) -> None:
    store = MemoryKeyStore()
    store.set("openai", SecretStr("sk-proj-AbCdEf123456"), "2026-11-26T10:00:00Z")
    rows = ks.status_all(store, settings_factory(openai_api_key=None))
    assert [r.provider for r in rows] == ["openai", "deepgram", "revai", "assemblyai"]
    assert rows[0].mask == "sk-pro****" and rows[0].updated_at == "2026-11-26T10:00:00Z"
    assert "AbCdEf" not in str([r.model_dump() for r in rows])
