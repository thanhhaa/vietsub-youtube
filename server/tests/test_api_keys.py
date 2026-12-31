"""Endpoint key dịch vụ AI (task 4.3, spec ai-providers, design D108, D109, D124, D125)."""

from __future__ import annotations

import base64
import json
import sys
import time
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.conftest import SERVER_URL, FakeKeyring, SettingsFactory
from tests.test_transport_crypto import encrypt_like_webcrypto
from vietsub import providers
from vietsub.api import create_app
from vietsub.asr_base import HttpResponse, TransientError
from vietsub.jobs import JobManager
from vietsub.key_store import KeyStore, MemoryKeyStore, OsKeyStore

EXT = "abcdefghijklmnopabcdefghijklmnop"
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}
KEY = "sk-proj-AbCdEf123456"


class FakeHttp:
    """Thay `urllib`: trả status cố định, ghi lại request (không gọi mạng)."""

    def __init__(self, status: int = 200, body: dict[str, Any] | None = None, error: bool = False) -> None:
        self.status, self.body, self.error = status, body or {}, error
        self.calls: list[tuple[str, str, dict[str, str]]] = []

    def __call__(self, method: str, url: str, *, headers: dict[str, str], timeout: float,
                 **_: Any) -> HttpResponse:
        self.calls.append((method, url, dict(headers)))
        if self.error:
            raise TransientError("lỗi mạng")
        return HttpResponse(self.status, {}, json.dumps(self.body).encode())


@pytest.fixture
def store() -> MemoryKeyStore:
    return MemoryKeyStore()


@pytest.fixture
def client_for(settings_factory: SettingsFactory, store: MemoryKeyStore):
    clients: list[TestClient] = []

    def make(http: FakeHttp | None = None, key_store: KeyStore | None = None, **overrides: Any) -> TestClient:
        s = settings_factory(**{"extension_id": EXT, **overrides})
        app = create_app(s, JobManager(s, runner=lambda *a: 0.0), key_store=key_store or store,
                         http=http or FakeHttp())
        c = TestClient(app, base_url=SERVER_URL)
        c.__enter__()
        clients.append(c)
        return c

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def encrypted(client: TestClient, provider: str, key: str = KEY, ts: int | None = None) -> dict[str, str]:
    public = client.get("/keys/public-key", headers=ORIGIN).json()["public_key"]
    plain = {"provider": provider, "key": key, "ts": int(time.time() * 1000) if ts is None else ts}
    return encrypt_like_webcrypto(public, plain).model_dump()


