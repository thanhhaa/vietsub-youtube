"""Chia câu thành cue hiển thị (task 7.3, design D11).

- Phần VI chia thành các cue vừa `max_lines` dòng × `max_chars` ký tự; điểm ngắt ưu tiên:
  dấu kết câu > dấu phẩy/gạch > trước liên từ > khoảng trắng gần giữa. Không ngắt giữa thuật ngữ
  của danh sách giữ nguyên (D115).
- Thời gian câu chia theo tỉ lệ ký tự VI, mỗi cue tối thiểu `min_seconds` nếu tổng cho phép.
- Phần EN chia thành cùng số cue theo tỉ lệ ký tự tương ứng, cắt tại ranh giới từ gần nhất,
  không cắt giữa thuật ngữ → song ngữ dùng chung mốc thời gian.
- Cue không mang danh sách thuật ngữ (D116); khung thuật ngữ do extension tính.
- align-cue-timing: câu có thời gian từ thật thì ranh giới cue = thời điểm bắt đầu của từ EN đầu
  tiên thuộc cue sau (D72); cue cuối của câu được giữ thêm `linger_seconds` (D73).
"""

from __future__ import annotations

import logging
import re
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from vietsub.cache import VideoCache
from vietsub.models import Cue, Sentence, Word
from vietsub.terms import TermLike, locate_terms

log = logging.getLogger(__name__)

# Điểm ngắt ưu tiên: ngắt TRƯỚC liên từ / hư từ mở đầu cụm — gần như không bao giờ cắt giữa từ ghép
# (D11; danh sách hiệu chỉnh sau khi xem cue thật của video 6FkRvTtUc-o — Open Questions).
CONJUNCTIONS = ("và", "nhưng", "vì", "nên", "rằng", "để", "hoặc", "mà", "thì", "khi", "nếu")
FUNCTION_WORDS = (
    "của", "các", "những", "một", "là", "cho", "với", "trong", "từ", "theo", "về", "bằng",
    "trên", "dưới", "giữa", "sau", "trước", "tại", "ở", "đến", "tới", "qua", "như", "hay",
    "được", "bị", "đã", "sẽ", "đang", "cũng", "không", "chứ", "do", "nhờ", "tức", "nghĩa",
)
BREAK_BEFORE = frozenset(CONJUNCTIONS + FUNCTION_WORDS)
# Cụm hai âm tiết không được tách dù âm tiết sau nằm trong BREAK_BEFORE.
KEEP_TOGETHER = frozenset({
    "thay vì", "bởi vì", "tại vì", "trở nên", "cho nên", "vì vậy", "do đó", "tức là",
    "nghĩa là", "như vậy", "có thể", "không những", "mà còn", "hay là", "hoặc là", "rồi thì",
})

_SENTENCE_END = ".?!;:…"
_SOFT = ",—–"


@dataclass(frozen=True)
class CueLayout:
    max_lines: int = 2
    max_chars: int = 42
    min_seconds: float = 1.0
    linger_seconds: float = 0.0  # D73 — pipeline truyền `cue_linger_seconds` (mặc định 0,5)


_GLUE = "\u00a0"  # khoảng trắng không ngắt — giữ thuật ngữ nhiều từ trên cùng một dòng


def _glue_terms(text: str, keep_terms: Sequence[TermLike]) -> str:
    chars = list(text)
    for start, end in _protected(text, keep_terms):
        for i in range(start, end):
            if chars[i] == " ":
                chars[i] = _GLUE
    return "".join(chars)


def wrap(text: str, max_chars: int, keep_terms: Sequence[TermLike] = ()) -> list[str]:
    """Xuống dòng tham lam theo từ, không tách thuật ngữ nhiều từ sang hai dòng.

    Từ (hoặc thuật ngữ) dài hơn `max_chars` đứng riêng một dòng.
    """
    lines: list[str] = []
    cur = ""
    for word in _glue_terms(" ".join(text.split()), keep_terms).split(" "):
        cand = f"{cur} {word}" if cur else word
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return [line.replace(_GLUE, " ") for line in lines]


def fits(text: str, layout: CueLayout, keep_terms: Sequence[TermLike] = ()) -> bool:
    return len(wrap(text, layout.max_chars, keep_terms)) <= layout.max_lines


def _protected(text: str, keep_terms: Sequence[TermLike]) -> list[tuple[int, int]]:
    return [(m.start, m.end) for m in locate_terms(text, keep_terms)]


