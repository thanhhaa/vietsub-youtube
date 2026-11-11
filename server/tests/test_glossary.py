from __future__ import annotations

from pathlib import Path

import pytest

from tests.fakes import FakeLLM, LLMCall
from vietsub.glossary import (
    GlossaryOut,
    Overrides,
    OverridesError,
    build_glossary_messages,
    find_terms,
    generate_glossary,
    load_overrides,
    merge_glossary,
)
from vietsub.models import GlossaryTerm

GD = GlossaryTerm(en="gradient descent", vi="phương pháp giảm dần độ dốc", aliases=["gradient-descent"])
LOSS = GlossaryTerm(en="loss", vi="hàm mất mát")
WEIGHT = GlossaryTerm(en="weight", vi="trọng số")


# --- 3.1 đọc file ghi đè ---------------------------------------------------


def test_overrides_missing_file(tmp_path: Path) -> None:
    assert load_overrides(tmp_path / "khong-co.yaml") == Overrides()


def test_overrides_flat_and_extended(tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text(
        "gradient descent: phương pháp giảm dần độ dốc\n"
        "Loss:\n"
        "  vi: hàm mất mát\n"
        "  aliases: [loss function, cost]\n"
        "weight: {vi: trọng số}\n",
        encoding="utf-8",
    )
    terms = load_overrides(path).terms
    assert terms == [
        GlossaryTerm(en="gradient descent", vi="phương pháp giảm dần độ dốc"),
        GlossaryTerm(en="Loss", vi="hàm mất mát", aliases=["loss function", "cost"]),
        GlossaryTerm(en="weight", vi="trọng số"),
    ]


def test_overrides_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("# chưa có gì\n", encoding="utf-8")
    assert load_overrides(path) == Overrides()


def test_overrides_syntax_error_has_position(tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("loss: hàm mất mát\ngradient descent: [chưa đóng\nweight: trọng số\n",
                    encoding="utf-8")
    with pytest.raises(OverridesError) as info:
        load_overrides(path)
    err = info.value
    assert err.line is not None and err.line >= 2
    assert str(path) in str(err)
    assert f":{err.line}:{err.column}" in str(err)


@pytest.mark.parametrize(
    ("content", "line"),
    [
        ("- loss\n- weight\n", 1),
        ("loss: hàm mất mát\nweight:\n  aliases: [w]\n", 3),
        ("loss: hàm mất mát\nLOSS: trùng\n", 2),
        ("loss: {vi: hàm mất mát, nghia: x}\n", 1),
        ("loss: \n", 1),
    ],
)
def test_overrides_structure_errors(tmp_path: Path, content: str, line: int) -> None:
    path = tmp_path / "o.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(OverridesError) as info:
        load_overrides(path)
    assert info.value.line == line


# --- 3.2 lượt 1 với client mock --------------------------------------------


def test_generate_glossary_schema_and_overrides_in_prompt() -> None:
    def respond(call: LLMCall) -> dict:
        assert call.schema is GlossaryOut
        return {
            "summary": " Bài giảng về tối ưu. ",
            "terms": [
                {"en": "gradient descent", "vi": "phương pháp giảm dần độ dốc",
                 "aliases": ["gradient-descent", "Gradient Descent"]},
                {"en": "loss", "vi": "hàm mất mát", "aliases": []},
                {"en": "Loss", "vi": "trùng", "aliases": []},
                {"en": " ", "vi": "rỗng", "aliases": []},
            ],
        }

    fake = FakeLLM(respond)
    result, usage = generate_glossary(
        fake, model="gpt-5.4-mini", reasoning_effort="low",
        transcript="We minimize the loss with gradient descent.",
        overrides=[GlossaryTerm(en="weight", vi="trọng số của mô hình")],
        title="Lecture 3",
    )
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call.model == "gpt-5.4-mini" and call.reasoning_effort == "low"
    assert call.messages[0]["role"] == "developer"
    assert "hạ gradient" in call.messages[0]["content"]  # prompt có ví dụ cấm ghép chữ
    assert "weight — trọng số của mô hình" in call.text
    assert "We minimize the loss with gradient descent." in call.text
    assert "Lecture 3" in call.text
    assert result.summary == "Bài giảng về tối ưu."
    assert [t.en for t in result.terms] == ["gradient descent", "loss"]
    assert result.terms[0].aliases == ["gradient-descent"]
    assert usage.tokens_in == 100


def test_generate_glossary_without_overrides() -> None:
    fake = FakeLLM(lambda call: {"summary": "x", "terms": []})
    generate_glossary(fake, model="m", reasoning_effort="low", transcript="t", overrides=[])
    assert "(không có)" in fake.calls[0].text


# --- 3.3 trộn glossary ------------------------------------------------------


def test_merge_override_wins_case_insensitive() -> None:
    llm = [GlossaryTerm(en="Gradient Descent", vi="hạ gradient"), LOSS]
    overrides = [GlossaryTerm(en="gradient descent", vi="phương pháp giảm dần độ dốc")]
    merged = merge_glossary(llm, overrides)
    assert [(e.en, e.vi, e.source) for e in merged] == [
        ("gradient descent", "phương pháp giảm dần độ dốc", "override"),
        ("loss", "hàm mất mát", "llm"),
    ]


def test_merge_extra_overrides_filtered_by_transcript() -> None:
    overrides = [WEIGHT, GlossaryTerm(en="attention", vi="cơ chế chú ý")]
    merged = merge_glossary([LOSS], overrides, texts=["Update the weights."])
    assert [(e.en, e.source) for e in merged] == [("loss", "llm"), ("weight", "override")]
    merged_all = merge_glossary([LOSS], overrides)
    assert [e.en for e in merged_all] == ["loss", "weight", "attention"]


# --- 3.4 bộ so khớp ---------------------------------------------------------


def test_find_terms_alias_and_plural() -> None:
    assert find_terms("Gradient-descent updates the Weights", [GD, WEIGHT]) == [
        "gradient descent", "weight",
    ]


def test_find_terms_no_partial_word() -> None:
    assert find_terms("This glossary is long", [LOSS]) == []
    assert find_terms("losses go down", [LOSS]) == ["loss"]
    assert find_terms("lossy compression", [LOSS]) == []


def test_find_terms_case_insensitive_and_order() -> None:
    glossary = [LOSS, GD]
    assert find_terms("GRADIENT DESCENT giảm LOSS, rồi loss lại tăng", glossary) == [
        "gradient descent", "loss",
    ]


def test_find_terms_vietnamese_text() -> None:
    vi = "Chúng ta tối thiểu hoá loss bằng gradient descent."
    assert find_terms(vi, [GD, LOSS]) == ["loss", "gradient descent"]


def test_find_terms_longest_match_wins() -> None:
    gradient = GlossaryTerm(en="gradient", vi="độ dốc")
    assert find_terms("use gradient descent here", [gradient, GD]) == ["gradient descent"]
    assert find_terms("the gradient of gradient descent", [gradient, GD]) == [
        "gradient", "gradient descent",
    ]


def test_find_terms_multiword_whitespace_and_symbols() -> None:
    cpp = GlossaryTerm(en="C++", vi="ngôn ngữ C++")
    assert find_terms("gradient\n descent in C++.", [GD, cpp]) == ["gradient descent", "C++"]


# --- lọc alias (vòng 3) ------------------------------------------------------


def test_clean_aliases_removes_plural_duplicates_and_conflicts() -> None:
    llm = [
        GlossaryTerm(en="neural network", vi="mạng nơ-ron", aliases=["neural networks", "neural net"]),
        GlossaryTerm(en="nonlinearity", vi="tính phi tuyến", aliases=["non-linearity", "non-linearities"]),
        GlossaryTerm(en="activation function", vi="hàm kích hoạt", aliases=["non-linearity", "activation"]),
        GlossaryTerm(en="overfit", vi="học quá khớp", aliases=["overfitting"]),
        GlossaryTerm(en="overfitting", vi="hiện tượng học quá khớp"),
        GlossaryTerm(en="classifier", vi="bộ phân loại"),
        GlossaryTerm(en="linear classifier", vi="bộ phân loại tuyến tính", aliases=["classifiers"]),
    ]
    merged = {e.en: e.aliases for e in merge_glossary(llm, [])}
    assert merged["neural network"] == ["neural net"]
    # y→ies không được bộ so khớp tự nhận nên alias số nhiều dạng này được giữ
    assert merged["nonlinearity"] == ["non-linearity", "non-linearities"]
    assert merged["activation function"] == ["activation"]    # alias đã bị mục trước nhận
    assert merged["overfit"] == []                            # trùng `en` của mục khác
    assert merged["linear classifier"] == []                  # số nhiều của `en` mục khác


def test_clean_aliases_override_claims_first() -> None:
    llm = [GlossaryTerm(en="backpropagation", vi="lan truyền ngược", aliases=["backprop"])]
    overrides = [GlossaryTerm(en="backprop trick", vi="mẹo", aliases=["backprop"])]
    merged = {e.en: e.aliases for e in merge_glossary(llm, overrides)}
    assert merged["backprop trick"] == ["backprop"]
    assert merged["backpropagation"] == []


# --- 3.5 mục loại trừ --------------------------------------------------------


def test_overrides_exclusion_entries(tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("parameter: ~\nmodel: null\nloss: hàm mất mát\nnote: '~'\n", encoding="utf-8")
    ov = load_overrides(path)
    assert ov.excluded == ["parameter", "model"]
    assert [t.en for t in ov.terms] == ["loss", "note"]  # '~' trong nháy là chuỗi


def test_blank_value_is_still_an_error(tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("loss: hàm mất mát\nweight:\n", encoding="utf-8")
    with pytest.raises(OverridesError) as info:
        load_overrides(path)
    assert info.value.line == 2


def test_merge_removes_excluded_terms_and_plurals() -> None:
    llm = [GlossaryTerm(en="parameter", vi="tham số"), GlossaryTerm(en="Models", vi="mô hình"), LOSS]
    merged = merge_glossary(llm, [], excluded=["Parameter", "model"])
    assert [e.en for e in merged] == ["loss"]
    assert find_terms("the parameters of the model", merged) == []


def test_glossary_prompt_lists_excluded() -> None:
    msgs = build_glossary_messages("t", [], excluded=["parameter", "model"])
    assert "KHÔNG đưa vào terms)\nparameter, model" in msgs[1]["content"]
    assert "KHÔNG đưa vào terms)\n(không có)" in build_glossary_messages("t", [])[1]["content"]


# --- 7.1 gắn thuật ngữ cho cue -------------------------------------------------

from vietsub.glossary import assign_terms  # noqa: E402


def test_assign_terms_case_and_plural_single_cue() -> None:
    out = assign_terms("Gradient Descent updates the weights", ["Gradient descent cập nhật các weights"], [GD, WEIGHT])
    assert out == [["gradient descent", "weight"]]


def test_assign_terms_term_in_later_cue() -> None:
    out = assign_terms("We minimize the loss with gradient descent.",
                       ["Chúng ta tối thiểu hoá loss", "bằng gradient descent."], [GD, LOSS])
    assert out == [["loss"], ["gradient descent"]]


def test_assign_terms_missing_in_vi_goes_to_first_cue_only() -> None:
    out = assign_terms("We minimize the loss with gradient descent.",
                       ["Chúng ta giảm mất mát", "bằng gradient descent."], [GD, LOSS])
    assert out == [["loss"], ["gradient descent"]]
    out = assign_terms("We minimize the loss with gradient descent.",
                       ["bằng gradient descent", "rồi giảm mất mát."], [GD, LOSS])
    assert out == [["gradient descent", "loss"], []]


def test_assign_terms_no_duplicates_and_only_sentence_terms() -> None:
    out = assign_terms("The loss.", ["loss và loss, cùng gradient descent"], [GD, LOSS])
    assert out == [["loss"]]  # gradient descent không có trong câu EN
    assert assign_terms("x", [], [LOSS]) == []
