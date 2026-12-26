from __future__ import annotations

import logging

import pytest

from vietsub.cost import CostTracker, Pricing, audio_cost, load_pricing, speech_cost, token_cost
from vietsub.models import Meta, Usage

PRICING = Pricing.model_validate({
    "updated": "2026-01-01",
    "models": {"m": {"input": 1.0, "cached_input": 0.1, "output": 4.0}},
    "transcription": {"t": 0.01},
})


def test_token_cost_with_cached() -> None:
    usage = Usage(tokens_in=1_000_000, tokens_cached=400_000, tokens_out=500_000)
    # 600k × 1.0 + 400k × 0.1 + 500k × 4.0 = 0.6 + 0.04 + 2.0
    assert token_cost(usage, "m", PRICING) == pytest.approx(2.64)


def test_audio_cost() -> None:
    assert audio_cost(80, "t", PRICING) == pytest.approx(0.8)


def test_unknown_model_is_zero_with_warning(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert token_cost(Usage(tokens_in=10), "la", PRICING) == 0.0
    assert "pricing.yaml" in caplog.text


def test_tracker_accumulates_and_thresholds() -> None:
    meta = Meta()
    tracker = CostTracker(meta, model="m", transcribe_model="t", pricing=PRICING)
    for _ in range(3):
        tracker.add_usage(Usage(tokens_in=100_000, tokens_cached=50_000, tokens_out=10_000))
    tracker.add_audio_minutes(10)
    assert (meta.tokens_in, meta.tokens_cached, meta.tokens_out) == (300_000, 150_000, 30_000)
    # 150k×1 + 150k×0.1 + 30k×4 = 0.15 + 0.015 + 0.12 = 0.285; + 0.1 audio
    assert meta.cost_usd == pytest.approx(0.385)
    assert tracker.over_threshold(0.3) and not tracker.over_threshold(2.0)


def test_bundled_pricing_has_default_models() -> None:
    p = load_pricing()
    assert "gpt-5.4-mini" in p.models and "gpt-transcribe" in p.transcription
    assert p.updated


# --- add-transcribe-providers 1.3: chi phí audio theo dịch vụ đã dùng (D103) ---------------


def test_audio_cost_by_transcriber_used() -> None:
    """Scenario "Chi phí audio theo dịch vụ đã dùng": 10 phút Deepgram → 0,043 USD."""
    pricing = load_pricing()
    meta = Meta(transcriber="deepgram/nova-3")
    tracker = CostTracker(meta, model="gpt-5.4-mini", transcribe_model="whisper-1", pricing=pricing)
    tracker.set_audio_minutes(10)
    assert meta.transcriber == "deepgram/nova-3"
    assert meta.cost_usd == pytest.approx(0.043)


def test_old_transcribed_video_uses_whisper_price() -> None:
    """Scenario "Video chép lời trước thay đổi này": không có tên dịch vụ → giá Whisper như trước."""
    pricing = load_pricing()
    meta = Meta.model_validate({"source": "transcribed", "audio_minutes": 10.0})
    tracker = CostTracker(meta, model="gpt-5.4-mini", transcribe_model="whisper-1", pricing=pricing)
    tracker.set_audio_minutes(10)
    assert meta.transcriber is None
    assert meta.cost_usd == pytest.approx(10 * pricing.transcription["whisper-1"])


def test_bundled_pricing_has_transcribe_providers() -> None:
    p = load_pricing()
    assert p.transcription["deepgram/nova-3"] == pytest.approx(0.0043)
    assert p.transcription["revai/machine"] == pytest.approx(0.00333)
    assert p.transcription["assemblyai/assemblyai-stt-3-7"] == pytest.approx(0.0035)
    # Whisper qua bộ chọn ghi "whisper/whisper-1" → tra phần sau "/"
    assert audio_cost(10, "whisper/whisper-1", p) == pytest.approx(10 * p.transcription["whisper-1"])


# --- add-voice-sub 2.4: chi phí giọng đọc theo ký tự (D155) --------------------------------


def test_speech_cost_per_million_chars(caplog: pytest.LogCaptureFixture) -> None:
    """Scenario "Xem chi phí": 12.345 ký tự với giá 30 USD mỗi 1 triệu → 0,37035 USD."""
    pricing = load_pricing()
    assert pricing.speech["google/chirp3-hd"] == pytest.approx(30.0)
    assert speech_cost(12_345, "google/chirp3-hd", pricing) == pytest.approx(0.37035)
    assert speech_cost(0, "la", pricing) == 0.0 and caplog.text == ""
    assert speech_cost(10, "la", pricing) == 0.0 and "pricing.yaml" in caplog.text
