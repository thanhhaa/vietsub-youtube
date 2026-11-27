"""Tra từ trên phụ đề (design D110, D119, D126).

Một lần gọi mô hình với Structured Outputs `{lemma, reading, part_of_speech, meaning}`, gửi kèm nguyên câu EN
làm ngữ cảnh. Timeout 20 giây, không retry. Chi phí không ghi vào `meta.json` của video nào.
Lỗi đổi thành mã `no_key | invalid_key | quota | rate_limit | timeout | bad_response`; thông báo
không bao giờ chứa key.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vietsub.llm import LLMClient, LLMError, Message

log = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
LOOKUP_PROMPT = PROMPTS_DIR / "lookup.md"
LOOKUP_TIMEOUT_SECONDS = 20.0
# Mức suy luận thấp nhất (D110). Model không nhận "none" (model cũ) thì dùng "low" — không phải retry
# vì request đầu bị từ chối trước khi chạy.
REASONING_EFFORTS: tuple[str, ...] = ("none", "low")

# D119: thêm ngôn ngữ đích = thêm một dòng; thêm ngôn ngữ nguồn = thêm hệ phiên âm.
TARGET_LANGS: dict[str, str] = {"vi": "tiếng Việt"}
READING_SYSTEMS: dict[str, str] = {"en": "IPA giọng Anh (British English)"}

ErrorCode = Literal["no_key", "invalid_key", "quota", "rate_limit", "timeout", "bad_response"]
NO_CREDIT = frozenset({
    "credit_balance_exhausted", "insufficient_quota",
    "organization_spend_limit_exceeded", "project_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
})


class LookupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=100)
    sentence: str = Field(min_length=1, max_length=1000)
    src: Literal["en"] = "en"
    tgt: Literal["vi"] = "vi"
    model: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9._:\-]*$")


class LookupOut(BaseModel):
    """Schema Structured Outputs của tra từ."""

    lemma: str = Field(description="Dạng gốc: danh từ số ít, động từ nguyên mẫu, cụm động từ giữ cả cụm")
    reading: str = Field(description="Phiên âm theo hệ của ngôn ngữ nguồn (tiếng Anh: IPA giọng Anh), không kèm /")
    part_of_speech: str = Field(description="Từ loại viết tắt tiếng Anh: n, v, adj, adv, phr v, prep, abbr…")
    meaning: str = Field(description="Nghĩa ngắn theo ngữ cảnh câu, bằng ngôn ngữ đích, tối đa 12 từ")


class LookupResult(BaseModel):
    text: str
    lemma: str
    reading: str
    part_of_speech: str
    meaning: str
    src: str
    tgt: str
    model: str


class WordLookupError(RuntimeError):
    """Tra từ lỗi; `code` là mã trả cho extension."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: ErrorCode = code


MESSAGES: dict[str, str] = {
    "no_key": "Chưa có key OpenAI: nhập ở tab \"Dịch vụ AI\" trong popup hoặc đặt OPENAI_API_KEY trong server/.env.",
    "invalid_key": "Key OpenAI sai hoặc đã bị thu hồi.",
    "quota": "Tài khoản OpenAI hết credit hoặc vượt hạn mức chi tiêu.",
    "rate_limit": "OpenAI đang giới hạn tốc độ, thử lại sau ít giây.",
    "timeout": "OpenAI không trả lời kịp (quá 20 giây) hoặc lỗi mạng.",
    "bad_response": "Mô hình trả kết quả không đúng dạng.",
}


def lookup_prompt_text(tgt: str, src: str) -> str:
    return (LOOKUP_PROMPT.read_text(encoding="utf-8")
            .replace("{target_name}", TARGET_LANGS[tgt])
            .replace("{reading_system}", READING_SYSTEMS[src]))


def build_lookup_messages(req: LookupRequest) -> list[Message]:
    text = " ".join(req.text.split())
    sentence = " ".join(req.sentence.split())
    return [
        {"role": "developer", "content": lookup_prompt_text(req.tgt, req.src)},
        {"role": "user", "content": f"Chọn: {text}\nCâu: {sentence}"},
    ]


def _clean(value: str) -> str:
    return " ".join(value.split())


def classify_error(exc: BaseException) -> ErrorCode | None:
    """Lỗi của SDK OpenAI → mã tra từ; không thuộc loại nào → `None`."""
    import openai

    if isinstance(exc, openai.AuthenticationError | openai.PermissionDeniedError):
        return "invalid_key"
    if isinstance(exc, openai.RateLimitError):
        code = str(getattr(exc, "code", None) or "")
        kind = str(getattr(exc, "type", None) or "")
        return "quota" if code in NO_CREDIT or kind in NO_CREDIT else "rate_limit"
    if isinstance(exc, openai.APIConnectionError):  # gồm cả APITimeoutError
        return "timeout"
    if isinstance(exc, LLMError | ValidationError):
        return "bad_response"
    return None


def _effort_rejected(exc: BaseException) -> bool:
    import openai

    return isinstance(exc, openai.BadRequestError) and "reasoning" in str(exc).lower()


def lookup(
    req: LookupRequest,
    *,
    api_key: str | None,
    default_model: str,
    client_factory: Callable[[str], LLMClient],
) -> LookupResult:
    if not api_key:
        raise WordLookupError("no_key", MESSAGES["no_key"])
    model = (req.model or "").strip() or default_model
    client = client_factory(api_key)
    messages = build_lookup_messages(req)
    out: LookupOut | None = None
    for effort in REASONING_EFFORTS:
        try:
            out, _usage = client.parse(model=model, messages=messages, schema=LookupOut, reasoning_effort=effort)
            break
        except Exception as exc:  # noqa: BLE001 — đổi thành mã lỗi, không để lộ chi tiết SDK
            if _effort_rejected(exc) and effort != REASONING_EFFORTS[-1]:
                continue
            code = classify_error(exc) or "bad_response"
            log.warning("Tra từ lỗi (%s): %s", code, type(exc).__name__)
            raise WordLookupError(code, MESSAGES[code]) from None
    assert out is not None
    result = LookupResult(
        text=_clean(req.text), lemma=_clean(out.lemma), reading=_clean(out.reading).strip("/").strip(),
        part_of_speech=_clean(out.part_of_speech), meaning=_clean(out.meaning),
        src=req.src, tgt=req.tgt, model=model,
    )
    if not result.meaning or not result.lemma:
        raise WordLookupError("bad_response", MESSAGES["bad_response"])
    return result
