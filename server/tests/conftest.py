"""Cách ly test khỏi key thật và khỏi `~/.vietsub` (task 1.3, design D19).

Mọi test lấy settings qua fixture `settings` (autouse) hoặc `settings_factory`:
- không đọc file `.env` nào (`_env_file=None`, và `Settings.model_config["env_file"]` bị vô hiệu);
- `OPENAI_API_KEY` thật bị xoá khỏi môi trường, thay bằng key giả; key Deepgram/Rev.ai/AssemblyAI
  thật bị xoá (test tự đặt key giả khi cần);
- cache, file ghi đè, danh sách cho phép và thư mục xuất trỏ vào `tmp_path`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import socket

import pytest

from vietsub import config
from vietsub.config import Settings

FAKE_KEY = "sk-test-not-a-real-key"

SettingsFactory = Callable[..., Settings]


@pytest.fixture
def settings_factory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SettingsFactory:
    def make(**overrides: Any) -> Settings:
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
        # key thật của dịch vụ transcription trong môi trường không được lọt vào test
        for name in ("DEEPGRAM_API_KEY", "REVAI_ACCESS_TOKEN", "ASSEMBLYAI_API_KEY",
                     "VIETSUB_TRANSCRIBE_PROVIDERS"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setitem(Settings.model_config, "env_file", None)
        overrides.setdefault("cache_dir", tmp_path / "cache")
        overrides.setdefault("overrides_path", tmp_path / "glossary_overrides.yaml")
        overrides.setdefault("allowlist_path", tmp_path / "english_allowlist.yaml")
        overrides.setdefault("export_dir", tmp_path / "export")  # không bao giờ ghi ra ~/Documents
        return Settings(_env_file=None, **overrides)

    return make


@pytest.fixture(autouse=True)
def settings(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch) -> Settings:
    s = settings_factory()
    config.get_settings.cache_clear()
    monkeypatch.setattr(config, "get_settings", lambda: s)
    return s


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chặn mọi kết nối mạng ra ngoài trong test (OpenAI, YouTube)."""

    def deny(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"Test không được gọi mạng thật: {args!r}")

    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket.socket, "connect_ex", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
