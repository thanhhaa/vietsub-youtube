"""Renderer `review.md` — chỉ đọc cache, không gọi dịch vụ nào (design D18, task 5.4).

Glossary ghi đè được trộn TẠI THỜI ĐIỂM RENDER; thuật ngữ của câu lấy bằng `find_terms`
trên câu EN; cảnh báo tính lại bằng hàm thuần của `validate.py`.
"""

from __future__ import annotations

from pathlib import Path

from vietsub.cache import VideoCache, atomic_write_text
from vietsub.config import Settings
from vietsub.glossary import find_terms, load_overrides, merge_glossary
from vietsub.models import GlossaryEntry, GlossaryLLMResult, Meta, Sentence, TranslationWarning
from vietsub.pipeline import load_translation
from vietsub.translate import format_ts
from vietsub.validate import compute_warnings

UNTRANSLATED = "chưa dịch"


class ReviewError(RuntimeError):
    pass


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _warning_text(w: TranslationWarning) -> str:
    if w.type == "missing_term":
        return "thiếu thuật ngữ: " + ", ".join(f'"{t}"' for t in (w.terms or []))
    return f"tỉ lệ độ dài VI/EN {w.ratio:.2f}"


def render_review_text(
    video_id: str,
    meta: Meta,
    sentences: list[Sentence],
    translations: dict[int, str],
    glossary: list[GlossaryEntry],
    summary: str | None,
    min_length_ratio: float,
) -> str:
    warnings = compute_warnings(sentences, translations, glossary, min_length_ratio)
    by_id: dict[int, list[TranslationWarning]] = {}
    for w in warnings:
        by_id.setdefault(w.id, []).append(w)
    translated = sum(1 for s in sentences if s.id in translations)
    n_missing = sum(1 for w in warnings if w.type == "missing_term")
    n_ratio = sum(1 for w in warnings if w.type == "length_ratio")

    out: list[str] = [
        f"# Review: {meta.title or video_id}",
        "",
        f"- Video: https://www.youtube.com/watch?v={video_id}",
        f"- Nguồn transcript: {meta.source or '?'}"
        + (f" ({meta.source_lang})" if meta.source_lang else ""),
        f"- Model: {meta.model or '?'} · pipeline_version {meta.pipeline_version}",
        f"- Câu đã dịch: {translated}/{len(sentences)}",
        f"- Cảnh báo: {n_missing} câu thiếu thuật ngữ, {n_ratio} câu có tỉ lệ độ dài thấp "
        f"(< {min_length_ratio})",
        "",
        "## Chi phí",
        "",
        "| tokens_in | tokens_cached | tokens_out | audio_minutes | cost_usd |",
        "|---:|---:|---:|---:|---:|",
        f"| {meta.tokens_in} | {meta.tokens_cached} | {meta.tokens_out} | "
        f"{meta.audio_minutes:.2f} | ${meta.cost_usd:.4f} |",
        "",
    ]
    if summary:
        out += ["## Tóm tắt", "", summary, ""]

    out += [
        f"## Glossary ({len(glossary)} mục)",
        "",
        "| Thuật ngữ | Nghĩa | Biến thể | Nguồn |",
        "|---|---|---|---|",
    ]
    for g in glossary:
        out.append(
            f"| {_cell(g.en)} | {_cell(g.vi)} | {_cell(', '.join(g.aliases))} | {g.source} |"
        )

    out += [
        "",
        "## Đối chiếu theo câu",
        "",
        "| id | Bắt đầu | EN | VI | Thuật ngữ | Cảnh báo |",
        "|---:|---|---|---|---|---|",
    ]
    for s in sentences:
        vi = translations.get(s.id)
        terms = ", ".join(find_terms(s.text, glossary))
        notes = "; ".join(_warning_text(w) for w in by_id.get(s.id, []))
        out.append(
            f"| {s.id} | {format_ts(s.start)} | {_cell(s.text)} | "
            f"{_cell(vi) if vi is not None else '**' + UNTRANSLATED + '**'} | "
            f"{_cell(terms)} | {_cell(notes)} |"
        )
    return "\n".join(out) + "\n"


def render_review(settings: Settings, video_id: str) -> Path:
    cache = VideoCache(settings.cache_dir, video_id)
    if not cache.step_path("sentences").exists():
        raise ReviewError(
            f"Video {video_id} chưa có dữ liệu trong cache ({cache.dir}); chạy `vietsub run` trước."
        )
    meta = cache.load_meta()
    sentences = [Sentence.model_validate(s) for s in cache.read_step("sentences")]
    glossary_llm = (
        GlossaryLLMResult.model_validate(cache.read_step("glossary_llm"))
        if cache.step_path("glossary_llm").exists()
        else None
    )
    overrides = load_overrides(settings.overrides_path)
    glossary = merge_glossary(
        glossary_llm.terms if glossary_llm else [],
        overrides.terms,
        texts=[s.text for s in sentences],
        excluded=overrides.excluded,
    )
    text = render_review_text(
        video_id,
        meta,
        sentences,
        load_translation(cache),
        glossary,
        glossary_llm.summary if glossary_llm else None,
        settings.min_length_ratio,
    )
    atomic_write_text(cache.review_path, text)
    return cache.review_path
