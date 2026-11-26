"""Chuẩn hoá từ của dịch vụ transcription thành mảnh (add-transcribe-providers D100, D101).

Mỗi client trả danh sách `(text_có_dấu_câu, start, end)` theo thời gian toàn video. Ở đây:
1. bỏ từ đệm um/uh (D101), giữ nguyên dạng nói tắt và dấu câu của dịch vụ;
2. cắt thành `Segment` tại từ kết thúc câu hoặc khi mảnh đủ `max_words` từ (D100). Mọi từ có
   `timed=True`, nên các bước sau đi đúng nhánh "có thời gian từ" hiện có.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from vietsub.align import ends_sentence
from vietsub.models import Segment, Word

RawWord = tuple[str, float, float]

FILLERS = frozenset({"um", "umm", "uh", "uhh", "uhm", "erm"})

_NORM_DROP = re.compile(r"[^\w]|_", re.UNICODE)


def _norm(token: str) -> str:
    """Chữ thường, bỏ dấu câu: "Um," → "um"; "uh-huh" → "uhhuh" (không phải từ đệm)."""
    return _NORM_DROP.sub("", token.lower())


def _capitalize(token: str) -> str:
    """Viết hoa chữ cái đầu tiên (bỏ qua dấu mở ngoặc/nháy đứng trước)."""
    for i, ch in enumerate(token):
        if ch.isalpha():
            return token[:i] + ch.upper() + token[i + 1:]
    return token


def drop_fillers(words: Sequence[RawWord]) -> list[RawWord]:
    """Bỏ token từ đệm cùng dấu câu dính theo; thời gian các từ còn lại giữ nguyên (D101).

    Từ đệm đứng đầu câu (viết hoa, ở đầu transcript hoặc sau từ kết thúc câu) → viết hoa từ kế
    tiếp được giữ lại. "uh-huh", "oh", "hmm" mang nghĩa nên được giữ.
    """
    out: list[RawWord] = []
    capitalize_next = False
    prev_text: str | None = None  # token đứng trước trong transcript gốc (kể cả từ đệm)
    for text, start, end in words:
        at_sentence_start = prev_text is None or ends_sentence(prev_text, text)
        if _norm(text) in FILLERS:
            if at_sentence_start and text[:1].isupper():
                capitalize_next = True
        else:
            if capitalize_next:
                text = _capitalize(text)
                capitalize_next = False
            out.append((text, start, end))
        prev_text = text
    return out


def words_to_segments(words: Sequence[RawWord], max_words: int) -> list[Segment]:
    """Cắt luồng từ thành mảnh tại từ kết thúc câu (`align.ends_sentence`) hoặc khi đủ
    `max_words` từ. Thời gian được giữ tăng dần: `start` không lùi so với từ trước, `end ≥ start`."""
    cleaned: list[Word] = []
    prev_start = 0.0
    for text, start, end in words:
        text = text.strip()
        if not text:
            continue
        s = max(float(start), prev_start)
        e = max(float(end), s)
        cleaned.append(Word(text=text, start=round(s, 3), end=round(e, 3), timed=True))
        prev_start = s

    segments: list[Segment] = []
    buf: list[Word] = []
    for i, word in enumerate(cleaned):
        buf.append(word)
        nxt = cleaned[i + 1].text if i + 1 < len(cleaned) else None
        if nxt is None or ends_sentence(word.text, nxt) or len(buf) >= max_words:
            segments.append(Segment(start=buf[0].start, end=buf[-1].end,
                                    text=" ".join(w.text for w in buf), words=buf))
            buf = []
    return segments


def normalize_words(words: Sequence[RawWord], max_words: int) -> list[Segment]:
    """Bỏ từ đệm rồi cắt thành mảnh — đường chung của mọi dịch vụ trả thời gian từ."""
    return words_to_segments(drop_fillers(words), max_words)
