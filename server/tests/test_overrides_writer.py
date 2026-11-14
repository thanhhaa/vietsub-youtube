"""Ghi file ghi đè và danh sách cho phép (task 5.1, 5.2, design D29, D30)."""

from __future__ import annotations

import datetime as dt
import difflib
from pathlib import Path

import pytest

from vietsub.glossary import OverridesError, load_overrides
from vietsub.models import GlossaryTerm
from vietsub.overrides_writer import (
    add_allowed_word,
    apply_override_edits,
    format_scalar,
    remove_allowed_words,
    remove_excluded,
)
from vietsub.validate import AllowlistError, load_allowlist

# Bản sao cấu trúc của ~/.vietsub/glossary_overrides.yaml: comment đầu + comment nhóm, mục chuỗi,
# mapping block có aliases, mục `~` kèm comment cuối dòng.
REAL_LIKE = """\
# Glossary cá nhân của vietsub — dùng chung cho mọi video (design D10).
#
#   thuật ngữ: nghĩa
#   từ: ~

# --- Giữ tiếng Anh: khái niệm -----------------------------------------------
deep learning: học sâu, học máy dùng mạng nơ-ron nhiều lớp
neural network:
  vi: mạng nơ-ron, mô hình gồm nhiều lớp phép tính nối tiếp nhau
  aliases: [neural net]
loss:
  vi: hàm mất mát, đo mức sai lệch giữa dự đoán và giá trị đúng
  aliases: [loss function]
sigmoid: hàm sigmoid, nén giá trị vào khoảng từ 0 đến 1

# --- Không phải thuật ngữ: luôn dịch sang tiếng Việt -------------------------
model: ~           # mô hình
layer: ~           # lớp
"""

DAY = dt.date(2026, 11, 13)


@pytest.fixture
def overrides(tmp_path: Path) -> Path:
    path = tmp_path / "glossary_overrides.yaml"
    path.write_text(REAL_LIKE, encoding="utf-8")
    return path


def diff(old: str, new: str) -> list[str]:
    return [line for line in difflib.ndiff(old.splitlines(), new.splitlines())
            if line[:2] in ("- ", "+ ")]


def test_add_new_term_keeps_every_old_line(overrides: Path) -> None:
    apply_override_edits(overrides, [GlossaryTerm(
        en="linear layer", vi="lớp tuyến tính, phép nhân ma trận cộng hệ số chệch")], today=DAY)
    new = overrides.read_text(encoding="utf-8")
    assert new.startswith(REAL_LIKE)
    assert diff(REAL_LIKE, new) == [
        "+ ", "+ # --- Thêm từ bảng Kiểm tra (2026-11-13)",
        "+ linear layer: lớp tuyến tính, phép nhân ma trận cộng hệ số chệch"]
    terms = {t.en: t.vi for t in load_overrides(overrides).terms}
    assert terms["linear layer"] == "lớp tuyến tính, phép nhân ma trận cộng hệ số chệch"
    assert (overrides.parent / "glossary_overrides.yaml.bak").read_text(encoding="utf-8") == REAL_LIKE


def test_same_day_section_added_once(overrides: Path) -> None:
    apply_override_edits(overrides, [GlossaryTerm(en="hidden layer", vi="lớp ẩn")], today=DAY)
    apply_override_edits(overrides, [], ["jailbreak"], today=DAY)
    text = overrides.read_text(encoding="utf-8")
    assert text.count("# --- Thêm từ bảng Kiểm tra (2026-11-13)") == 1
    assert text.endswith("hidden layer: lớp ẩn\njailbreak: ~\n")


def test_edit_mapping_vi_only(overrides: Path) -> None:
    apply_override_edits(overrides, [GlossaryTerm(en="Loss", vi="hàm đo mức sai lệch")], today=DAY)
    new = overrides.read_text(encoding="utf-8")
    assert diff(REAL_LIKE, new) == [
        "-   vi: hàm mất mát, đo mức sai lệch giữa dự đoán và giá trị đúng",
        "+   vi: hàm đo mức sai lệch"]
    loss = next(t for t in load_overrides(overrides).terms if t.en == "loss")
    assert loss.aliases == ["loss function"]


def test_edit_scalar_value_in_place(overrides: Path) -> None:
    apply_override_edits(overrides, [GlossaryTerm(en="sigmoid", vi="hàm nén giá trị vào khoảng 0 đến 1")])
    assert diff(REAL_LIKE, overrides.read_text(encoding="utf-8")) == [
        "- sigmoid: hàm sigmoid, nén giá trị vào khoảng từ 0 đến 1",
        "+ sigmoid: hàm nén giá trị vào khoảng 0 đến 1"]


