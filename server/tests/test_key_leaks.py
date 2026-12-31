"""Quét rò rỉ key (task 4.6, spec ai-providers "Server không trả key ra ngoài", design D117).

Dùng key giả `sk-test-SECRET123`: lưu và kiểm tra key qua API, chạy một job thật của pipeline (mô hình,
nguồn và mạng đều giả), tra từ, rồi quét thư mục cache, thư mục xuất, log và các phản hồi.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.conftest import SERVER_URL, FakeKeyring, SettingsFactory
from tests.fakes import FakeLLM
from tests.test_api_keys import FakeHttp
from tests.test_pipeline import CountingSource, Responder
from tests.test_transport_crypto import encrypt_like_webcrypto
from vietsub.api import create_app
from vietsub.key_store import OsKeyStore

SECRET = "SECRET123"
KEY = f"sk-test-{SECRET}"
VID = "abcdefghijk"
EXT = "abcdefghijklmnopabcdefghijklmnop"
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}


def files_containing(root: Path, needle: str) -> list[str]:
    if not root.exists():
        return []
    return [str(p) for p in root.rglob("*")
            if p.is_file() and needle.encode() in p.read_bytes()]


def test_no_key_in_cache_export_logs_or_responses(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, fake_keyring: FakeKeyring,
) -> None:
    import vietsub.fetch
    import vietsub.llm

    keys_used: list[str] = []
    responder = Responder()

    def fake_openai(key: str, **_: Any) -> FakeLLM:
        keys_used.append(key)
        return FakeLLM(responder)

    source = CountingSource(10)
    monkeypatch.setattr(vietsub.llm, "OpenAILLM", fake_openai)
    monkeypatch.setattr(vietsub.fetch, "YtDlpSource", lambda: source)

    settings = settings_factory(extension_id=EXT, openai_api_key=None)
    lookup_llm = FakeLLM(lambda call: {"lemma": "Loss", "reading": "lɒs", "part_of_speech": "n",
                                       "meaning": "Hàm mất mát"})
    responses: list[str] = []
    caplog.set_level(logging.DEBUG)
    with TestClient(create_app(settings, key_store=OsKeyStore(fake_keyring), http=FakeHttp(200),
                               llm_factory=lambda key: (keys_used.append(key), lookup_llm)[1]), base_url=SERVER_URL) as client:
        public = client.get("/keys/public-key", headers=ORIGIN).json()["public_key"]
        body = encrypt_like_webcrypto(public, {"provider": "openai", "key": KEY,
                                               "ts": int(time.time() * 1000)}).model_dump()
        assert KEY not in json.dumps(body)
        responses.append(client.put("/keys/openai", json=body, headers=ORIGIN).text)
        responses.append(client.post("/keys/openai/verify", headers=ORIGIN).text)
        responses.append(client.get("/keys", headers=ORIGIN).text)

        job = client.post("/jobs", json={"video_id": VID}).json()
        deadline = time.monotonic() + 10
        status: dict[str, Any] = {}
        while time.monotonic() < deadline:
            resp = client.get(f"/jobs/{job['job_id']}")
            responses.append(resp.text)
            status = resp.json()
            if status["status"] in ("done", "error"):
                break
            time.sleep(0.02)
        assert status["status"] == "done", status

        responses.append(client.post("/lookup", json={"text": "loss", "sentence": "We minimize the loss.",
                                                      "src": "en", "tgt": "vi"}, headers=ORIGIN).text)
        responses.append(client.get(f"/subs/{VID}").text)
        responses.append(client.get("/videos").text)

    # key thật sự được dùng (job và tra từ), lấy từ kho key (giả)
    assert len(keys_used) >= 2 and set(keys_used) == {KEY}  # job + tra từ
    assert fake_keyring.data[("vietsub", "openai")] == KEY
    # …nhưng không lọt ra đâu cả
    assert [r for r in responses if SECRET in r] == []
    assert SECRET not in caplog.text
    assert files_containing(settings.cache_dir, SECRET) == []
    assert settings.export_dir is not None
    assert files_containing(settings.export_dir, SECRET) == []


def test_no_google_key_in_voice_cache_logs_or_responses(
    settings_factory: SettingsFactory, caplog: pytest.LogCaptureFixture, fake_keyring: FakeKeyring,
) -> None:
    """add-voice-sub 2.6: endpoint voice, cả khi thành công lẫn khi Google trả lỗi có chứa key."""
    from tests.test_voice import FakeGoogle, google_error, ok, write_cues

    key = f"test-google-{SECRET}"
    settings = settings_factory(extension_id=EXT)
    write_cues(settings, {1: ["Chào."], 2: ["Tạm biệt."]})
    store = OsKeyStore(fake_keyring)
    store.set("google", SecretStr(key), "t")
    http = FakeGoogle(ok(), google_error(400, "API_KEY_INVALID", f"API key not valid: {key}"),
                      google_error(400, message=f"Bad request, key={key}"))
    caplog.set_level(logging.DEBUG)
    with TestClient(create_app(settings, key_store=store, http=http), base_url="http://127.0.0.1:8765") as client:
        responses = [client.post(f"/subs/{VID}/voice", json={"sid": sid}, headers=ORIGIN) for sid in (1, 2, 2, 99)]
    assert [r.status_code for r in responses] == [200, 502, 502, 404]
    assert all(c["headers"]["X-Goog-Api-Key"] == key for c in http.calls)  # key thật sự được dùng
    assert [r.text for r in responses if SECRET in r.text] == []
    assert SECRET not in caplog.text
    assert files_containing(settings.cache_dir, SECRET) == []


def test_no_google_key_in_voice_track_job(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    tmp_path: Path, fake_keyring: FakeKeyring,
) -> None:
    """add-voice-audio-file 2.2: job tạo file giọng, cả khi Google trả lỗi có chứa key và khi tạo xong."""
    import sys

    from tests.test_jobs import wait_job
    from tests.test_voice import FakeGoogle, google_error, write_cues
    from tests.test_voice_track import FAKE_FFMPEG
    from vietsub import voice_jobs, voice_track

    script = tmp_path / "fake_ffmpeg.py"
    script.write_text(FAKE_FFMPEG.format(mode="ok"), encoding="utf-8")
    monkeypatch.setattr(voice_track, "_FFMPEG", (sys.executable, str(script)))
    monkeypatch.setattr(voice_jobs, "RETRY_DELAYS", ())
    key = f"test-google-{SECRET}"
    settings = settings_factory(extension_id=EXT)
    write_cues(settings, {1: ["Chào."]})
    store = OsKeyStore(fake_keyring)
    store.set("google", SecretStr(key), "t")
    http = FakeGoogle(google_error(400, "API_KEY_INVALID", f"API key not valid: {key}"),
                      google_error(400, message=f"Bad request, key={key}"))
    caplog.set_level(logging.DEBUG)
    url = f"/subs/{VID}/voice-track"
    responses: list[str] = []
    with TestClient(create_app(settings, key_store=store, http=http), base_url=SERVER_URL) as client:
        for want, code in (("error", "invalid_key"), ("error", "bad_response"), ("done", None)):
            responses.append(client.get(url, headers=ORIGIN).text)
            created = client.post(url, json={"confirmed_chars": 5}, headers=ORIGIN)
            assert created.status_code == 200, created.text
            job_id = created.json()["job_id"]
            wait_job(client.app.state.jobs, job_id, want)
            job = client.get(f"/jobs/{job_id}")
            assert job.json()["code"] == code
            responses += [created.text, job.text, client.get(url, headers=ORIGIN).text]
        responses.append(client.get("/videos").text)
        track = client.get(f"/videos/{VID}/files/vi.ogg")
    assert track.status_code == 200 and SECRET.encode() not in track.content
    assert all(c["headers"]["X-Goog-Api-Key"] == key for c in http.calls)  # key thật sự được dùng
    assert [r for r in responses if SECRET in r] == []
    assert SECRET not in caplog.text
    assert files_containing(settings.cache_dir, SECRET) == []
