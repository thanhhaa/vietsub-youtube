"""Xuất `en.srt`/`vi.srt` từ cue (task 7.4)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from vietsub.models import Cue
from vietsub.resegment import wrap
from vietsub.terms import TermLike


def format_timestamp(seconds: float) -> str:
    """`HH:MM:SS,mmm` (làm tròn tới mili giây, không âm)."""
    ms = max(0, round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(
    cues: Sequence[Cue],
    lang: Literal["en", "vi"],
    *,
    max_chars: int = 42,
    keep_terms: Sequence[TermLike] = (),
) -> str:
    blocks: list[str] = []
    n = 0
    for cue in cues:
        text = cue.en if lang == "en" else cue.vi
        if not text.strip():
            continue  # phần EN có thể rỗng khi câu EN ít từ hơn số cue
        n += 1
        lines = wrap(text, max_chars, keep_terms)
        blocks.append(
            f"{n}\n{format_timestamp(cue.start)} --> {format_timestamp(cue.end)}\n" + "\n".join(lines)
        )
    return "\n\n".join(blocks) + "\n" if blocks else ""
