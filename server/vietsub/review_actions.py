"""Báo cáo kiểm tra và thao tác trả phí của bảng Kiểm tra (design D20, D31, D33, D115, D116).

- `build_report`: báo cáo theo danh sách cho phép, danh sách tự động của video và trạng thái bỏ
  qua hiện hành; chỉ đọc, không gọi dịch vụ trả phí.
- `retranslate`: dịch lại các câu đã chọn (job `retranslate`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from vietsub import cloud
from vietsub.cache import StepKeys, VideoCache
from vietsub.config import Settings
from vietsub.cost import CostTracker, Pricing, load_pricing, token_cost
from vietsub.jobs import RunCallbacks
from vietsub.llm import LLMClient
from vietsub.models import (
    KeepTerm,
    ReviewEstimate,
    ReviewReport,
    Sentence,
    TranslationWarning,
    Usage,
    VideoResult,
)
from vietsub.pipeline import (
    load_summary,
    load_translation,
    translate_config,
    update_review_meta,
    write_outputs,
)
from vietsub.resegment import CueLayout, build_cues
from vietsub.terms import keep_list
from vietsub.translate import Notes, TranslationError, Translator, script_note
from vietsub.validate import BUILTIN_ALLOW, compute_review, compute_warnings, load_allowlist


class NotTranslated(LookupError):
    """Video chưa có `cues.json` (404)."""


@dataclass
class VideoContext:
    cache: VideoCache
    sentences: list[Sentence]
    translations: dict[int, str]
    summary: str
    auto_terms: list[KeepTerm]  # danh sách tự động của video (`summary.json`, D115)
    allow: frozenset[str]  # BUILTIN_ALLOW ∪ file người dùng
    user_allow: frozenset[str] = frozenset()  # chỉ file người dùng

    @property
    def keep_terms(self) -> list[KeepTerm]:
        """Danh sách giữ nguyên dùng khi dịch lại: tự động ∪ danh sách cho phép (D115)."""
        return keep_list(self.auto_terms, self.user_allow)


def load_context(settings: Settings, video_id: str) -> VideoContext:
    """Dữ liệu cache của video + danh sách cho phép hiện hành (chỉ đọc).

    Cache cũ không có `summary.json` (D121) → tóm tắt rỗng, danh sách tự động rỗng. File danh sách
    cho phép hỏng → `AllowlistError` (kèm vị trí)."""
    cache = VideoCache(settings.cache_dir, video_id)
    if not cache.step_path("cues").exists():
        raise NotTranslated(f"Video {video_id} chưa có phụ đề")
    user_allow = load_allowlist(settings.allowlist_path)
    sentences = [Sentence.model_validate(x) for x in cache.read_step("sentences")]
    summary = load_summary(cache)
    return VideoContext(cache, sentences, load_translation(cache),
                        summary.summary if summary else "",
                        list(summary.keep_terms) if summary else [],
                        BUILTIN_ALLOW | user_allow, user_allow)


# ---------------------------------------------------------------------------
# Báo cáo (D20, D31)
# ---------------------------------------------------------------------------


def estimate(settings: Settings, ctx: VideoContext, pricing: Pricing | None = None) -> ReviewEstimate:
    """Chi phí ước tính (D31): dịch lại = chi phí bước `translation` / số câu × 2."""
    pricing = pricing or load_pricing()
    model = settings.translate_model
    meta = ctx.cache.load_meta()
    usage = meta.step_usage.get("translation") or Usage(
        tokens_in=meta.tokens_in, tokens_cached=meta.tokens_cached, tokens_out=meta.tokens_out)
    per_sentence = token_cost(usage, model, pricing) / max(1, len(ctx.sentences)) * 2
    return ReviewEstimate(retranslate_per_sentence_usd=round(per_sentence, 6))


def report_from_context(settings: Settings, video_id: str, ctx: VideoContext) -> ReviewReport:
    warnings = compute_warnings(ctx.sentences, ctx.translations, ctx.auto_terms,
                                settings.min_length_ratio, allow=ctx.allow)
    report = compute_review(video_id, ctx.sentences, ctx.translations, warnings=warnings,
                            ignored=ctx.cache.load_ignored())
    report.allowlist = sorted(ctx.user_allow)
    report.builtin_allow = sorted(BUILTIN_ALLOW)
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
    if known - ctx.translations.keys():
        # dựng lại cue từ bản dịch thiếu câu sẽ làm trống các câu đó trong phụ đề (fix-job-failure-handling D166)
        raise ValueError("Bản dịch của video chưa đủ câu vì lần làm mới trước bị lỗi. Bấm \"Làm mới\" ở popup để dịch "
                         "xong trước, rồi dịch lại từng câu.")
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

    warnings = compute_warnings(chosen, translations, ctx.auto_terms, settings.min_length_ratio,
                                allow=ctx.allow)
    notes: Notes = retranslate_notes(warnings)
    keep_terms = ctx.keep_terms
    translator = Translator(
        client=_client(settings, llm), config=translate_config(settings, video_id),
        sentences=ctx.sentences, keep_terms=keep_terms, summary=ctx.summary,
        on_chunk=save_chunk, on_usage=add_usage,
    )
    cb.on_progress("retranslate", 0.0)
    error: TranslationError | None = None
    try:
        translator.translate_selected(chosen, notes)
    except TranslationError as exc:
        error = exc

    update_review_meta(meta, cache, settings, ctx.sentences, translations, ctx.auto_terms,
                       ctx.allow)
    layout = CueLayout(settings.cue_max_lines, settings.cue_max_chars_per_line,
                       settings.cue_min_seconds, settings.cue_linger_seconds)
    cues = build_cues(ctx.sentences, translations, keep_terms, layout)
    meta.step_keys["cues"] = StepKeys(settings, cache)["cues"]  # pipeline không coi cue là cũ
    result = VideoResult(video_id=video_id, cues=cues, meta=meta)
    write_outputs(cache, result, settings.cue_max_chars_per_line, keep_terms,
                  export_dir=settings.export_dir)
    cache.save_meta(meta)
    # kết quả đã vào cache (kể cả khi lỗi một phần) → đồng bộ trước khi báo lỗi (D88)
    cloud.sync_after_write(settings, video_id)
    if error is not None:
        raise error
    return run_cost()
