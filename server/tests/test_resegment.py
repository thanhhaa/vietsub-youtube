from __future__ import annotations

import json
from pathlib import Path

import pytest

from vietsub.fetch import parse_json3
from vietsub.models import Cue, GlossaryTerm, Sentence
from vietsub.glossary import locate_terms
from vietsub.resegment import CueLayout, allocate_durations, build_cues, fits, split_vi, wrap
from vietsub.segment import build_sentences

GD = GlossaryTerm(en="gradient descent", vi="phương pháp giảm dần độ dốc")
LOSS = GlossaryTerm(en="loss", vi="hàm mất mát")
G = [GD, LOSS]
LAYOUT = CueLayout(max_lines=2, max_chars=42, min_seconds=1.0)


def check_invariants(sentences: list[Sentence], tr: dict[int, str], cues: list[Cue],
                     glossary: list[GlossaryTerm], layout: CueLayout = LAYOUT) -> None:
    by_sentence: dict[int, list[Cue]] = {}
    it = iter(cues)
    for s in sentences:
        group: list[Cue] = []
        target = " ".join(tr[s.id].split())
        while " ".join(c.vi for c in group) != target:
            group.append(next(it))
        by_sentence[s.id] = group
    assert [c.id for c in cues] == list(range(1, len(cues) + 1))
    for a, b in zip(cues, cues[1:]):
        assert a.end <= b.start + 1e-9, "cue chồng thời gian"
    for s in sentences:
        group = by_sentence[s.id]
        en = " ".join(s.text.split())
        assert " ".join(c.en for c in group if c.en) == en           # nối EN = câu gốc
        assert all(s.start - 1e-9 <= c.start <= c.end <= s.end + 1e-9 for c in group)
        assert group[-1].end == pytest.approx(s.end)
        words = en.split()
        for c in group:
            if c.en:                                               # không cắt giữa từ
                parts = c.en.split()
                assert any(words[i:i + len(parts)] == parts for i in range(len(words)))
            assert fits(c.vi, layout) or len(c.vi.split()) == 1 or " " not in c.vi
        for attr, full in (("en", en), ("vi", " ".join(tr[s.id].split()))):
            parts = [getattr(c, attr) for c in group if getattr(c, attr)]
            bounds, pos = [], 0
            for p in parts[:-1]:                                   # vị trí ranh giới trong câu nối
                pos += len(p) + 1
                bounds.append(pos - 1)
            for m in locate_terms(full, glossary):                 # không thuật ngữ nào vắt qua ranh giới
                assert not any(m.start < b < m.end for b in bounds), (attr, full[m.start:m.end])


def test_short_sentence_single_cue() -> None:
    s = [Sentence(id=1, start=1.0, end=3.5, text="We minimize the loss with gradient descent.")]
    tr = {1: "Chúng ta tối thiểu hoá loss bằng gradient descent."}
    cues = build_cues(s, tr, G, LAYOUT)
    assert len(cues) == 1
    c = cues[0]
    assert (c.start, c.end, c.en, c.vi, c.terms) == (1.0, 3.5, s[0].text, tr[1], ["loss", "gradient descent"])


def test_long_sentence_split_shares_timing() -> None:
    en = ("So if you have training data like this, which is linearly separable, and now you want to find "
          "some optimal set of weights and biases that will minimize some loss term with gradient descent.")
    vi = ("Vậy nếu bạn có dữ liệu huấn luyện như thế này, vốn tách được tuyến tính, và giờ bạn muốn tìm "
          "một bộ trọng số và hệ số chệch tối ưu để tối thiểu hoá một thành phần loss bằng gradient descent.")
    s = [Sentence(id=1, start=10.0, end=22.0, text=en)]
    cues = build_cues(s, {1: vi}, G, LAYOUT)
    assert len(cues) >= 3
    check_invariants(s, {1: vi}, cues, G)
    assert all(c.end - c.start >= 1.0 - 1e-9 for c in cues)
    assert any("gradient descent" in c.vi for c in cues)
    assert ["gradient descent" in c.terms for c in cues].count(True) == 1


