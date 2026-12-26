"""Endpoint `POST /subs/{video_id}/voice` (add-voice-sub 2.5, design D154)."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.conftest import SettingsFactory
from tests.test_voice import KEY, VID, FakeGoogle, Reply, google_error, write_cues
from vietsub.api import create_app
from vietsub.asr_base import TransientError
from vietsub.config import Settings
from vietsub.jobs import JobManager
from vietsub.key_store import MemoryKeyStore

EXT = "abcdefghijklmnopabcdefghijklmnop"
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}
URL = f"/subs/{VID}/voice"


@pytest.fixture
def setup(settings_factory: SettingsFactory):
    clients: list[TestClient] = []

    def make(*replies: Reply, key: str | None = KEY, **overrides: Any) -> tuple[TestClient, FakeGoogle, Settings]:
        store = MemoryKeyStore()
        if key:
            store.set("google", SecretStr(key), "t")
        s = settings_factory(**{"extension_id": EXT, **overrides})
        write_cues(s, {11: ["Câu trước."], 12: ["SARA BEERY: Được", "rồi."], 13: ["[CƯỜI]"]})
        http = FakeGoogle(*replies)
        client = TestClient(create_app(s, JobManager(s, runner=lambda *a: 0.0), key_store=store, http=http),
                            base_url="http://127.0.0.1:8765")  # đúng `Host` extension gửi, không phải `testserver`
        client.__enter__()
        clients.append(client)
        return client, http, s

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def test_success_then_cached(setup: Any) -> None:
    client, http, _ = setup()
    resp = client.post(URL, json={"sid": 12}, headers=ORIGIN)
    assert resp.status_code == 200
    expected = {"sid": 12, "mime": "audio/ogg", "audio": base64.b64encode("tts:Được rồi.".encode()).decode(),
                "cached": False, "usage": {"chars": 9, "cost_usd": 0.00027}}
    assert resp.json() == expected
    assert client.post(URL, json={"sid": 12}, headers=ORIGIN).json() == {**expected, "cached": True}
    assert len(http.calls) == 1


def test_sentence_without_speech_needs_no_key(setup: Any) -> None:
    client, http, _ = setup(key=None)
    resp = client.post(URL, json={"sid": 13}, headers=ORIGIN)
    assert resp.status_code == 200 and http.calls == []
    assert resp.json() == {"sid": 13, "mime": "audio/ogg", "audio": None, "cached": False,
                           "usage": {"chars": 0, "cost_usd": 0.0}}


@pytest.mark.parametrize("url", [URL, "/subs/chuadichvid/voice"])
def test_unknown_sentence_or_video_404(setup: Any, url: str) -> None:
    """Scenario "Câu không tồn tại"."""
    client, http, s = setup()
    assert client.post(url, json={"sid": 9999}, headers=ORIGIN).status_code == 404
    assert http.calls == [] and not (Path(s.cache_dir) / "chuadichvid").exists()


def test_old_cache_without_sid(setup: Any) -> None:
    """Thiếu `sid` thì bổ sung như `GET /subs`; không bổ sung được → 404."""
    client, _, s = setup()
    cache = write_cues(s, {1: ["Chào."]}, sid=False)
    assert client.post(URL, json={"sid": 1}, headers=ORIGIN).status_code == 200
    cache.step_path("sentences").unlink()
    assert client.post(URL, json={"sid": 1}, headers=ORIGIN).status_code == 404


@pytest.mark.parametrize("body", [
    {"sid": 12, "text": "đọc hộ câu này"}, {"sid": 12, "key": KEY}, {}, {"sid": "12"}, {"sid": True}, {"sid": 1.5},
])
def test_only_sid_accepted(setup: Any, body: dict[str, Any]) -> None:
    """Scenario "Request không có chữ và key"; 422 không lặp lại giá trị đã gửi."""
    client, http, _ = setup()
    resp = client.post(URL, json=body, headers=ORIGIN)
    assert resp.status_code == 422 and http.calls == []
    assert "SECRET123" not in resp.text


def test_invalid_video_id_422(setup: Any) -> None:
    client, _, _ = setup()
    assert client.post("/subs/ngan/voice", json={"sid": 1}, headers=ORIGIN).status_code == 422


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://example.com"}])
def test_other_origin_403(setup: Any, headers: dict[str, str]) -> None:
    """Scenario "Trang web khác gọi endpoint"."""
    client, http, _ = setup()
    resp = client.post(URL, json={"sid": 12}, headers=headers)
    assert resp.status_code == 403 and resp.json()["error"] == "forbidden_origin" and http.calls == []


def test_missing_extension_id_403(setup: Any) -> None:
    client, http, _ = setup(extension_id="")
    resp = client.post(URL, json={"sid": 12}, headers=ORIGIN)
    assert resp.status_code == 403 and resp.json()["error"] == "extension_id_missing" and http.calls == []
    assert "VIETSUB_EXTENSION_ID" in resp.json()["message"] and "Voice sub" in resp.json()["message"]


@pytest.mark.parametrize(("replies", "key", "code", "status"), [
    ([], None, "no_key", 400),
    ([google_error(400, "API_KEY_INVALID", KEY)], KEY, "invalid_key", 502),
    ([google_error(403, "SERVICE_DISABLED")], KEY, "api_disabled", 502),
    ([google_error(403, "BILLING_DISABLED")], KEY, "no_credit", 502),
    ([google_error(429)], KEY, "rate_limit", 429),
    ([TransientError("quá giờ")] * 2, KEY, "timeout", 504),
    ([google_error(500)] * 2, KEY, "bad_response", 502),
])
def test_error_status(setup: Any, replies: list[Reply], key: str | None, code: str, status: int) -> None:
    client, _, _ = setup(*replies, key=key)
    resp = client.post(URL, json={"sid": 12}, headers=ORIGIN)
    assert resp.status_code == status
    assert set(resp.json()) == {"error", "message"} and resp.json()["error"] == code and resp.json()["message"]
    assert "SECRET123" not in resp.text
