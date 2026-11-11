"""Chia câu thành cue hiển thị (task 7.3, design D11).

- Phần VI chia thành các cue vừa `max_lines` dòng × `max_chars` ký tự; điểm ngắt ưu tiên:
  dấu kết câu > dấu phẩy/gạch > trước liên từ > khoảng trắng gần giữa. Không ngắt giữa thuật ngữ.
- Thời gian câu chia theo tỉ lệ ký tự VI, mỗi cue tối thiểu `min_seconds` nếu tổng cho phép.
- Phần EN chia thành cùng số cue theo tỉ lệ ký tự tương ứng, cắt tại ranh giới từ gần nhất,
  không cắt giữa thuật ngữ glossary → song ngữ dùng chung mốc thời gian.
- Thuật ngữ của cue gắn bằng `assign_terms` (task 7.1).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from vietsub.glossary import assign_terms, locate_terms
from vietsub.models import Cue, GlossaryTerm, Sentence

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


_GLUE = "\u00a0"  # khoảng trắng không ngắt — giữ thuật ngữ nhiều từ trên cùng một dòng


def _glue_terms(text: str, glossary: Sequence[GlossaryTerm]) -> str:
    chars = list(text)
    for start, end in _protected(text, glossary):
        for i in range(start, end):
            if chars[i] == " ":
                chars[i] = _GLUE
    return "".join(chars)


def wrap(text: str, max_chars: int, glossary: Sequence[GlossaryTerm] = ()) -> list[str]:
    """Xuống dòng tham lam theo từ, không tách thuật ngữ glossary nhiều từ sang hai dòng.

    Từ (hoặc thuật ngữ) dài hơn `max_chars` đứng riêng một dòng.
    """
    lines: list[str] = []
    cur = ""
    for word in _glue_terms(" ".join(text.split()), glossary).split(" "):
        cand = f"{cur} {word}" if cur else word
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return [line.replace(_GLUE, " ") for line in lines]


def fits(text: str, layout: CueLayout, glossary: Sequence[GlossaryTerm] = ()) -> bool:
    return len(wrap(text, layout.max_chars, glossary)) <= layout.max_lines


def _protected(text: str, glossary: Sequence[GlossaryTerm]) -> list[tuple[int, int]]:
    return [(m.start, m.end) for m in locate_terms(text, glossary)]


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


def split_vi(text: str, layout: CueLayout, glossary: Sequence[GlossaryTerm]) -> list[str]:
    """Chia đôi đệ quy cho tới khi mọi phần vừa một cue."""
    text = " ".join(text.split())
    if not text or fits(text, layout, glossary):
        return [text] if text else []
    cut = _best_break(text, _protected(text, glossary))
    if cut is None:
        return [text]
    left, right = text[:cut].strip(), text[cut:].strip()
    return split_vi(left, layout, glossary) + split_vi(right, layout, glossary)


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


def split_en(text: str, fractions: Sequence[float], glossary: Sequence[GlossaryTerm]) -> list[str]:
    """Chia EN thành len(fractions)+1 phần tại ranh giới từ gần vị trí tỉ lệ nhất.

    Không cắt giữa từ hay thuật ngữ glossary nhiều từ; nếu điểm gần nhất nằm trong thuật ngữ
    thì dời ra trước/sau thuật ngữ (phía gần hơn) — vì chỉ xét khoảng trắng ngoài thuật ngữ.
    """
    text = " ".join(text.split())
    cands = _space_positions(text, _protected(text, glossary))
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
    return [text[a:b].strip() for a, b in zip(bounds, bounds[1:])]


def sentence_to_cues(
    sentence: Sentence,
    vi: str,
    layout: CueLayout,
    glossary: Sequence[GlossaryTerm],
    first_id: int,
) -> list[Cue]:
    vi_parts = split_vi(vi, layout, glossary) or [vi.strip()]
    lengths = [len(p) for p in vi_parts]
    total_len = sum(lengths) or 1
    fractions: list[float] = []
    acc = 0
    for length in lengths[:-1]:
        acc += length
        fractions.append(acc / total_len)
    en_parts = split_en(sentence.text, fractions, glossary)

    span = max(0.0, sentence.end - sentence.start)
    durs = allocate_durations(lengths, span, layout.min_seconds)
    terms = assign_terms(sentence.text, vi_parts, glossary)

    cues: list[Cue] = []
    t = sentence.start
    for k, (en, part, d) in enumerate(zip(en_parts, vi_parts, durs)):
        end = sentence.end if k == len(vi_parts) - 1 else t + d
        cues.append(Cue(id=first_id + k, start=round(t, 3), end=round(end, 3), en=en, vi=part,
                        terms=terms[k]))
        t = end
    return cues


def build_cues(
    sentences: Sequence[Sentence],
    translations: Mapping[int, str],
    glossary: Sequence[GlossaryTerm],
    layout: CueLayout,
) -> list[Cue]:
    cues: list[Cue] = []
    prev_end = 0.0
    for s in sentences:
        vi = translations.get(s.id)
        if vi is None:
            continue
        start = max(s.start, prev_end)  # bảo đảm không chồng thời gian giữa các câu
        adjusted = Sentence(id=s.id, start=start, end=max(start, s.end), text=s.text)
        new = sentence_to_cues(adjusted, vi, layout, glossary, first_id=len(cues) + 1)
        cues.extend(new)
        prev_end = new[-1].end
    return cues



def reassign_terms(
    cues: Sequence[Cue],
    sentences: Sequence[Sentence],
    translations: Mapping[int, str],
    glossary: Sequence[GlossaryTerm],
) -> list[Cue]:
    """Gắn lại thuật ngữ cho cue đã có mà không đổi chữ hay thời gian (dùng cho `reglossary`).

    Cue được nhóm theo câu: phần VI của các cue liên tiếp nối lại đúng bằng bản dịch của câu
    (bất biến của `build_cues`). Không khớp được → lỗi, vì cache không nhất quán.
    """
    result: list[Cue] = []
    i = 0
    for s in sentences:
        vi = translations.get(s.id)
        if vi is None:
            continue
        target = " ".join(vi.split())
        group: list[Cue] = []
        while i < len(cues) and " ".join(c.vi for c in group) != target:
            group.append(cues[i])
            i += 1
        if " ".join(c.vi for c in group) != target:
            raise ValueError(f"cues.json không khớp bản dịch của câu {s.id} — chạy lại với --force=cues")
        terms = assign_terms(s.text, [c.vi for c in group], glossary)
        result.extend(c.model_copy(update={"terms": t}) for c, t in zip(group, terms))
    if i != len(cues):
        raise ValueError("cues.json có cue thừa so với bản dịch — chạy lại với --force=cues")
    return result
