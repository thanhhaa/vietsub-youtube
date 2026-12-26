"""Cộng dồn token/phút audio và ước tính chi phí theo `pricing.yaml` (design D8, task 5.2)."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from vietsub.models import Meta, Usage

log = logging.getLogger(__name__)

PRICING_PATH = Path(__file__).resolve().parent / "pricing.yaml"


class ModelPrice(BaseModel):
    input: float
    cached_input: float
    output: float


class Pricing(BaseModel):
    updated: str
    models: dict[str, ModelPrice] = Field(default_factory=dict)
    transcription: dict[str, float] = Field(default_factory=dict)
    speech: dict[str, float] = Field(default_factory=dict)


def load_pricing(path: Path = PRICING_PATH) -> Pricing:
    return Pricing.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def token_cost(usage: Usage, model: str, pricing: Pricing) -> float:
    """`tokens_cached` là một phần của `tokens_in` (theo cách OpenAI báo usage)."""
    price = pricing.models.get(model)
    if price is None:
        log.warning("Model %r không có trong pricing.yaml — chi phí token tính là 0.", model)
        return 0.0
    uncached = max(0, usage.tokens_in - usage.tokens_cached)
    return (
        uncached * price.input
        + usage.tokens_cached * price.cached_input
        + usage.tokens_out * price.output
    ) / 1_000_000


def audio_price(model: str, pricing: Pricing) -> float | None:
    """Giá mỗi phút của `model`: khoá đầy đủ ("deepgram/nova-3"), không có thì phần sau "/"."""
    price = pricing.transcription.get(model)
    if price is None and "/" in model:
        price = pricing.transcription.get(model.split("/", 1)[1])
    return price


def audio_cost(minutes: float, model: str, pricing: Pricing) -> float:
    price = audio_price(model, pricing)
    if price is None:
        if minutes:
            log.warning("Model %r không có trong pricing.yaml — chi phí audio tính là 0.", model)
        return 0.0
    return minutes * price


def speech_cost(chars: int, model: str, pricing: Pricing) -> float:
    """Chi phí tạo giọng đọc: giá trong `speech` tính cho mỗi 1 triệu ký tự (add-voice-sub D155)."""
    price = pricing.speech.get(model)
    if price is None:
        if chars:
            log.warning("Giọng %r không có trong pricing.yaml — chi phí giọng đọc tính là 0.", model)
        return 0.0
    return chars * price / 1_000_000


class CostTracker:
    """Cộng usage vào `Meta` và tính lại `cost_usd` sau mỗi lần gọi."""

    def __init__(self, meta: Meta, *, model: str, transcribe_model: str,
                 pricing: Pricing | None = None) -> None:
        self.meta = meta
        self.model = model
        self.transcribe_model = transcribe_model
        self.pricing = pricing or load_pricing()

    def add_usage(self, usage: Usage) -> None:
        self.meta.tokens_in += usage.tokens_in
        self.meta.tokens_cached += usage.tokens_cached
        self.meta.tokens_out += usage.tokens_out
        self._recompute()

    def remove_usage(self, usage: Usage) -> None:
        self.meta.tokens_in = max(0, self.meta.tokens_in - usage.tokens_in)
        self.meta.tokens_cached = max(0, self.meta.tokens_cached - usage.tokens_cached)
        self.meta.tokens_out = max(0, self.meta.tokens_out - usage.tokens_out)
        self._recompute()

    def set_audio_minutes(self, minutes: float) -> None:
        self.meta.audio_minutes = round(minutes, 4)
        self._recompute()

    def add_audio_minutes(self, minutes: float) -> None:
        self.meta.audio_minutes += minutes
        self._recompute()

    def _recompute(self) -> None:
        usage = Usage(tokens_in=self.meta.tokens_in, tokens_cached=self.meta.tokens_cached,
                      tokens_out=self.meta.tokens_out)
        # Giá audio theo dịch vụ đã dùng; video chép lời trước D103 → model whisper cấu hình.
        transcriber = self.meta.transcriber or self.transcribe_model
        cost = token_cost(usage, self.model, self.pricing) + audio_cost(
            self.meta.audio_minutes, transcriber, self.pricing
        )
        self.meta.cost_usd = round(cost, 6)

    def over_threshold(self, threshold_usd: float) -> bool:
        return self.meta.cost_usd > threshold_usd
