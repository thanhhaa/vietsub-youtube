"""Lựa chọn dịch vụ chép lời trong `settings.json` (add-transcriber-picker 1.1, D208–D212)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import SettingsFactory
from vietsub.config import DEFAULT_TRANSCRIBE_PROVIDERS, Settings
from vietsub.user_settings import (
    SettingsWriteError,
    effective_order,
    load_transcriber,
    save_transcriber,
    settings_path,
    with_user_choice,
)

ORDER = ["deepgram", "revai", "assemblyai", "whisper"]


def stored(settings: Settings) -> Any:
    return json.loads(settings_path(settings).read_text(encoding="utf-8"))


def test_file_sits_next_to_cache_dir(settings: Settings, tmp_path: Path) -> None:
    assert settings_path(settings) == tmp_path / "settings.json"
    assert settings_path(Settings(_env_file=None)) == Path("~/.vietsub/settings.json").expanduser()


def test_no_file_means_no_choice_and_no_warning(settings: Settings, caplog: pytest.LogCaptureFixture) -> None:
    assert load_transcriber(settings) is None
    assert with_user_choice(settings).transcribe_providers == ORDER
    assert caplog.text == "" and not settings_path(settings).exists()


@pytest.mark.parametrize(("name", "order"), [
    ("deepgram", ORDER),
    ("revai", ["revai", "deepgram", "assemblyai", "whisper"]),
    ("whisper", ["whisper", "deepgram", "revai", "assemblyai"]),
])
def test_choice_goes_first_rest_keeps_order(settings: Settings, name: str, order: list[str]) -> None:
    save_transcriber(settings, name)
    assert stored(settings) == {"transcriber": name}
    chosen = with_user_choice(settings)
    assert load_transcriber(settings) == name and chosen.transcribe_providers == order
    assert with_user_choice(chosen).transcribe_providers == order  # áp hai lần không đổi kết quả


def test_original_settings_and_shared_lists_untouched(settings: Settings) -> None:
    save_transcriber(settings, "revai")
    before = settings.transcribe_providers
    chosen = with_user_choice(settings)
    chosen.transcribe_providers.append("x")
    assert settings.transcribe_providers is before and before == ORDER
    assert DEFAULT_TRANSCRIBE_PROVIDERS == ORDER
    order = effective_order(before, None)
    assert order == before and order is not before


def test_clear_choice(settings: Settings) -> None:
    save_transcriber(settings, "revai")
    save_transcriber(settings, None)
    assert stored(settings) == {} and load_transcriber(settings) is None
    save_transcriber(settings, None)  # bỏ chọn khi chưa chọn
    assert load_transcriber(settings) is None


def test_env_list_limits_the_choice(settings_factory: SettingsFactory, caplog: pytest.LogCaptureFixture) -> None:
    """Scenario "Dịch vụ bị gỡ khỏi cấu hình"."""
    save_transcriber(settings_factory(), "revai")
    s = settings_factory(transcribe_providers=["deepgram", "whisper"])
    assert with_user_choice(s).transcribe_providers == ["deepgram", "whisper"]
    assert "'revai'" in caplog.text and str(settings_path(s)) in caplog.text


@pytest.mark.parametrize("name", ["whisper", "khong-co", "", "RevAI"])
def test_save_rejects_name_outside_env_list(settings_factory: SettingsFactory, name: str) -> None:
    """Scenario "Dịch vụ không có trong cấu hình"."""
    s = settings_factory(transcribe_providers=["assemblyai", "deepgram"])
    save_transcriber(s, "deepgram")
    with pytest.raises(ValueError, match="assemblyai, deepgram"):
        save_transcriber(s, name)
    assert stored(s) == {"transcriber": "deepgram"}


BAD_CONTENT = {
    "sai JSON": b'{"transcriber": "revai"',
    "rong": b"",
    "khong phai UTF-8": b'{"transcriber": "\xff\xfe"}',
    "list": b'["revai"]',
    "so": b"5",
    "null": b"null",
    "chuoi": b'"revai"',
    "long qua sau": b"[" * 200_000,
}
BAD_FIELD = {
    "truong la so": b'{"transcriber": 5}',
    "truong la list": b'{"transcriber": ["revai"]}',
    "truong la object": b'{"transcriber": {"name": "revai"}}',
    "ten la": b'{"transcriber": "khong-co"}',
    "chuoi rong": b'{"transcriber": ""}',
}
BAD = {**BAD_CONTENT, **BAD_FIELD}


@pytest.mark.parametrize("content", BAD.values(), ids=BAD.keys())
def test_bad_file_warns_uses_env_order_and_is_rewritten(settings: Settings, content: bytes,
                                                        caplog: pytest.LogCaptureFixture) -> None:
    """Scenario "File cài đặt hỏng": không ném lỗi, cảnh báo kèm đường dẫn; lần lưu sau ghi lại được."""
    path = settings_path(settings)
    path.write_bytes(content)
    assert with_user_choice(settings).transcribe_providers == ORDER
    assert [r.levelname for r in caplog.records] == ["WARNING"] and str(path) in caplog.text
    assert path.read_bytes() == content  # đọc không sửa file
    save_transcriber(settings, "revai")
    assert stored(settings) == {"transcriber": "revai"}


def test_path_is_directory(settings: Settings, caplog: pytest.LogCaptureFixture) -> None:
    path = settings_path(settings)
    path.mkdir()
    assert load_transcriber(settings) is None and str(path) in caplog.text
    with pytest.raises(SettingsWriteError) as info:
        save_transcriber(settings, "revai")
    assert str(path) in str(info.value) and path.is_dir()
    assert [p.name for p in path.parent.glob("*.tmp")] == []


def test_unknown_fields_kept(settings: Settings) -> None:
    path = settings_path(settings)
    path.write_text('{"giao_diện": {"chữ": "to"}, "transcriber": "revai"}', encoding="utf-8")
    save_transcriber(settings, "whisper")
    assert stored(settings) == {"giao_diện": {"chữ": "to"}, "transcriber": "whisper"}
    save_transcriber(settings, None)
    assert stored(settings) == {"giao_diện": {"chữ": "to"}}


def test_write_error_names_the_file(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    from vietsub import user_settings

    save_transcriber(settings, "revai")

    def denied(path: Path, data: Any) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(user_settings, "atomic_write_json", denied)
    with pytest.raises(SettingsWriteError, match="Permission denied") as info:
        save_transcriber(settings, "whisper")
    assert str(settings_path(settings)) in str(info.value)
    assert stored(settings) == {"transcriber": "revai"}


def test_parent_dir_created_on_first_save(settings_factory: SettingsFactory, tmp_path: Path) -> None:
    s = settings_factory(cache_dir=tmp_path / "moi" / "cache")
    save_transcriber(s, "revai")
    assert load_transcriber(s) == "revai"
