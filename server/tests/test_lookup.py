"""Tra từ qua server (task 4.4, spec word-lookup, design D110, D126). Mô hình là `FakeLLM`."""

from __future__ import annotations

import logging
from typing import Any

import httpx2 as httpx
import openai
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.conftest import SERVER_URL, SettingsFactory
from tests.fakes import FakeLLM, LLMCall
from vietsub.api import create_app
from vietsub.jobs import JobManager
from vietsub.key_store import MemoryKeyStore
from vietsub.llm import LLMError
from vietsub.lookup import LookupOut

EXT = "abcdefghijklmnopabcdefghijklmnop"
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}
KEY = "sk-test-SECRET123"
SENTENCE = "We minimize the loss with gradient descent."
LOSS = {"lemma": "Loss", "reading": "lɒs", "part_of_speech": "n", "meaning": "Hàm mất mát"}


def _openai_status(cls: type, status: int, error: dict[str, Any]) -> Any:
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")
    response = httpx.Response(status, request=request, json={"error": error})
    return cls(error.get("message", "err"), response=response, body=error)


@pytest.fixture
def setup(settings_factory: SettingsFactory):
    clients: list[TestClient] = []

    def make(responder: Any = None, *, keychain: str | None = KEY, **overrides: Any):
        store = MemoryKeyStore()
        if keychain:
            store.set("openai", SecretStr(keychain), "t")
        overrides.setdefault("openai_api_key", None)
        s = settings_factory(extension_id=EXT, **overrides)
        fake = FakeLLM(responder or (lambda call: LOSS))
        keys_seen: list[str] = []

        def factory(key: str) -> FakeLLM:
            keys_seen.append(key)
            return fake

        app = create_app(s, JobManager(s, runner=lambda *a: 0.0), key_store=store, llm_factory=factory)
        client = TestClient(app, base_url=SERVER_URL)
        client.__enter__()
        clients.append(client)
        return client, fake, keys_seen

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def body(**extra: Any) -> dict[str, Any]:
    return {"text": "loss", "sentence": SENTENCE, "src": "en", "tgt": "vi", **extra}


def test_lookup_sends_sentence_and_target(setup: Any) -> None:
    """Scenario "Tra "loss" trong câu máy học" phía server."""
    client, fake, keys_seen = setup()
    resp = client.post("/lookup", json=body(), headers=ORIGIN)
    assert resp.status_code == 200
    data = resp.json()
    assert data == {"text": "loss", **LOSS, "src": "en", "tgt": "vi", "model": "gpt-5.4-mini"}
    call: LLMCall = fake.calls[0]
    assert SENTENCE in call.text and "tiếng Việt" in call.text
    assert call.schema is LookupOut and call.model == "gpt-5.4-mini"
    assert keys_seen == [KEY]


def test_prompt_has_style_rules_and_examples(setup: Any) -> None:
    client, fake, _ = setup()
    client.post("/lookup", json=body(), headers=ORIGIN)
    prompt = fake.calls[0].messages[0]["content"]
    assert "tối đa 12 từ" in prompt and "IPA giọng Anh" in prompt
    examples = [line for line in prompt.splitlines() if line.startswith("| ") and "Câu" not in line]
    assert 8 <= len(examples) <= 10
    assert "Habit | ˈhæb.ɪt | n | Thói quen" in prompt
    assert "{target_name}" not in prompt and "{reading_system}" not in prompt


def test_lookup_model_from_request(setup: Any) -> None:
    """Scenario "Đổi model tra từ"."""
    client, fake, _ = setup()
    assert client.post("/lookup", json=body(model="gpt-5.4"), headers=ORIGIN).json()["model"] == "gpt-5.4"
    assert fake.calls[0].model == "gpt-5.4"


def test_lowest_reasoning_effort_with_fallback(setup: Any) -> None:
    def responder(call: LLMCall) -> Any:
        if call.reasoning_effort == "none":
            raise _openai_status(openai.BadRequestError, 400,
                                 {"message": "Unsupported value: 'reasoning.effort' does not support 'none'"})
        return LOSS

    client, fake, _ = setup(responder)
    assert client.post("/lookup", json=body(), headers=ORIGIN).status_code == 200
    assert [c.reasoning_effort for c in fake.calls] == ["none", "low"]