def _inside(pos: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(s < pos < e for s, e in spans)


def _space_positions(text: str, spans: Sequence[tuple[int, int]]) -> list[int]:
    """Vị trí các khoảng trắng (ranh giới từ) không nằm trong thuật ngữ."""
    return [m.start() for m in re.finditer(r" ", text) if not _inside(m.start(), spans)]


def _priority(text: str, pos: int) -> int:
    before = text[:pos].rstrip()
    after = text[pos:].lstrip().lower()
    if before.endswith(tuple(_SENTENCE_END)):
        return 3
    if before.endswith(tuple(_SOFT)):
        return 2
    next_word = after.split(" ", 1)[0] if after else ""
    prev_word = before.split()[-1].lower() if before.split() else ""
    if next_word in BREAK_BEFORE and f"{prev_word} {next_word}" not in KEEP_TOGETHER:
        return 1
    return 0


def _best_break(text: str, spans: Sequence[tuple[int, int]]) -> int | None:
    cands = _space_positions(text, spans)
    if not cands:
        return None
    n = len(text)
    mid = n / 2
    # Điểm ngắt ưu tiên chỉ xét ở vùng giữa để không sinh cue quá ngắn.
    central = [p for p in cands if 0.25 * n <= p <= 0.75 * n]
    pool = central or cands
    return max(pool, key=lambda p: (_priority(text, p), -abs(p - mid)))


def split_vi(text: str, layout: CueLayout, keep_terms: Sequence[TermLike]) -> list[str]:
    """Chia đôi đệ quy cho tới khi mọi phần vừa một cue."""
    text = " ".join(text.split())
    if not text or fits(text, layout, keep_terms):
        return [text] if text else []
    cut = _best_break(text, _protected(text, keep_terms))
    if cut is None:
        return [text]
    left, right = text[:cut].strip(), text[cut:].strip()
    return split_vi(left, layout, keep_terms) + split_vi(right, layout, keep_terms)


def allocate_durations(weights: Sequence[int], total: float, min_seconds: float) -> list[float]:
    """Chia `total` theo tỉ lệ `weights`; nâng cue ngắn lên `min_seconds` nếu tổng cho phép."""
    n = len(weights)
    w = [max(1, x) for x in weights]
    if n * min_seconds > total:
        return [total * x / sum(w) for x in w]
    fixed: dict[int, float] = {}
    while True:
        free = [i for i in range(n) if i not in fixed]
        remaining = total - sum(fixed.values())
        wsum = sum(w[i] for i in free)
        durs = {i: remaining * w[i] / wsum for i in free}
        short = [i for i, d in durs.items() if d < min_seconds]
        if not short:
            return [fixed.get(i, durs.get(i, 0.0)) for i in range(n)]
        for i in short:
            fixed[i] = min_seconds


def split_en(
    text: str, fractions: Sequence[float], keep_terms: Sequence[TermLike]
) -> tuple[list[str], list[int]]:
    """Chia EN thành len(fractions)+1 phần tại ranh giới từ gần vị trí tỉ lệ nhất.

    Không cắt giữa từ hay thuật ngữ nhiều từ; nếu điểm gần nhất nằm trong thuật ngữ
    thì dời ra trước/sau thuật ngữ (phía gần hơn) — vì chỉ xét khoảng trắng ngoài thuật ngữ.
    Trả thêm chỉ số token (tách theo khoảng trắng) bắt đầu của mỗi phần (D72).
    """
    text = " ".join(text.split())
    cands = _space_positions(text, _protected(text, keep_terms))
    cuts: list[int] = []
    last = 0
    for frac in fractions:
        target = frac * len(text)
        options = [p for p in cands if p > last]
        if not options:
            cuts.append(len(text))
            last = len(text)
            continue
        p = min(options, key=lambda q: abs(q - target))
        cuts.append(p)
        last = p
    bounds = [0, *cuts, len(text)]
    parts = [text[a:b].strip() for a, b in zip(bounds, bounds[1:])]
    starts = [len(text[:a].split()) for a in bounds[:-1]]
    return parts, starts


def _word_index(words: Sequence[Word], token_index: int) -> int:
    """Chỉ số từ chứa token thứ `token_index` (từ có thể gồm nhiều token, vd. "here —");
    token nằm giữa một từ → từ kế tiếp."""
    acc = 0
    for i, w in enumerate(words):
        if acc >= token_index:
            return i
        acc += len(w.text.split())
    return len(words)


def word_boundaries(
    words: Sequence[Word], token_starts: Sequence[int], start: float, end: float, min_seconds: float
) -> list[float]:
    """Mốc ranh giới giữa các cue của câu theo thời gian từ (D72).

    Ranh giới trước cue k+1 = `start` của từ EN đầu tiên của cue đó. Nếu thời lượng câu cho phép
    mọi cue dài ít nhất `min_seconds`, ranh giới được dời ít nhất có thể, ưu tiên dời về sau.
    """
    bounds: list[float] = []
    prev = start
    for tok in token_starts[1:]:
        i = _word_index(words, tok)
        b = words[i].start if i < len(words) else end
        b = min(max(b, prev), end)
        bounds.append(b)
        prev = b
    n = len(bounds) + 1
    if n * min_seconds <= end - start + 1e-9:
        prev = start
        for k in range(len(bounds)):          # dời về sau cho cue phía trước đủ dài
            bounds[k] = max(bounds[k], prev + min_seconds)
            prev = bounds[k]
        nxt = end
        for k in reversed(range(len(bounds))):  # kéo về trước nếu cue phía sau thiếu
            bounds[k] = min(bounds[k], nxt - min_seconds)
            nxt = bounds[k]
    return bounds


def sentence_to_cues(
    sentence: Sentence,
    vi: str,
    layout: CueLayout,
    keep_terms: Sequence[TermLike],
    first_id: int,
) -> list[Cue]:
    vi_parts = split_vi(vi, layout, keep_terms) or [vi.strip()]
    lengths = [len(p) for p in vi_parts]
    total_len = sum(lengths) or 1
    fractions: list[float] = []
    acc = 0
    for length in lengths[:-1]:
        acc += length
        fractions.append(acc / total_len)
    en_parts, token_starts = split_en(sentence.text, fractions, keep_terms)

    words = sentence.words
    if words and any(w.timed for w in words):
        inner = word_boundaries(words, token_starts, sentence.start, sentence.end, layout.min_seconds)
    else:  # không có thời gian từ thật → chia theo tỉ lệ độ dài VI như trước
        span = max(0.0, sentence.end - sentence.start)
        durs = allocate_durations(lengths, span, layout.min_seconds)
        inner, t = [], sentence.start
        for d in durs[:-1]:
            t += d
            inner.append(t)
    bounds = [sentence.start, *inner, sentence.end]

    return [
        Cue(id=first_id + k, start=round(bounds[k], 3), end=round(bounds[k + 1], 3), en=en, vi=part)
        for k, (en, part) in enumerate(zip(en_parts, vi_parts))
    ]


def build_cues(
    sentences: Sequence[Sentence],
    translations: Mapping[int, str],
    keep_terms: Sequence[TermLike],
    layout: CueLayout,
) -> list[Cue]:
    cues: list[Cue] = []
    last_of_sentence: list[int] = []  # chỉ số cue cuối của mỗi câu
    prev_end = 0.0
    for s in sentences:
        vi = translations.get(s.id)
        if vi is None:
            continue
        start = max(s.start, prev_end)  # bảo đảm không chồng thời gian giữa các câu
        adjusted = s.model_copy(update={"start": start, "end": max(start, s.end)})
        new = sentence_to_cues(adjusted, vi, layout, keep_terms, first_id=len(cues) + 1)
        cues.extend(c.model_copy(update={"sid": s.id}) for c in new)  # D131
        last_of_sentence.append(len(cues) - 1)
        prev_end = new[-1].end
    if layout.linger_seconds > 0:
        # D73: giữ cue cuối của câu thêm một chút, không vượt thời điểm bắt đầu của cue kế tiếp.
        for i in last_of_sentence:
            limit = cues[i + 1].start if i + 1 < len(cues) else float("inf")
            end = min(cues[i].end + layout.linger_seconds, max(limit, cues[i].end))
            cues[i] = cues[i].model_copy(update={"end": round(end, 3)})
    return cues


def assign_sentence_ids(cues: Sequence[Cue], sentences: Sequence[Sentence]) -> list[Cue]:
    """Gán `sid` cho cue của cache cũ (D132): `id` của câu cuối cùng có `start ≤ cue.start + 0.001`.

    Đúng với cue do `build_cues` sinh: cue đầu mỗi câu bắt đầu ở `max(s.start, prev_end) ≥ s.start` và mọi
    cue của một câu nằm trước câu sau. Cue nằm trước câu đầu tiên (không xảy ra với cache do pipeline ghi)
    thuộc câu đầu tiên. Không có câu thì trả cue như cũ.
    """
    if not sentences:
        return list(cues)
    ordered = sorted(sentences, key=lambda s: s.start)
    starts = [s.start for s in ordered]
    out: list[Cue] = []
    for c in cues:
        i = max(bisect_right(starts, c.start + 0.001) - 1, 0)
        out.append(c.model_copy(update={"sid": ordered[i].id}))
    return out


def with_sentence_ids(cache: VideoCache, raw: Any) -> Any:
    """Cue (JSON) của cache cũ thiếu `sid` → gán từ `sentences.json` (D132); lỗi đọc thì trả như cũ."""
    if not isinstance(raw, list) or all(isinstance(c, dict) and "sid" in c for c in raw):
        return raw
    try:
        cues = [Cue.model_validate(c) for c in raw]
        sentences = [Sentence.model_validate(s) for s in cache.read_step("sentences")]
    except Exception as exc:  # noqa: BLE001 — thiếu/hỏng sentences.json: extension tự suy câu (D134)
        log.info("Không bổ sung sid cho %s: %s", cache.video_id, exc)
        return raw
    if not sentences:
        return raw
    return [{**c, "sid": cue.sid} for c, cue in zip(raw, assign_sentence_ids(cues, sentences))]
