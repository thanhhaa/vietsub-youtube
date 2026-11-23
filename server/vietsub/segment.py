"""Ghép mảnh transcript thành câu bằng quy tắc (design D4, task 4.1; align-cue-timing D71).

Ghép câu chạy trên luồng từ của mọi mảnh (`align.segment_words`). Luồng được chia thành các
"khối" tại những chỗ có thể ngắt câu:

- ranh giới mảnh (luôn là chỗ có thể ngắt, như trước);
- ranh giới giữa hai từ có thời gian thật (khoảng trống đo được);
- điểm tách câu bên trong mảnh (D25), khi bật `split_inner` (nhánh transcription).

Rồi áp thuật toán D4 trên các khối: ngắt khi khối kết thúc câu (dấu câu, trừ viết tắt và số
thập phân — chỉ xét ở ranh giới mảnh và điểm tách D25), khi khoảng trống tới khối sau lớn hơn
`silence_gap_seconds`, hoặc khi vượt giới hạn — khi đó cắt tại khoảng trống dài nhất. Từ ước lượng
không có khoảng trống nên phụ đề tác giả ra đúng kết quả như trước.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from vietsub.align import ABBREVIATIONS, ends_sentence, inner_ends, is_inner_end, segment_words
from vietsub.models import Segment, Sentence, Word

__all__ = ["ABBREVIATIONS", "build_sentences", "ends_sentence", "split_segments"]


def _normalize(text: str) -> str:
    return " ".join(text.split())


def split_segments(segments: Sequence[Segment]) -> list[Segment]:
    """Tách mảnh tại dấu kết thúc câu nằm giữa mảnh (D25, nhánh transcription).

    Wrapper trên luồng từ: điểm tách là `align.inner_ends`, thời gian lấy theo từ (có thời gian
    thật thì dùng, không thì chia theo tỉ lệ số ký tự). Phần cuối kết thúc đúng tại `end` của mảnh.
    """
    result: list[Segment] = []
    for seg in segments:
        words = segment_words(seg.model_copy(update={"text": _normalize(seg.text)}))
        cuts = inner_ends([w.text for w in words])
        if not cuts:
            result.append(seg)
            continue
        bounds = [0, *[i + 1 for i in cuts], len(words)]
        for a, z in zip(bounds, bounds[1:]):
            part = words[a:z]
            timed = any(w.timed for w in part)
            result.append(Segment(
                start=part[0].start,
                end=seg.end if z == len(words) else part[-1].end,
                text=" ".join(w.text for w in part),
                words=part if timed else None,
            ))
    return result


@dataclass
class _Block:
    """Dãy từ liền nhau không có chỗ ngắt câu bên trong."""

    words: list[Word]
    # Ranh giới sau khối được xét dấu kết thúc câu (ranh giới mảnh hoặc điểm tách D25).
    punct_end: bool

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end

    @property
    def n_words(self) -> int:
        return sum(len(w.text.split()) for w in self.words)


def _blocks(segments: Sequence[Segment], split_inner: bool) -> list[_Block]:
    blocks: list[_Block] = []
    for seg in segments:
        text = _normalize(seg.text)
        if not text:
            continue
        words = segment_words(seg.model_copy(update={"text": text}))
        cur: list[Word] = []
        for i, w in enumerate(words):
            cur.append(w)
            if i == len(words) - 1:
                blocks.append(_Block(cur, punct_end=True))
                break
            nxt = words[i + 1]
            inner_end = split_inner and is_inner_end(w.text, nxt.text)
            if inner_end or (w.timed and nxt.timed):
                blocks.append(_Block(cur, punct_end=inner_end))
                cur = []
    return blocks


def _too_long(buf: Sequence[_Block], max_words: int, max_seconds: float) -> bool:
    words = sum(b.n_words for b in buf)
    return words > max_words or (buf[-1].end - buf[0].start) > max_seconds


def _best_cut(buf: Sequence[_Block]) -> int:
    """Chỉ số ranh giới (1..len-1) có khoảng trống dài nhất; hoà → ranh giới muộn nhất."""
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
    split_inner: bool = False,
) -> list[Sentence]:
    """Ghép luồng từ thành câu; mỗi câu lấy start/end từ từ đầu và từ cuối của nó (D71).

    Ngắt câu khi: khối kết thúc bằng `. ? !` (trừ viết tắt, số thập phân), khoảng trống tới khối
    sau > `silence_gap_seconds`, hoặc câu vượt `max_words`/`max_seconds` — khi đó ngắt tại ranh
    giới có khoảng trống dài nhất trong phần đã gom (không vượt giới hạn). `split_inner`: tách tại
    dấu kết thúc câu nằm giữa mảnh (D25). `Sentence.words` chỉ ghi khi câu có từ có thời gian thật.
    """
    blocks = _blocks(segments, split_inner)

    groups: list[list[_Block]] = []
    buf: list[_Block] = []

    for idx, block in enumerate(blocks):
        buf.append(block)
        # Vượt giới hạn: buf[:-1] còn trong giới hạn nên mọi phần đầu buf[:cut] (cut ≤ len-1)
        # đều hợp lệ; chọn ranh giới có khoảng trống dài nhất, giữ phần còn lại để gom tiếp.
        # Một khối đơn lẻ đã vượt giới hạn thì giữ nguyên (không cắt giữa mảnh ước lượng).
        while len(buf) > 1 and _too_long(buf, max_words, max_seconds):
            cut = _best_cut(buf)
            groups.append(buf[:cut])
            buf = buf[cut:]

        nxt = blocks[idx + 1] if idx + 1 < len(blocks) else None
        if nxt is None:
            break
        punct = block.punct_end and ends_sentence(block.words[-1].text, nxt.words[0].text)
        if punct or (nxt.start - block.end) > silence_gap_seconds:
            groups.append(buf)
            buf = []

    if buf:
        groups.append(buf)

    sentences: list[Sentence] = []
    for i, group in enumerate(groups, start=1):
        words = [w for b in group for w in b.words]
        sentences.append(Sentence(
            id=i,
            start=words[0].start,
            end=words[-1].end,
            text=" ".join(w.text for w in words),
            words=words if any(w.timed for w in words) else None,
        ))
    return sentences