def test_env_key_used_when_keychain_empty(setup: Any) -> None:
    client, _, keys_seen = setup(keychain=None, openai_api_key=SecretStr("sk-env-only-key"))
    assert client.post("/lookup", json=body(), headers=ORIGIN).status_code == 200
    assert keys_seen == ["sk-env-only-key"]


def test_no_key(setup: Any) -> None:
    client, fake, _ = setup(keychain=None)
    resp = client.post("/lookup", json=body(), headers=ORIGIN)
    assert resp.status_code == 400 and resp.json()["error"] == "no_key"
    assert "Dịch vụ AI" in resp.json()["message"] and fake.calls == []


@pytest.mark.parametrize(("exc", "code"), [
    (lambda: _openai_status(openai.AuthenticationError, 401,
                            {"message": f"Incorrect API key provided: {KEY}", "code": "invalid_api_key"}),
     "invalid_key"),
    (lambda: _openai_status(openai.RateLimitError, 429,
                            {"message": "quota", "code": "insufficient_quota", "type": "insufficient_quota"}),
     "quota"),
    (lambda: _openai_status(openai.RateLimitError, 429,
                            {"message": "Rate limit reached", "code": "rate_limit_exceeded", "type": "requests"}),
     "rate_limit"),
    (lambda: openai.APITimeoutError(request=httpx.Request("POST", "https://api.openai.com/v1/responses")),
     "timeout"),
    (lambda: LLMError("Mô hình không trả về kết quả đúng schema."), "bad_response"),
])
def test_error_codes_do_not_leak_key(setup: Any, caplog: pytest.LogCaptureFixture, exc: Any, code: str) -> None:
    def responder(call: LLMCall) -> Any:
        raise exc()

    client, _, _ = setup(responder)
    with caplog.at_level(logging.DEBUG):
        resp = client.post("/lookup", json=body(), headers=ORIGIN)
    assert resp.json()["error"] == code and resp.status_code >= 400
    assert "SECRET123" not in resp.text and "SECRET123" not in caplog.text


def test_wrong_schema_is_bad_response(setup: Any) -> None:
    client, _, _ = setup(lambda call: {"lemma": "Loss"})
    assert client.post("/lookup", json=body(), headers=ORIGIN).json()["error"] == "bad_response"


def test_empty_meaning_is_bad_response(setup: Any) -> None:
    client, _, _ = setup(lambda call: {**LOSS, "meaning": "  "})
    assert client.post("/lookup", json=body(), headers=ORIGIN).json()["error"] == "bad_response"


def test_html_meaning_returned_as_plain_text(setup: Any) -> None:
    """Phía server trả nguyên chuỗi; extension chỉ gán qua `textContent` (scenario "Phản hồi chứa thẻ HTML")."""
    client, _, _ = setup(lambda call: {**LOSS, "meaning": "<img src=x onerror=alert(1)>"})
    assert client.post("/lookup", json=body(), headers=ORIGIN).json()["meaning"] == "<img src=x onerror=alert(1)>"


def test_reading_slashes_stripped(setup: Any) -> None:
    client, _, _ = setup(lambda call: {**LOSS, "reading": "/lɒs/"})
    assert client.post("/lookup", json=body(), headers=ORIGIN).json()["reading"] == "lɒs"


@pytest.mark.parametrize("bad", [
    {"text": ""}, {"sentence": ""}, {"tgt": "fr"}, {"src": "ja"}, {"key": KEY},
    {"text": "x" * 101}, {"model": "gpt 5; rm -rf"},
])
def test_invalid_request_422_without_echoing_key(setup: Any, bad: dict[str, Any]) -> None:
    """Request tra từ không có trường key (scenario "Request tra từ không có key")."""
    client, fake, _ = setup()
    resp = client.post("/lookup", json=body(**bad), headers=ORIGIN)
    assert resp.status_code == 422 and fake.calls == []
    assert "SECRET123" not in resp.text


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://example.com"}])
def test_lookup_requires_extension_origin(setup: Any, headers: dict[str, str]) -> None:
    client, fake, _ = setup()
    assert client.post("/lookup", json=body(), headers=headers).status_code == 403
    assert fake.calls == []
