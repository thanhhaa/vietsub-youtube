"""Bộ phát hiện $0 của `translation-review` (task 1.3, 2.1–2.5, design D20–D23, D27–D29, D115)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from vietsub.cache import VideoCache
from vietsub.models import KeepTerm, Sentence
from vietsub.validate import (
    BUILTIN_ALLOW,
    AllowlistError,
    compute_review,
    compute_warnings,
    english_words,
    foreign_script,
    is_vietnamese_syllable,
    load_allowlist,
    speaker_label,
)


def G(en: str, aliases: list[str] | None = None) -> KeepTerm:
    """Một mục của danh sách tự động của video."""
    return KeepTerm(en=en, aliases=aliases or [])


def words(en: str, vi: str, auto: list[KeepTerm] | None = None, **kw: object) -> list[str]:
    return english_words(en, vi, auto or [], **kw)  # type: ignore[arg-type]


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
    with pytest.raises(AllowlistError, match=rf"{re.escape(str(path))}:\d+:\d+") as exc:
        load_allowlist(path)
    assert exc.value.line is not None


def test_allowlist_non_string_item(tmp_path: Path) -> None:
    path = tmp_path / "allow.yaml"
    path.write_text("- internet\n- 42\n", encoding="utf-8")
    with pytest.raises(AllowlistError, match=rf"{re.escape(str(path))}:2:3"):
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


# --- 2.2 từ tiếng Anh trong câu VI ----------------------------------------------------------


def test_single_english_word() -> None:
    """Scenario "Từ đơn bị giữ tiếng Anh"."""
    found = english_words("We have different parameters.", "Chúng ta có các parameters khác nhau.", [])
    assert found == ["parameters"]


def test_multiword_phrase_not_in_keep_list() -> None:
    """Scenario "Thuật ngữ bị giữ tiếng Anh": đúng một vấn đề với cả cụm."""
    found = english_words("We add a linear layer.", "Ta thêm một linear layer vào cuối mạng.", [])
    assert found == ["linear layer"]


def test_names_and_acronyms() -> None:
    """Scenario "Tên riêng và từ viết tắt"."""
    assert words("Llama 2 was trained on GPUs.", "Llama 2 dùng GPU để huấn luyện.") == []


def test_term_in_auto_list_is_not_reported() -> None:
    """Scenario "Thuật ngữ trong danh sách tự động"."""
    vi = "Ta dùng gradient descent để tối ưu."
    assert words("We use gradient descent to optimize.", vi, [G("gradient descent")]) == []


def test_user_glossary_does_not_affect_detection() -> None:
    """Scenario "Glossary của người dùng không ảnh hưởng": chỉ danh sách của video được tính."""
    assert words("We use gradient descent.", "Ta dùng gradient descent.", []) == ["gradient descent"]


def test_unaccented_vietnamese_words() -> None:
    assert words("This number tells us how good the model is.",
                 "Con số này cho ta biết mô hình tốt đến đâu.") == []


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
    assert found == ["open-source"]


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


# --- 2.5 tổng hợp và bỏ qua --------------------------------------------------------------

SENTS = [
    Sentence(id=1, start=0.0, end=2.0, text="We have different parameters."),
    Sentence(id=2, start=2.0, end=4.0, text="SARA BEERY: Yes, exactly."),
    Sentence(id=3, start=4.0, end=6.0, text="Does that make sense?"),
]
TR = {1: "Chúng ta có các parameters khác nhau.", 2: "Đúng vậy.", 3: "Như vậy có منط?"}
AUTO = [G("sigmoid")]


def _review(ignored: set[str] = set()) -> object:  # noqa: B006
    warnings = compute_warnings(SENTS, TR, AUTO, 0.6)
    return compute_review("vid", SENTS, TR, warnings=warnings, ignored=ignored)


def test_compute_warnings_new_types() -> None:
    by = {(w.type, w.id) for w in compute_warnings(SENTS, TR, AUTO, 0.6)}
    assert {("english_word", 1), ("speaker_label", 2), ("foreign_script", 3)} <= by


def test_compute_review_counts_and_keys() -> None:
    report = _review()
    keys = [i.key for s in report.sentences for i in s.issues]  # type: ignore[attr-defined]
    assert "english_word:1:parameters" in keys
    assert "speaker_label:2:sara beery:" in keys
    assert report.ignored == 0  # type: ignore[attr-defined]
    assert report.open == len(report.sentences) == 3  # type: ignore[attr-defined]
    assert "glossary" not in report.model_dump()  # type: ignore[attr-defined]


def test_ignore_then_restore_per_video(tmp_path: Path) -> None:
    a, b = VideoCache(tmp_path, "videoAAAAAA"), VideoCache(tmp_path, "videoBBBBBB")
    assert a.load_ignored() == set()
    before = _review().open  # type: ignore[attr-defined]

    key = "foreign_script:3:منط"  # câu 3 chỉ có 1 vấn đề → hết cần xem
    a.set_ignored(key, True)
    report_a, report_b = _review(a.load_ignored()), _review(b.load_ignored())
    assert report_a.open == before - 1 and report_a.ignored == 1  # type: ignore[attr-defined]
    assert "foreign_script" not in report_a.counts  # type: ignore[attr-defined]
    assert report_b.open == before  # type: ignore[attr-defined]
    assert json.loads(a.review_state_path.read_text(encoding="utf-8"))["ignored"] == [key]

    a.set_ignored(key, False)
    assert _review(a.load_ignored()).open == before  # type: ignore[attr-defined]


def test_hyphenated_compound_reported_whole() -> None:
    assert words("", "Kết quả state-of-the-art và các non-linearities.") == [
        "state-of-the-art", "non-linearities"]


def test_builtin_loanwords_symbols_units() -> None:
    assert words("", "Viết code cho demo, tệp zip 140 gigabyte, theta và z sub j, max của vector.") == []


def test_spelling_variants_of_keep_terms() -> None:
    gloss = [G("backpropagation"), G("machine learning"), G("nonlinearity")]
    vi = "Ta dùng back propagation trong các machine-learning models có non-linearities."
    assert words("", vi, gloss) == ["models"]


def test_counts_are_per_sentence() -> None:
    """Scenario "Đếm theo câu": câu 152 có hai cụm, câu 153 mất nhãn → mỗi loại 1, tổng 2."""
    sents = [Sentence(id=152, start=0.0, end=2.0, text="Different parameters for some cost."),
             Sentence(id=153, start=2.0, end=4.0, text="SAM: Yes.")]
    tr = {152: "Các parameters khác nhau cho một cost nào đó.", 153: "Vâng."}
    warnings = compute_warnings(sents, tr, [], 0.6)
    assert [w.words for w in warnings if w.type == "english_word"] == [["parameters", "cost"]]
    report = compute_review("vid", sents, tr, warnings=warnings)
    assert report.counts == {"english_word": 1, "speaker_label": 1} and report.open == 2
    # bỏ qua một trong hai cụm: câu vẫn còn vấn đề → vẫn tính 1; câu có vấn đề đã bỏ qua: 1
    partial = compute_review("vid", sents, tr, warnings=warnings, ignored={"english_word:152:cost"})
    assert partial.open == 2 and partial.counts["english_word"] == 1 and partial.ignored == 1
    both = compute_review("vid", sents, tr, warnings=warnings,
                          ignored={"english_word:152:cost", "english_word:152:parameters"})
    assert both.open == 1 and "english_word" not in both.counts and both.ignored == 1


def test_no_missing_term_warning() -> None:
    """Bản dịch bỏ mất thuật ngữ của danh sách tự động không bị cảnh báo (D115)."""
    sents = [Sentence(id=1, start=0.0, end=2.0, text="We minimize the loss with gradient descent.")]
    tr = {1: "Ta tối thiểu hoá hàm mất mát bằng phương pháp hạ dốc."}
    assert compute_warnings(sents, tr, [G("loss"), G("gradient descent")], 0.6) == []
