"""Lớp căn thời gian dùng chung (align-cue-timing D65, D70).

Mọi bước sau `source` làm việc trên danh sách từ có thời gian (`Word`), bất kể thời gian đến từ
dịch vụ transcription (`timed=True`) hay được ước lượng theo tỉ lệ ký tự (`timed=False`). Nhờ vậy
đổi dịch vụ chỉ cần sửa ranh giới transcription.

- `segment_words(seg)`: từ của một mảnh — có `words` thì dùng, không có thì ước lượng (cùng công
  thức D25 nên điểm tách câu bên trong mảnh không đổi).
- `load_silences(...)`: khoảng lặng của `audio/full.ogg` (ffmpeg `silencedetect`), cache
  `audio/silences.json`; không có audio thì rỗng, không tải lại.
- `snap_segments(...)`: dời ranh giới câu ước lượng bên trong mảnh vào giữa khoảng lặng gần nhất.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from pathlib import Path

from vietsub.cache import atomic_write_json, read_json
from vietsub.models import Segment, Word

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Dấu kết thúc câu (D4, D25) — dùng chung cho ước lượng từ và ghép câu
# ---------------------------------------------------------------------------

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
# Điểm tách bên trong mảnh (D25): token trước kết thúc bằng dấu kết câu (+ ký tự đóng), token sau
# bắt đầu bằng chữ hoa, chữ số hoặc ngoặc mở.
_INNER_HEAD_RE = re.compile(r"[.?!…][\"'”’)\]»]*$")
_INNER_NEXT_RE = re.compile(r"^[A-Z0-9\"'“‘(\[«]")


def ends_sentence(text: str, next_text: str | None) -> bool:
    """`text` (mảnh hoặc từ hiện tại) có kết thúc câu không, xét viết tắt và số thập phân."""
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


def is_inner_end(token: str, next_token: str) -> bool:
    """Ranh giới giữa hai token liền nhau trong một mảnh có phải điểm tách câu D25 không."""
    return bool(
        _INNER_HEAD_RE.search(token)
        and _INNER_NEXT_RE.match(next_token)
        and ends_sentence(token, next_token)
    )


def inner_ends(tokens: Sequence[str]) -> list[int]:
    """Chỉ số i (0..n-2) mà ranh giới sau token i là điểm tách câu bên trong mảnh."""
    return [i for i in range(len(tokens) - 1) if is_inner_end(tokens[i], tokens[i + 1])]


# ---------------------------------------------------------------------------
# Từ của mảnh (D65)
# ---------------------------------------------------------------------------


def estimate_words(seg: Segment, tokens: Sequence[str] | None = None) -> list[Word]:
    """Ước lượng thời gian từng token theo tỉ lệ ký tự (`timed=False`).

    Mỗi token chiếm `len(token)` cộng khoảng trắng phía sau; khoảng trắng tại điểm tách câu bên
    trong mảnh không được tính — đúng công thức D25 (thời gian chia theo độ dài các phần, không tính
    khoảng trắng ở mép), nên ranh giới câu rơi đúng chỗ `split_segments` cũ. Giữa hai từ không có
    khoảng trống; từ đầu bắt đầu tại `seg.start`, từ cuối kết thúc tại `seg.end`.
    """
    toks = list(tokens) if tokens is not None else seg.text.split()
    if not toks:
        return []
    cuts = set(inner_ends(toks))
    weights = [len(t) + (0 if i == len(toks) - 1 or i in cuts else 1) for i, t in enumerate(toks)]
    total = sum(weights) or 1
    duration = seg.end - seg.start
    words: list[Word] = []
    acc = 0
    t = seg.start
    for i, (tok, w) in enumerate(zip(toks, weights)):
        acc += w
        end = seg.end if i == len(toks) - 1 else round(seg.start + duration * acc / total, 3)
        words.append(Word(text=tok, start=t, end=end, timed=False))
        t = end
    return words


def segment_words(seg: Segment) -> list[Word]:
    """Từ của mảnh: `seg.words` nếu có, không thì ước lượng theo tỉ lệ ký tự."""
    if seg.words:
        return list(seg.words)
    return estimate_words(seg)


# ---------------------------------------------------------------------------
# Khoảng lặng (D70)
# ---------------------------------------------------------------------------

SILENCES_FILE = "silences.json"


def load_silences(
    audio_dir: Path, tools: object | None, noise_db: float, min_seconds: float
) -> list[tuple[float, float]]:
    """Khoảng lặng của `audio_dir/full.ogg`, cache trong `silences.json` theo ngưỡng.

    Không có audio (hoặc không có công cụ) → rỗng, không tải lại. Lỗi ffmpeg → rỗng kèm cảnh báo:
    bám khoảng lặng chỉ là cải thiện, không được làm hỏng job.
    """
    from vietsub.transcribe import FULL_NAME, TranscriptionError

    full = audio_dir / FULL_NAME
    if not full.exists() or tools is None:
        return []
    path = audio_dir / SILENCES_FILE
    params = {"noise_db": noise_db, "min_seconds": min_seconds}
    if path.exists():
        try:
            data = read_json(path)
            if data.get("params") == params:
                return [(float(s), float(e)) for s, e in data["silences"]]
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("silences.json hỏng → đo lại khoảng lặng")
    try:
        silences = tools.silences(full, noise_db, min_seconds)  # type: ignore[attr-defined]
    except (TranscriptionError, OSError, ValueError) as exc:
        log.warning("Không đo được khoảng lặng (%s) → giữ mốc ước lượng.", exc)
        return []
    atomic_write_json(path, {"params": params, "silences": [[s, e] for s, e in silences]})
    return [(float(s), float(e)) for s, e in silences]


def _rescale(words: Sequence[Word], old: tuple[float, float], new: tuple[float, float]) -> list[Word]:
    """Co giãn tuyến tính thời gian các từ ước lượng từ khoảng `old` sang `new`."""
    (a, b), (c, d) = old, new
    span = b - a

    def f(x: float) -> float:
        return round(c + (x - a) * (d - c) / span, 3) if span > 0 else c

    out = [w.model_copy(update={"start": f(w.start), "end": f(w.end)}) for w in words]
    if out:  # mép khớp đúng mốc mới, không lệch vì làm tròn
        out[0] = out[0].model_copy(update={"start": c})
        out[-1] = out[-1].model_copy(update={"end": d})
    return out


def snap_segment(
    seg: Segment, silences: Sequence[tuple[float, float]], window: float, min_silence: float
) -> Segment:
    """Dời ranh giới câu bên trong mảnh (ước lượng) vào giữa khoảng lặng gần nhất (D70).

    Chỉ áp cho mảnh không có `words`. Khoảng lặng phải dài ít nhất `min_silence`, tâm nằm trong
    ±`window` quanh mốc ước lượng và nằm giữa hai ranh giới kề bên. Ranh giới mảnh giữ nguyên.
    Mảnh có ranh giới được dời trả về kèm `words` ước lượng (`timed=False`) đã co giãn lại.
    """
    if seg.words or not silences:
        return seg
    words = estimate_words(seg)
    cuts = inner_ends([w.text for w in words])
    if not cuts:
        return seg
    bounds = [seg.start] + [words[i].end for i in cuts] + [seg.end]
    new_bounds = list(bounds)
    moved = False
    for k in range(1, len(bounds) - 1):
        b = bounds[k]
        lo, hi = new_bounds[k - 1], bounds[k + 1]
        cands = [
            (s + e) / 2 for s, e in silences
            if e - s >= min_silence and abs((s + e) / 2 - b) <= window and lo < (s + e) / 2 < hi
        ]
        if cands:
            new_bounds[k] = round(min(cands, key=lambda c: abs(c - b)), 3)
            moved = moved or new_bounds[k] != b
    if not moved:
        return seg
    pieces: list[Word] = []
    starts = [0] + [i + 1 for i in cuts]
    ends = [i + 1 for i in cuts] + [len(words)]
    for k, (a, z) in enumerate(zip(starts, ends)):
        pieces.extend(_rescale(words[a:z], (bounds[k], bounds[k + 1]), (new_bounds[k], new_bounds[k + 1])))
    return seg.model_copy(update={"words": pieces})


def snap_segments(
    segments: Sequence[Segment],
    silences: Sequence[tuple[float, float]],
    *,
    window: float,
    min_silence: float,
) -> list[Segment]:
    if not silences:
        return list(segments)
    return [snap_segment(s, silences, window, min_silence) for s in segments]
