"""Hợp đồng extension ↔ server cho endpoint chỉ dành cho extension (D125).

Test đơn vị của server tự đặt header `Origin`, nên không phát hiện được lỗi gặp trên máy thật: Chrome **không gửi
`Origin`** cho GET/PUT/DELETE từ service worker có `host_permissions`, chỉ POST có. Test này:

1. chạy `extension/api.js` thật bằng Node, ghi lại request (method, path, headers, body) mà nó tạo cho mọi thao tác
   key, chọn dịch vụ chép lời, tra từ, tạo giọng đọc và tạo file giọng;
2. thêm header theo đúng cách Chrome làm (`CHROME_ADDS_ORIGIN_FOR`);
3. gửi lại vào server và đòi không có request nào bị 403.

Đổi cách extension xưng danh hoặc cách server kiểm tra mà quên phía kia → test này đỏ.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.conftest import SERVER_URL, SettingsFactory
from tests.fakes import FakeLLM
from tests.test_voice import KEY, VID, FakeGoogle, write_cues
from vietsub.api import create_app
from vietsub.config import SERVER_DIR
from vietsub.jobs import JobManager
from vietsub.key_store import MemoryKeyStore

EXT = "abcdefghijklmnopabcdefghijklmnop"
EXTENSION_DIR = SERVER_DIR.parent / "extension"

# Hành vi Chrome đo trên máy thật (2026-11-26, popup tab "Dịch vụ AI" bị 403 ở GET /keys): request từ service worker
# có host_permissions chỉ mang `Origin: chrome-extension://<id>` khi method là POST.
CHROME_ADDS_ORIGIN_FOR = frozenset({"POST"})

DUMP_REQUESTS_JS = r"""
const { createClient } = require("./api.js");
const calls = [];
const fetch = async (url, init = {}) => {
  const u = new URL(url);
  calls.push({ method: init.method || "GET", path: u.pathname + u.search, headers: init.headers || {},
               body: init.body === undefined ? null : JSON.parse(init.body) });
  return { ok: true, status: 200, json: async () => ({}) };
};
const c = createClient({ fetch, getServerUrl: async () => "http://127.0.0.1:8765", extensionId: process.argv[1] });
const payload = { wrapped_key: "AAAA", iv: "AAAA", ciphertext: "AAAA" };
(async () => {
  await c.getKeys();
  await c.getPublicKey();
  await c.putKey("revai", payload);
  await c.verifyKey("revai");
  await c.deleteKey("revai");
  await c.setTranscriber("revai");
  await c.lookup({ text: "loss", sentence: "We minimize the loss.", src: "en", tgt: "vi" });
  await c.getVoice("abcdefghijk", 12);
  await c.getVoiceTrack("abcdefghijk");
  await c.createVoiceTrack("abcdefghijk", 9);
  process.stdout.write(JSON.stringify(calls));
})().catch((err) => { console.error(err); process.exit(1); });
"""


def extension_requests() -> list[dict[str, Any]]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("không có node")
    out = subprocess.run([node, "-e", DUMP_REQUESTS_JS, EXT], cwd=EXTENSION_DIR, capture_output=True,
                         text=True, encoding="utf-8", timeout=30, check=True)
    calls: list[dict[str, Any]] = json.loads(out.stdout)
    return calls


def as_chrome_sends(call: dict[str, Any]) -> dict[str, str]:
    headers = dict(call["headers"])
    if call["method"] in CHROME_ADDS_ORIGIN_FOR:
        headers["Origin"] = f"chrome-extension://{EXT}"
    return headers


@pytest.fixture
def client(settings_factory: SettingsFactory):
    s = settings_factory(extension_id=EXT)
    llm = FakeLLM(lambda call: {"lemma": "loss", "reading": "lɒs", "part_of_speech": "n", "meaning": "mất mát"})
    app = create_app(s, JobManager(s, runner=lambda *a: 0.0), key_store=MemoryKeyStore(),
                     llm_factory=lambda key: llm)
    with TestClient(app, base_url=SERVER_URL) as c:
        yield c


def send(client: TestClient, call: dict[str, Any], headers: dict[str, str]) -> int:
    kwargs: dict[str, Any] = {"headers": headers}
    if call["body"] is not None:
        kwargs["json"] = call["body"]
    return client.request(call["method"], call["path"], **kwargs).status_code


def test_dump_covers_every_extension_only_method() -> None:
    methods = {c["method"] for c in extension_requests()}
    assert methods == {"GET", "PUT", "POST", "DELETE"}


def test_every_extension_request_passes_origin_check(client: TestClient) -> None:
    """Request đúng như Chrome gửi (GET/PUT/DELETE không có Origin) không được bị 403."""
    rejected = [f"{c['method']} {c['path']}" for c in extension_requests()
                if send(client, c, as_chrome_sends(c)) == 403]
    assert rejected == []


def test_without_extension_header_get_is_rejected(client: TestClient) -> None:
    """Chứng minh test trên bắt được lỗi cũ: bỏ header tự xưng thì GET/PUT/DELETE (không có Origin) bị 403."""
    rejected = set()
    for c in extension_requests():
        headers = {k: v for k, v in as_chrome_sends(c).items() if k.lower() != "x-vietsub-extension"}
        if send(client, c, headers) == 403:
            rejected.add(c["method"])
    assert rejected == {"GET", "PUT", "DELETE"}


def test_set_transcriber_request_is_accepted_by_server(client: TestClient) -> None:
    """Request `setTranscriber` thật của api.js (PUT, Chrome không gửi `Origin`) lưu được lựa chọn; trang web khác và request
    thiếu header tự xưng bị 403, lựa chọn đã lưu không đổi (add-transcriber-picker D213, D215)."""
    [call] = [c for c in extension_requests() if c["path"] == "/transcriber"]
    assert call["method"] == "PUT" and call["body"] == {"provider": "revai"}
    headers = as_chrome_sends(call)
    assert "Origin" not in headers

    def selected() -> str | None:
        name: str | None = client.get("/keys", headers=headers).json()["transcriber"]["selected"]
        return name

    assert selected() is None
    assert send(client, call, {**headers, "Origin": "https://example.com"}) == 403
    assert send(client, call, {k: v for k, v in headers.items() if k != "X-Vietsub-Extension"}) == 403
    assert selected() is None
    assert send(client, call, headers) == 200
    assert selected() == "revai"
    assert send(client, {**call, "body": {"provider": None}}, headers) == 200
    assert selected() is None


def test_get_voice_request_is_accepted_by_server(settings_factory: SettingsFactory) -> None:
    """Request `getVoice` thật của api.js (POST, Chrome thêm `Origin`) tạo được giọng: đúng đường dẫn và body (D154)."""
    [call] = [c for c in extension_requests() if c["path"].endswith("/voice")]
    assert call["method"] == "POST" and call["body"] == {"sid": 12}
    s = settings_factory(extension_id=EXT)
    write_cues(s, {12: ["Được rồi."]})
    store = MemoryKeyStore()
    store.set("google", SecretStr(KEY), "t")
    google = FakeGoogle()
    with TestClient(create_app(s, JobManager(s, runner=lambda *a: 0.0), key_store=store, http=google), base_url="http://127.0.0.1:8765") as c:
        assert send(c, call, as_chrome_sends(call)) == 200
        assert send(c, call, {**as_chrome_sends(call), "Origin": "https://example.com"}) == 403
    assert len(google.calls) == 1


def test_voice_track_requests_are_accepted_by_server(settings_factory: SettingsFactory) -> None:
    """Hai request thật của api.js cho file giọng: `GET` không có `Origin`, `POST` có `Origin` của extension
    (add-voice-audio-file D192). Trang web khác bị 403 và không có job nào."""
    quote, create = [c for c in extension_requests() if c["path"] == f"/subs/{VID}/voice-track"]
    assert (quote["method"], quote["body"]) == ("GET", None)
    assert (create["method"], create["body"]) == ("POST", {"confirmed_chars": 9})
    get_headers, post_headers = as_chrome_sends(quote), as_chrome_sends(create)
    assert "Origin" not in get_headers
    assert post_headers["Origin"] == f"chrome-extension://{EXT}"

    s = settings_factory(extension_id=EXT)
    write_cues(s, {12: ["Được rồi."]})
    manager = JobManager(s, runner=lambda *a: 0.0, voice_runner=lambda *a: 0.0)
    google = FakeGoogle()
    with TestClient(create_app(s, manager, key_store=MemoryKeyStore(), http=google), base_url=SERVER_URL) as c:
        for call, headers in ((quote, get_headers), (create, post_headers)):
            assert send(c, call, {**headers, "Origin": "https://example.com"}) == 403
        assert manager.jobs == {}
        view = c.get(quote["path"], headers=get_headers)
        assert view.status_code == 200
        assert (view.json()["state"], view.json()["missing_chars"], view.json()["job"]) == ("none", 9, None)
        created = c.post(create["path"], headers=post_headers, json=create["body"])
        assert created.status_code == 200
        assert list(manager.jobs) == [created.json()["job_id"]]
    assert google.calls == []
