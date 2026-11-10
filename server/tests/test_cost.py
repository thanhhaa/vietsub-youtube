from __future__ import annotations

import logging

import pytest

from vietsub.cost import CostTracker, Pricing, audio_cost, load_pricing, token_cost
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
