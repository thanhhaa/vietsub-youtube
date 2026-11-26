"""Chọn dịch vụ transcription theo thứ tự ưu tiên (add-transcribe-providers D96, D97, D106).

- Dịch vụ thiếu key bị bỏ qua, không gửi request nào.
- `ProviderUnavailable` (sai key, hết credit) → ghi lý do, chép lại TOÀN BỘ video bằng dịch vụ kế
  tiếp. Transcript của một video đến từ đúng một dịch vụ.
- `TranscriptionError` (gồm cả lỗi tạm thời đã gọi lại tới giới hạn) → dừng, không chuyển dịch vụ.
- Hết dịch vụ → lỗi liệt kê lý do của từng dịch vụ; không có transcript nào được trả về.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vietsub.asr_base import (
    HttpRequest,
    ProviderContext,
    ProviderResult,
    ProviderUnavailable,
    TranscribeProvider,
    TranscriptionError,
    http_request,
)
from vietsub.config import PROVIDER_KEY_ENV, Settings
from vietsub.models import SkippedTranscriber

log = logging.getLogger(__name__)

REASON_TEXT = {
    "missing_key": "chưa cấu hình key",
    "auth": "key sai hoặc bị thu hồi",
    "no_credit": "hết credit/quota",
}


@dataclass
class SelectionOutcome:
    result: ProviderResult
    skipped: list[SkippedTranscriber] = field(default_factory=list)


def build_providers(
    settings: Settings,
    *,
    tools: Any,
    download: Callable[[Path], Path],
    transcriber: Any | None = None,
    http: HttpRequest = http_request,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, TranscribeProvider | None]:
    """Dịch vụ theo `settings.transcribe_providers`; thiếu key → `None`.

    `transcriber`: client Whisper theo mảnh đã tạo sẵn (test, hoặc caller truyền vào) — khi có thì
    Whisper không cần `OPENAI_API_KEY`.
    """
    from vietsub.asr_providers import AssemblyAIProvider, DeepgramProvider, RevAiProvider, WhisperProvider

    common = {"timeout": settings.transcribe_timeout_seconds,
              "max_attempts": settings.transcribe_max_attempts, "sleep": sleep}
    http_classes = {"deepgram": DeepgramProvider, "revai": RevAiProvider, "assemblyai": AssemblyAIProvider}
    out: dict[str, TranscribeProvider | None] = {}
    for name in settings.transcribe_providers:
        key = settings.provider_key(name)
        if name == "whisper":
            out[name] = (WhisperProvider(key, model=settings.transcribe_model, tools=tools,
                                         download=download, chunk_seconds=settings.audio_chunk_seconds,
                                         transcriber=transcriber, **common)
                         if key or transcriber is not None else None)
        else:
            out[name] = (http_classes[name](key, max_words=settings.sentence_max_words, http=http,
                                            **common)
                         if key else None)
    return out


def transcribe_with_fallback(
    order: Sequence[str],
    providers: Mapping[str, TranscribeProvider | None],
    *,
    prepare_audio: Callable[[], Path],
    ctx: ProviderContext,
) -> SelectionOutcome:
    """Thử lần lượt theo `order`. `prepare_audio` (tải + chuẩn hoá `full.ogg`) chỉ được gọi khi
    có ít nhất một dịch vụ có key."""
    skipped: list[SkippedTranscriber] = []
    details: dict[str, str] = {}
    available = [name for name in order if providers.get(name) is not None]
    if not available:
        names = ", ".join(dict.fromkeys(PROVIDER_KEY_ENV[n] for n in order))
        raise TranscriptionError(
            "Chưa cấu hình key cho dịch vụ transcription nào trong VIETSUB_TRANSCRIBE_PROVIDERS "
            f"({', '.join(order)}) — nhập key ở tab \"Dịch vụ AI\" trong popup, hoặc đặt ít nhất một "
            f"trong các biến: {names} (server/.env)."
        )
    full_audio = prepare_audio()
    for name in order:
        provider = providers.get(name)
        if provider is None:
            skipped.append(SkippedTranscriber(provider=name, reason="missing_key"))
            log.info("Bỏ qua %s: %s (%s).", name, REASON_TEXT["missing_key"], PROVIDER_KEY_ENV[name])
            continue
        try:
            result = provider.transcribe(full_audio, ctx)
        except ProviderUnavailable as exc:
            skipped.append(SkippedTranscriber(provider=name, reason=exc.reason))
            details[name] = exc.detail
            log.warning("Bỏ qua %s: %s%s → chuyển dịch vụ kế tiếp.", name, REASON_TEXT[exc.reason],
                        f" ({exc.detail})" if exc.detail else "")
            continue
        if skipped:
            log.info("Chép lời bằng %s (đã bỏ qua: %s).", result.name,
                     ", ".join(f"{s.provider}: {s.reason}" for s in skipped))
        return SelectionOutcome(result=result, skipped=skipped)
    lines = "; ".join(
        f"{s.provider}: {REASON_TEXT[s.reason]}" + (f" ({details[s.provider]})" if details.get(s.provider) else "")
        for s in skipped
    )
    raise TranscriptionError(f"Không dịch vụ transcription nào dùng được — {lines}.")
