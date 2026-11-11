"""Lượt 2: dịch theo cụm có ngữ cảnh (design D5–D7, task 4.2–4.4).

Prompt dựng theo thứ tự cố định-trước, thay đổi-sau để tận dụng prompt caching:
  [developer: prompts/translate.md] [user: tóm tắt + glossary] [user: ngữ cảnh + câu cần dịch]
Hai message đầu giống hệt nhau giữa mọi cụm của một video.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from vietsub.glossary import locate_terms
from vietsub.llm import LLMClient, LLMError, Message
from vietsub.models import GlossaryTerm, Sentence, Usage
from vietsub.validate import check_chunk, missing_terms

log = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
TRANSLATE_PROMPT = PROMPTS_DIR / "translate.md"


class _ItemOut(BaseModel):
    id: int
    vi: str


class TranslationOut(BaseModel):
    """Schema Structured Outputs của lượt 2: `{"items":[{"id":int,"vi":string}]}`."""

    items: list[_ItemOut]


class TranslationError(RuntimeError):
    """Một cụm nhỏ nhất vẫn không dịch hợp lệ; nêu khoảng thời gian video bị ảnh hưởng."""

    def __init__(self, sentences: Sequence[Sentence], reason: str) -> None:
        self.first_id = sentences[0].id
        self.last_id = sentences[-1].id
        self.start = sentences[0].start
        self.end = sentences[-1].end
        super().__init__(
            f"Không dịch được câu {self.first_id}–{self.last_id} "
            f"({format_ts(self.start)}–{format_ts(self.end)}): {reason}"
        )


def format_ts(seconds: float) -> str:
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


@dataclass(frozen=True)
class TranslateConfig:
    model: str
    reasoning_effort: str
    chunk_size: int = 40
    context_before: int = 5
    context_after: int = 3
    max_retries: int = 2
    min_split_size: int = 5
    term_retries: int = 1
    cache_key: str | None = None


# ---------------------------------------------------------------------------
# Dựng prompt (task 4.2)
# ---------------------------------------------------------------------------


def translate_prompt_text() -> str:
    return TRANSLATE_PROMPT.read_text(encoding="utf-8")


def build_fixed_messages(summary: str, glossary: Sequence[GlossaryTerm]) -> list[Message]:
    lines = [f"- {g.en} — {g.vi}" for g in glossary] or ["(không có)"]
    fixed = f"## Tóm tắt video\n{summary.strip()}\n\n## Glossary\n" + "\n".join(lines)
    return [
        {"role": "developer", "content": translate_prompt_text()},
        {"role": "user", "content": fixed},
    ]


def build_chunk_message(
    chunk: Sequence[Sentence],
    before: Sequence[Sentence],
    after: Sequence[Sentence],
    glossary: Sequence[GlossaryTerm],
    reminders: Mapping[int, Sequence[str]] | None = None,
) -> Message:
    def ctx(items: Sequence[Sentence]) -> str:
        return "\n".join(f"- {s.text}" for s in items) if items else "(không có)"

    payload = [{"id": s.id, "en": s.text, "terms": surface_terms(s.text, glossary)} for s in chunk]
    parts = [
        "## Ngữ cảnh trước (chỉ đọc, không dịch)",
        ctx(before),
        "## Câu cần dịch",
        json.dumps(payload, ensure_ascii=False, indent=1),
        "## Ngữ cảnh sau (chỉ đọc, không dịch)",
        ctx(after),
    ]
    if reminders:
        notes = "\n".join(
            f"- id {i}: bản dịch trước bị thiếu, lần này MUST giữ nguyên văn tiếng Anh "
            + ", ".join(f'"{t}"' for t in terms)
            for i, terms in reminders.items()
        )
        parts += ["## Nhắc lại thuật ngữ bắt buộc", notes]
    return {"role": "user", "content": "\n\n".join(parts)}


def surface_terms(text: str, glossary: Sequence[GlossaryTerm]) -> list[str]:
    """Thuật ngữ của câu theo đúng cách viết trong câu gốc (lần xuất hiện đầu), không trùng."""
    seen: dict[str, str] = {}
    for m in locate_terms(text, glossary):
        seen.setdefault(m.term, text[m.start : m.end])
    return list(seen.values())


def make_chunks(sentences: Sequence[Sentence], size: int) -> list[list[Sentence]]:
    return [list(sentences[i : i + size]) for i in range(0, len(sentences), size)]


# ---------------------------------------------------------------------------
# Dịch (task 4.3, 4.4)
# ---------------------------------------------------------------------------


OnChunk = Callable[[dict[int, str]], None]
OnUsage = Callable[[Usage], None]
OnProgress = Callable[[float], None]


@dataclass
class Translator:
    client: LLMClient
    config: TranslateConfig
    sentences: Sequence[Sentence]
    glossary: Sequence[GlossaryTerm]
    summary: str
    on_chunk: OnChunk
    on_usage: OnUsage
    on_progress: OnProgress | None = None

    def __post_init__(self) -> None:
        self._index = {s.id: i for i, s in enumerate(self.sentences)}
        self._fixed = build_fixed_messages(self.summary, self.glossary)
        # Chỉ thuật ngữ đã chốt mới được dịch lại khi thiếu (D6, chốt sau task 5.6).
        self._override_terms = [g for g in self.glossary if getattr(g, "source", None) == "override"]
        self._done = 0

    def messages_for(
        self, chunk: Sequence[Sentence], reminders: Mapping[int, Sequence[str]] | None = None
    ) -> list[Message]:
        first = self._index[chunk[0].id]
        last = self._index[chunk[-1].id]
        before = self.sentences[max(0, first - self.config.context_before) : first]
        after = self.sentences[last + 1 : last + 1 + self.config.context_after]
        return [*self._fixed, build_chunk_message(chunk, before, after, self.glossary, reminders)]

    def _call(
        self, chunk: Sequence[Sentence], reminders: Mapping[int, Sequence[str]] | None = None
    ) -> tuple[dict[int, str] | None, str]:
        try:
            out, usage = self.client.parse(
                model=self.config.model,
                messages=self.messages_for(chunk, reminders),
                schema=TranslationOut,
                reasoning_effort=self.config.reasoning_effort,
                cache_key=self.config.cache_key,
            )
        except LLMError as exc:
            self.on_usage(exc.usage)
            return None, str(exc)
        self.on_usage(usage)
        pairs = [(item.id, item.vi) for item in out.items]
        problems = check_chunk([s.id for s in chunk], pairs)
        if problems:
            return None, "; ".join(problems)
        return {i: vi.strip() for i, vi in pairs}, ""

    def _translate_chunk(self, chunk: list[Sentence]) -> None:
        reason = ""
        for attempt in range(1 + self.config.max_retries):
            result, reason = self._call(chunk)
            if result is None:
                log.warning(
                    "Cụm câu %d–%d bị từ chối (lần %d): %s",
                    chunk[0].id, chunk[-1].id, attempt + 1, reason,
                )
            if result is not None:
                result = self._retry_missing_terms(chunk, result)
                self.on_chunk(result)
                self._done += len(chunk)
                if self.on_progress:
                    self.on_progress(self._done / max(1, len(self.sentences)))
                return
        if len(chunk) >= 2 * self.config.min_split_size:
            mid = len(chunk) // 2
            self._translate_chunk(chunk[:mid])
            self._translate_chunk(chunk[mid:])
            return
        raise TranslationError(chunk, reason)

    def _missing_override(self, s: Sentence, vi: str) -> list[str]:
        return missing_terms(s.text, vi, self._override_terms) if self._override_terms else []

    def _retry_missing_terms(self, chunk: list[Sentence], result: dict[int, str]) -> dict[int, str]:
        """Gửi lại chung một request các câu của cụm thiếu thuật ngữ override (D6).

        Mỗi câu giữ bản thiếu ít thuật ngữ nhất qua các lần (hoà → bản sau). Lần gửi lại
        không hợp lệ thì bỏ qua, giữ bản đang có — không làm job thất bại.
        """
        best = dict(result)
        by_id = {s.id: s for s in chunk}
        for _ in range(self.config.term_retries):
            missing = {s.id: self._missing_override(s, best[s.id]) for s in chunk}
            missing = {i: t for i, t in missing.items() if t}
            if not missing:
                break
            retry = [by_id[i] for i in sorted(missing, key=lambda i: self._index[i])]
            again, reason = self._call(retry, reminders=missing)
            if again is None:
                log.warning("Dịch lại thuật ngữ cho câu %s bị từ chối: %s", sorted(missing), reason)
                continue
            for i, vi in again.items():
                if len(self._missing_override(by_id[i], vi)) <= len(missing[i]):
                    best[i] = vi
        return best

    def run(self, existing: Mapping[int, str]) -> None:
        """Dịch mọi câu chưa có trong `existing`; cụm đã dịch đủ được bỏ qua."""
        self._done = sum(1 for s in self.sentences if s.id in existing)
        if self.on_progress:
            self.on_progress(self._done / max(1, len(self.sentences)))
        for chunk in make_chunks(self.sentences, self.config.chunk_size):
            todo = [s for s in chunk if s.id not in existing]
            if todo:
                self._translate_chunk(todo)
