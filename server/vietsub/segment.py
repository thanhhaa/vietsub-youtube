"""Ghép mảnh transcript thành câu bằng quy tắc (design D4, task 4.1)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from vietsub.models import Segment, Sentence

# Viết tắt phổ biến kết thúc bằng dấu chấm nhưng không kết thúc câu (so khớp chữ thường).
ABBREVIATIONS = frozenset(
    {
        "e.g.", "i.e.", "cf.", "vs.", "approx.", "fig.", "eq.", "no.", "vol.", "al.",
        "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "st.", "inc.", "ltd.",
    }
)

_TRAILING_CLOSERS = "\"'”’)]»"
_END_RE = re.compile(r"[.?!…]$")
_DECIMAL_TAIL_RE = re.compile(r"\d\.$")
_STARTS_WITH_DIGIT_RE = re.compile(r"^\d")


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _word_count(text: str) -> int:
    return len(text.split())


def ends_sentence(text: str, next_text: str | None) -> bool:
    """`text` (mảnh hiện tại) có kết thúc câu không, xét viết tắt và số thập phân."""
    stripped = text.rstrip().rstrip(_TRAILING_CLOSERS)
    if not _END_RE.search(stripped):
        return False
    last_word = stripped.split()[-1].lower() if stripped.split() else ""
    if last_word in ABBREVIATIONS:
        return False
    # "giá trị là 3." + "5 phần trăm" → số thập phân bị cắt ngang hai mảnh.
    if _DECIMAL_TAIL_RE.search(stripped) and next_text and _STARTS_WITH_DIGIT_RE.match(next_text):
        return False
    return True


def _too_long(buf: Sequence[Segment], max_words: int, max_seconds: float) -> bool:
    words = sum(_word_count(s.text) for s in buf)
    return words > max_words or (buf[-1].end - buf[0].start) > max_seconds


def _best_cut(buf: Sequence[Segment]) -> int:
    """Chỉ số ranh giới (1..len-1) có khoảng lặng dài nhất; hoà → ranh giới muộn nhất."""
    best, best_gap = len(buf) - 1, float("-inf")
    for i in range(1, len(buf)):
        gap = buf[i].start - buf[i - 1].end
        if gap >= best_gap:
            best, best_gap = i, gap
    return best


def build_sentences(
    segments: Sequence[Segment],
    *,
    silence_gap_seconds: float = 1.2,
    max_words: int = 40,
    max_seconds: float = 15.0,
) -> list[Sentence]:
    """Ghép mảnh liên tiếp thành câu; mỗi câu lấy start/end từ các mảnh tạo nên nó.

    Ngắt câu khi: mảnh kết thúc bằng `. ? !` (trừ viết tắt, số thập phân), khoảng lặng tới
    mảnh sau > `silence_gap_seconds`, hoặc câu vượt `max_words`/`max_seconds` — khi đó ngắt
    tại ranh giới mảnh có khoảng lặng dài nhất trong phần đã gom (không vượt giới hạn).
    """
    items = [Segment(start=s.start, end=s.end, text=_normalize(s.text)) for s in segments]
    items = [s for s in items if s.text]

    groups: list[list[Segment]] = []
    buf: list[Segment] = []

    for idx, seg in enumerate(items):
        buf.append(seg)
        # Vượt giới hạn: buf[:-1] còn trong giới hạn nên mọi phần đầu buf[:cut] (cut ≤ len-1)
        # đều hợp lệ; chọn ranh giới có khoảng lặng dài nhất, giữ phần còn lại để gom tiếp.
        # Một mảnh đơn lẻ đã vượt giới hạn thì giữ nguyên (không cắt giữa mảnh).
        while len(buf) > 1 and _too_long(buf, max_words, max_seconds):
            cut = _best_cut(buf)
            groups.append(buf[:cut])
            buf = buf[cut:]

        nxt = items[idx + 1] if idx + 1 < len(items) else None
        if nxt is None:
            break
        if ends_sentence(seg.text, nxt.text) or (nxt.start - seg.end) > silence_gap_seconds:
            groups.append(buf)
            buf = []

    if buf:
        groups.append(buf)

    return [
        Sentence(
            id=i,
            start=group[0].start,
            end=group[-1].end,
            text=" ".join(s.text for s in group),
        )
        for i, group in enumerate(groups, start=1)
    ]
