"""Key không đi theo chuyển hướng (spec security-assurance, task 2.9): hai server local thật, server đầu trả 3xx."""

from __future__ import annotations

import dataclasses
import logging
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, SecretStr

from vietsub import providers
from vietsub.asr_base import ProviderContext, TranscriptionError, http_request
from vietsub.asr_providers import AssemblyAIProvider, DeepgramProvider, RevAiProvider
from vietsub.llm import OpenAILLM
from vietsub.transcribe import OpenAITranscriber

pytestmark = pytest.mark.loopback

KEY = "fake-key-must-not-leak"
CODES = [301, 302, 303, 307, 308]


class Recorder:
    """Server HTTP ghi lại mọi request; có `location` thì trả `code` + `Location`, không thì trả 200."""

    def __init__(self, code: int = 200, location: str | None = None) -> None:
        self.code, self.location = code, location
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.requests.append((self.command, self.path, {k.lower(): v for k, v in self.headers.items()}))
                self.send_response(outer.code)
                if outer.location:
                    self.send_header("Location", outer.location)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            do_GET = do_POST = handle_any

            def log_message(self, *args: Any) -> None:
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()


@pytest.fixture
def servers(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Recorder, Recorder]]:
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    other = Recorder()
    first = Recorder(302, other.url + "/lay-key")
    yield first, other
    first.close()
    other.close()


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("code", CODES)
def test_http_request_returns_3xx_without_following(servers: tuple[Recorder, Recorder], code: int,
                                                    method: str) -> None:
    first, other = servers
    first.code = code
    resp = http_request(method, first.url + "/v1", headers={"Authorization": f"Token {KEY}"},
                        body=b"audio" if method == "POST" else None, timeout=5)
    assert resp.status == code
    assert len(first.requests) == 1 and first.requests[0][2]["authorization"] == f"Token {KEY}"
    assert other.requests == []


@pytest.mark.parametrize("cls, attr, path", [(DeepgramProvider, "URL", "/v1/listen"), (RevAiProvider, "BASE", ""),
                                             (AssemblyAIProvider, "BASE", "")])
def test_transcribe_provider_reports_redirect_as_service_error(
        servers: tuple[Recorder, Recorder], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
        caplog: pytest.LogCaptureFixture, cls: Any, attr: str, path: str) -> None:
    """Scenario "Dịch vụ trả về chuyển hướng"."""
    first, other = servers
    monkeypatch.setattr(cls, attr, first.url + path)
    audio = tmp_path / "full.ogg"
    audio.write_bytes(b"audio")
    with caplog.at_level(logging.DEBUG), pytest.raises(TranscriptionError, match="HTTP 302") as info:
        cls(KEY, max_words=10, timeout=5).transcribe(audio, ProviderContext(audio_dir=tmp_path))
    assert cls.name in str(info.value)
    assert len(first.requests) == 1 and other.requests == []
    assert KEY not in str(info.value) and KEY not in caplog.text


def test_verify_key_reports_redirect(servers: tuple[Recorder, Recorder], monkeypatch: pytest.MonkeyPatch,
                                     caplog: pytest.LogCaptureFixture) -> None:
    first, other = servers
    monkeypatch.setitem(providers.PROVIDERS, "deepgram",
                        dataclasses.replace(providers.PROVIDERS["deepgram"], check_url=first.url))
    with caplog.at_level(logging.DEBUG):
        result = providers.verify("deepgram", SecretStr(KEY))
    assert not result.valid and result.reason == "error" and "302" in result.message
    assert other.requests == [] and KEY not in result.message and KEY not in caplog.text


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("what", ["translate", "whisper"])
def test_openai_sdk_does_not_follow(servers: tuple[Recorder, Recorder], monkeypatch: pytest.MonkeyPatch,
                                    tmp_path: Path, caplog: pytest.LogCaptureFixture, code: int, what: str) -> None:
    from openai import APIStatusError

    class Out(BaseModel):
        x: str

    first, other = servers
    first.code = code
    monkeypatch.setenv("OPENAI_BASE_URL", first.url + "/v1")
    audio = tmp_path / "part.ogg"
    audio.write_bytes(b"audio")
    with caplog.at_level(logging.DEBUG), pytest.raises(APIStatusError) as info:
        if what == "translate":
            OpenAILLM(KEY, timeout=5, max_retries=0).parse(
                model="m", messages=[{"role": "user", "content": "x"}], schema=Out, reasoning_effort="low")
        else:
            OpenAITranscriber(KEY, "whisper-1", timeout=5, max_retries=0).transcribe(audio, None)
    assert info.value.status_code == code
    assert len(first.requests) == 1 and other.requests == []
    assert KEY not in str(info.value) and KEY not in caplog.text
