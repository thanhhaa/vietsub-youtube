"""add-transcribe-providers 2.1, 2.2: phân loại lỗi, `http_request`, `with_retries` (D97, D98, D104)."""

from __future__ import annotations

import io
import socket
import traceback
import urllib.error
import urllib.request
import urllib.response
from email.message import Message
from typing import Any

import pytest

from vietsub.asr_base import (
    HttpResponse,
    ProviderUnavailable,
    TranscriptionError,
    TransientError,
    http_request,
    retry_after_seconds,
    transient_for_status,
    with_retries,
)


class _Resp:
    def __init__(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.status = status
        self._body = body
        self.headers = Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def _http_error(code: int, body: bytes, headers: dict[str, str] | None = None) -> urllib.error.HTTPError:
    msg = Message()
    for k, v in (headers or {}).items():
        msg[k] = v
    return urllib.error.HTTPError("https://x.test/v1", code, "err", msg, io.BytesIO(body))


def _opener(result: Any) -> Any:
    calls: list[Any] = []

    def open_url(req: Any, timeout: float) -> Any:
        calls.append((req, timeout))
        if isinstance(result, BaseException):
            raise result
        return result

    open_url.calls = calls  # type: ignore[attr-defined]
    return open_url


def test_http_request_200_returns_body_and_sends_request() -> None:
    opener = _opener(_Resp(200, b'{"ok": true}', {"Content-Type": "application/json"}))
    resp = http_request("POST", "https://x.test/v1?a=1", headers={"Authorization": "Token k"},
                        body=b"audio", timeout=12, opener=opener)
    assert resp.status == 200 and resp.json() == {"ok": True}
    assert resp.header("content-type") == "application/json"
    req, timeout = opener.calls[0]
    assert (req.get_method(), req.full_url, req.data, timeout) == ("POST", "https://x.test/v1?a=1", b"audio", 12)
    assert req.get_header("Authorization") == "Token k"


@pytest.mark.parametrize("code", [400, 401, 402, 404, 429, 500, 503])
def test_http_request_error_status_is_returned_not_raised(code: int) -> None:
    resp = http_request("GET", "https://x.test/v1", timeout=1,
                        opener=_opener(_http_error(code, b'{"err_code": "X"}', {"Retry-After": "7"})))
    assert resp.status == code and resp.json() == {"err_code": "X"}
    assert resp.header("Retry-After") == "7"


@pytest.mark.parametrize("exc", [socket.timeout("timed out"), TimeoutError("timed out")])
def test_http_request_timeout_is_transient(exc: BaseException) -> None:
    with pytest.raises(TransientError, match="quá thời gian chờ 30 s") as info:
        http_request("GET", "https://x.test/v1?key=secret", timeout=30, opener=_opener(exc))
    assert "secret" not in str(info.value)  # không ghi query string (có thể chứa tham số) vào lỗi
    assert info.value.retry_after is None


def test_http_request_urlerror_is_transient() -> None:
    with pytest.raises(TransientError, match="lỗi mạng"):
        http_request("GET", "https://x.test/v1", timeout=1,
                     opener=_opener(urllib.error.URLError("Name or service not known")))


def test_http_request_connection_reset_is_transient() -> None:
    with pytest.raises(TransientError, match="lỗi mạng"):
        http_request("GET", "https://x.test/v1", timeout=1, opener=_opener(ConnectionResetError()))


def test_retry_after_seconds_and_http_date() -> None:
    assert retry_after_seconds(HttpResponse(429, {"retry-after": "12"}, b"")) == 12
    assert retry_after_seconds(HttpResponse(429, {}, b"")) is None
    date = HttpResponse(429, {"Retry-After": "Wed, 21 Oct 2015 07:28:30 GMT"}, b"")
    assert retry_after_seconds(date, now=lambda: 1445412480.0) == pytest.approx(30)


def test_transient_for_status() -> None:
    assert transient_for_status("deepgram", HttpResponse(401, {}, b"")) is None
    assert transient_for_status("deepgram", HttpResponse(400, {}, b"")) is None
    err = transient_for_status("deepgram", HttpResponse(429, {"Retry-After": "40"}, b"slow down"))
    assert err is not None and err.retry_after == 40 and "429" in str(err)
    assert transient_for_status("deepgram", HttpResponse(502, {}, b"")) is not None


def test_provider_unavailable_fields() -> None:
    err = ProviderUnavailable("deepgram", "no_credit", "ASR_PAYMENT_REQUIRED")
    assert (err.provider, err.reason) == ("deepgram", "no_credit")
    assert "deepgram" in str(err) and "ASR_PAYMENT_REQUIRED" in str(err)


# --- with_retries (D98) --------------------------------------------------------------------


class _Flaky:
    def __init__(self, errors: list[BaseException], result: str = "ok") -> None:
        self.errors = list(errors)
        self.result = result
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self.result


def test_with_retries_backoff_sequence_then_gives_up() -> None:
    waits: list[float] = []
    call = _Flaky([TransientError(f"HTTP 503 #{i}") for i in range(5)])
    with pytest.raises(TranscriptionError) as info:
        with_retries(call, provider="deepgram", max_attempts=5, sleep=waits.append)
    assert waits == [5, 15, 45, 135]
    assert call.calls == 5
    assert "deepgram" in str(info.value) and "HTTP 503 #4" in str(info.value)


def test_with_retries_success_on_second_attempt() -> None:
    waits: list[float] = []
    call = _Flaky([TransientError("quá thời gian chờ")])
    assert with_retries(call, provider="deepgram", max_attempts=5, sleep=waits.append) == "ok"
    assert call.calls == 2 and waits == [5]


def test_with_retries_respects_larger_retry_after() -> None:
    """Scenario "Bị giới hạn tần suất gọi": chờ ít nhất bằng thời gian đề nghị."""
    waits: list[float] = []
    call = _Flaky([TransientError("429", retry_after=60), TransientError("429", retry_after=2)])
    with_retries(call, provider="assemblyai", max_attempts=5, sleep=waits.append)
    assert waits == [60, 15]  # Retry-After nhỏ hơn backoff thì giữ backoff


@pytest.mark.parametrize("exc", [ProviderUnavailable("deepgram", "auth"), TranscriptionError("400"),
                                 ValueError("bug")])
def test_with_retries_does_not_catch_other_errors(exc: BaseException) -> None:
    waits: list[float] = []
    call = _Flaky([exc])
    with pytest.raises(type(exc)):
        with_retries(call, provider="deepgram", max_attempts=5, sleep=waits.append)
    assert call.calls == 1 and waits == []


def test_with_retries_single_attempt_never_sleeps() -> None:
    waits: list[float] = []
    with pytest.raises(TranscriptionError):
        with_retries(_Flaky([TransientError("x")]), provider="revai", max_attempts=1, sleep=waits.append)
    assert waits == []


def test_http_request_invalid_header_does_not_leak_key() -> None:
    """Key có xuống dòng: `http.client` ném `ValueError` chứa nguyên key trước khi mở kết nối (add-voice-sub)."""
    secret = "SECRET" + "123"  # ghép lúc chạy: traceback in lại dòng nguồn của test
    with pytest.raises(ValueError) as info:
        http_request("GET", "https://127.0.0.1:9/v1?a=1", headers={"Authorization": f"Token test-fake\n{secret}"},
                     timeout=1)
    shown = "".join(traceback.format_exception(info.value))
    assert secret not in shown and "ký tự không hợp lệ" in shown


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_http_request_does_not_follow_redirects(monkeypatch: pytest.MonkeyPatch, method: str, code: int) -> None:
    """D164: đi theo `Location` là gửi header có key sang host khác. Dùng hàm mở kết nối mặc định, chỉ thay tầng HTTPS."""
    seen: list[str] = []

    def https_open(self: Any, req: urllib.request.Request) -> Any:
        seen.append(req.full_url)
        headers = Message()
        status = 200
        if req.host == "x.test":
            headers["Location"], status = "https://evil.test/steal", code
        resp = urllib.response.addinfourl(io.BytesIO(b"{}"), headers, req.full_url, status)
        resp.msg = "x"  # type: ignore[attr-defined]
        return resp

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", https_open)
    resp = http_request(method, "https://x.test/v1", headers={"X-Goog-Api-Key": "test-fake"},
                        body=b"{}" if method == "POST" else None, timeout=1)
    assert (resp.status, resp.header("location")) == (code, "https://evil.test/steal")
    assert seen == ["https://x.test/v1"]
