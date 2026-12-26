from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.conftest import FAKE_KEY, SettingsFactory
from vietsub.config import SERVER_DIR, Settings

ENV_EXAMPLE = SERVER_DIR / ".env.example"


def _example_pairs() -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition("=")
        pairs.append((name.strip(), value.strip()))
    return pairs


def _example_vars() -> dict[str, str]:
    return dict(_example_pairs())


def test_env_example_has_no_duplicate_keys() -> None:
    # dict() nuốt khoá trùng nên test so khớp field không phát hiện được; kiểm riêng ở đây
    names = [name for name, _ in _example_pairs()]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    assert not duplicates, f"Khoá khai báo trùng trong .env.example: {duplicates}"


def _env_name(field: str) -> str:
    alias = Settings.model_fields[field].validation_alias
    return alias if isinstance(alias, str) else f"VIETSUB_{field.upper()}"


def test_defaults(settings: Settings) -> None:
    assert settings.translate_model == "gpt-5.4-mini"
    assert settings.reasoning_effort == "low"
    assert settings.sub_lang_priority == ["en", "en-US", "en-GB"]
    assert settings.chunk_size == 40
    assert settings.port == 8765
    assert settings.host == "127.0.0.1"


def test_load_from_environment(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIETSUB_TRANSLATE_MODEL", "gpt-5.4-nano")
    monkeypatch.setenv("VIETSUB_CHUNK_SIZE", "25")
    monkeypatch.setenv("VIETSUB_SUB_LANG_PRIORITY", "en-GB, en")
    monkeypatch.setenv("VIETSUB_ALLOW_AUTO_CAPTIONS", "true")
    monkeypatch.setenv("VIETSUB_MIN_LENGTH_RATIO", "0.5")
    s = settings_factory()
    assert s.translate_model == "gpt-5.4-nano"
    assert s.chunk_size == 25
    assert s.sub_lang_priority == ["en-GB", "en"]
    assert s.allow_auto_captions is True
    assert s.min_length_ratio == 0.5


def test_env_example_matches_settings_fields() -> None:
    example = _example_vars()
    expected = {_env_name(f) for f in Settings.model_fields}
    assert set(example) == expected


def test_env_example_values_are_defaults(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    defaults = settings_factory(cache_dir=Path("~/.vietsub/cache"),
                                allowlist_path=Path("~/.vietsub/english_allowlist.yaml"),
                                export_dir=Path("~/Documents/Vietsub"))
    for name, value in _example_vars().items():
        if name == "OPENAI_API_KEY":
            assert value == ""
            continue
        monkeypatch.setenv(name, value)
    # đường dẫn: lấy từ file mẫu qua biến môi trường (không ghi đè bằng tham số), so với mặc định đã expand
    from_example = Settings(_env_file=None)
    # cache_dir/allowlist_path: so sánh trực tiếp với giá trị đã expand từ file mẫu
    assert from_example.model_dump(exclude={"openai_api_key"}) == defaults.model_dump(
        exclude={"openai_api_key"}
    )
    assert Settings.model_fields["cache_dir"].default == Path(
        _example_vars()["VIETSUB_CACHE_DIR"]
    )
    assert Settings.model_fields["allowlist_path"].default == Path(
        _example_vars()["VIETSUB_ALLOWLIST_PATH"]
    )
    assert Settings.model_fields["export_dir"].default == Path(
        _example_vars()["VIETSUB_EXPORT_DIR"]
    )


def test_export_dir_default_empty_and_expand(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings(_env_file=None).export_dir == Path("~/Documents/Vietsub").expanduser()
    assert Settings(_env_file=None).export_dir.is_absolute()
    for empty in ("", "  "):
        monkeypatch.setenv("VIETSUB_EXPORT_DIR", empty)
        assert Settings(_env_file=None).export_dir is None, repr(empty)
    monkeypatch.setenv("VIETSUB_EXPORT_DIR", "~/x")
    assert Settings(_env_file=None).export_dir == Path("~/x").expanduser()
    assert settings_factory(export_dir=None).export_dir is None


def test_review_settings_from_environment(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    defaults = Settings.model_fields
    assert defaults["split_transcribed_segments"].default is True
    assert defaults["allowlist_path"].default == Path("~/.vietsub/english_allowlist.yaml")
    monkeypatch.setenv("VIETSUB_SPLIT_TRANSCRIBED_SEGMENTS", "false")
    monkeypatch.setenv("VIETSUB_ALLOWLIST_PATH", "~/allow.yaml")
    s = Settings(_env_file=None)
    assert s.split_transcribed_segments is False
    assert s.allowlist_path == Path("~/allow.yaml").expanduser()


def test_real_key_in_env_and_dotenv_is_isolated(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulated_real = "sk-proj-SIMULATEDREALKEY0123456789"
    (tmp_path / ".env").write_text(f"OPENAI_API_KEY={simulated_real}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", simulated_real)

    # Đối chứng: không cách ly thì file .env trong tmp_path sẽ được đọc.
    monkeypatch.delenv("OPENAI_API_KEY")
    leaked = Settings(_env_file=tmp_path / ".env")
    assert leaked.require_api_key() == simulated_real

    monkeypatch.setenv("OPENAI_API_KEY", simulated_real)
    s = settings_factory()
    assert s.require_api_key() == FAKE_KEY


def test_repr_and_str_do_not_leak_key(settings: Settings) -> None:
    for text in (repr(settings), str(settings), str(settings.model_dump())):
        assert FAKE_KEY not in text
    assert re.search(r"\*{5,}", repr(settings))


def test_missing_key_error_has_no_value(settings_factory: SettingsFactory) -> None:
    s = settings_factory(openai_api_key=None)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        s.require_api_key()


# --- add-cloud-dashboard 2.1: cấu hình R2 (D95) ---------------------------------------

R2_SECRET = "s3cr3t-value"
R2_FULL = {
    "r2_account_id": "acc123",
    "r2_access_key_id": "AKID",
    "r2_secret_access_key": R2_SECRET,
    "r2_bucket": "vietsub",
}


def test_cloud_sync_off_without_any_value(settings: Settings) -> None:
    assert settings.cloud_sync_enabled is False
    assert settings.missing_cloud_settings() == []


def test_cloud_sync_on_with_all_four(settings_factory: SettingsFactory) -> None:
    s = settings_factory(**R2_FULL)
    assert s.cloud_sync_enabled is True
    assert s.missing_cloud_settings() == []


def test_cloud_sync_partial_reports_missing_secret(settings_factory: SettingsFactory) -> None:
    s = settings_factory(**{**R2_FULL, "r2_secret_access_key": None})
    assert s.cloud_sync_enabled is False
    assert s.missing_cloud_settings() == ["VIETSUB_R2_SECRET_ACCESS_KEY"]


def test_cloud_sync_empty_values_count_as_missing(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIETSUB_R2_ACCOUNT_ID", "acc123")
    monkeypatch.setenv("VIETSUB_R2_ACCESS_KEY_ID", "AKID")
    monkeypatch.setenv("VIETSUB_R2_SECRET_ACCESS_KEY", "")
    monkeypatch.setenv("VIETSUB_R2_BUCKET", "  ")
    s = settings_factory()
    assert s.r2_secret_access_key is None and s.r2_bucket is None
    assert s.cloud_sync_enabled is False
    assert s.missing_cloud_settings() == ["VIETSUB_R2_SECRET_ACCESS_KEY", "VIETSUB_R2_BUCKET"]
    for name in ("VIETSUB_R2_ACCOUNT_ID", "VIETSUB_R2_ACCESS_KEY_ID"):
        monkeypatch.setenv(name, "")
    assert settings_factory().missing_cloud_settings() == []


def test_cloud_sync_from_environment(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIETSUB_R2_ACCOUNT_ID", "acc123")
    monkeypatch.setenv("VIETSUB_R2_ACCESS_KEY_ID", "AKID")
    monkeypatch.setenv("VIETSUB_R2_SECRET_ACCESS_KEY", R2_SECRET)
    monkeypatch.setenv("VIETSUB_R2_BUCKET", "vietsub")
    s = settings_factory()
    assert s.cloud_sync_enabled is True
    assert s.r2_secret_access_key is not None
    assert s.r2_secret_access_key.get_secret_value() == R2_SECRET


def test_repr_does_not_leak_r2_secret(settings_factory: SettingsFactory) -> None:
    s = settings_factory(**R2_FULL)
    for text in (repr(s), str(s), str(s.model_dump()), s.model_dump_json()):
        assert R2_SECRET not in text


# --- add-transcribe-providers 1.1: key và thứ tự dịch vụ transcription (D98, D106) -----------

TRANSCRIBE_SECRETS = {
    "DEEPGRAM_API_KEY": "dg-secret-value-123",
    "REVAI_ACCESS_TOKEN": "rev-secret-value-456",
    "ASSEMBLYAI_API_KEY": "aai-secret-value-789",
}


def test_transcribe_provider_defaults(settings: Settings) -> None:
    assert settings.transcribe_providers == ["deepgram", "revai", "assemblyai", "whisper"]
    assert settings.transcribe_max_attempts == 5
    assert settings.transcribe_timeout_seconds == 600
    assert settings.deepgram_api_key is None
    assert settings.revai_access_token is None
    assert settings.assemblyai_api_key is None
    assert settings.provider_key("deepgram") is None
    assert settings.provider_key("whisper") == FAKE_KEY  # Whisper dùng chung OPENAI_API_KEY


def test_transcribe_provider_order_from_environment(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIETSUB_TRANSCRIBE_PROVIDERS", " AssemblyAI , deepgram ")
    monkeypatch.setenv("VIETSUB_TRANSCRIBE_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("VIETSUB_TRANSCRIBE_TIMEOUT_SECONDS", "120")
    s = Settings(_env_file=None)
    assert s.transcribe_providers == ["assemblyai", "deepgram"]
    assert s.transcribe_max_attempts == 3
    assert s.transcribe_timeout_seconds == 120
    monkeypatch.setenv("VIETSUB_TRANSCRIBE_PROVIDERS", "whisper")
    assert Settings(_env_file=None).transcribe_providers == ["whisper"]


@pytest.mark.parametrize("empty", ["", "  ", " , "])
def test_transcribe_providers_empty_uses_default(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, empty: str
) -> None:
    monkeypatch.setenv("VIETSUB_TRANSCRIBE_PROVIDERS", empty)
    assert Settings(_env_file=None).transcribe_providers == ["deepgram", "revai", "assemblyai", "whisper"]


@pytest.mark.parametrize(
    ("value", "message"),
    [("deepgram,google", "google"), ("deepgram,revai,deepgram", "trùng")],
)
def test_transcribe_providers_unknown_or_duplicate_is_error(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, value: str, message: str
) -> None:
    from pydantic import ValidationError

    monkeypatch.setenv("VIETSUB_TRANSCRIBE_PROVIDERS", value)
    with pytest.raises(ValidationError, match=message):
        Settings(_env_file=None)


def test_transcribe_keys_from_environment(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in TRANSCRIBE_SECRETS.items():
        monkeypatch.setenv(name, f"  {value} ")
    s = Settings(_env_file=None)
    assert s.provider_key("deepgram") == TRANSCRIBE_SECRETS["DEEPGRAM_API_KEY"]
    assert s.provider_key("revai") == TRANSCRIBE_SECRETS["REVAI_ACCESS_TOKEN"]
    assert s.provider_key("assemblyai") == TRANSCRIBE_SECRETS["ASSEMBLYAI_API_KEY"]


@pytest.mark.parametrize("empty", ["", "   "])
def test_empty_transcribe_key_counts_as_missing(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, empty: str
) -> None:
    for name in TRANSCRIBE_SECRETS:
        monkeypatch.setenv(name, empty)
    s = Settings(_env_file=None)
    assert (s.deepgram_api_key, s.revai_access_token, s.assemblyai_api_key) == (None, None, None)
    assert [s.provider_key(p) for p in ("deepgram", "revai", "assemblyai")] == [None, None, None]


def test_repr_does_not_leak_transcribe_keys(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in TRANSCRIBE_SECRETS.items():
        monkeypatch.setenv(name, value)
    s = Settings(_env_file=None)
    for text in (repr(s), str(s), str(s.model_dump()), s.model_dump_json()):
        for value in TRANSCRIBE_SECRETS.values():
            assert value not in text


# --- add-voice-sub 1.2: key Google Cloud cho Voice sub (D160) ---------------------------------


def test_google_key_from_environment(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    assert settings.google_tts_api_key is None
    monkeypatch.setenv("GOOGLE_TTS_API_KEY", "  test-google-SECRET123 ")
    s = Settings(_env_file=None)
    assert s.google_tts_api_key is not None
    assert s.google_tts_api_key.get_secret_value() == "test-google-SECRET123"
    for text in (repr(s), str(s), str(s.model_dump()), s.model_dump_json()):
        assert "SECRET123" not in text


@pytest.mark.parametrize("empty", ["", "   "])
def test_empty_google_key_counts_as_missing(monkeypatch: pytest.MonkeyPatch, empty: str) -> None:
    monkeypatch.setenv("GOOGLE_TTS_API_KEY", empty)
    assert Settings(_env_file=None).google_tts_api_key is None
