"""Bộ phát hiện $0 của `translation-review` (task 1.3, 2.1–2.5, design D20–D24, D27–D29)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vietsub.cache import VideoCache
from vietsub.models import GlossaryEntry, GlossaryTerm, Sentence
from vietsub.validate import (
    BUILTIN_ALLOW,
    AllowlistError,
    compute_review,
    compute_warnings,
    english_words,
    foreign_script,
    gloss_issues,
    is_vietnamese_syllable,
    load_allowlist,
    speaker_label,
)


def G(en: str, vi: str = "nghĩa", source: str = "llm", aliases: list[str] | None = None
      ) -> GlossaryEntry:
    return GlossaryEntry(en=en, vi=vi, source=source, aliases=aliases or [])  # type: ignore[arg-type]


def words(en: str, vi: str, glossary: list[GlossaryTerm] | None = None, **kw: object) -> list[str]:
    return [p.text for p in english_words(en, vi, glossary or [], **kw)]  # type: ignore[arg-type]


# --- 1.3 danh sách cho phép ---------------------------------------------------------


def test_allowlist_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_allowlist(tmp_path / "none.yaml") == frozenset()


def test_allowlist_valid_file(tmp_path: Path) -> None:
    path = tmp_path / "allow.yaml"
    path.write_text("# từ được giữ tiếng Anh\n- Internet\n- open source  # cụm\n", encoding="utf-8")
    assert load_allowlist(path) == {"internet", "open source"}


def test_allowlist_broken_yaml_reports_position(tmp_path: Path) -> None:
    path = tmp_path / "allow.yaml"
    path.write_text("- internet\n- [oops\n", encoding="utf-8")
    with pytest.raises(AllowlistError, match=rf"{path}:\d+:\d+") as exc:
        load_allowlist(path)
    assert exc.value.line is not None


def test_allowlist_non_string_item(tmp_path: Path) -> None:
    path = tmp_path / "allow.yaml"
    path.write_text("- internet\n- 42\n", encoding="utf-8")
    with pytest.raises(AllowlistError, match=rf"{path}:2:3"):
        load_allowlist(path)


def test_builtin_allow_has_initial_words() -> None:
    assert {"internet", "email", "video", "ok"} <= BUILTIN_ALLOW


# --- 2.1 âm tiết tiếng Việt không dấu ---------------------------------------------------


@pytest.mark.parametrize("token", ["cho", "con", "ta", "anh", "nghieng", "khuya", "quan", "Con", "gi"])
def test_vietnamese_syllables(token: str) -> None:
    assert is_vietnamese_syllable(token)


@pytest.mark.parametrize("token", ["layer", "model", "cost", "set", "input", "data", "matrix",
                                   "network", "ok", "jailbreak"])
def test_not_vietnamese_syllables(token: str) -> None:
    assert not is_vietnamese_syllable(token)


# --- 2.2 từ tiếng Anh ngoài glossary ------------------------------------------------------


def test_single_english_word() -> None:
    found = english_words("We have different parameters.", "Chúng ta có các parameters khác nhau.", [])
    assert [(p.text, p.action) for p in found] == [("parameters", "translate")]


def test_multiword_phrase_not_in_glossary() -> None:
    found = english_words("We add a linear layer.", "Ta thêm một linear layer vào cuối mạng.", [])
    assert [(p.text, p.action) for p in found] == [("linear layer", "glossary")]


def test_glossary_terms_names_and_acronyms() -> None:
    vi = "Llama 2 dùng gradient descent và GPU để huấn luyện."
    assert words("Llama 2 uses gradient descent and GPUs.", vi, [G("gradient descent")]) == []


def test_unaccented_vietnamese_words() -> None:
    assert words("This number tells us how good the model is.",
                 "Con số này cho ta biết mô hình tốt đến đâu.") == []


def test_excluded_word_is_reported() -> None:
    # `layer: ~` trong file ghi đè → không nằm trong glossary đã trộn → vẫn bị báo
    found = english_words("All the layers.", "Tất cả các layer.", [], excluded=["layer"])
    assert [(p.text, p.action) for p in found] == [("layer", "translate")]


def test_phrase_with_excluded_word_suggests_translate() -> None:
    found = english_words("", "Một hidden layer nữa.", [], excluded=["layer"])
    assert [(p.text, p.action) for p in found] == [("hidden layer", "translate")]


def test_capitalized_word_at_sentence_start_present_in_en() -> None:
    assert words("This layer is deep.", "Layer này rất sâu.") == ["Layer"]
    # Không có trong EN (dạng chữ thường) → tên riêng
    assert words("Python is easy.", "Python rất dễ.") == []


def test_product_names_and_code() -> None:
    vi = "Meta.ai và Zephyr 7b Beta, hàm `foo bar`, file train.py, biến x và iPhone."
    assert words("Meta.ai and Zephyr 7b Beta.", vi) == []


def test_allowlist_and_plural() -> None:
    assert words("", "Tôi gửi các email và videos.") == []
    assert words("", "Dùng internet.", allow={"internet"}) == []
    assert words("", "Dùng internet.", allow=set()) == ["internet"]


def test_duplicate_phrases_reported_once() -> None:
    assert words("", "Các parameters này và Parameters kia.") == ["parameters"]


def test_hyphen_joins_phrase_but_counts_as_one_word() -> None:
    found = english_words("", "Mô hình open-source mới.", [])
    assert [(p.text, p.action) for p in found] == [("open-source", "translate")]


def test_vietnamese_hyphenated_word() -> None:
    assert words("", "Mạng nơ-ron và Pa-ri.") == []


# --- 2.3 chữ ngôn ngữ khác, nhãn người nói ----------------------------------------------


def test_arabic_letters() -> None:
    assert foreign_script("Does that make sense?", "Như vậy có منط?") == ["منط"]


def test_greek_symbols_ignored() -> None:
    assert foreign_script("theta star is the optimum.", "θ* là điểm tối ưu.") == []


def test_script_already_in_en() -> None:
    assert foreign_script("Thanks to Дмитрий.", "Cảm ơn Дмитрий.") == []


def test_cjk_hangul_cyrillic_reported() -> None:
    assert foreign_script("It is used.", "Nó được предназнач cho 模型 và 모델.") == [
        "предназнач", "模型", "모델"]


def test_latin_diacritics_not_foreign() -> None:
    assert foreign_script("Schrödinger's cat.", "Con mèo của Schrödinger, ñ, ç.") == []


def test_speaker_label_lost() -> None:
    assert speaker_label("SARA BEERY: Yes, exactly.", "Đúng vậy.") == "SARA BEERY:"


def test_speaker_label_translated_role() -> None:
    assert speaker_label("AUDIENCE: What about bias?", "KHÁN GIẢ: Còn bias thì sao?") is None


def test_speaker_label_absent_in_en() -> None:
    assert speaker_label("Yes, exactly.", "Đúng vậy.") is None
    assert speaker_label("So: we begin.", "Vậy: ta bắt đầu.") is None


# --- 2.4 nghĩa glossary -------------------------------------------------------------------


def _gloss(entries: list[GlossaryEntry]) -> dict[str, tuple[list[str], list[str]]]:
    return {g.term: (list(g.reasons), g.words) for g in gloss_issues(entries)}


def test_meaning_contains_other_english_word() -> None:
    result = _gloss([G("prompt injection", "kỹ thuật chèn lệnh để hijack mô hình")])
    assert result == {"prompt injection": (["english_word"], ["hijack"])}


def test_meaning_mentions_other_glossary_term() -> None:
    assert _gloss([G("batch", "nhóm mẫu"), G("batch size", "số lượng mẫu trong mỗi batch")]) == {}


def test_meaning_starts_with_english_term() -> None:
    result = _gloss([G("gradient descent", "phương pháp giảm dần độ dốc"),
                     G("stochastic gradient descent", "gradient descent ngẫu nhiên")])
    assert result == {"stochastic gradient descent": (["starts_english"], ["gradient descent"])}


def test_meaning_contains_itself() -> None:
    result = _gloss([G("sigmoid", "hàm sigmoid, nén giá trị vào khoảng 0 đến 1")])
    assert result == {"sigmoid": (["self_term"], ["sigmoid"])}


def test_meaning_greek_start_and_allowlist() -> None:
    assert _gloss([G("theta star", "θ*, bộ tham số tối ưu làm sai số nhỏ nhất")]) == {}
    assert _gloss([G("web app", "ứng dụng chạy trên web")]) == {}
    assert gloss_issues([G("x", "dùng internet")], allow={"internet"}) == []


# --- 2.5 tổng hợp và bỏ qua --------------------------------------------------------------

SENTS = [
    Sentence(id=1, start=0.0, end=2.0, text="We have different parameters."),
    Sentence(id=2, start=2.0, end=4.0, text="SARA BEERY: Yes, exactly."),
    Sentence(id=3, start=4.0, end=6.0, text="Does that make sense?"),
]
TR = {1: "Chúng ta có các parameters khác nhau.", 2: "Đúng vậy.", 3: "Như vậy có منط?"}
GLOSS = [G("sigmoid", "hàm sigmoid, nén giá trị")]


def _review(ignored: set[str] = set()) -> object:  # noqa: B006
    warnings = compute_warnings(SENTS, TR, GLOSS, 0.6)
    return compute_review("vid", SENTS, TR, GLOSS, warnings=warnings,
                          glossary_warnings=gloss_issues(GLOSS), ignored=ignored)


def test_compute_warnings_new_types() -> None:
    by = {(w.type, w.id) for w in compute_warnings(SENTS, TR, GLOSS, 0.6)}
    assert {("english_word", 1), ("speaker_label", 2), ("foreign_script", 3)} <= by


def test_compute_review_counts_and_keys() -> None:
    report = _review()
    keys = [i.key for s in report.sentences for i in s.issues]  # type: ignore[attr-defined]
    assert "english_word:1:parameters" in keys
    assert "speaker_label:2:sara beery:" in keys
    assert report.glossary[0].issues[0].key == "gloss:sigmoid:self_term"  # type: ignore[attr-defined]
    assert report.counts["gloss"] == 1 and report.ignored == 0  # type: ignore[attr-defined]
    # đếm theo mục: 3 câu + 1 thuật ngữ
    assert report.open == len(report.sentences) + len(report.glossary) == 4  # type: ignore[attr-defined]


def test_ignore_then_restore_per_video(tmp_path: Path) -> None:
    a, b = VideoCache(tmp_path, "videoAAAAAA"), VideoCache(tmp_path, "videoBBBBBB")
    assert a.load_ignored() == set()
    before = _review().open  # type: ignore[attr-defined]

    a.set_ignored("gloss:sigmoid:self_term", True)  # mục "sigmoid" chỉ có 1 vấn đề → hết cần xem
    report_a, report_b = _review(a.load_ignored()), _review(b.load_ignored())
    assert report_a.open == before - 1 and report_a.ignored == 1  # type: ignore[attr-defined]
    assert "gloss" not in report_a.counts  # type: ignore[attr-defined]
    assert report_a.glossary[0].issues[0].ignored  # type: ignore[attr-defined]
    assert report_b.open == before  # type: ignore[attr-defined]
    assert json.loads(a.review_state_path.read_text())["ignored"] == ["gloss:sigmoid:self_term"]

    a.set_ignored("gloss:sigmoid:self_term", False)
    assert _review(a.load_ignored()).open == before  # type: ignore[attr-defined]


def test_hyphenated_compound_reported_whole() -> None:
    assert words("", "Kết quả state-of-the-art và các non-linearities.") == [
        "state-of-the-art", "non-linearities"]


def test_builtin_loanwords_symbols_units() -> None:
    assert words("", "Viết code cho demo, tệp zip 140 gigabyte, theta và z sub j, max của vector.") == []


def test_spelling_variants_of_glossary_terms() -> None:
    gloss = [G("backpropagation"), G("machine learning"), G("nonlinearity")]
    vi = "Ta dùng back propagation trong các machine-learning models có non-linearities."
    assert words("", vi, gloss) == ["models"]


def test_counts_are_per_item() -> None:
    """Scenario "Đếm theo mục": câu có 2 cụm tiếng Anh và thuật ngữ có 2 lý do đều tính 1."""
    sents = [Sentence(id=152, start=0.0, end=2.0, text="Different parameters for some cost.")]
    tr = {152: "Các parameters khác nhau cho một cost nào đó."}
    gloss = [G("gradient descent", "phương pháp giảm dần độ dốc"),
             G("sigmoid", "gradient descent dùng hàm sigmoid")]
    warnings = compute_warnings(sents, tr, gloss, 0.6)
    gw = gloss_issues(gloss)
    assert [w.words for w in warnings if w.type == "english_word"] == [["parameters", "cost"]]
    assert [len(g.reasons) for g in gw if g.term == "sigmoid"] == [2]
    report = compute_review("vid", sents, tr, gloss, warnings=warnings, glossary_warnings=gw)
    assert report.counts == {"english_word": 1, "gloss": 1} and report.open == 2
    # bỏ qua một trong hai cụm: câu vẫn còn vấn đề → vẫn tính 1; mục có vấn đề đã bỏ qua: 1
    partial = compute_review("vid", sents, tr, gloss, warnings=warnings, glossary_warnings=gw,
                             ignored={"english_word:152:cost"})
    assert partial.open == 2 and partial.counts["english_word"] == 1 and partial.ignored == 1
    both = compute_review("vid", sents, tr, gloss, warnings=warnings, glossary_warnings=gw,
                          ignored={"english_word:152:cost", "english_word:152:parameters"})
    assert both.open == 1 and "english_word" not in both.counts and both.ignored == 1
