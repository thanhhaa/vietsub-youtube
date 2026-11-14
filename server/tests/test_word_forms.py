"""Bảng ca so khớp dạng từ dùng chung với extension (task 1.5, design D44)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vietsub.validate import forms_overlap

CASES = json.loads((Path(__file__).parent / "fixtures" / "word_forms_cases.json")
                   .read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize(("a", "b", "match"), CASES)
def test_word_forms_cases(a: str, b: str, match: bool) -> None:
    assert forms_overlap(a, b) is match
    assert forms_overlap(b, a) is match  # đối xứng
