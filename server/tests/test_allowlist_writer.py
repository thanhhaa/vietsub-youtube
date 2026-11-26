"""Ghi danh sách cho phép (task 5.2, design D29, D30, D45) — chuyển từ test file ghi đè đã bỏ."""

from __future__ import annotations

import difflib
from pathlib import Path

import pytest

from vietsub.allowlist_writer import add_allowed_word, format_scalar, remove_allowed_words
from vietsub.validate import AllowlistError, load_allowlist


def diff(old: str, new: str) -> list[str]:
    return [line for line in difflib.ndiff(old.splitlines(), new.splitlines())
            if line[:2] in ("- ", "+ ")]


def test_format_scalar() -> None:
    assert format_scalar("lớp ẩn") == "lớp ẩn"
    assert format_scalar("a: b") == '"a: b"'
    assert format_scalar("yes") == '"yes"'
    assert format_scalar("open source", as_key=True) == "open source"
    assert format_scalar("a: b", in_list=True) == '"a: b"'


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