def test_list_keys_masks_and_sources(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Popup lấy danh sách key"."""
    store.set("openai", SecretStr(KEY), "2026-11-26T10:00:00Z")
    client = client_for(openai_api_key=SecretStr("sk-env-should-not-win"),
                        deepgram_api_key=SecretStr("dg-env-0123456789abcdef"))
    resp = client.get("/keys", headers=ORIGIN)
    assert resp.status_code == 200
    rows = {r["provider"]: r for r in resp.json()["keys"]}
    assert list(rows) == ["openai", "deepgram", "revai", "assemblyai", "google"]
    assert rows["openai"] == {"provider": "openai", "present": True, "source": "keychain",
                              "mask": "sk-pro****", "updated_at": "2026-11-26T10:00:00Z"}
    assert rows["deepgram"]["source"] == "env" and rows["deepgram"]["mask"] == "dg-env****"
    assert rows["revai"]["present"] is False and rows["assemblyai"]["source"] is None
    assert KEY not in resp.text and "0123456789abcdef" not in resp.text and "should-not-win" not in resp.text
    assert resp.json()["key_store"] == {"label": "Kho trong bộ nhớ", "available": True}
    assert resp.json()["default_lookup_model"] == "gpt-5.4-mini"


def test_keys_reports_dedicated_python(client_for: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from vietsub import key_store

    def platform(name: str) -> None:
        monkeypatch.setattr(key_store, "sys", SimpleNamespace(platform=name, executable=sys.executable))

    platform("darwin")
    monkeypatch.setattr(key_store, "is_dedicated_python", lambda *a, **k: False)
    assert client_for().get("/keys", headers=ORIGIN).json()["dedicated_python"] is False
    monkeypatch.setattr(key_store, "is_dedicated_python", lambda *a, **k: True)
    assert client_for().get("/keys", headers=ORIGIN).json()["dedicated_python"] is True
    for name in ("win32", "linux"):  # ngoài macOS Python riêng không thêm bảo vệ (D141)
        platform(name)
        assert client_for().get("/keys", headers=ORIGIN).json()["dedicated_python"] is None


# --- kho key không dùng được / báo lỗi (D139, D141) ------------------------------------


class LockedKeyring(FakeKeyring):
    """Đọc được nhưng từ chối ghi/xoá, bằng lỗi lạ có chứa key (như `pywintypes.error`)."""

    def set_password(self, service: str, username: str, password: str) -> None:
        raise OSError(f"sk-proj-SECRET {password}")

    def delete_password(self, service: str, username: str) -> None:
        raise OSError("sk-proj-SECRET")


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_key_store_error_is_503(client_for: Any, method: str, caplog: pytest.LogCaptureFixture) -> None:
    """Scenario "Hệ điều hành báo lỗi khi ghi" và "Kho key bị khoá": 503 có mã, key còn nguyên, không lộ lỗi gốc."""
    fake = LockedKeyring()
    fake.data[("vietsub", "openai")] = "sk-old-key-0000"
    client = client_for(key_store=OsKeyStore(fake))
    body = encrypted(client, "openai", key="sk-proj-SECRET-1") if method == "PUT" else None
    resp = client.request(method, "/keys/openai", json=body, headers=ORIGIN)
    assert resp.status_code == 503 and set(resp.json()) == {"error", "message"}
    assert resp.json()["error"] == "key_store_error" and "macOS Keychain" in resp.json()["message"]
    assert "SECRET" not in resp.text and "SECRET" not in caplog.text
    assert fake.data[("vietsub", "openai")] == "sk-old-key-0000"


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_key_store_unavailable_is_503(client_for: Any, method: str, tmp_path: Any) -> None:
    client = client_for(key_store=OsKeyStore(None))
    body = encrypted(client, "openai") if method == "PUT" else None  # lấy public key vẫn được
    resp = client.request(method, "/keys/openai", json=body, headers=ORIGIN)
    assert resp.status_code == 503 and resp.json()["error"] == "key_store_unavailable"
    assert "server/.env" in resp.json()["message"] and KEY not in resp.text
    assert [p for p in tmp_path.rglob("*") if p.is_file() and KEY.encode() in p.read_bytes()] == []


def test_unavailable_store_still_uses_env(client_for: Any) -> None:
    """Scenario "Linux không có Secret Service" và "Máy không có kho key" phía server."""
    http = FakeHttp(200)
    client = client_for(http, key_store=OsKeyStore(None), openai_api_key=SecretStr("sk-env-0123456789"))
    data = client.get("/keys", headers=ORIGIN).json()
    assert data["key_store"] == {"label": None, "available": False}
    assert data["keys"][0]["source"] == "env"
    assert client.post("/keys/openai/verify", headers=ORIGIN).json()["valid"] is True
    assert http.calls[0][2] == {"Authorization": "Bearer sk-env-0123456789"}


def test_public_key_writes_nothing_to_store(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Lấy public key không ghi vào kho key" (D138)."""
    fake = FakeKeyring()
    for s in (store, OsKeyStore(fake)):
        client = client_for(key_store=s)
        first = client.get("/keys/public-key", headers=ORIGIN).json()["public_key"]
        assert client.get("/keys/public-key", headers=ORIGIN).json()["public_key"] == first
    assert fake.data == {} and store.blobs == {}
    assert [store.get(p) for p in ("openai", "deepgram", "revai", "assemblyai", "google")] == [None] * 5


def test_restart_rejects_old_payload_and_accepts_new(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Server khởi động lại"."""
    old = encrypted(client_for(), "openai")
    restarted = client_for()
    assert restarted.put("/keys/openai", json=old, headers=ORIGIN).status_code == 400
    assert store.get("openai") is None
    assert restarted.put("/keys/openai", json=encrypted(restarted, "openai"), headers=ORIGIN).status_code == 200
    assert store.get("openai") is not None


def test_put_key_encrypted_roundtrip(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Lưu key OpenAI" phía server: body không có key gốc, Keychain có key."""
    client = client_for()
    body = encrypted(client, "openai")
    assert KEY not in json.dumps(body)
    resp = client.put("/keys/openai", json=body, headers=ORIGIN)
    assert resp.status_code == 200
    assert resp.json()["mask"] == "sk-pro****" and resp.json()["source"] == "keychain"
    stored = store.get("openai")
    assert stored is not None and stored.get_secret_value() == KEY
    assert store.updated_at("openai")
    assert KEY not in resp.text


def test_broken_payload_rejected(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Payload hỏng": lỗi, Keychain không đổi, lỗi không chứa payload."""
    store.set("openai", SecretStr("sk-old-key-0000"), "t")
    client = client_for()
    body = encrypted(client, "openai")
    raw = bytearray(base64.b64decode(body["ciphertext"]))
    raw[0] ^= 0xFF
    body["ciphertext"] = base64.b64encode(bytes(raw)).decode()
    resp = client.put("/keys/openai", json=body, headers=ORIGIN)
    assert resp.status_code == 400
    assert body["ciphertext"] not in resp.text and body["wrapped_key"] not in resp.text
    assert store.get("openai").get_secret_value() == "sk-old-key-0000"  # type: ignore[union-attr]


def test_put_key_for_other_provider_rejected(client_for: Any, store: MemoryKeyStore) -> None:
    client = client_for()
    resp = client.put("/keys/openai", json=encrypted(client, "deepgram"), headers=ORIGIN)
    assert resp.status_code == 400 and store.get("openai") is None


def test_unknown_provider_404(client_for: Any) -> None:
    client = client_for()
    assert client.delete("/keys/gemini", headers=ORIGIN).status_code == 404
    assert client.post("/keys/gemini/verify", headers=ORIGIN).status_code == 404


def test_delete_key_falls_back_to_env(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Xoá key": về "chưa có" hoặc "từ server/.env"."""
    store.set("deepgram", SecretStr("dg-chain-111111"), "t")
    store.set("revai", SecretStr("rv-chain-222222"), "t")
    client = client_for(deepgram_api_key=SecretStr("dg-env-333333"))
    after = client.delete("/keys/deepgram", headers=ORIGIN).json()
    assert after["source"] == "env" and store.get("deepgram") is None
    after = client.delete("/keys/revai", headers=ORIGIN).json()
    assert after["present"] is False and after["source"] is None


@pytest.mark.parametrize("headers", [{"Origin": "https://example.com"}, {},
                                     {"Origin": "chrome-extension://otherextensionidxxxxxxxxxxxxxxxx"}])
def test_other_origin_forbidden(client_for: Any, store: MemoryKeyStore, headers: dict[str, str]) -> None:
    """Scenario "Trang web khác gọi endpoint key" và thiếu `Origin` → 403, Keychain không đổi."""
    store.set("openai", SecretStr(KEY), "t")
    client = client_for()
    assert client.delete("/keys/openai", headers=headers).status_code == 403
    assert client.get("/keys", headers=headers).status_code == 403
    assert client.get("/keys/public-key", headers=headers).status_code == 403
    assert client.post("/keys/openai/verify", headers=headers).status_code == 403
    assert store.get("openai") is not None


def test_origin_errors_have_codes(client_for: Any) -> None:
    """403 phân biệt server chưa đặt ID và origin sai, để popup chỉ đúng cách sửa."""
    wrong = client_for().get("/keys", headers={"Origin": "chrome-extension://otherextensionidxxxxxxxxxxxxxxxx"})
    assert wrong.status_code == 403 and wrong.json()["error"] == "forbidden_origin"
    missing = client_for(extension_id="").get("/keys", headers=ORIGIN)
    assert missing.status_code == 403 and missing.json()["error"] == "extension_id_missing"
    assert "VIETSUB_EXTENSION_ID" in missing.json()["message"]


EXT_HEADER = {"X-Vietsub-Extension": EXT}


def test_no_origin_with_extension_header_allowed(client_for: Any, store: MemoryKeyStore) -> None:
    """Chrome không gửi `Origin` cho GET/PUT/DELETE từ service worker có host_permissions (D125)."""
    client = client_for()
    assert client.get("/keys", headers=EXT_HEADER).status_code == 200
    public = client.get("/keys/public-key", headers=EXT_HEADER).json()["public_key"]
    body = encrypt_like_webcrypto(public, {"provider": "revai", "key": "rv-test-123456",
                                           "ts": int(time.time() * 1000)}).model_dump()
    assert client.put("/keys/revai", json=body, headers=EXT_HEADER).status_code == 200
    assert store.get("revai") is not None
    assert client.delete("/keys/revai", headers=EXT_HEADER).status_code == 200
    assert store.get("revai") is None


@pytest.mark.parametrize("headers", [
    {"X-Vietsub-Extension": "otherextensionidxxxxxxxxxxxxxxxx"},           # ID khác
    {"X-Vietsub-Extension": ""},                                          # rỗng
    {**EXT_HEADER, "Sec-Fetch-Site": "same-origin"},                       # trang /dashboard
    {**EXT_HEADER, "Origin": "https://example.com"},                       # web khác (preflight đã lọt)
    {**EXT_HEADER, "Origin": "http://127.0.0.1:8765"},                     # /dashboard gửi POST
])
def test_extension_header_cannot_bypass(client_for: Any, store: MemoryKeyStore, headers: dict[str, str]) -> None:
    store.set("openai", SecretStr(KEY), "t")
    client = client_for()
    assert client.delete("/keys/openai", headers=headers).status_code == 403
    assert client.get("/keys", headers=headers).status_code == 403
    assert store.get("openai") is not None


def test_origin_rejection_logged_without_secrets(client_for: Any, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("WARNING"):
        client_for().get("/keys", headers={"X-Vietsub-Extension": "wrong-but-secretish-value"})
    assert "Từ chối GET /keys" in caplog.text and "wrong-but-secretish-value" not in caplog.text


def test_cors_allows_extension_header(client_for: Any) -> None:
    pre = client_for().options("/keys", headers={
        **ORIGIN, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-vietsub-extension"})
    assert pre.status_code == 200
    assert "x-vietsub-extension" in pre.headers.get("access-control-allow-headers", "").lower()


def test_dashboard_origin_forbidden(client_for: Any) -> None:
    client = client_for()
    assert client.get("/keys", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 403


def test_no_extension_id_forbids_everything(settings_factory: SettingsFactory, store: MemoryKeyStore) -> None:
    s = settings_factory(extension_id="")
    with TestClient(create_app(s, JobManager(s, runner=lambda *a: 0.0), key_store=store), base_url=SERVER_URL) as client:
        assert client.get("/keys", headers=ORIGIN).status_code == 403


def test_verify_valid_key(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Key hợp lệ" (AssemblyAI, HTTP 200)."""
    store.set("assemblyai", SecretStr("aai-key-123456"), "t")
    http = FakeHttp(200)
    client = client_for(http)
    resp = client.post("/keys/assemblyai/verify", headers=ORIGIN).json()
    assert resp["valid"] is True and resp["reason"] == "ok"
    method, url, headers = http.calls[0]
    assert (method, url) == ("GET", "https://api.assemblyai.com/v2/transcript?limit=1")
    assert headers == {"Authorization": "aai-key-123456"}


def test_verify_wrong_key(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Key sai" (Rev.ai, HTTP 401)."""
    store.set("revai", SecretStr("rv-wrong-123456"), "t")
    http = FakeHttp(401)
    resp = client_for(http).post("/keys/revai/verify", headers=ORIGIN).json()
    assert resp["valid"] is False and resp["reason"] == "invalid_key" and "sai" in resp["message"]
    assert http.calls[0][1] == "https://api.rev.ai/speechtotext/v1/account"
    assert http.calls[0][2] == {"Authorization": "Bearer rv-wrong-123456"}


def test_verify_uses_env_key_when_no_keychain(client_for: Any) -> None:
    http = FakeHttp(200)
    client_for(http, deepgram_api_key=SecretStr("dg-env-123456")).post("/keys/deepgram/verify", headers=ORIGIN)
    assert http.calls[0][1:] == ("https://api.deepgram.com/v1/projects", {"Authorization": "Token dg-env-123456"})


def test_verify_openai_reasons(client_for: Any, store: MemoryKeyStore) -> None:
    store.set("openai", SecretStr(KEY), "t")
    no_credit = FakeHttp(429, {"error": {"code": "credit_balance_exhausted", "type": "insufficient_quota"}})
    assert client_for(no_credit).post("/keys/openai/verify", headers=ORIGIN).json()["reason"] == "no_credit"
    assert no_credit.calls[0][1:] == ("https://api.openai.com/v1/models", {"Authorization": f"Bearer {KEY}"})
    limited = FakeHttp(429, {"error": {"code": "rate_limit_exceeded", "type": "requests"}})
    assert client_for(limited).post("/keys/openai/verify", headers=ORIGIN).json()["reason"] == "rate_limit"
    down = FakeHttp(error=True)
    assert client_for(down).post("/keys/openai/verify", headers=ORIGIN).json()["reason"] == "network"


# --- Google Cloud (add-voice-sub 1.2, D160) --------------------------------------------

GOOGLE_KEY = "test-google-SECRET123"


def google_error(status: int, *reasons: str) -> FakeHttp:
    """Phản hồi lỗi dạng `google.rpc.Status`; `ErrorInfo` không nhất thiết đứng đầu `details`."""
    details: list[dict[str, Any]] = [{"@type": "type.googleapis.com/google.rpc.Help", "links": []}]
    details += [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": r, "domain": "googleapis.com"}
                for r in reasons]
    return FakeHttp(status, {"error": {"code": status, "message": f"lỗi có {GOOGLE_KEY}", "details": details}})


def test_verify_google_valid_key(client_for: Any, store: MemoryKeyStore) -> None:
    """Scenario "Key Google hợp lệ": chỉ một request đọc danh sách giọng, key nằm trong header."""
    client = client_for(http := FakeHttp(200, {"voices": []}))
    put = client.put("/keys/google", json=encrypted(client, "google", key=GOOGLE_KEY), headers=ORIGIN)
    assert put.status_code == 200 and put.json()["mask"] == "test-g****"
    resp = client.post("/keys/google/verify", headers=ORIGIN).json()
    assert resp["valid"] is True and resp["reason"] == "ok"
    assert http.calls == [("GET", "https://texttospeech.googleapis.com/v1/voices?languageCode=vi-VN",
                           {"X-Goog-Api-Key": GOOGLE_KEY})]


@pytest.mark.parametrize(("http", "reason", "text"), [
    (google_error(400, "API_KEY_INVALID"), "invalid_key", "Key sai"),
    (google_error(403, "SERVICE_DISABLED"), "api_disabled", "chưa bật Cloud Text-to-Speech API"),
    (google_error(403, "BILLING_DISABLED"), "no_credit", "chưa bật thanh toán"),
    (google_error(403, "SOMETHING_ELSE"), "invalid_key", "Key sai"),
    (google_error(403), "invalid_key", "Key sai"),
    (google_error(429, "RATE_LIMIT_EXCEEDED"), "rate_limit", "giới hạn tốc độ"),
    (google_error(400, "SOMETHING_ELSE"), "error", "HTTP 400"),
    (google_error(503), "error", "HTTP 503"),
    (FakeHttp(error=True), "network", "Lỗi mạng"),
])
def test_verify_google_reasons(client_for: Any, store: MemoryKeyStore, http: FakeHttp, reason: str,
                               text: str) -> None:
    """Scenario "Key Google sai", "API chưa bật" và các lý do còn lại; không trả nội dung lỗi của dịch vụ."""
    store.set("google", SecretStr(GOOGLE_KEY), "t")
    resp = client_for(http).post("/keys/google/verify", headers=ORIGIN)
    assert resp.json()["valid"] is False and resp.json()["reason"] == reason
    assert text in resp.json()["message"] and "SECRET123" not in resp.text


@pytest.mark.parametrize("body", [b"", b"<html>", b"[]", b'{"error": "x"}', b'{"error": {"details": null}}',
                                  b'{"error": {"details": ["x", {"reason": 1}]}}'])
def test_classify_google_unexpected_body(body: bytes) -> None:
    assert providers.classify("google", HttpResponse(403, {}, body)) == "invalid_key"
    assert providers.classify("google", HttpResponse(400, {}, body)) == "error"


def test_google_reasons_do_not_affect_other_providers() -> None:
    body = json.dumps({"error": {"details": [{"reason": "SERVICE_DISABLED"}]}}).encode()
    assert providers.classify("deepgram", HttpResponse(403, {}, body)) == "invalid_key"


@pytest.mark.parametrize("provider", providers.PROVIDER_IDS)
def test_verify_key_with_newline_is_invalid_and_never_leaks(provider: str, caplog: pytest.LogCaptureFixture) -> None:
    """Dùng `http_request` thật: `http.client` từ chối header trước khi mở kết nối, nên không có request nào ra mạng."""
    with caplog.at_level("DEBUG"):
        result = providers.verify(provider, SecretStr("test-fake\nSECRET123"))
    assert (result.valid, result.reason) == (False, "invalid_key")
    assert "SECRET123" not in result.model_dump_json() + caplog.text


def test_verify_without_key_does_not_call_network(client_for: Any) -> None:
    http = FakeHttp(200)
    resp = client_for(http, openai_api_key=None).post("/keys/openai/verify", headers=ORIGIN).json()
    assert resp["reason"] == "no_key" and http.calls == []


def test_cors_allows_put_for_extension(client_for: Any) -> None:
    pre = client_for().options("/keys/openai", headers={
        **ORIGIN, "Access-Control-Request-Method": "PUT", "Access-Control-Request-Headers": "content-type"})
    assert pre.headers.get("access-control-allow-origin") == ORIGIN["Origin"]
    assert "PUT" in pre.headers.get("access-control-allow-methods", "")


# --- dịch vụ chép lời ưu tiên (add-transcriber-picker 1.3, D213, D215) -------------------


def settings_file(client: TestClient) -> Any:
    from vietsub.user_settings import settings_path

    return settings_path(client.app.state.jobs.settings)  # type: ignore[attr-defined]


DEFAULT_TRANSCRIBER = {
    "selected": None,
    "order": ["deepgram", "revai", "assemblyai", "whisper"],
    "options": [{"name": "deepgram", "key_provider": "deepgram"}, {"name": "revai", "key_provider": "revai"},
                {"name": "assemblyai", "key_provider": "assemblyai"}, {"name": "whisper", "key_provider": "openai"}],
}


def test_keys_lists_transcriber_options(client_for: Any) -> None:
    """`whisper` dùng key của `openai`; `google` không chép lời nên không có trong danh sách."""
    client = client_for()
    assert client.get("/keys", headers=ORIGIN).json()["transcriber"] == DEFAULT_TRANSCRIBER
    assert not settings_file(client).exists()


def test_choose_and_clear_transcriber(client_for: Any) -> None:
    """Chọn được cả khi dịch vụ chưa có key; phản hồi của `PUT` giống phần `transcriber` của `GET /keys`."""
    client = client_for()
    resp = client.put("/transcriber", json={"provider": "revai"}, headers=ORIGIN)
    want = {**DEFAULT_TRANSCRIBER, "selected": "revai", "order": ["revai", "deepgram", "assemblyai", "whisper"]}
    assert resp.status_code == 200 and resp.json() == want
    assert json.loads(settings_file(client).read_text(encoding="utf-8")) == {"transcriber": "revai"}
    # Scenario "Khởi động lại server"
    assert client_for().get("/keys", headers=ORIGIN).json()["transcriber"] == want
    resp = client.put("/transcriber", json={"provider": None}, headers=ORIGIN)
    assert resp.status_code == 200 and resp.json() == DEFAULT_TRANSCRIBER
    assert client.get("/keys", headers=ORIGIN).json()["transcriber"] == DEFAULT_TRANSCRIBER


@pytest.mark.parametrize("body", [{"provider": "whisper"}, {"provider": "google"}, {"provider": "SECRET123"},
                                  {"provider": ""}, {"provider": 5}, {"provider": ["deepgram"]}, {}, [], None,
                                  {"provider": "deepgram", "x": 1}])
def test_bad_transcriber_is_422_and_keeps_choice(client_for: Any, body: Any) -> None:
    """Scenario "Dịch vụ không có trong cấu hình": tên lạ, tên ngoài `.env`, sai kiểu, trường lạ."""
    client = client_for(transcribe_providers=["assemblyai", "deepgram"])
    assert client.put("/transcriber", json={"provider": "deepgram"}, headers=ORIGIN).status_code == 200
    before = settings_file(client).read_bytes()
    resp = client.put("/transcriber", json=body, headers=ORIGIN)
    assert resp.status_code == 422 and "SECRET123" not in resp.text  # 422 không lặp lại giá trị đã gửi (D117)
    assert settings_file(client).read_bytes() == before


def test_transcriber_options_follow_env(client_for: Any, caplog: pytest.LogCaptureFixture) -> None:
    client = client_for(transcribe_providers=["whisper", "deepgram"])
    settings_file(client).write_text('{"transcriber": "revai"}', encoding="utf-8")
    data = client.get("/keys", headers=ORIGIN).json()["transcriber"]  # lựa chọn không còn được phép → bỏ qua
    assert data == {"selected": None, "order": ["whisper", "deepgram"],
                    "options": [{"name": "whisper", "key_provider": "openai"},
                                {"name": "deepgram", "key_provider": "deepgram"}]}
    assert str(settings_file(client)) in caplog.text


def test_broken_settings_file_does_not_break_keys_tab(client_for: Any) -> None:
    client = client_for()
    settings_file(client).write_bytes(b"\xff[1")
    assert client.get("/keys", headers=ORIGIN).json()["transcriber"] == DEFAULT_TRANSCRIBER
    assert client.put("/transcriber", json={"provider": "revai"}, headers=ORIGIN).json()["selected"] == "revai"


def test_settings_write_error_is_500_with_code(client_for: Any) -> None:
    client = client_for()
    settings_file(client).mkdir()  # đường dẫn là thư mục: không ghi đè được
    resp = client.put("/transcriber", json={"provider": "revai"}, headers=ORIGIN)
    assert resp.status_code == 500 and set(resp.json()) == {"error", "message"}
    assert resp.json()["error"] == "settings_write_failed" and str(settings_file(client)) in resp.json()["message"]
    assert resp.headers["access-control-allow-origin"] == ORIGIN["Origin"]  # popup đọc được lý do


@pytest.mark.parametrize("headers", [
    {}, {"Origin": "https://example.com"}, {"Origin": "http://127.0.0.1:8765"},
    {**EXT_HEADER, "Origin": "https://example.com"}, {**EXT_HEADER, "Sec-Fetch-Site": "same-origin"},
    {"X-Vietsub-Extension": "otherextensionidxxxxxxxxxxxxxxxx"},
])
def test_transcriber_only_from_extension(client_for: Any, headers: dict[str, str]) -> None:
    """Scenario "Trang web khác đổi dịch vụ chép lời" và thiếu cả hai header → 403, file không đổi."""
    client = client_for()
    assert client.put("/transcriber", json={"provider": "deepgram"}, headers=EXT_HEADER).status_code == 200
    before = settings_file(client).read_bytes()
    resp = client.put("/transcriber", json={"provider": "revai"}, headers=headers)
    assert resp.status_code == 403 and resp.json()["error"] == "forbidden_origin"
    assert settings_file(client).read_bytes() == before


def test_transcriber_needs_extension_id(client_for: Any) -> None:
    client = client_for(extension_id="")
    resp = client.put("/transcriber", json={"provider": "revai"}, headers=ORIGIN)
    assert resp.status_code == 403 and resp.json()["error"] == "extension_id_missing"
    assert not settings_file(client).exists()
