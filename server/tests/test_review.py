from __future__ import annotations

from typing import Any

import pytest

from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.models import KeepTerm, Meta, Sentence, SummaryResult
from vietsub.review import ReviewError, render_review

VID = "abcdefghijk"


@pytest.fixture(autouse=True)
def no_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*a: Any, **k: Any) -> Any:
        raise AssertionError("review không được mở kết nối mạng")

    import vietsub.llm
    import vietsub.fetch
    monkeypatch.setattr(vietsub.llm, "OpenAILLM", deny)
    monkeypatch.setattr(vietsub.fetch, "YtDlpSource", deny)


def build_cache(settings: Settings, n: int = 10, translated: int | None = None) -> VideoCache:
    cache = VideoCache(settings.cache_dir, VID)
    sentences = [Sentence(id=i, start=i * 5.0, end=i * 5.0 + 4, text=f"Step {i} lowers the loss.")
                 for i in range(1, n + 1)]
    sentences[0] = Sentence(id=1, start=5.0, end=9.0,
                            text="We minimize the loss with gradient descent.")
    cache.write_step("sentences", sentences)
    cache.write_step("summary", SummaryResult(summary="Tối ưu hoá mô hình.", keep_terms=[
        KeepTerm(en="loss", reading="lɒs"),
        KeepTerm(en="gradient descent", reading="ˈɡreɪ.di.ənt dɪˈsent"),
    ]))
    count = n if translated is None else translated
    tr = {str(i): f"Bước {i} làm giảm loss." for i in range(1, count + 1)}
    if count >= 1:
        tr["1"] = "Chúng ta tối thiểu hoá loss bằng phương pháp hạ dốc."
    cache.write_step("translation", tr)
    cache.save_meta(Meta(model="gpt-5.4-mini", source="manual_subs", source_lang="en-US",
                         title="Bài giảng", tokens_in=1234, tokens_cached=200, tokens_out=567,
                         cost_usd=0.0123))
    return cache


def rows(text: str) -> dict[int, str]:
    section = text.split("## Đối chiếu theo câu", 1)[1]
    result = {}
    for line in section.splitlines():
        if line.startswith("| ") and line[2].isdigit():
            result[int(line.split("|")[1])] = line
    return result


def test_review_created_without_paid_calls(settings: Settings) -> None:
    build_cache(settings)
    path = render_review(settings, VID)
    text = path.read_text(encoding="utf-8")
    assert path.name == "review.md"
    assert "# Review: Bài giảng" in text
    assert "| 1234 | 200 | 567 | 0.00 | $0.0123 |" in text
    assert "Tối ưu hoá mô hình." in text
    assert len(rows(text)) == 10
    assert "| 2 | 00:10 | Step 2 lowers the loss. | Bước 2 làm giảm loss. |  |" in text
    # không có cột thuật ngữ và danh sách glossary (D116)
    assert "| id | Bắt đầu | EN | VI | Cảnh báo |" in text
    assert "Glossary" not in text and "Thuật ngữ" not in text and "lɒs" not in text


def test_dropped_term_not_marked(settings: Settings) -> None:
    """Câu 1 bỏ mất "gradient descent" → không có cảnh báo thiếu thuật ngữ (D115)."""
    build_cache(settings)
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "thiếu thuật ngữ" not in text
    assert rows(text)[1].endswith("|  |")


def test_old_cache_with_glossary_only(settings: Settings) -> None:
    """Cache cũ chỉ có `glossary_llm.json`: review vẫn tạo được, không đọc glossary cũ."""
    cache = build_cache(settings)
    cache.step_path("summary").unlink()
    cache.path("glossary_llm.json").write_text(
        '{"summary": "TÓM TẮT CŨ", "terms": [{"en": "loss", "vi": "NGHĨA CŨ", "aliases": []}]}',
        encoding="utf-8")
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "TÓM TẮT CŨ" not in text and "NGHĨA CŨ" not in text
    assert 'từ tiếng Anh: "loss"' in rows(text)[2]  # không còn danh sách tự động làm ngoại lệ


def test_partial_translation_marks_untranslated(settings: Settings) -> None:
    # 5 cụm × 2 câu; dịch xong 2/5 cụm = 4 câu
    build_cache(settings, n=10, translated=4)
    text = render_review(settings, VID).read_text(encoding="utf-8")
    r = rows(text)
    assert len(r) == 10
    assert all("chưa dịch" not in r[i] for i in range(1, 5))
    assert all("**chưa dịch**" in r[i] for i in range(5, 11))
    assert "Câu đã dịch: 4/10" in text


