"""add-transcribe-providers 5.2: bộ chọn dịch vụ (requirement "Chọn dịch vụ transcription theo thứ
tự ưu tiên", "Tự chuyển dịch vụ khi sai key hoặc hết credit", "Chờ và gọi lại khi gặp lỗi tạm thời")."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.conftest import SettingsFactory
from tests.test_asr_providers import DG, FakeHttp, err, fixture, ok
from vietsub.asr_base import ProviderContext, ProviderResult, ProviderUnavailable, TranscriptionError
from vietsub.asr_select import build_providers, transcribe_with_fallback
from vietsub.models import Segment, SkippedTranscriber, Word

ORDER = ["deepgram", "revai", "assemblyai", "whisper"]


class FakeProvider:
    def __init__(self, name: str, error: BaseException | None = None) -> None:
        self.name = name
        self.error = error
        self.calls: list[Path] = []

    def transcribe(self, full_audio: Path, ctx: ProviderContext) -> ProviderResult:
        self.calls.append(full_audio)
        if self.error is not None:
            raise self.error
        word = Word(text="Hi.", start=0.0, end=0.5)
        return ProviderResult(name=f"{self.name}/m", billed_seconds=60,
                              segments=[Segment(start=0.0, end=0.5, text="Hi.", words=[word])])


class Audio:
    def __init__(self, tmp_path: Path) -> None:
        self.calls = 0
        self.path = tmp_path / "audio" / "full.ogg"

    def __call__(self) -> Path:
        self.calls += 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(b"OGG")
        return self.path


def run(tmp_path: Path, providers: dict[str, Any], order: list[str] | None = None) -> Any:
    audio = Audio(tmp_path)
    out = transcribe_with_fallback(order or ORDER, providers, prepare_audio=audio,
                                   ctx=ProviderContext(audio_dir=tmp_path / "audio"))
    return out, audio


def all_four(**errors: BaseException) -> dict[str, FakeProvider]:
    return {name: FakeProvider(name, errors.get(name)) for name in ORDER}


# --- Chọn dịch vụ theo thứ tự ưu tiên --------------------------------------------------------


def test_all_keys_deepgram_used(tmp_path: Path) -> None:
    providers = all_four()
    out, audio = run(tmp_path, providers)
    assert out.result.name == "deepgram/m" and out.skipped == []
    assert [len(p.calls) for p in providers.values()] == [1, 0, 0, 0]
    assert audio.calls == 1


def test_missing_first_key_uses_revai(tmp_path: Path) -> None:
    providers: dict[str, Any] = {**all_four(), "deepgram": None}
    out, _ = run(tmp_path, providers)
    assert out.result.name == "revai/m"
    assert out.skipped == [SkippedTranscriber(provider="deepgram", reason="missing_key")]


def test_custom_order(tmp_path: Path) -> None:
    providers = all_four()
    out, _ = run(tmp_path, providers, order=["assemblyai", "deepgram"])
    assert out.result.name == "assemblyai/m" and providers["deepgram"].calls == []


def test_no_key_at_all_sends_nothing(tmp_path: Path) -> None:
    with pytest.raises(TranscriptionError) as info:
        run(tmp_path, {name: None for name in ORDER})
    msg = str(info.value)
    assert "Chưa cấu hình key" in msg
    assert "Dịch vụ AI" in msg and "server/.env" in msg  # scenario "Không có key ở đâu cả"
    for var in ("DEEPGRAM_API_KEY", "REVAI_ACCESS_TOKEN", "ASSEMBLYAI_API_KEY", "OPENAI_API_KEY"):
        assert var in msg
    assert not (tmp_path / "audio").exists()  # không tải audio


# --- Tự chuyển dịch vụ khi sai key hoặc hết credit -----------------------------------------


def test_deepgram_no_credit_switches_to_revai(tmp_path: Path) -> None:
    providers = all_four(deepgram=ProviderUnavailable("deepgram", "no_credit", "ASR_PAYMENT_REQUIRED"))
    out, audio = run(tmp_path, providers)
    assert out.result.name == "revai/m"
    assert providers["revai"].calls == [audio.path]  # toàn bộ audio, cùng file
    assert out.skipped == [SkippedTranscriber(provider="deepgram", reason="no_credit")]
    assert providers["assemblyai"].calls == [] and audio.calls == 1


def test_bad_key_switches_without_retrying(tmp_path: Path) -> None:
    providers = all_four(deepgram=ProviderUnavailable("deepgram", "auth"))
    out, _ = run(tmp_path, providers)
    assert len(providers["deepgram"].calls) == 1 and out.result.name == "revai/m"


def test_revai_no_balance_after_job_switches(tmp_path: Path) -> None:
    providers = all_four(revai=ProviderUnavailable("revai", "no_credit", "insufficient_balance"))
    providers_any: dict[str, Any] = {**providers, "deepgram": None}
    out, _ = run(tmp_path, providers_any)
    assert out.result.name == "assemblyai/m"
    assert [s.reason for s in out.skipped] == ["missing_key", "no_credit"]


def test_every_provider_unavailable_lists_reasons(tmp_path: Path) -> None:
    providers: dict[str, Any] = {
        "deepgram": FakeProvider("deepgram", ProviderUnavailable("deepgram", "no_credit", "ASR_PAYMENT_REQUIRED")),
        "revai": FakeProvider("revai", ProviderUnavailable("revai", "auth")),
        "assemblyai": None,
        "whisper": FakeProvider("whisper", ProviderUnavailable("whisper", "no_credit", "insufficient_quota")),
    }
    with pytest.raises(TranscriptionError) as info:
        run(tmp_path, providers)
    msg = str(info.value)
    assert "deepgram: hết credit/quota (ASR_PAYMENT_REQUIRED)" in msg
    assert "revai: key sai" in msg and "assemblyai: chưa cấu hình key" in msg
    assert "whisper: hết credit/quota (insufficient_quota)" in msg


# --- Chờ và gọi lại khi gặp lỗi tạm thời (qua client thật + HTTP giả) ------------------------


def _providers_with_http(settings_factory: SettingsFactory, http: FakeHttp, waits: list[float]) -> Any:
    from tests.test_transcribe import FakeTools
    from tests.fakes import ExplodingClient

    s = settings_factory(deepgram_api_key="dg", revai_access_token="rev", assemblyai_api_key="aai")
    return build_providers(s, tools=FakeTools([30.0]), download=lambda d: d / "full.ogg",
                           transcriber=ExplodingClient("whisper"), http=http, sleep=waits.append)


def test_deepgram_timeout_once_then_ok(tmp_path: Path, settings_factory: SettingsFactory) -> None:
    from vietsub.asr_base import TransientError

    waits: list[float] = []
    http = FakeHttp({DG: [TransientError("quá thời gian chờ"), ok(fixture("deepgram_synthVlog01_short.json"))]})
    out, _ = run(tmp_path, _providers_with_http(settings_factory, http, waits))
    assert out.result.name == "deepgram/nova-3" and waits == [5]
    assert {c["url"].split("/")[2] for c in http.calls} == {"api.deepgram.com"}


def test_persistent_server_error_stops_without_switching(
    tmp_path: Path, settings_factory: SettingsFactory
) -> None:
    waits: list[float] = []
    http = FakeHttp({DG: [err(503, {"err_code": "X"})]})
    with pytest.raises(TranscriptionError, match="deepgram"):
        run(tmp_path, _providers_with_http(settings_factory, http, waits))
    assert waits == [5, 15, 45, 135]  # 5 lần gọi (mặc định)
    assert {c["url"].split("/")[2] for c in http.calls} == {"api.deepgram.com"}


def test_build_providers_respects_keys_and_order(settings_factory: SettingsFactory) -> None:
    from tests.test_transcribe import FakeTools

    s = settings_factory(revai_access_token="rev", transcribe_providers=["revai", "deepgram", "whisper"])
    built = build_providers(s, tools=FakeTools([1.0]), download=lambda d: d)
    assert list(built) == ["revai", "deepgram", "whisper"]
    assert built["deepgram"] is None and built["revai"] is not None
    assert built["whisper"] is not None  # OPENAI_API_KEY (giả) có trong settings
    no_openai = settings_factory(openai_api_key=None)
    assert build_providers(no_openai, tools=None, download=lambda d: d)["whisper"] is None
