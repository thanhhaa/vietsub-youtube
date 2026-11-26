"""Danh sách giữ nguyên và bộ so khớp thuật ngữ (D9, D115)."""

from __future__ import annotations

from vietsub.models import KeepTerm
from vietsub.terms import find_terms, keep_list, locate_terms, surface_terms

AUTO = [KeepTerm(en="gradient descent", aliases=["GD"], reading="ˈɡreɪ.di.ənt dɪˈsent"),
        KeepTerm(en="loss", reading="lɒs")]


def test_keep_list_union_user_wins_and_keeps_aliases() -> None:
    merged = keep_list(AUTO, ["Gradient  Descent", "internet", "loss", "internet"])
    assert [t.en for t in merged] == ["Gradient Descent", "loss", "internet"]
    assert merged[0].aliases == ["GD"] and merged[0].reading == ""
    assert merged[2] == KeepTerm(en="internet")


def test_keep_list_empty_sources() -> None:
    assert keep_list([], []) == []
    assert keep_list(AUTO, []) == AUTO
    assert keep_list([], ["  ", "dropout"]) == [KeepTerm(en="dropout")]


def test_matching_whole_words_plural_and_aliases() -> None:
    text = "GD minimizes losses, not lossless gradient descents."
    assert find_terms(text, AUTO) == ["gradient descent", "loss"]
    assert [text[m.start:m.end] for m in locate_terms(text, AUTO)] == ["GD", "losses", "gradient descents"]
    assert surface_terms(text, AUTO) == ["GD", "losses"]
