"""Kiểm tra kết quả dịch (task 4.4, design D6) — toàn hàm thuần.

- `check_chunk`: tính toàn vẹn của một cụm (đủ id, không thừa, không rỗng).
- `missing_terms` / `compute_warnings`: phát hiện câu thiếu thuật ngữ và câu bị rút gọn.
  Dùng chung cho pipeline (ghi `meta.warnings`) và `review.py` (tính lại khi render).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from vietsub.glossary import find_terms
from vietsub.models import GlossaryTerm, Sentence, TranslationWarning


def check_chunk(sent_ids: Sequence[int], items: Iterable[tuple[int, str]]) -> list[str]:
    """Danh sách vấn đề của một cụm; rỗng nghĩa là hợp lệ."""
    expected = set(sent_ids)
    problems: list[str] = []
    seen: set[int] = set()
    for item_id, vi in items:
        if item_id not in expected:
            problems.append(f"id thừa {item_id}")
        elif item_id in seen:
            problems.append(f"id trùng {item_id}")
        elif not vi.strip():
            problems.append(f"bản dịch rỗng cho id {item_id}")
        seen.add(item_id)
    missing = sorted(expected - seen)
    if missing:
        problems.append(f"thiếu id {missing}")
    return problems


def missing_terms(en: str, vi: str, glossary: Sequence[GlossaryTerm]) -> list[str]:
    """Thuật ngữ có trong câu EN nhưng không có trong câu VI (cùng bộ so khớp D9)."""
    required = find_terms(en, glossary)
    if not required:
        return []
    present = set(find_terms(vi, glossary))
    return [t for t in required if t not in present]


# Câu EN ngắn hơn ngưỡng này ("Yeah.", "It's slightly biased.") cho tỉ lệ độ dài nhiễu → không xét.
MIN_RATIO_CHECK_CHARS = 25


def length_ratio(en: str, vi: str) -> float:
    en_len = len(en.strip())
    return len(vi.strip()) / en_len if en_len else 1.0


def compute_warnings(
    sentences: Sequence[Sentence],
    translations: Mapping[int, str],
    glossary: Sequence[GlossaryTerm],
    min_length_ratio: float,
) -> list[TranslationWarning]:
    """Cảnh báo cho mọi câu đã dịch; câu chưa dịch bị bỏ qua."""
    warnings: list[TranslationWarning] = []
    for s in sentences:
        vi = translations.get(s.id)
        if vi is None:
            continue
        lost = missing_terms(s.text, vi, glossary)
        if lost:
            warnings.append(TranslationWarning(type="missing_term", id=s.id, terms=lost))
        ratio = length_ratio(s.text, vi)
        if len(s.text.strip()) >= MIN_RATIO_CHECK_CHARS and ratio < min_length_ratio:
            warnings.append(TranslationWarning(type="length_ratio", id=s.id, ratio=round(ratio, 3)))
    return warnings
