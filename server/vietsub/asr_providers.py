"""Client của các dịch vụ transcription (add-transcribe-providers D96, D97, D99, D105).

Mỗi client gửi nguyên `full.ogg`, phân loại lỗi theo mã chính thức của hãng (D97), lưu phản hồi
thô vào `audio/<dịch vụ>.json` (có file này thì không gọi mạng), và với dịch vụ bất đồng bộ thì
lưu mã job vào `audio/<dịch vụ>.job.json` ngay sau khi gửi (D99) để chạy lại không gửi lại audio.

`WhisperProvider` bọc luồng cắt mảnh cũ (`transcribe.transcribe_audio`).
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vietsub.asr_base import (
    HttpRequest,
    HttpResponse,
    ProviderContext,
    ProviderResult,
    ProviderUnavailable,
    TranscriptionError,
    TransientError,
    http_request,
    transient_for_status,
    with_retries,
)
from vietsub.asr_words import RawWord, normalize_words
from vietsub.cache import atomic_write_json, read_json

log = logging.getLogger(__name__)

Sleep = Callable[[float], None]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json_or_empty(resp: HttpResponse) -> dict[str, Any]:
    try:
        data = resp.json()
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


class _HttpProvider:
    """Phần chung: key, hàm HTTP, thời gian chờ mỗi request, gọi lại (D98)."""

    name = ""
    model = ""

    def __init__(
        self,
        api_key: str,
        *,
        max_words: int,
        timeout: float = 600.0,
        max_attempts: int = 5,
        http: HttpRequest = http_request,
        sleep: Sleep = time.sleep,
    ) -> None:
        self._key = api_key
        self._max_words = max_words
        self._timeout = timeout
        self._max_attempts = max_attempts
        self._http = http
        self._sleep = sleep

    @property
    def full_name(self) -> str:
        return f"{self.name}/{self.model}"

    def _retry(self, call: Callable[[], Any]) -> Any:
        return with_retries(call, provider=self.name, max_attempts=self._max_attempts, sleep=self._sleep)

    def _request(self, method: str, url: str, *, headers: dict[str, str] | None = None,
                 body: bytes | None = None) -> HttpResponse:
        return self._http(method, url, headers=headers, body=body, timeout=self._timeout)

    def _fail(self, resp: HttpResponse, what: str) -> Exception:
        """Lỗi chung sau khi client đã xét mã riêng: 429/5xx → tạm thời, còn lại → dừng."""
        transient = transient_for_status(self.name, resp)
        if transient is not None:
            return transient
        return TranscriptionError(f"{self.name} {what}: HTTP {resp.status} {resp.text()}")

    def _result(self, words: list[RawWord], billed_seconds: float, ctx: ProviderContext) -> ProviderResult:
        segments = normalize_words(words, self._max_words)
        if not segments:
            raise TranscriptionError(f"{self.name} trả transcript rỗng.")
        if ctx.on_progress:
            ctx.on_progress(1.0)
        return ProviderResult(name=self.full_name, segments=segments, billed_seconds=billed_seconds)


# ---------------------------------------------------------------------------
# Deepgram (đồng bộ)
# ---------------------------------------------------------------------------


class DeepgramProvider(_HttpProvider):
    name = "deepgram"
    model = "nova-3"
    URL = "https://api.deepgram.com/v1/listen?model=nova-3&language=en&smart_format=true"

    def transcribe(self, full_audio: Path, ctx: ProviderContext) -> ProviderResult:
        cache = ctx.audio_dir / "deepgram.json"
        if cache.exists():
            data = read_json(cache)
        else:
            log.info("deepgram: gửi %s (%.1f MB).", full_audio.name, full_audio.stat().st_size / 1e6)
            data = self._retry(lambda: self._listen(full_audio))
            atomic_write_json(cache, data)
        return self._result(self.words(data), float(data["metadata"]["duration"]), ctx)

    def _listen(self, full_audio: Path) -> dict[str, Any]:
        resp = self._request("POST", self.URL, body=full_audio.read_bytes(), headers={
            "Authorization": f"Token {self._key}", "Content-Type": "audio/ogg"})
        if resp.status == 200:
            return resp.json()  # type: ignore[no-any-return]
        code = str(_json_or_empty(resp).get("err_code", ""))
        if resp.status == 401 or (resp.status == 403 and code == "INSUFFICIENT_PERMISSIONS"):
            raise ProviderUnavailable(self.name, "auth", code or f"HTTP {resp.status}")
        if resp.status == 402:
            raise ProviderUnavailable(self.name, "no_credit", code or "HTTP 402")
        raise self._fail(resp, "listen")

    @staticmethod
    def words(data: dict[str, Any]) -> list[RawWord]:
        channels = data.get("results", {}).get("channels") or []
        alts = channels[0].get("alternatives") or [] if channels else []
        if not alts:
            raise TranscriptionError("deepgram: phản hồi không có kết quả chép lời.")
        return [(str(w.get("punctuated_word") or w["word"]), float(w["start"]), float(w["end"]))
                for w in alts[0].get("words", [])]


# ---------------------------------------------------------------------------
# Dịch vụ bất đồng bộ: gửi → lưu mã job → hỏi trạng thái → lấy kết quả (D99)
# ---------------------------------------------------------------------------


class _JobGone(Exception):
    """Job đã lưu không còn dùng được (hãng báo 404 hoặc thất bại) → xoá mã job, gửi lại."""


class _AsyncProvider(_HttpProvider):
    poll_seconds = 5.0

    def transcribe(self, full_audio: Path, ctx: ProviderContext) -> ProviderResult:
        result_path = ctx.audio_dir / f"{self.name}.json"
        job_path = ctx.audio_dir / f"{self.name}.job.json"
        if not result_path.exists():
            atomic_write_json(result_path, self._run_job(full_audio, job_path))
            job_path.unlink(missing_ok=True)
        data = read_json(result_path)
        return self._result(self.words(data), self.billed_seconds(data), ctx)

    def _run_job(self, full_audio: Path, job_path: Path) -> dict[str, Any]:
        resumed = job_path.exists()
        for _ in range(2):  # job cũ hỏng → gửi lại đúng một lần
            if job_path.exists():
                job_id = str(read_json(job_path)["job_id"])
                log.info("%s: tiếp tục hỏi trạng thái job %s đã gửi trước đó.", self.name, job_id)
            else:
                log.info("%s: gửi %s (%.1f MB).", self.name, full_audio.name,
                         full_audio.stat().st_size / 1e6)
                job_id = self._submit(full_audio)
                atomic_write_json(job_path, {"job_id": job_id, "submitted_at": _now_iso()})
            try:
                return self._wait(job_id, job_path)
            except _JobGone as exc:
                job_path.unlink(missing_ok=True)
                if not resumed:
                    raise TranscriptionError(f"{self.name}: job {job_id} thất bại — {exc}") from exc
                log.warning("%s: job cũ %s không dùng được (%s) → gửi lại audio.", self.name, job_id, exc)
                resumed = False
        raise AssertionError("không tới được")  # pragma: no cover

    def _wait(self, job_id: str, job_path: Path) -> dict[str, Any]:
        while True:
            done = self._retry(lambda: self._poll(job_id, job_path))
            if done is not None:
                return done  # type: ignore[no-any-return]
            self._sleep(self.poll_seconds)

    def _no_credit(self, job_path: Path, detail: str) -> ProviderUnavailable:
        job_path.unlink(missing_ok=True)  # nạp thêm credit rồi chạy lại thì gửi job mới
        return ProviderUnavailable(self.name, "no_credit", detail)

    # do lớp con cài đặt
    def _submit(self, full_audio: Path) -> str: ...  # pragma: no cover
    def _poll(self, job_id: str, job_path: Path) -> dict[str, Any] | None: ...  # pragma: no cover
    @staticmethod
    def words(data: dict[str, Any]) -> list[RawWord]: ...  # pragma: no cover
    @staticmethod
    def billed_seconds(data: dict[str, Any]) -> float: ...  # pragma: no cover


class RevAiProvider(_AsyncProvider):
    name = "revai"
    model = "machine"
    BASE = "https://api.rev.ai/speechtotext/v1"
    OPTIONS = {"transcriber": "machine", "verbatim": True, "language": "en"}
    NO_CREDIT = frozenset({"insufficient_balance", "invoicing_limit_exceeded"})
    poll_seconds = 5.0

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"}

    def _check_auth(self, resp: HttpResponse) -> None:
        if resp.status == 401:
            raise ProviderUnavailable(self.name, "auth", "HTTP 401")

    def _submit(self, full_audio: Path) -> str:
        boundary = uuid.uuid4().hex
        body = b"".join([
            f'--{boundary}\r\nContent-Disposition: form-data; name="options"\r\n\r\n'.encode(),
            json.dumps(self.OPTIONS).encode(), b"\r\n",
            (f'--{boundary}\r\nContent-Disposition: form-data; name="media"; '
             f'filename="{full_audio.name}"\r\nContent-Type: audio/ogg\r\n\r\n').encode(),
            full_audio.read_bytes(), b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ])

        def call() -> str:
            resp = self._request("POST", f"{self.BASE}/jobs", body=body, headers={
                **self._auth(), "Content-Type": f"multipart/form-data; boundary={boundary}"})
            self._check_auth(resp)
            if resp.status in (200, 201):
                return str(resp.json()["id"])
            raise self._fail(resp, "gửi job")

        return self._retry(call)  # type: ignore[no-any-return]

    def _poll(self, job_id: str, job_path: Path) -> dict[str, Any] | None:
        resp = self._request("GET", f"{self.BASE}/jobs/{job_id}", headers=self._auth())
        self._check_auth(resp)
        if resp.status == 404:
            raise _JobGone("HTTP 404")
        if resp.status != 200:
            raise self._fail(resp, "hỏi trạng thái job")
        job = resp.json()
        status = job.get("status")
        if status == "in_progress":
            return None
        if status == "failed":
            failure = str(job.get("failure") or "")
            if failure in self.NO_CREDIT:
                raise self._no_credit(job_path, failure)
            raise _JobGone(f"{failure}: {job.get('failure_detail') or ''}".strip(": "))
        if status != "transcribed":
            raise TranscriptionError(f"revai: trạng thái job lạ {status!r}")
        return {"job": job, "transcript": self._transcript(job_id)}

    def _transcript(self, job_id: str) -> dict[str, Any]:
        resp = self._request("GET", f"{self.BASE}/jobs/{job_id}/transcript", headers={
            **self._auth(), "Accept": "application/vnd.rev.transcript.v1.0+json"})
        self._check_auth(resp)
        if resp.status != 200:
            raise self._fail(resp, "lấy transcript")
        return resp.json()  # type: ignore[no-any-return]

    @staticmethod
    def words(data: dict[str, Any]) -> list[RawWord]:
        """Phần tử `text` nối thêm các phần tử `punct` liền sau (trừ khoảng trắng) — D100."""
        out: list[list[Any]] = []
        lead = ""  # dấu câu đứng trước từ đầu tiên của monologue
        for mono in data["transcript"].get("monologues", []):
            for el in mono.get("elements", []):
                value = str(el.get("value", ""))
                if el.get("type") == "text":
                    out.append([lead + value, float(el["ts"]), float(el["end_ts"])])
                    lead = ""
                elif el.get("type") == "punct" and value.strip():
                    if out:
                        out[-1][0] += value.strip()
                    else:
                        lead += value.strip()
        return [(w[0], w[1], w[2]) for w in out]

    @staticmethod
    def billed_seconds(data: dict[str, Any]) -> float:
        return float(data["job"].get("duration_seconds") or 0)


class AssemblyAIProvider(_AsyncProvider):
    name = "assemblyai"
    model = "assemblyai-stt-3-7"
    BASE = "https://api.assemblyai.com"
    OPTIONS = {"speech_models": ["assemblyai-stt-3-7"], "disfluencies": True, "language_code": "en"}
    NO_CREDIT_TEXT = "account balance is negative"
    poll_seconds = 3.0  # dưới giới hạn 60 lần/phút

    def _auth(self) -> dict[str, str]:
        return {"authorization": self._key}

    def _check(self, resp: HttpResponse, job_path: Path | None = None) -> None:
        if resp.status == 401:
            raise ProviderUnavailable(self.name, "auth", "HTTP 401")
        if resp.status == 402 or (resp.status >= 400 and self.NO_CREDIT_TEXT in resp.text(2000).lower()):
            detail = str(_json_or_empty(resp).get("error") or f"HTTP {resp.status}")
            if job_path is not None:
                raise self._no_credit(job_path, detail)
            raise ProviderUnavailable(self.name, "no_credit", detail)

    def _submit(self, full_audio: Path) -> str:
        audio = full_audio.read_bytes()

        def upload() -> str:
            resp = self._request("POST", f"{self.BASE}/v2/upload", body=audio, headers={
                **self._auth(), "Content-Type": "application/octet-stream"})
            self._check(resp)
            if resp.status == 200:
                return str(resp.json()["upload_url"])
            raise self._fail(resp, "upload")

        upload_url: str = self._retry(upload)
        payload = json.dumps({"audio_url": upload_url, **self.OPTIONS}).encode()

        def submit() -> str:
            resp = self._request("POST", f"{self.BASE}/v2/transcript", body=payload, headers={
                **self._auth(), "Content-Type": "application/json"})
            self._check(resp)
            if resp.status == 200:
                return str(resp.json()["id"])
            raise self._fail(resp, "gửi job")

        return self._retry(submit)  # type: ignore[no-any-return]

    def _poll(self, job_id: str, job_path: Path) -> dict[str, Any] | None:
        resp = self._request("GET", f"{self.BASE}/v2/transcript/{job_id}", headers=self._auth())
        self._check(resp, job_path)
        if resp.status == 404:
            raise _JobGone("HTTP 404")
        if resp.status != 200:
            raise self._fail(resp, "hỏi trạng thái job")
        data = resp.json()
        status = data.get("status")
        if status in ("queued", "processing"):
            return None
        if status == "error":
            error = str(data.get("error") or "")
            if self.NO_CREDIT_TEXT in error.lower():
                raise self._no_credit(job_path, error)
            raise _JobGone(error)
        if status != "completed":
            raise TranscriptionError(f"assemblyai: trạng thái job lạ {status!r}")
        return data  # type: ignore[no-any-return]

    @staticmethod
    def words(data: dict[str, Any]) -> list[RawWord]:
        return [(str(w["text"]), float(w["start"]) / 1000, float(w["end"]) / 1000)
                for w in data.get("words") or []]

    @staticmethod
    def billed_seconds(data: dict[str, Any]) -> float:
        return float(data.get("audio_duration") or 0)


# ---------------------------------------------------------------------------
# Whisper: bọc luồng cắt mảnh + gợi ý ngữ cảnh cũ (D96)
# ---------------------------------------------------------------------------

OPENAI_NO_CREDIT = frozenset({"credit_balance_exhausted", "insufficient_quota"})


def classify_openai_error(exc: BaseException) -> Exception | None:
    """Lỗi của SDK OpenAI → loại lỗi D97; không thuộc loại nào → `None` (giữ nguyên lỗi gốc)."""
    import openai

    if isinstance(exc, openai.AuthenticationError):
        return ProviderUnavailable("whisper", "auth", "HTTP 401")
    if isinstance(exc, openai.RateLimitError):
        code = str(getattr(exc, "code", None) or "")
        kind = str(getattr(exc, "type", None) or "")
        if code in OPENAI_NO_CREDIT or kind in OPENAI_NO_CREDIT:
            return ProviderUnavailable("whisper", "no_credit", code or kind)
        retry_after = None
        headers = getattr(getattr(exc, "response", None), "headers", None)
        if headers is not None:
            from vietsub.asr_base import retry_after_seconds

            retry_after = retry_after_seconds(HttpResponse(429, dict(headers.items()), b""))
        return TransientError(f"whisper HTTP 429: {exc}", retry_after=retry_after)
    if isinstance(exc, openai.APIStatusError) and exc.status_code >= 500:
        return TransientError(f"whisper HTTP {exc.status_code}: {exc}")
    if isinstance(exc, openai.APIConnectionError):  # gồm cả APITimeoutError
        return TransientError(f"whisper: {exc}")
    return None


class _RetryingTranscriber:
    """Bọc `Transcriber` theo mảnh: phân loại lỗi OpenAI (D97) và gọi lại lỗi tạm thời (D98)."""

    def __init__(self, inner: Any, *, max_attempts: int, sleep: Sleep) -> None:
        self._inner = inner
        self._max_attempts = max_attempts
        self._sleep = sleep

    def transcribe(self, path: Path, prompt: str | None) -> Any:
        def call() -> Any:
            try:
                return self._inner.transcribe(path, prompt)
            except Exception as exc:
                mapped = classify_openai_error(exc)
                if mapped is None:
                    raise
                raise mapped from exc

        return with_retries(call, provider="whisper", max_attempts=self._max_attempts, sleep=self._sleep)


class WhisperProvider:
    """`whisper-1` qua `transcribe.transcribe_audio`: cắt mảnh < 25 MB, gợi ý ngữ cảnh (D74),
    cache `part_NN.json` — hành vi như trước thay đổi này."""

    name = "whisper"

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str,
        tools: Any,
        download: Callable[[Path], Path],
        chunk_seconds: int,
        transcriber: Any | None = None,
        timeout: float = 600.0,
        max_attempts: int = 5,
        sleep: Sleep = time.sleep,
    ) -> None:
        self._key = api_key
        self.model = model
        self._tools = tools
        self._download = download
        self._chunk_seconds = chunk_seconds
        self._transcriber = transcriber
        self._timeout = timeout
        self._max_attempts = max_attempts
        self._sleep = sleep

    def transcribe(self, full_audio: Path, ctx: ProviderContext) -> ProviderResult:
        from vietsub.transcribe import OpenAITranscriber, transcribe_audio

        inner = self._transcriber
        if inner is None:
            if not self._key:
                raise ProviderUnavailable(self.name, "missing_key")
            inner = OpenAITranscriber(self._key, self.model, max_retries=0, timeout=self._timeout)
        outcome = transcribe_audio(
            ctx.audio_dir,
            download=self._download,
            tools=self._tools,
            transcriber=_RetryingTranscriber(inner, max_attempts=self._max_attempts, sleep=self._sleep),
            model=self.model,
            chunk_seconds=self._chunk_seconds,
            prompt=ctx.title,
            on_progress=ctx.on_progress,
        )
        return ProviderResult(name=f"whisper/{self.model}", segments=outcome.segments,
                              billed_seconds=outcome.audio_minutes * 60)
