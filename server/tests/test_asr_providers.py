"""add-transcribe-providers 4.1–4.3: client Deepgram, Rev.ai, AssemblyAI (D97, D99, D100, D105).

Không gọi mạng thật: `FakeHttp` thay `http_request`, trả phản hồi theo hàng đợi cho từng
(method, url). Phản hồi thành công lấy từ fixture tự dựng theo cấu trúc phản hồi thật (synthVlog01).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from vietsub.asr_base import (
    HttpResponse,
    ProviderContext,
    ProviderUnavailable,
    TranscriptionError,
    TransientError,
)
from vietsub.asr_providers import AssemblyAIProvider, DeepgramProvider, RevAiProvider

FIXTURES = Path(__file__).parent / "fixtures"
KEY = "test-provider-key"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def ok(data: Any, status: int = 200) -> HttpResponse:
    return HttpResponse(status, {"Content-Type": "application/json"}, json.dumps(data).encode())


def err(status: int, data: Any = None, headers: dict[str, str] | None = None) -> HttpResponse:
    body = json.dumps(data).encode() if data is not None else b""
    return HttpResponse(status, headers or {}, body)


Item = HttpResponse | BaseException | Callable[[], HttpResponse]


class FakeHttp:
    def __init__(self, routes: dict[tuple[str, str], list[Item]]) -> None:
        self.routes = {k: list(v) for k, v in routes.items()}
        self.calls: list[dict[str, Any]] = []

    def __call__(self, method: str, url: str, *, headers: dict[str, str] | None = None,
                 body: bytes | None = None, timeout: float) -> HttpResponse:
        self.calls.append({"method": method, "url": url, "headers": headers or {}, "body": body,
                           "timeout": timeout})
        for (m, prefix), queue in self.routes.items():
            if m == method and url.startswith(prefix):
                if not queue:
                    raise AssertionError(f"hết phản hồi giả cho {method} {url}")
                item = queue.pop(0) if len(queue) > 1 else queue[0]
                if isinstance(item, BaseException):
                    raise item
                return item() if callable(item) else item
        raise AssertionError(f"request không mong đợi: {method} {url}")

    def count(self, method: str, prefix: str) -> int:
        return sum(1 for c in self.calls if c["method"] == method and c["url"].startswith(prefix))


@pytest.fixture
def audio(tmp_path: Path) -> Path:
    d = tmp_path / "audio"
    d.mkdir()
    (d / "full.ogg").write_bytes(b"OGG" * 10)
    return d


def ctx(audio_dir: Path) -> ProviderContext:
    return ProviderContext(audio_dir=audio_dir, title="Hot Ones")


def make(cls: type, http: FakeHttp, waits: list[float] | None = None, **kw: Any) -> Any:
    return cls(KEY, max_words=40, timeout=99, max_attempts=kw.pop("max_attempts", 3), http=http,
               sleep=(waits if waits is not None else []).append, **kw)


# ---------------------------------------------------------------------------
# 4.1 Deepgram
# ---------------------------------------------------------------------------

DG = ("POST", "https://api.deepgram.com/v1/listen")


def test_deepgram_success_keeps_contractions_and_caches(audio: Path) -> None:
    http = FakeHttp({DG: [ok(fixture("deepgram_synthVlog01_short.json"))]})
    result = make(DeepgramProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert result.name == "deepgram/nova-3"
    assert result.billed_seconds == pytest.approx(590.2745)
    text = " ".join(s.text for s in result.segments)
    assert "wanna" in text and "kinda" in text
    assert all(s.words and all(w.timed for w in s.words) for s in result.segments)
    starts = [w.start for s in result.segments for w in s.words or []]
    assert starts == sorted(starts) and starts[0] >= 240
    # request đúng D105: nguyên file, model nova-3 + smart_format, không có gợi ý ngữ cảnh
    call = http.calls[0]
    assert "model=nova-3" in call["url"] and "smart_format=true" in call["url"]
    assert "language=en" in call["url"] and "keyterm" not in call["url"]
    assert call["body"] == (audio / "full.ogg").read_bytes()
    assert call["headers"]["Authorization"] == f"Token {KEY}"
    assert call["headers"]["Content-Type"] == "audio/ogg" and call["timeout"] == 99
    assert "Hot Ones" not in call["url"]
    assert (audio / "deepgram.json").exists()
    # chạy lại: dùng kết quả đã lưu, không gọi mạng
    http2 = FakeHttp({})
    again = make(DeepgramProvider, http2).transcribe(audio / "full.ogg", ctx(audio))
    assert http2.calls == [] and again.segments == result.segments


@pytest.mark.parametrize(
    ("status", "body", "reason"),
    [
        (401, {"err_code": "INVALID_AUTH", "err_msg": "Invalid credentials."}, "auth"),
        (403, {"err_code": "INSUFFICIENT_PERMISSIONS", "err_msg": "..."}, "auth"),
        (402, {"err_code": "ASR_PAYMENT_REQUIRED", "err_msg": "Project does not have enough credits."},
         "no_credit"),
    ],
)
def test_deepgram_unavailable(audio: Path, status: int, body: dict[str, str], reason: str) -> None:
    http = FakeHttp({DG: [err(status, body)]})
    with pytest.raises(ProviderUnavailable) as info:
        make(DeepgramProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == reason and info.value.provider == "deepgram"
    assert http.count(*DG) == 1  # không gọi lại
    assert not (audio / "deepgram.json").exists()


def test_deepgram_transient_then_success(audio: Path) -> None:
    waits: list[float] = []
    http = FakeHttp({DG: [TransientError("quá thời gian chờ 99 s"),
                          err(429, {"err_code": "TOO_MANY_REQUESTS"}, {"Retry-After": "30"}),
                          ok(fixture("deepgram_synthVlog01_short.json"))]})
    make(DeepgramProvider, http, waits).transcribe(audio / "full.ogg", ctx(audio))
    assert http.count(*DG) == 3 and waits == [5, 30]


def test_deepgram_server_errors_until_limit(audio: Path) -> None:
    http = FakeHttp({DG: [err(503, {"err_code": "X"})]})
    with pytest.raises(TranscriptionError, match="deepgram.*503"):
        make(DeepgramProvider, http, max_attempts=3).transcribe(audio / "full.ogg", ctx(audio))
    assert http.count(*DG) == 3


def test_deepgram_bad_request_stops(audio: Path) -> None:
    http = FakeHttp({DG: [err(400, {"err_code": "Bad Request", "err_msg": "corrupt audio"})]})
    with pytest.raises(TranscriptionError, match="400"):
        make(DeepgramProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert http.count(*DG) == 1


# ---------------------------------------------------------------------------
# 4.2 Rev.ai
# ---------------------------------------------------------------------------

REV = "https://api.rev.ai/speechtotext/v1"
REV_SUBMIT = ("POST", f"{REV}/jobs")
REV_JOB = ("GET", f"{REV}/jobs/J1")


def rev_fixture() -> dict[str, Any]:
    return fixture("revai_synthVlog01_short.json")


def rev_job(status: str, **extra: Any) -> HttpResponse:
    return ok({"id": "J1", "status": status, "duration_seconds": 590.27, **extra})


def rev_routes(*job_states: HttpResponse) -> dict[tuple[str, str], list[Item]]:
    # GET /jobs/J1/transcript phải đứng trước GET /jobs/J1 (khớp theo tiền tố)
    return {
        ("GET", f"{REV}/jobs/J1/transcript"): [ok(rev_fixture()["transcript"])],
        REV_SUBMIT: [ok({"id": "J1", "status": "in_progress"})],
        REV_JOB: list(job_states),
    }


def test_revai_submit_poll_and_parse(audio: Path) -> None:
    waits: list[float] = []
    http = FakeHttp(rev_routes(rev_job("in_progress"), rev_job("transcribed")))
    result = make(RevAiProvider, http, waits).transcribe(audio / "full.ogg", ctx(audio))
    assert result.name == "revai/machine" and result.billed_seconds == pytest.approx(590.27)
    text = " ".join(s.text for s in result.segments)
    assert "wanna" in text and "Um" not in text.split() and "Um," not in text.split()
    assert text.startswith("The bus was")
    assert waits == [5.0]  # hỏi trạng thái mỗi 5 s
    submit = http.calls[0]
    assert submit["headers"]["Authorization"] == f"Bearer {KEY}"
    assert submit["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
    body = submit["body"]
    assert b'name="options"' in body and b'"verbatim": true' in body and b'"transcriber": "machine"' in body
    assert b'name="media"; filename="full.ogg"' in body and (audio / "full.ogg").read_bytes() in body
    assert b"Hot Ones" not in body  # không gửi gợi ý ngữ cảnh
    transcript_call = [c for c in http.calls if c["url"].endswith("/transcript")][0]
    assert transcript_call["headers"]["Accept"] == "application/vnd.rev.transcript.v1.0+json"
    assert (audio / "revai.json").exists() and not (audio / "revai.job.json").exists()


def test_revai_words_join_punct() -> None:
    data = {"job": {}, "transcript": {"monologues": [{"speaker": 0, "elements": [
        {"type": "text", "value": "Hello", "ts": 0.0, "end_ts": 0.2},
        {"type": "punct", "value": ","}, {"type": "punct", "value": " "},
        {"type": "text", "value": "world", "ts": 0.3, "end_ts": 0.5},
        {"type": "punct", "value": "."},
    ]}]}}
    assert RevAiProvider.words(data) == [("Hello,", 0.0, 0.2), ("world.", 0.3, 0.5)]


def test_revai_saves_job_id_immediately_and_resumes_without_resubmit(audio: Path) -> None:
    """Scenario "Mất kết nối khi đang chờ kết quả": chạy lại chỉ gọi GET /jobs/{id}, không POST /jobs."""
    http = FakeHttp({REV_SUBMIT: [ok({"id": "J1", "status": "in_progress"})],
                     REV_JOB: [TransientError("lỗi mạng: Network is unreachable")]})
    with pytest.raises(TranscriptionError, match="revai"):
        make(RevAiProvider, http, max_attempts=2).transcribe(audio / "full.ogg", ctx(audio))
    saved = json.loads((audio / "revai.job.json").read_text(encoding="utf-8"))
    assert saved["job_id"] == "J1" and saved["submitted_at"]

    http2 = FakeHttp(rev_routes(rev_job("transcribed")))
    result = make(RevAiProvider, http2).transcribe(audio / "full.ogg", ctx(audio))
    assert http2.count(*REV_SUBMIT) == 0 and http2.count(*REV_JOB) >= 1
    assert result.name == "revai/machine"
    assert not (audio / "revai.job.json").exists()


@pytest.mark.parametrize("failure", ["insufficient_balance", "invoicing_limit_exceeded"])
def test_revai_no_balance_after_job_accepted(audio: Path, failure: str) -> None:
    """Scenario "Rev.ai báo hết số dư sau khi nhận job"."""
    http = FakeHttp(rev_routes(rev_job("failed", failure=failure, failure_detail="Balance too low")))
    with pytest.raises(ProviderUnavailable) as info:
        make(RevAiProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == "no_credit" and info.value.provider == "revai"
    assert not (audio / "revai.job.json").exists()  # nạp thêm credit rồi chạy lại → job mới


def test_revai_auth_error_on_submit(audio: Path) -> None:
    http = FakeHttp({REV_SUBMIT: [err(401, {"title": "Authorization has been denied for this request"})]})
    with pytest.raises(ProviderUnavailable) as info:
        make(RevAiProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == "auth"
    assert not (audio / "revai.job.json").exists()


@pytest.mark.parametrize("old_job", [err(404, {"title": "could not find job"}),
                                     rev_job("failed", failure="download_failure")])
def test_revai_old_job_gone_resubmits(audio: Path, old_job: HttpResponse) -> None:
    (audio / "revai.job.json").write_text('{"job_id": "OLD", "submitted_at": "x"}', encoding="utf-8")
    routes = rev_routes(rev_job("transcribed"))
    routes[("GET", f"{REV}/jobs/OLD")] = [old_job]
    http = FakeHttp(routes)
    result = make(RevAiProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert http.count(*REV_SUBMIT) == 1 and result.name == "revai/machine"


def test_revai_new_job_failed_stops(audio: Path) -> None:
    http = FakeHttp(rev_routes(rev_job("failed", failure="internal_processing")))
    with pytest.raises(TranscriptionError, match="internal_processing"):
        make(RevAiProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert http.count(*REV_SUBMIT) == 1
    assert not (audio / "revai.job.json").exists()


# ---------------------------------------------------------------------------
# 4.3 AssemblyAI
# ---------------------------------------------------------------------------

AAI = "https://api.assemblyai.com"
AAI_UPLOAD = ("POST", f"{AAI}/v2/upload")
AAI_SUBMIT = ("POST", f"{AAI}/v2/transcript")
AAI_JOB = ("GET", f"{AAI}/v2/transcript/T1")


def aai_routes(*states: HttpResponse) -> dict[tuple[str, str], list[Item]]:
    return {
        AAI_UPLOAD: [ok({"upload_url": "https://cdn.assemblyai.com/upload/abc"})],
        AAI_SUBMIT: [ok({"id": "T1", "status": "queued"})],
        AAI_JOB: list(states),
    }


def aai_done() -> HttpResponse:
    return ok({**fixture("assemblyai_synthVlog01_short.json"), "id": "T1"})


def test_assemblyai_upload_submit_poll_and_parse(audio: Path) -> None:
    waits: list[float] = []
    http = FakeHttp(aai_routes(ok({"id": "T1", "status": "processing"}), aai_done()))
    result = make(AssemblyAIProvider, http, waits).transcribe(audio / "full.ogg", ctx(audio))
    assert result.name == "assemblyai/assemblyai-stt-3-7" and result.billed_seconds == 591
    words = [w for s in result.segments for w in s.words or []]
    assert 240 <= words[0].start < 263  # ms → s
    assert all(w.text.lower().strip(",.") not in {"um", "uh"} for w in words)
    raw = [w["text"] for w in fixture("assemblyai_synthVlog01_short.json")["words"]]
    assert "Um," in raw and len(words) == len(raw) - 1  # fixture có đúng một từ đệm
    assert waits == [3.0]
    upload, submit = http.calls[0], http.calls[1]
    assert upload["headers"]["authorization"] == KEY and upload["body"] == (audio / "full.ogg").read_bytes()
    payload = json.loads(submit["body"])
    assert payload == {"audio_url": "https://cdn.assemblyai.com/upload/abc",
                       "speech_models": ["assemblyai-stt-3-7"], "disfluencies": True,
                       "language_code": "en"}
    assert (audio / "assemblyai.json").exists() and not (audio / "assemblyai.job.json").exists()


def test_assemblyai_resume_with_saved_job(audio: Path) -> None:
    http = FakeHttp(aai_routes(TransientError("lỗi mạng")))
    with pytest.raises(TranscriptionError):
        make(AssemblyAIProvider, http, max_attempts=1).transcribe(audio / "full.ogg", ctx(audio))
    assert json.loads((audio / "assemblyai.job.json").read_text(encoding="utf-8"))["job_id"] == "T1"
    http2 = FakeHttp(aai_routes(aai_done()))
    make(AssemblyAIProvider, http2).transcribe(audio / "full.ogg", ctx(audio))
    assert http2.count(*AAI_UPLOAD) == 0 and http2.count(*AAI_SUBMIT) == 0


@pytest.mark.parametrize(
    "routes",
    [
        # thông báo trong docs, không có mã HTTP riêng
        {AAI_UPLOAD: [err(400, {"error": "Your current account balance is negative. Please top up."})]},
        {AAI_UPLOAD: [err(402, {"error": "Payment required"})]},
    ],
)
def test_assemblyai_no_credit_on_request(audio: Path, routes: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ProviderUnavailable) as info:
        make(AssemblyAIProvider, FakeHttp(routes)).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == "no_credit"


def test_assemblyai_no_credit_in_job_error(audio: Path) -> None:
    http = FakeHttp(aai_routes(ok({"id": "T1", "status": "error",
                                   "error": "Your current account balance is negative."})))
    with pytest.raises(ProviderUnavailable) as info:
        make(AssemblyAIProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == "no_credit"
    assert not (audio / "assemblyai.job.json").exists()


def test_assemblyai_auth_error(audio: Path) -> None:
    http = FakeHttp({AAI_UPLOAD: [err(401, {"error": "Invalid API key"})]})
    with pytest.raises(ProviderUnavailable) as info:
        make(AssemblyAIProvider, http).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == "auth"


def test_assemblyai_rate_limit_then_ok(audio: Path) -> None:
    waits: list[float] = []
    routes = aai_routes(aai_done())
    routes[AAI_UPLOAD] = [err(429, {"error": "Too many requests"}, {"Retry-After": "20"}),
                          ok({"upload_url": "u"})]
    make(AssemblyAIProvider, FakeHttp(routes), waits).transcribe(audio / "full.ogg", ctx(audio))
    assert waits == [20]


def test_assemblyai_other_job_error_stops(audio: Path) -> None:
    http = FakeHttp(aai_routes(ok({"id": "T1", "status": "error", "error": "File does not appear to contain audio."})))
    with pytest.raises(TranscriptionError, match="contain audio"):
        make(AssemblyAIProvider, http).transcribe(audio / "full.ogg", ctx(audio))


# ---------------------------------------------------------------------------
# 5.1 Whisper: bọc luồng cũ + phân loại lỗi OpenAI (D97)
# ---------------------------------------------------------------------------

import httpx2 as httpx  # noqa: E402  (phụ thuộc của SDK openai)
import openai  # noqa: E402

from vietsub.asr_providers import WhisperProvider, classify_openai_error  # noqa: E402


def _openai_status(cls: type, status: int, error: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
    request = httpx.Request("POST", "https://api.openai.com/v1/audio/transcriptions")
    response = httpx.Response(status, headers=headers or {}, request=request, json={"error": error})
    return cls(error.get("message", "err"), response=response, body=error)


def test_classify_openai_errors() -> None:
    auth = classify_openai_error(_openai_status(openai.AuthenticationError, 401,
                                                {"message": "Incorrect API key", "code": "invalid_api_key"}))
    assert isinstance(auth, ProviderUnavailable) and auth.reason == "auth"
    for error in ({"message": "x", "code": "credit_balance_exhausted", "type": "billing_error"},
                  {"message": "x", "type": "insufficient_quota", "code": "insufficient_quota"}):
        no_credit = classify_openai_error(_openai_status(openai.RateLimitError, 429, error))
        assert isinstance(no_credit, ProviderUnavailable) and no_credit.reason == "no_credit"
    rate = classify_openai_error(_openai_status(
        openai.RateLimitError, 429, {"message": "Rate limit reached", "type": "requests",
                                     "code": "rate_limit_exceeded"}, {"retry-after": "21"}))
    assert isinstance(rate, TransientError) and rate.retry_after == 21
    server = classify_openai_error(_openai_status(openai.InternalServerError, 503, {"message": "busy"}))
    assert isinstance(server, TransientError)
    conn = classify_openai_error(openai.APITimeoutError(request=httpx.Request("POST", "https://x")))
    assert isinstance(conn, TransientError)
    assert classify_openai_error(_openai_status(openai.BadRequestError, 400, {"message": "bad"})) is None
    assert classify_openai_error(ValueError("x")) is None


class _WhisperFake:
    """`Transcriber` theo mảnh; `errors`: lỗi ném ra ở các lần gọi đầu."""

    def __init__(self, errors: list[BaseException] | None = None) -> None:
        self.errors = list(errors or [])
        self.calls: list[str | None] = []

    def transcribe(self, path: Path, prompt: str | None) -> Any:
        from vietsub.models import Segment
        from vietsub.transcribe import PartTranscript

        self.calls.append(prompt)
        if self.errors:
            raise self.errors.pop(0)
        return PartTranscript(segments=[Segment(start=0.0, end=4.0, text="Hello there.")],
                              billed_seconds=30)


def _whisper(audio_dir: Path, fake: _WhisperFake, waits: list[float]) -> WhisperProvider:
    from tests.test_transcribe import FakeTools

    return WhisperProvider(None, model="whisper-1", tools=FakeTools([30.0]),
                           download=lambda d: d / "full.ogg", chunk_seconds=600, transcriber=fake,
                           max_attempts=3, sleep=waits.append)


def test_whisper_provider_keeps_prompt_and_parts(audio: Path) -> None:
    from vietsub.transcribe import PUNCTUATION_PRIMER

    waits: list[float] = []
    fake = _WhisperFake([_openai_status(openai.InternalServerError, 500, {"message": "oops"})])
    result = _whisper(audio, fake, waits).transcribe(audio / "full.ogg", ctx(audio))
    assert result.name == "whisper/whisper-1" and result.billed_seconds == pytest.approx(30)
    assert [s.text for s in result.segments] == ["Hello there."]
    assert fake.calls == [f"{PUNCTUATION_PRIMER}\nHot Ones"] * 2  # gợi ý ngữ cảnh như cũ
    assert waits == [5] and (audio / "part_00.json").exists()


def test_whisper_provider_no_quota_is_unavailable(audio: Path) -> None:
    fake = _WhisperFake([_openai_status(openai.RateLimitError, 429,
                                        {"message": "quota", "type": "insufficient_quota"})])
    with pytest.raises(ProviderUnavailable) as info:
        _whisper(audio, fake, []).transcribe(audio / "full.ogg", ctx(audio))
    assert info.value.reason == "no_credit" and len(fake.calls) == 1


def test_whisper_provider_other_errors_pass_through(audio: Path) -> None:
    fake = _WhisperFake([_openai_status(openai.BadRequestError, 400, {"message": "bad file"})])
    with pytest.raises(openai.BadRequestError):
        _whisper(audio, fake, []).transcribe(audio / "full.ogg", ctx(audio))
