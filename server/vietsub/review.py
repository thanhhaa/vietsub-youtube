"""Renderer `review.md` — chỉ đọc cache, không gọi dịch vụ nào (design D18, task 5.4).

Glossary ghi đè và danh sách cho phép được đọc TẠI THỜI ĐIỂM RENDER; thuật ngữ của câu lấy
bằng `find_terms` trên câu EN; cảnh báo tính lại bằng hàm thuần của `validate.py` (D20), mục đã
bỏ qua (`review_state.json`) được ghi "đã bỏ qua".
"""

from __future__ import annotations

from pathlib import Path

from vietsub.cache import VideoCache, atomic_write_text
from vietsub.config import Settings
from vietsub.glossary import find_terms, load_overrides, merge_glossary
from vietsub.models import (
    GlossaryEntry,
    GlossaryLLMResult,
    Meta,
    ReviewIssue,
    Sentence,
)
from vietsub.pipeline import load_translation
from vietsub.translate import format_ts
from vietsub.validate import (
    BUILTIN_ALLOW,
    allowed_words,
    compute_review,
    compute_warnings,
    gloss_issues,
)

UNTRANSLATED = "chưa dịch"


class ReviewError(RuntimeError):
    pass


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


_GLOSS_REASONS = {
    "starts_english": "mở đầu bằng tiếng Anh",
    "english_word": "chứa từ tiếng Anh",
    "self_term": "chứa chính thuật ngữ",
}


def _quoted(items: list[str] | None) -> str:
    return ", ".join(f'"{t}"' for t in (items or []))


def issue_text(issue: ReviewIssue) -> str:
    """Mô tả một vấn đề bằng tiếng Việt (dùng cho `review.md`)."""
    if issue.type == "missing_term":
        text = "thiếu thuật ngữ: " + _quoted(issue.terms)
    elif issue.type == "length_ratio":
        text = f"tỉ lệ độ dài VI/EN {issue.ratio or 0:.2f}"
    elif issue.type == "english_word":
        text = "từ tiếng Anh: " + _quoted(issue.words)
    elif issue.type == "foreign_script":
        text = "chữ ngôn ngữ khác: " + _quoted(issue.words)
    elif issue.type == "speaker_label":
        text = f'mất nhãn người nói "{issue.label}"'
    else:
        text = f"nghĩa glossary {_GLOSS_REASONS.get(issue.reason or '', issue.reason)}"
        if issue.reason != "starts_english" or issue.words:
            text += ": " + _quoted(issue.words)
    return text + (" (đã bỏ qua)" if issue.ignored else "")


_SKIP_REASONS = {
    "missing_key": "chưa có key",
    "auth": "key sai",
    "no_credit": "hết credit",
}


def _transcriber_line(meta: Meta) -> list[str]:
    """Dòng "Dịch vụ transcription" (add-transcribe-providers D103); video không có → không ghi."""
    if not meta.transcriber:
        return []
    line = f"- Dịch vụ transcription: {meta.transcriber}"
    if meta.transcriber_skipped:
        line += " (bỏ qua " + ", ".join(
            f"{s.provider}: {_SKIP_REASONS.get(s.reason, s.reason)}" for s in meta.transcriber_skipped
        ) + ")"
    return [line]


def render_review_text(
    video_id: str,
    meta: Meta,
    sentences: list[Sentence],
    translations: dict[int, str],
    glossary: list[GlossaryEntry],
    summary: str | None,
    min_length_ratio: float,
    *,
    allow: frozenset[str] = BUILTIN_ALLOW,
    excluded: list[str] | None = None,
    ignored: set[str] | None = None,
) -> str:
    warnings = compute_warnings(sentences, translations, glossary, min_length_ratio,
                                allow=allow, excluded=excluded or [])
    report = compute_review(video_id, sentences, translations, glossary, warnings=warnings,
                            glossary_warnings=gloss_issues(glossary, allow),
                            ignored=ignored or set())
    by_id = {row.id: row.issues for row in report.sentences}
    by_term = {row.term: row.issues for row in report.glossary}
    translated = sum(1 for s in sentences if s.id in translations)

    def n_sent(kind: str) -> int:
        return report.counts.get(kind, 0)

    n_gloss = report.counts.get("gloss", 0)

    out: list[str] = [
        f"# Review: {meta.title or video_id}",
        "",
        f"- Video: https://www.youtube.com/watch?v={video_id}",
        f"- Nguồn transcript: {meta.source or '?'}"
        + (f" ({meta.source_lang})" if meta.source_lang else ""),
        *_transcriber_line(meta),
        f"- Model: {meta.model or '?'} · pipeline_version {meta.pipeline_version}",
        f"- Câu đã dịch: {translated}/{len(sentences)}",
        f"- Cảnh báo: {n_sent('missing_term')} câu thiếu thuật ngữ, {n_sent('length_ratio')} câu "
        f"có tỉ lệ độ dài thấp (< {min_length_ratio}), {n_sent('english_word')} câu có từ tiếng "
        f"Anh, {n_sent('foreign_script')} câu có chữ ngôn ngữ khác, {n_sent('speaker_label')} câu "
        f"mất nhãn người nói, {n_gloss} mục glossary có vấn đề nghĩa",
        f"- Mục cần xem (câu, thuật ngữ còn vấn đề chưa bỏ qua): {report.open} · "
        f"mục có vấn đề đã bỏ qua: {report.ignored}",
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
        "| Thuật ngữ | Nghĩa | Biến thể | Nguồn | Vấn đề nghĩa |",
        "|---|---|---|---|---|",
    ]
    for g in glossary:
        problems = "; ".join(issue_text(i) for i in by_term.get(g.en, []))
        out.append(
            f"| {_cell(g.en)} | {_cell(g.vi)} | {_cell(', '.join(g.aliases))} | {g.source} | "
            f"{_cell(problems)} |"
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
        notes = "; ".join(issue_text(i) for i in by_id.get(s.id, []))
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
    allow = allowed_words(settings.allowlist_path)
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
        allow=allow,
        excluded=overrides.excluded,
        ignored=cache.load_ignored(),
    )
    atomic_write_text(cache.review_path, text)
    return cache.review_path
