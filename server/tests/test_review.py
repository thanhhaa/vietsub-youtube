from __future__ import annotations

from typing import Any

import pytest

from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.models import GlossaryLLMResult, GlossaryTerm, Meta, Sentence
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
    cache.write_step("glossary_llm", GlossaryLLMResult(summary="Tối ưu hoá mô hình.", terms=[
        GlossaryTerm(en="loss", vi="hàm mất mát"),
        GlossaryTerm(en="gradient descent", vi="phương pháp giảm dần độ dốc"),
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
    assert "| loss | hàm mất mát |  | llm |" in text
    assert "Tối ưu hoá mô hình." in text
    assert len(rows(text)) == 10
    assert "| 2 | 00:10 | Step 2 lowers the loss. | Bước 2 làm giảm loss. | loss |  |" in text


def test_override_change_visible_immediately(settings: Settings) -> None:
    build_cache(settings)
    render_review(settings, VID)
    settings.overrides_path.write_text("loss: hàm đo mức sai lệch\n", encoding="utf-8")
    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert "| loss | hàm đo mức sai lệch |  | override |" in text
    assert "hàm mất mát" not in text
    assert VideoCache(settings.cache_dir, VID).load_meta().tokens_in == 1234


def test_missing_term_marked(settings: Settings) -> None:
    build_cache(settings)
    text = render_review(settings, VID).read_text(encoding="utf-8")
    row = rows(text)[1]
    assert 'thiếu thuật ngữ: "gradient descent"' in row
    assert "loss, gradient descent" in row
    assert "thiếu thuật ngữ" not in rows(text)[2]
    assert "1 câu thiếu thuật ngữ" in text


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
    cache.write_step("glossary_llm", GlossaryLLMResult(summary="Tóm tắt.", terms=[
        GlossaryTerm(en="loss", vi="hàm mất mát"),
        GlossaryTerm(en="sigmoid", vi="hàm sigmoid, nén giá trị vào khoảng 0 đến 1"),
    ]))
    tr = {str(s.id): f"Bước {s.id} làm giảm loss." for s in sentences}
    tr["152"] = "Chúng ta có các parameters khác nhau."
    cache.write_step("translation", tr)
    cache.save_meta(Meta(title="Bài giảng"))
    cache.set_ignored("gloss:sigmoid:self_term", True)

    text = render_review(settings, VID).read_text(encoding="utf-8")
    assert 'từ tiếng Anh: "parameters"' in rows(text)[152]
    assert "từ tiếng Anh" not in rows(text)[151]
    sigmoid = next(line for line in text.splitlines() if line.startswith("| sigmoid |"))
    assert 'nghĩa glossary chứa chính thuật ngữ: "sigmoid" (đã bỏ qua)' in sigmoid
    assert "1 câu có từ tiếng Anh" in text and "0 mục glossary có vấn đề nghĩa" in text
    assert "Mục cần xem (câu, thuật ngữ còn vấn đề chưa bỏ qua): 1 · mục có vấn đề đã bỏ qua: 1" in text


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
