"""Danh sách thuật ngữ giữ nguyên của video và bộ so khớp thuật ngữ (design D9, D115).

Danh sách giữ nguyên = danh sách tự động (`summary.json`, nguồn `auto`) ∪ danh sách cho phép của
người dùng (nguồn `user`, không gồm `BUILTIN_ALLOW`). Bộ so khớp dùng chung cho câu EN, câu VI,
chia cue và phát hiện từ tiếng Anh.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from vietsub.models import KeepTerm


class TermLike(Protocol):
    """Mục có dạng chuẩn `en` và các cách viết khác `aliases`."""

    @property
    def en(self) -> str: ...

    @property
    def aliases(self) -> Sequence[str]: ...


@dataclass(frozen=True)
class TermMatch:
    term: str  # `en` chuẩn của mục
    start: int
    end: int


def _pattern_regex(pattern: str) -> str:
    words = pattern.split()
    body = r"\s+".join(re.escape(w) for w in words)
    return rf"(?<!\w){body}(?:s|es)?(?!\w)"


@lru_cache(maxsize=256)
def _compiled(patterns: tuple[tuple[str, str], ...]) -> list[tuple[str, re.Pattern[str]]]:
    # Mẫu dài trước để "gradient descent" thắng "gradient" khi chồng nhau.
    ordered = sorted(patterns, key=lambda item: len(item[1]), reverse=True)
    return [(term, re.compile(_pattern_regex(p), re.IGNORECASE)) for term, p in ordered]


def _patterns(terms: Iterable[TermLike]) -> tuple[tuple[str, str], ...]:
    result: list[tuple[str, str]] = []
    for entry in terms:
        for p in (entry.en, *entry.aliases):
            if p.strip():
                result.append((entry.en, p.strip()))
    return tuple(result)


def locate_terms(text: str, terms: Iterable[TermLike]) -> list[TermMatch]:
    """Mọi lần xuất hiện (không chồng nhau, ưu tiên mẫu dài) theo vị trí trong `text`."""
    taken: list[tuple[int, int]] = []
    matches: list[TermMatch] = []
    for term, regex in _compiled(_patterns(terms)):
        for m in regex.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            matches.append(TermMatch(term, m.start(), m.end()))
    matches.sort(key=lambda m: m.start)
    return matches


def find_terms(text: str, terms: Iterable[TermLike]) -> list[str]:
    """Tập thuật ngữ (theo `en` chuẩn) có trong `text`, không trùng, theo vị trí xuất hiện.

    Không phân biệt hoa thường, theo ranh giới từ, tính aliases và số nhiều `s`/`es` của từ cuối.
    """
    seen: dict[str, None] = {}
    for match in locate_terms(text, terms):
        seen.setdefault(match.term, None)
    return list(seen)


def surface_terms(text: str, terms: Sequence[TermLike]) -> list[str]:
    """Thuật ngữ của câu theo đúng cách viết trong câu gốc (lần xuất hiện đầu), không trùng."""
    seen: dict[str, str] = {}
    for m in locate_terms(text, terms):
        seen.setdefault(m.term, text[m.start : m.end])
    return list(seen.values())


# Hư từ tiếng Anh một chữ: không bao giờ là thuật ngữ cần giữ (D127). Vẫn được phép xuất hiện trong
# câu VI nếu nằm trong danh sách cho phép, nhưng không bị đưa vào `terms` bắt buộc của request dịch.
FUNCTION_WORDS = frozenset("""
a an the of to in on at by for from with without into onto about over under up down out off
and or but nor so yet if then than as because while though although
is are was were be been being am do does did have has had will would shall should can could may might must
i me my mine you your yours he him his she her hers it its we us our ours they them their theirs
this that these those there here what which who whom whose when where why how
not no yes very just also too all any some each every both either neither
""".split())


def keep_list(auto: Iterable[KeepTerm], user: Iterable[str]) -> list[KeepTerm]:
    """Danh sách giữ nguyên của video (D115): tự động ∪ danh sách cho phép của người dùng.

    Trùng nhau (so chữ thường, gộp khoảng trắng) thì mục của người dùng thắng; cách viết khác của
    mục tự động vẫn được giữ để so khớp. Thứ tự: mục tự động trước, rồi mục chỉ có ở người dùng.
    Hư từ một chữ (`FUNCTION_WORDS`, D127) bị bỏ ở cả hai nguồn.
    """
    def norm(text: str) -> str:
        return " ".join(text.split()).lower()

    auto = [t for t in auto if norm(t.en) not in FUNCTION_WORDS]
    user_words = [" ".join(w.split()) for w in user if w.strip() and norm(w) not in FUNCTION_WORDS]
    user_keys = {norm(w): w for w in user_words}
    result: list[KeepTerm] = []
    seen: set[str] = set()
    for term in auto:
        key = norm(term.en)
        if not key or key in seen:
            continue
        seen.add(key)
        if key in user_keys:
            result.append(KeepTerm(en=user_keys[key], aliases=list(term.aliases)))
        else:
            result.append(term)
    for word in user_words:
        key = norm(word)
        if key not in seen:
            seen.add(key)
            result.append(KeepTerm(en=word))
    return result
