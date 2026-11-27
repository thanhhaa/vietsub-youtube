"""Renderer `review.md` — chỉ đọc cache, không gọi dịch vụ nào (design D18, task 5.4).

Danh sách cho phép được đọc TẠI THỜI ĐIỂM RENDER; danh sách tự động của video lấy từ
`summary.json` (D115); cảnh báo tính lại bằng hàm thuần của `validate.py` (D20), mục đã bỏ qua
(`review_state.json`) được ghi "đã bỏ qua". Không có cột thuật ngữ (D116).
"""

from __future__ import annotations

from pathlib import Path

from vietsub.cache import VideoCache, atomic_write_text
from vietsub.config import Settings
from vietsub.models import KeepTerm, Meta, ReviewIssue, Sentence
from vietsub.pipeline import load_summary, load_translation
from vietsub.translate import format_ts
from vietsub.validate import BUILTIN_ALLOW, allowed_words, compute_review, compute_warnings

UNTRANSLATED = "chưa dịch"


class ReviewError(RuntimeError):
    pass


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _quoted(items: list[str] | None) -> str:
    return ", ".join(f'"{t}"' for t in (items or []))


def issue_text(issue: ReviewIssue) -> str:
    """Mô tả một vấn đề bằng tiếng Việt (dùng cho `review.md`)."""
    if issue.type == "length_ratio":
        text = f"tỉ lệ độ dài VI/EN {issue.ratio or 0:.2f}"
    elif issue.type == "english_word":
        text = "từ tiếng Anh: " + _quoted(issue.words)
    elif issue.type == "foreign_script":
        text = "chữ ngôn ngữ khác: " + _quoted(issue.words)
    else:
        text = f'mất nhãn người nói "{issue.label}"'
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
    auto_terms: list[KeepTerm],
    summary: str | None,
    min_length_ratio: float,
    *,
    allow: frozenset[str] = BUILTIN_ALLOW,
    ignored: set[str] | None = None,
) -> str:
    warnings = compute_warnings(sentences, translations, auto_terms, min_length_ratio, allow=allow)
    report = compute_review(video_id, sentences, translations, warnings=warnings,
                            ignored=ignored or set())
    by_id = {row.id: row.issues for row in report.sentences}
    translated = sum(1 for s in sentences if s.id in translations)

    def n_sent(kind: str) -> int:
        return report.counts.get(kind, 0)

    out: list[str] = [
        f"# Review: {meta.title or video_id}",
        "",
        f"- Video: https://www.youtube.com/watch?v={video_id}",
        f"- Nguồn transcript: {meta.source or '?'}"
        + (f" ({meta.source_lang})" if meta.source_lang else ""),
        *_transcriber_line(meta),
        f"- Model: {meta.model or '?'} · pipeline_version {meta.pipeline_version}",
        f"- Câu đã dịch: {translated}/{len(sentences)}",
        f"- Cảnh báo: {n_sent('length_ratio')} câu có tỉ lệ độ dài thấp (< {min_length_ratio}), "
        f"{n_sent('english_word')} câu có từ tiếng Anh, {n_sent('foreign_script')} câu có chữ "
        f"ngôn ngữ khác, {n_sent('speaker_label')} câu mất nhãn người nói",
        f"- Câu cần xem (còn vấn đề chưa bỏ qua): {report.open} · "
        f"câu có vấn đề đã bỏ qua: {report.ignored}",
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
        "## Đối chiếu theo câu",
        "",
        "| id | Bắt đầu | EN | VI | Cảnh báo |",
        "|---:|---|---|---|---|",
    ]
    for s in sentences:
        vi = translations.get(s.id)
        notes = "; ".join(issue_text(i) for i in by_id.get(s.id, []))
        out.append(
            f"| {s.id} | {format_ts(s.start)} | {_cell(s.text)} | "
            f"{_cell(vi) if vi is not None else '**' + UNTRANSLATED + '**'} | {_cell(notes)} |"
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
    summary = load_summary(cache)
    text = render_review_text(
        video_id,
        meta,
        sentences,
        load_translation(cache),
        summary.keep_terms if summary else [],
        summary.summary if summary else None,
        settings.min_length_ratio,
        allow=allowed_words(settings.allowlist_path),
        ignored=cache.load_ignored(),
    )
    atomic_write_text(cache.review_path, text)
    return cache.review_path