def test_exclude_new_word(overrides: Path) -> None:
    apply_override_edits(overrides, [], ["jailbreak"], today=DAY)
    new = overrides.read_text(encoding="utf-8")
    assert new.startswith(REAL_LIKE) and new.endswith("jailbreak: ~\n")
    assert "jailbreak" in load_overrides(overrides).excluded


def test_exclude_existing_entries(overrides: Path) -> None:
    apply_override_edits(overrides, [], ["sigmoid", "neural network", "model"])
    new = overrides.read_text(encoding="utf-8")
    assert sorted(diff(REAL_LIKE, new)) == sorted([
        "- neural network:",
        "-   vi: mạng nơ-ron, mô hình gồm nhiều lớp phép tính nối tiếp nhau",
        "-   aliases: [neural net]",
        "+ neural network: ~",
        "- sigmoid: hàm sigmoid, nén giá trị vào khoảng từ 0 đến 1",
        "+ sigmoid: ~"])
    result = load_overrides(overrides)
    assert {"sigmoid", "neural network", "model", "layer"} <= set(result.excluded)


def test_meaning_with_special_characters_round_trips(overrides: Path) -> None:
    tricky = {
        "ratio": 'tỉ lệ: phần "đúng" trên tổng # không phải comment',
        "hash": "ký hiệu #1 và: dấu hai chấm",
        "lead": "- bắt đầu bằng gạch",
    }
    apply_override_edits(overrides, [GlossaryTerm(en=k, vi=v) for k, v in tricky.items()], today=DAY)
    apply_override_edits(overrides, [GlossaryTerm(en="layer", vi="{lạ}: [x]")])
    got = {t.en: t.vi for t in load_overrides(overrides).terms}
    assert {k: got[k] for k in tricky} == tricky
    assert got["layer"] == "{lạ}: [x]" and "layer" not in load_overrides(overrides).excluded


def test_broken_file_is_not_touched(overrides: Path) -> None:
    broken = REAL_LIKE + "bad: [oops\n"
    overrides.write_text(broken, encoding="utf-8")
    with pytest.raises(OverridesError):
        apply_override_edits(overrides, [GlossaryTerm(en="x y", vi="z")])
    assert overrides.read_text(encoding="utf-8") == broken
    assert not (overrides.parent / "glossary_overrides.yaml.bak").exists()


def test_missing_file_is_created(tmp_path: Path) -> None:
    path = tmp_path / "new.yaml"
    apply_override_edits(path, [GlossaryTerm(en="linear layer", vi="lớp tuyến tính")], ["jailbreak"],
                         today=DAY)
    result = load_overrides(path)
    assert [t.en for t in result.terms] == ["linear layer"] and result.excluded == ["jailbreak"]


def test_rejects_empty_and_duplicates(overrides: Path) -> None:
    with pytest.raises(ValueError):
        apply_override_edits(overrides, [GlossaryTerm(en="a", vi="  ")])
    with pytest.raises(ValueError):
        apply_override_edits(overrides, [GlossaryTerm(en="a", vi="b")], ["A"])
    assert overrides.read_text(encoding="utf-8") == REAL_LIKE


def test_format_scalar() -> None:
    assert format_scalar("lớp ẩn") == "lớp ẩn"
    assert format_scalar("a: b") == '"a: b"'
    assert format_scalar("yes") == '"yes"'
    assert format_scalar("open source", as_key=True) == "open source"


# --- 5.2 danh sách cho phép --------------------------------------------------------------


def test_allowlist_create_append_dedupe(tmp_path: Path) -> None:
    path = tmp_path / "english_allowlist.yaml"
    assert add_allowed_word(path, "internet")
    assert path.read_text(encoding="utf-8").startswith("# Từ tiếng Anh được phép")
    path.write_text(path.read_text(encoding="utf-8") + "# ghi chú tay\n- cluster", encoding="utf-8")
    assert add_allowed_word(path, "pixel")
    assert not add_allowed_word(path, "Internet")
    text = path.read_text(encoding="utf-8")
    assert "# ghi chú tay\n- cluster\n- pixel\n" in text and text.count("internet") == 1
    assert load_allowlist(path) == {"internet", "cluster", "pixel"}
    assert add_allowed_word(path, "yes")  # cần trích dẫn để YAML không đọc thành bool
    assert "yes" in load_allowlist(path)


def test_allowlist_broken_file_not_written(tmp_path: Path) -> None:
    path = tmp_path / "english_allowlist.yaml"
    path.write_text("- [oops\n", encoding="utf-8")
    with pytest.raises(AllowlistError):
        add_allowed_word(path, "pixel")
    assert path.read_text(encoding="utf-8") == "- [oops\n"


