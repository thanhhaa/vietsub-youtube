"""Báo cáo kiểm tra và các thao tác trả phí của bảng Kiểm tra (design D20, D31, D33, D34).

- `build_report`: báo cáo theo glossary ghi đè, danh sách cho phép và trạng thái bỏ qua hiện hành;
  chỉ đọc, không gọi dịch vụ trả phí.
- `retranslate`: dịch lại các câu đã chọn (job `retranslate`).
- `suggest`: gợi ý nghĩa cho cụm tiếng Anh (job `suggest`), không ghi file nào ngoài `meta.json`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from vietsub import cloud
from vietsub.cache import StepKeys, VideoCache
from vietsub.config import Settings
from vietsub.cost import CostTracker, Pricing, load_pricing, token_cost
from vietsub.glossary import Overrides, find_terms, load_overrides, merge_glossary
from vietsub.jobs import RunCallbacks
from vietsub.llm import LLMClient, Message
from vietsub.models import (
    GlossaryEntry,
    GlossaryLLMResult,
    GlossaryTerm,
    ReviewEstimate,
    ReviewReport,
    Sentence,
    TranslationWarning,
    Usage,
    VideoResult,
)
from vietsub.pipeline import load_translation, translate_config, update_review_meta, write_outputs
from vietsub.resegment import CueLayout, build_cues
from vietsub.translate import Notes, TranslationError, Translator, script_note
from vietsub.validate import (
    BUILTIN_ALLOW,
    compute_review,
    compute_warnings,
    find_conflicts,
    gloss_issues,
    load_allowlist,
)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
SUGGEST_PROMPT = PROMPTS_DIR / "suggest_meaning.md"
MAX_EXAMPLES = 3
MAX_PHRASES = 20


class NotTranslated(LookupError):
    """Video chưa có `cues.json` (404)."""


@dataclass
class VideoContext:
    cache: VideoCache
    sentences: list[Sentence]
    translations: dict[int, str]
    glossary: list[GlossaryEntry]
    summary: str
    overrides: Overrides
    allow: frozenset[str]  # BUILTIN_ALLOW ∪ file người dùng
    user_allow: frozenset[str] = frozenset()  # chỉ file người dùng (D44)


def load_context(settings: Settings, video_id: str) -> VideoContext:
    """Dữ liệu cache của video + glossary ghi đè và danh sách cho phép hiện hành (chỉ đọc).

    File ghi đè/danh sách cho phép hỏng → `OverridesError`/`AllowlistError` (kèm vị trí)."""
    cache = VideoCache(settings.cache_dir, video_id)
    if not cache.step_path("cues").exists():
        raise NotTranslated(f"Video {video_id} chưa có phụ đề")
    overrides = load_overrides(settings.overrides_path)
    user_allow = load_allowlist(settings.allowlist_path)
    sentences = [Sentence.model_validate(x) for x in cache.read_step("sentences")]
    llm = GlossaryLLMResult.model_validate(cache.read_step("glossary_llm"))
    glossary = merge_glossary(llm.terms, overrides.terms, texts=[s.text for s in sentences],
                              excluded=overrides.excluded)
    return VideoContext(cache, sentences, load_translation(cache), glossary, llm.summary,
                        overrides, BUILTIN_ALLOW | user_allow, user_allow)


# ---------------------------------------------------------------------------
# Báo cáo (D20, D31)
# ---------------------------------------------------------------------------


def suggest_prompt_text() -> str:
    return SUGGEST_PROMPT.read_text(encoding="utf-8")


def estimate(settings: Settings, ctx: VideoContext, pricing: Pricing | None = None) -> ReviewEstimate:
    """Chi phí ước tính (D31): dịch lại = chi phí bước `translation` / số câu × 2; gợi ý = cỡ prompt
    cố định (prompt + tóm tắt + glossary, ~3 ký tự/token) + mỗi cụm vài câu ví dụ."""
    pricing = pricing or load_pricing()
    model = settings.translate_model
    meta = ctx.cache.load_meta()
    usage = meta.step_usage.get("translation") or Usage(
        tokens_in=meta.tokens_in, tokens_cached=meta.tokens_cached, tokens_out=meta.tokens_out)
    per_sentence = token_cost(usage, model, pricing) / max(1, len(ctx.sentences)) * 2
    fixed_chars = len(suggest_prompt_text()) + len(ctx.summary) + sum(
        len(g.en) + len(g.vi) + 5 for g in ctx.glossary)
    base = token_cost(Usage(tokens_in=fixed_chars // 3, tokens_out=300), model, pricing)
    per_phrase = token_cost(Usage(tokens_in=200, tokens_out=150), model, pricing)
    return ReviewEstimate(retranslate_per_sentence_usd=round(per_sentence, 6),
                          suggest_base_usd=round(base, 6), suggest_per_phrase_usd=round(per_phrase, 6))


def report_from_context(settings: Settings, video_id: str, ctx: VideoContext) -> ReviewReport:
    warnings = compute_warnings(ctx.sentences, ctx.translations, ctx.glossary,
                                settings.min_length_ratio, allow=ctx.allow,
                                excluded=ctx.overrides.excluded)
    report = compute_review(video_id, ctx.sentences, ctx.translations, ctx.glossary,
                            warnings=warnings,
                            glossary_warnings=gloss_issues(ctx.glossary, ctx.allow),
                            ignored=ctx.cache.load_ignored())
    excluded = {" ".join(e.split()).lower() for e in ctx.overrides.excluded}
    report.allowlist = sorted(ctx.user_allow)
    report.builtin_allow = sorted(BUILTIN_ALLOW)
    report.excluded = sorted(excluded)
    report.conflicts = find_conflicts(ctx.user_allow, excluded)
    return report


def build_report(settings: Settings, video_id: str, pricing: Pricing | None = None) -> ReviewReport:
    """Báo cáo kiểm tra tính tại thời điểm yêu cầu — không ghi file, không gọi mô hình."""
    ctx = load_context(settings, video_id)
    report = report_from_context(settings, video_id, ctx)
    report.estimate = estimate(settings, ctx, pricing)
    return report


# ---------------------------------------------------------------------------
# Dịch lại câu đã chọn (D33)
# ---------------------------------------------------------------------------


def _quoted(items: Sequence[str]) -> str:
    return ", ".join(f"«{x}»" for x in items)


def retranslate_notes(warnings: Sequence[TranslationWarning]) -> dict[int, list[str]]:
    """Lời nhắc theo vấn đề hiện hành của từng câu (D33)."""
    notes: dict[int, list[str]] = {}
    for w in warnings:
        if w.type == "english_word":
            line = (f"bản trước giữ từ tiếng Anh {_quoted(w.words or [])}: dịch các từ này sang "
                    "tiếng Việt (chỉ giữ tiếng Anh thuật ngữ trong `terms` và tên riêng)")
        elif w.type == "foreign_script":
            line = script_note(w.words or [])
        elif w.type == "speaker_label":
            line = f"giữ nhãn người nói «{w.label}» ở đầu câu"
        elif w.type == "missing_term":
            line = f"giữ nguyên văn tiếng Anh {_quoted(w.terms or [])}"
        else:
            line = "bản trước có thể thiếu ý, dịch đủ mọi ý của câu gốc"
        notes.setdefault(w.id, []).append(line)
    return notes


def _client(settings: Settings, llm: LLMClient | None) -> LLMClient:
    if llm is not None:
        return llm
    from vietsub.llm import OpenAILLM

    return OpenAILLM(settings.require_api_key())


def _noop_callbacks() -> RunCallbacks:
    return RunCallbacks(on_progress=lambda stage, p: None, on_cost=lambda c: None)


def retranslate(
    settings: Settings,
    video_id: str,
    ids: Sequence[int],
    cb: RunCallbacks | None = None,
    *,
    llm: LLMClient | None = None,
    pricing: Pricing | None = None,
) -> float:
    """Dịch lại riêng các câu `ids` với cùng ngữ cảnh như lần đầu (D33). Trả chi phí của lần này.

    Mỗi cụm thành công ghi ngay vào `translation.json`; cụm lỗi giữ bản cũ và job báo lỗi nêu câu.
    Sau đó (kể cả khi lỗi giữa chừng) cảnh báo, cue, SRT và khoá bước `cues` được cập nhật.
    """
    cb = cb or _noop_callbacks()
    ctx = load_context(settings, video_id)
    known = {s.id for s in ctx.sentences}
    chosen_ids = set(ids)
    if not chosen_ids or chosen_ids - known:
        raise ValueError(f"Id câu không hợp lệ: {sorted(chosen_ids - known) or 'danh sách rỗng'}")
    cache = ctx.cache
    meta = cache.load_meta()
    tracker = CostTracker(meta, model=settings.translate_model,
                          transcribe_model=settings.transcribe_model, pricing=pricing)
    run = Usage()
    translations = dict(ctx.translations)
    chosen = [s for s in ctx.sentences if s.id in chosen_ids]
    done = 0

    def run_cost() -> float:
        return round(token_cost(run, settings.translate_model, tracker.pricing), 6)

    def save_chunk(result: dict[int, str]) -> None:
        nonlocal done
        translations.update(result)
        cache.write_step("translation", {str(k): translations[k] for k in sorted(translations)})
        done += len(result)
        cb.on_progress("retranslate", done / len(chosen))

    def add_usage(usage: Usage) -> None:
        nonlocal run
        meta.step_usage["translation"] = meta.step_usage.get("translation", Usage()) + usage
        run = run + usage
        tracker.add_usage(usage)
        cache.save_meta(meta)
        cb.on_cost(run_cost())

    warnings = compute_warnings(chosen, translations, ctx.glossary, settings.min_length_ratio,
                                allow=ctx.allow, excluded=ctx.overrides.excluded)
    notes: Notes = retranslate_notes(warnings)
    translator = Translator(
        client=_client(settings, llm), config=translate_config(settings, video_id),
        sentences=ctx.sentences, glossary=ctx.glossary, summary=ctx.summary,
        on_chunk=save_chunk, on_usage=add_usage,
    )
    cb.on_progress("retranslate", 0.0)
    error: TranslationError | None = None
    try:
        translator.translate_selected(chosen, notes)
    except TranslationError as exc:
        error = exc

    update_review_meta(meta, cache, settings, ctx.sentences, translations, ctx.glossary,
                       ctx.overrides, ctx.allow)
    layout = CueLayout(settings.cue_max_lines, settings.cue_max_chars_per_line,
                       settings.cue_min_seconds, settings.cue_linger_seconds)
    cues = build_cues(ctx.sentences, translations, ctx.glossary, layout)
    meta.step_keys["cues"] = StepKeys(settings, cache)["cues"]  # pipeline không coi cue là cũ
    result = VideoResult(video_id=video_id, glossary=ctx.glossary, cues=cues, meta=meta)
    write_outputs(cache, result, settings.cue_max_chars_per_line, ctx.glossary,
                  export_dir=settings.export_dir)
    cache.save_meta(meta)
    # kết quả đã vào cache (kể cả khi lỗi một phần) → đồng bộ trước khi báo lỗi (D88)
    cloud.sync_after_write(settings, video_id)
    if error is not None:
        raise error
    return run_cost()


# ---------------------------------------------------------------------------
# Gợi ý nghĩa (D34)
# ---------------------------------------------------------------------------


class _SuggestItem(BaseModel):
    en: str
    vi: str


class SuggestOut(BaseModel):
    """Schema Structured Outputs của gợi ý nghĩa: `{"items":[{"en","vi"}]}`."""

    items: list[_SuggestItem]


def _examples(phrase: str, ctx: VideoContext) -> list[str]:
    probe = [GlossaryTerm(en=phrase, vi="-")]
    found = [s.text for s in ctx.sentences if find_terms(s.text, probe)][:MAX_EXAMPLES]
    if found:
        return found
    return [f"(câu VI) {vi}" for _, vi in sorted(ctx.translations.items())
            if find_terms(vi, probe)][:MAX_EXAMPLES]


def build_suggest_messages(phrases: Sequence[str], ctx: VideoContext) -> list[Message]:
    lines = [f"- {g.en} — {g.vi}" for g in ctx.glossary] or ["(không có)"]
    blocks = []
    for phrase in phrases:
        ex = _examples(phrase, ctx)
        blocks.append(f"### {phrase}\n" + ("\n".join(f"- {t}" for t in ex) if ex else "(không có câu ví dụ)"))
    user = (f"## Tóm tắt video\n{ctx.summary.strip()}\n\n## Glossary hiện có\n" + "\n".join(lines)
            + "\n\n## Cụm cần gợi ý nghĩa\n\n" + "\n\n".join(blocks))
    return [{"role": "developer", "content": suggest_prompt_text()},
            {"role": "user", "content": user}]


def suggest(
    settings: Settings,
    video_id: str,
    phrases: Sequence[str],
    cb: RunCallbacks | None = None,
    *,
    llm: LLMClient | None = None,
    pricing: Pricing | None = None,
) -> tuple[float, dict[str, Any]]:
    """Gọi mô hình một lần gợi ý nghĩa cho các cụm (D34). Không ghi glossary hay file ghi đè;
    token cộng vào `meta.step_usage["review"]`. Mỗi gợi ý kèm vấn đề nghĩa (`gloss_issues`)."""
    cb = cb or _noop_callbacks()
    clean = list(dict.fromkeys(" ".join(p.split()) for p in phrases if p.strip()))
    if not clean or len(clean) > MAX_PHRASES:
        raise ValueError(f"Cần 1–{MAX_PHRASES} cụm không rỗng")
    ctx = load_context(settings, video_id)
    cache = ctx.cache
    meta = cache.load_meta()
    tracker = CostTracker(meta, model=settings.translate_model,
                          transcribe_model=settings.transcribe_model, pricing=pricing)
    cb.on_progress("suggest", 0.0)
    out, usage = _client(settings, llm).parse(
        model=settings.translate_model, messages=build_suggest_messages(clean, ctx),
        schema=SuggestOut, reasoning_effort=settings.reasoning_effort,
    )
    meta.step_usage["review"] = meta.step_usage.get("review", Usage()) + usage
    tracker.add_usage(usage)
    cache.save_meta(meta)
    cost = round(token_cost(usage, settings.translate_model, tracker.pricing), 6)
    cb.on_cost(cost)

    got = {i.en.strip().lower(): " ".join(i.vi.split()) for i in out.items}
    items: list[dict[str, Any]] = []
    for phrase in clean:
        vi = got.get(phrase.lower(), "")
        if not vi:
            continue
        others = [g for g in ctx.glossary if g.en.lower() != phrase.lower()]
        issues = [g for g in gloss_issues([*others, GlossaryTerm(en=phrase, vi=vi)], ctx.allow)
                  if g.term == phrase]
        items.append({"en": phrase, "vi": vi,
                      "reasons": list(issues[0].reasons) if issues else [],
                      "words": issues[0].words if issues else []})
    if not items:
        raise RuntimeError("Mô hình không trả nghĩa gợi ý nào hợp lệ")
    cb.on_progress("suggest", 1.0)
    return cost, {"items": items}