def test_review_without_cache_errors(settings: Settings) -> None:
    with pytest.raises(ReviewError, match="vietsub run"):
        render_review(settings, VID)


def test_pipe_characters_escaped(settings: Settings) -> None:
    cache = build_cache(settings, n=2)
    cache.write_step("translation", {"1": "a | b", "2": "c"})
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "a \\| b" in rows(text)[1]


def test_new_issue_types_in_review(settings: Settings) -> None:
    """Scenario "Cảnh báo loại mới trong review" (add-translation-review, task 2.6)."""
    cache = VideoCache(settings.cache_dir, VID)
    sentences = [Sentence(id=i, start=float(i), end=i + 0.5, text=f"Step {i} lowers the loss.")
                 for i in range(150, 154)]
    sentences[2] = Sentence(id=152, start=152.0, end=153.0, text="We have different parameters.")
    cache.write_step("sentences", sentences)
    sentences[3] = Sentence(id=153, start=153.0, end=154.0, text="SAM: Yes.")
    cache.write_step("summary", SummaryResult(summary="Tóm tắt.", keep_terms=[KeepTerm(en="loss")]))
    tr = {str(s.id): f"Bước {s.id} làm giảm loss." for s in sentences}
    tr["152"] = "Chúng ta có các parameters khác nhau."
    tr["153"] = "Vâng."
    cache.write_step("sentences", sentences)
    cache.write_step("translation", tr)
    cache.save_meta(Meta(title="Bài giảng"))
    cache.set_ignored("speaker_label:153:sam:", True)

    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert 'từ tiếng Anh: "parameters"' in rows(text)[152]
    assert "từ tiếng Anh" not in rows(text)[151]
    assert 'mất nhãn người nói "SAM:" (đã bỏ qua)' in rows(text)[153]
    assert "1 câu có từ tiếng Anh" in text and "0 câu mất nhãn người nói" in text  # đã bỏ qua → không đếm
    assert "Câu cần xem (còn vấn đề chưa bỏ qua): 1 · câu có vấn đề đã bỏ qua: 1" in text


def test_review_reads_allowlist_at_render_time(settings: Settings) -> None:
    cache = build_cache(settings, n=2)
    cache.write_step("translation", {"1": "Ta dùng loss và gradient descent qua internet.",
                                      "2": "Bước 2 làm giảm loss trên cluster."})
    settings.allowlist_path.write_text("- internet\n", encoding="utf-8")
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "từ tiếng Anh" not in rows(text)[1]
    assert 'từ tiếng Anh: "cluster"' in rows(text)[2]
    settings.allowlist_path.write_text("- internet\n- cluster\n", encoding="utf-8")
    assert "từ tiếng Anh" not in rows(render_review(settings, VID).read_text(encoding="utf-8"))[2]


# --- add-transcribe-providers 5.4: dòng "Dịch vụ transcription" (D103) -----------------------


def test_review_shows_transcriber_and_skipped(settings: Settings) -> None:
    from vietsub.models import SkippedTranscriber

    cache = build_cache(settings)
    meta = cache.load_meta()
    meta.source = "transcribed"
    meta.transcriber = "revai/machine"
    meta.transcriber_skipped = [SkippedTranscriber(provider="deepgram", reason="no_credit")]
    cache.save_meta(meta)
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "- Dịch vụ transcription: revai/machine (bỏ qua deepgram: hết credit)" in text
    lines = text.splitlines()
    assert lines.index("- Dịch vụ transcription: revai/machine (bỏ qua deepgram: hết credit)") == (
        next(i for i, line in enumerate(lines) if line.startswith("- Nguồn transcript:")) + 1)


def test_review_transcriber_without_skips(settings: Settings) -> None:
    cache = build_cache(settings)
    meta = cache.load_meta()
    meta.transcriber = "deepgram/nova-3"
    cache.save_meta(meta)
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "- Dịch vụ transcription: deepgram/nova-3\n" in text


def test_review_without_transcriber_has_no_line(settings: Settings) -> None:
    build_cache(settings)
    assert "Dịch vụ transcription" not in render_review(settings, VID).read_text(encoding="utf-8")