# --- improve-extension-ux 1.1: gỡ khỏi danh sách cho phép (D45) --------------------------

ALLOW_TEXT = """\
# Từ tiếng Anh được phép giữ trong câu VI — sửa tay được.
- input
- data set   # thêm tay ngày 12/11
- cost
- parameters
"""


@pytest.fixture
def allowlist(tmp_path: Path) -> Path:
    path = tmp_path / "english_allowlist.yaml"
    path.write_text(ALLOW_TEXT, encoding="utf-8")
    return path


def test_remove_allowed_word_scenario(allowlist: Path) -> None:
    """Scenario "Gỡ từ khỏi danh sách cho phép": gỡ "Data Set" (hoa thường khác)."""
    assert remove_allowed_words(allowlist, ["Data Set"]) == ["data set"]
    text = allowlist.read_text(encoding="utf-8")
    assert diff(ALLOW_TEXT, text) == ["- - data set   # thêm tay ngày 12/11"]  # comment cuối dòng mất theo
    assert text.startswith("# Từ tiếng Anh được phép")
    assert load_allowlist(allowlist) == {"input", "cost", "parameters"}
    assert (allowlist.parent / "english_allowlist.yaml.bak").read_text(encoding="utf-8") == ALLOW_TEXT


def test_remove_allowed_word_plural_forms(allowlist: Path) -> None:
    assert sorted(remove_allowed_words(allowlist, ["parameter", "costs"])) == ["cost", "parameters"]
    assert load_allowlist(allowlist) == {"input", "data set"}


def test_remove_allowed_word_no_match_no_write(allowlist: Path) -> None:
    assert remove_allowed_words(allowlist, ["layer"]) == []
    assert remove_allowed_words(allowlist, []) == []
    assert allowlist.read_text(encoding="utf-8") == ALLOW_TEXT
    assert not (allowlist.parent / "english_allowlist.yaml.bak").exists()
    assert remove_allowed_words(allowlist.parent / "missing.yaml", ["x"]) == []


def test_remove_allowed_word_broken_file_untouched(allowlist: Path) -> None:
    allowlist.write_text("- input\n- [oops\n", encoding="utf-8")
    with pytest.raises(AllowlistError):
        remove_allowed_words(allowlist, ["input"])
    assert allowlist.read_text(encoding="utf-8") == "- input\n- [oops\n"
    assert not (allowlist.parent / "english_allowlist.yaml.bak").exists()


def test_remove_allowed_word_last_line_without_newline(tmp_path: Path) -> None:
    path = tmp_path / "a.yaml"
    path.write_text("- input\n- cost", encoding="utf-8")
    assert remove_allowed_words(path, ["cost"]) == ["cost"]
    assert path.read_text(encoding="utf-8") == "- input\n"


# --- improve-extension-ux 1.2: gỡ mục `từ: ~` khỏi file ghi đè (D45) ----------------------


def test_remove_excluded_only_that_line(overrides: Path) -> None:
    assert remove_excluded(overrides, ["layers"]) == ["layer"]
    new = overrides.read_text(encoding="utf-8")
    assert diff(REAL_LIKE, new) == ["- layer: ~           # lớp"]
    result = load_overrides(overrides)
    assert result.excluded == ["model"] and len(result.terms) == 4
    assert (overrides.parent / "glossary_overrides.yaml.bak").read_text(encoding="utf-8") == REAL_LIKE


def test_remove_excluded_keeps_entries_with_meaning(overrides: Path) -> None:
    assert remove_excluded(overrides, ["loss", "Sigmoid", "neural network"]) == []
    assert overrides.read_text(encoding="utf-8") == REAL_LIKE
    assert not (overrides.parent / "glossary_overrides.yaml.bak").exists()


def test_remove_excluded_null_spelling_and_multiword(tmp_path: Path) -> None:
    path = tmp_path / "o.yaml"
    path.write_text("# đầu\ndata set: null\nloss: hàm mất mát\nModel: ~\n", encoding="utf-8")
    assert sorted(remove_excluded(path, ["Data Set", "models"])) == ["Model", "data set"]
    assert path.read_text(encoding="utf-8") == "# đầu\nloss: hàm mất mát\n"


def test_remove_excluded_broken_file(overrides: Path) -> None:
    broken = REAL_LIKE + "bad: [oops\n"
    overrides.write_text(broken, encoding="utf-8")
    with pytest.raises(OverridesError):
        remove_excluded(overrides, ["layer"])
    assert overrides.read_text(encoding="utf-8") == broken
    assert not (overrides.parent / "glossary_overrides.yaml.bak").exists()