def test_break_prefers_punctuation() -> None:
    vi = ("Đây là phần đầu tiên của một câu khá dài và nhiều chữ, còn đây là phần thứ hai "
          "cũng dài tương tự như vậy")
    parts = split_vi(vi, LAYOUT, [])
    assert parts[0].endswith(",")


def test_break_never_inside_term() -> None:
    vi = "x" * 30 + " cập nhật bằng gradient descent " + "y" * 30
    for p in split_vi(vi, CueLayout(max_lines=1, max_chars=42), G):
        assert not p.endswith("gradient") and not p.startswith("descent")


def test_allocate_durations_min_seconds() -> None:
    d = allocate_durations([100, 5, 100], 10.0, 1.0)
    assert sum(d) == pytest.approx(10.0) and min(d) == pytest.approx(1.0)
    assert allocate_durations([1, 1, 1], 2.0, 1.0) == pytest.approx([2 / 3] * 3)  # không đủ tổng


def test_overlapping_sentences_are_shifted() -> None:
    s = [Sentence(id=1, start=0.0, end=5.0, text="First one."), Sentence(id=2, start=4.0, end=6.0, text="Second.")]
    cues = build_cues(s, {1: "Câu một.", 2: "Câu hai."}, [], LAYOUT)
    assert cues[1].start == pytest.approx(5.0)


def test_wrap() -> None:
    assert wrap("aaa bbb ccc", 7) == ["aaa bbb", "ccc"]
    assert wrap("x" * 50, 42) == ["x" * 50]


REAL_TR = Path(__file__).resolve().parents[2] / "docs" / "eval" / "6FkRvTtUc-o-translation-r4.json"
REAL_GL = Path(__file__).resolve().parents[2] / "docs" / "eval" / "6FkRvTtUc-o-glossary-r4.json"


@pytest.mark.skipif(not REAL_TR.exists(), reason="thiếu bản dịch thật vòng 4")
def test_invariants_on_real_lecture() -> None:
    segs = parse_json3((Path(__file__).parent / "fixtures" / "manual_6FkRvTtUc-o.json3").read_text(encoding="utf-8"))
    sentences = build_sentences(segs)
    tr = {int(k): v for k, v in json.loads(REAL_TR.read_text(encoding="utf-8")).items()}
    assert len(tr) == len(sentences) == 623
    glossary = [GlossaryTerm(**t) for t in json.loads(REAL_GL.read_text(encoding="utf-8"))["terms"]]
    cues = build_cues(sentences, tr, glossary, LAYOUT)
    check_invariants(sentences, tr, cues, glossary)
    assert 623 < len(cues) < 3 * 623


def test_wrap_keeps_terms_on_one_line() -> None:
    sgd = GlossaryTerm(en="stochastic gradient descent", vi="giảm dần độ dốc ngẫu nhiên")
    text = "khác nhau của những thứ như stochastic gradient descent, vân vân."
    assert wrap(text, 42) == ["khác nhau của những thứ như stochastic", "gradient descent, vân vân."]
    assert wrap(text, 42, [sgd]) == ["khác nhau của những thứ như", "stochastic gradient descent, vân vân."]


def test_priority_function_words_and_keep_together() -> None:
    from vietsub.resegment import _priority

    t = "là có những quy tắc kinh nghiệm tổng quát nào thật sự"
    assert _priority(t, t.index(" nghiệm")) == 0
    t2 = "tìm một điểm cực tiểu trên toàn bộ dữ liệu"
    assert _priority(t2, t2.index(" trên")) == 1
    t3 = "thay vì nói underfitting"
    assert _priority(t3, t3.index(" vì")) == 0
    t4 = "làm cho mạng trở nên dễ huấn luyện"
    assert _priority(t4, t4.index(" nên")) == 0
