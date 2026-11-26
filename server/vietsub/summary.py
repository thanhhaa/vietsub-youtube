"""Bước `summary` (design D114, D115): một lần gọi mô hình trên toàn transcript, trả về tóm tắt chủ đề
và danh sách thuật ngữ giữ nguyên tự động (`{en, aliases, reading}`, không nghĩa).

Không đọc dữ liệu thuật ngữ của phiên bản trước (D121).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from vietsub.llm import LLMClient, Message
from vietsub.models import KeepTerm, SummaryResult, Usage

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
SUMMARY_PROMPT = PROMPTS_DIR / "summary.md"


class _KeepTermOut(BaseModel):
    en: str = Field(description="Dạng chuẩn, số ít của thuật ngữ")
    aliases: list[str] = Field(description="Cách viết khác của cùng thuật ngữ có trong transcript")
    reading: str = Field(description="Phiên âm IPA giọng Anh, không kèm dấu /")


class SummaryOut(BaseModel):
    """Schema Structured Outputs của bước `summary`."""

    summary: str
    keep_terms: list[_KeepTermOut]


def summary_prompt_text() -> str:
    return SUMMARY_PROMPT.read_text(encoding="utf-8")


def build_summary_messages(transcript: str, title: str | None = None) -> list[Message]:
    header = f"Tiêu đề video: {title}\n\n" if title else ""
    return [
        {"role": "developer", "content": summary_prompt_text()},
        {"role": "user", "content": f"{header}## Transcript\n{transcript}"},
    ]


def clean_keep_terms(items: list[_KeepTermOut]) -> list[KeepTerm]:
    """Bỏ mục rỗng/trùng (so chữ thường), alias rỗng hoặc trùng `en`, dấu `/` bao quanh phiên âm."""
    terms: list[KeepTerm] = []
    seen: set[str] = set()
    for t in items:
        en = " ".join(t.en.split())
        if not en or en.lower() in seen:
            continue
        seen.add(en.lower())
        aliases = list(dict.fromkeys(
            a.strip() for a in t.aliases if a.strip() and a.strip().lower() != en.lower()))
        terms.append(KeepTerm(en=en, aliases=aliases, reading=t.reading.strip().strip("/").strip()))
    return terms


def generate_summary(
    client: LLMClient,
    *,
    model: str,
    reasoning_effort: str,
    transcript: str,
    title: str | None = None,
) -> tuple[SummaryResult, Usage]:
    out, usage = client.parse(
        model=model,
        messages=build_summary_messages(transcript, title),
        schema=SummaryOut,
        reasoning_effort=reasoning_effort,
    )
    return SummaryResult(summary=out.summary.strip(), keep_terms=clean_keep_terms(out.keep_terms)), usage
