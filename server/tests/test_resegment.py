from __future__ import annotations

import json
from pathlib import Path

import pytest

from vietsub.fetch import parse_json3
from vietsub.models import Cue, KeepTerm, Sentence
from vietsub.terms import locate_terms
from vietsub.resegment import CueLayout, allocate_durations, build_cues, fits, split_vi, wrap
from vietsub.segment import build_sentences

GD = KeepTerm(en="gradient descent")
LOSS = KeepTerm(en="loss")
G = [GD, LOSS]
LAYOUT = CueLayout(max_lines=2, max_chars=42, min_seconds=1.0)


def check_invariants(sentences: list[Sentence], tr: dict[int, str], cues: list[Cue],
                     glossary: list[KeepTerm], layout: CueLayout = LAYOUT) -> None:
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
        linger = layout.linger_seconds
        assert all(s.start - 1e-9 <= c.start <= c.end <= s.end + 1e-9 for c in group[:-1])
        assert s.start - 1e-9 <= group[-1].start and s.end - 1e-9 <= group[-1].end <= s.end + linger + 1e-9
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
    assert (c.start, c.end, c.en, c.vi) == (1.0, 3.5, s[0].text, tr[1])
    assert "terms" not in c.model_dump()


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
    assert ["gradient descent" in c.vi for c in cues].count(True) == 1  # không bị cắt đôi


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
    glossary = [KeepTerm(en=t["en"], aliases=t.get("aliases", []))
                for t in json.loads(REAL_GL.read_text(encoding="utf-8"))["terms"]]
    cues = build_cues(sentences, tr, glossary, LAYOUT)
    check_invariants(sentences, tr, cues, glossary)
    assert 623 < len(cues) < 3 * 623


def test_wrap_keeps_terms_on_one_line() -> None:
    sgd = KeepTerm(en="stochastic gradient descent")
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


# --- align-cue-timing 5.1–5.2: thời gian cue theo từ (D72) và giữ cue (D73) ------------------

from vietsub.models import Word  # noqa: E402
from vietsub.resegment import sentence_to_cues, split_en, word_boundaries  # noqa: E402


def timed_sentence(sid: int, words: list[tuple[str, float, float]]) -> Sentence:
    ws = [Word(text=w, start=s, end=e) for w, s, e in words]
    return Sentence(id=sid, start=ws[0].start, end=ws[-1].end, text=" ".join(w.text for w in ws), words=ws)


def test_split_en_returns_start_token_indices() -> None:
    parts, starts = split_en("I just calmly waited near them and walked back.", [0.6], [])
    assert len(parts) == 2 and starts[0] == 0
    assert starts[1] == len(parts[0].split())


def test_cue_boundary_at_english_word_start() -> None:
    """Scenario "Ranh giới cue theo từ tiếng Anh": cue 2 bắt đầu bằng "walked" (390.1 s)."""
    s = timed_sentence(1, [("I", 388.3, 388.4), ("just", 388.4, 388.7), ("calmly", 388.7, 389.2),
                           ("waited", 389.2, 389.6), ("near", 389.6, 389.8), ("them", 389.8, 389.95),
                           ("and", 389.95, 390.05), ("walked", 390.1, 390.4), ("back", 390.4, 390.8),
                           ("to", 390.8, 391.0), ("the", 391.0, 391.1), ("harbor.", 391.1, 391.6)])
    assert word_boundaries(s.words or [], [0, 7], s.start, s.end, 1.0) == [390.1]
    vi = "Tôi chỉ bình tĩnh đứng đợi gần họ, rồi đi bộ về bến cảng mà không nói thêm một lời nào cả."
    cues = sentence_to_cues(s, vi, LAYOUT, [], first_id=1)
    assert len(cues) >= 2
    for prev, cue in zip(cues, cues[1:]):
        first = cue.en.split()[0]
        w = next(x for x in s.words or [] if x.text == first)
        assert prev.end == cue.start == w.start
    assert cues[0].start == 388.3 and cues[-1].end == 391.6


def test_short_cue_boundary_moved_minimally() -> None:
    """Scenario "Cue quá ngắn theo thời gian từ": câu 3,0–6,0 s, từ đầu cue 2 lúc 3,4 s → 4,0 s."""
    words = [Word(text="a", start=3.0, end=3.3), Word(text="b", start=3.4, end=5.0),
             Word(text="c", start=5.0, end=6.0)]
    assert word_boundaries(words, [0, 1], 3.0, 6.0, 1.0) == [4.0]
    assert word_boundaries(words, [0, 2], 3.0, 6.0, 1.0) == [5.0]  # đã đủ dài → giữ
    assert word_boundaries(words, [0, 2], 3.0, 5.5, 1.0) == [4.5]  # cue sau thiếu → kéo về trước
    # 3 cue × 1,0 s > 1,5 s: không đủ tổng → giữ mốc từ, chỉ kẹp vào cuối câu
    assert word_boundaries(words, [0, 1, 2], 3.0, 4.5, 1.0) == [3.4, 4.5]


def test_sentence_without_word_times_keeps_proportional_timing() -> None:
    """Scenario "Câu không có thời gian từ" (phụ đề tác giả, hoặc chỉ có từ ước lượng)."""
    vi = "Chúng ta tối thiểu hoá loss bằng gradient descent, rồi kiểm tra lại mô hình trên tập kiểm định."
    plain = Sentence(id=1, start=0.0, end=6.0, text="We minimize the loss with gradient descent and check it.")
    est = plain.model_copy(update={"words": [Word(text=w, start=0.0, end=6.0, timed=False)
                                             for w in plain.text.split()]})
    a = sentence_to_cues(plain, vi, LAYOUT, G, first_id=1)
    assert len(a) >= 2
    durs = allocate_durations([len(c.vi) for c in a], 6.0, 1.0)
    assert a[0].end == pytest.approx(durs[0], abs=1e-3)
    assert sentence_to_cues(est, vi, LAYOUT, G, first_id=1) == a


LINGER = CueLayout(max_lines=2, max_chars=42, min_seconds=1.0, linger_seconds=0.5)


def test_linger_into_pause_after_sentence() -> None:
    """Scenario "Khoảng lặng sau câu": từ cuối 390,5 s, câu sau 391,1 s → cue cuối tới 391,0 s."""
    s1 = timed_sentence(1, [("I", 389.0, 389.5), ("left.", 389.5, 390.5)])
    s2 = timed_sentence(2, [("Then", 391.1, 391.5), ("nothing.", 391.5, 392.9)])
    s3 = timed_sentence(3, [("Okay.", 393.2, 394.0)])
    cues = build_cues([s1, s2, s3], {1: "Tôi đi.", 2: "Rồi chẳng có gì.", 3: "Được."}, [], LINGER)
    assert [c.end for c in cues] == [391.0, 393.2, 394.5]
    assert [c.start for c in cues] == [389.0, 391.1, 393.2]  # scenario "Khoảng lặng ngắn sau câu"


def _no_overlap(cues: list[Cue]) -> None:
    assert all(c.start <= c.end for c in cues)
    assert all(a.end <= b.start + 1e-9 for a, b in zip(cues, cues[1:])), "cue chồng thời gian"


def test_no_overlap_on_all_fixtures() -> None:
    """Kiểm trên fixture thật: phụ đề tác giả và transcript 29RNfxge9ws (không có từ), cộng một
    bản có từ giả lập từ chính transcript đó."""
    fixtures = Path(__file__).parent / "fixtures"
    manual = build_sentences(parse_json3((fixtures / "manual_6FkRvTtUc-o.json3").read_text(encoding="utf-8")))
    from vietsub.models import Segment

    raw = json.loads((fixtures / "transcribed_29RNfxge9ws_source.json").read_text(encoding="utf-8"))
    segs = [Segment.model_validate(x) for x in raw]
    transcribed = build_sentences(segs, split_inner=True)
    from vietsub.align import estimate_words

    timed_segs = [s.model_copy(update={"words": [w.model_copy(update={"timed": True})
                                                 for w in estimate_words(s)]}) for s in segs]
    timed = build_sentences(timed_segs, split_inner=True)
    assert all(s.words for s in timed)
    for sentences in (manual, transcribed, timed):
        tr = {s.id: ("Câu dịch dài vừa phải cho phép chia thành nhiều cue khác nhau, " * 2).strip()
              for s in sentences}
        for layout in (LAYOUT, LINGER):
            cues = build_cues(sentences, tr, [], layout)
            _no_overlap(cues)
            check_invariants(sentences, tr, cues, [], layout)


# --- add-sentence-shortcuts 1.1 (D131): số thứ tự câu trong cue -----------------------


def test_build_cues_sid_per_sentence() -> None:
    en = ("So if you have training data like this, which is linearly separable, and now you want to find "
          "some optimal set of weights and biases that will minimize some loss term with gradient descent.")
    vi = ("Vậy nếu bạn có dữ liệu huấn luyện như thế này, vốn tách được tuyến tính, và giờ bạn muốn tìm "
          "một bộ trọng số và hệ số chệch tối ưu để tối thiểu hoá một thành phần loss bằng gradient descent.")
    s = [Sentence(id=1, start=0.0, end=2.0, text="Hello there."),
         Sentence(id=2, start=2.0, end=3.0, text="Skipped."),          # không có bản dịch → bị bỏ
         Sentence(id=3, start=10.0, end=22.0, text=en),
         Sentence(id=4, start=22.0, end=24.0, text="Done.")]
    cues = build_cues(s, {1: "Xin chào.", 3: vi, 4: "Xong."}, G, LAYOUT)
    sids = [c.sid for c in cues]
    assert sids[0] == 1 and sids[-1] == 4
    assert sids.count(3) == len(cues) - 2 >= 3     # câu dài chia ≥ 3 cue, cùng sid
    assert 2 not in sids
    assert [c.id for c in cues] == list(range(1, len(cues) + 1))
    assert all(c.model_dump()["sid"] == c.sid for c in cues)


def test_cue_without_sid_serializes_without_key() -> None:
    c = Cue(id=1, start=0.0, end=1.0, en="a", vi="b")
    assert "sid" not in c.model_dump() and '"sid"' not in c.model_dump_json()
    assert Cue.model_validate({"id": 1, "start": 0, "end": 1, "en": "a", "vi": "b", "sid": 7}).sid == 7


def test_assign_sentence_ids_matches_build_cues() -> None:
    """D132: suy `sid` từ thời gian cho cue không có `sid` ra đúng như `build_cues` ghi (kể cả câu chồng giờ)."""
    from vietsub.resegment import assign_sentence_ids

    s = [Sentence(id=1, start=0.0, end=2.0, text="Hello there."),
         Sentence(id=2, start=1.5, end=4.0, text="This sentence overlaps the first one a little bit."),
         Sentence(id=5, start=9.0, end=21.0, text=("So if you have training data like this, which is linearly "
                                                    "separable, and now you want to find some optimal set of "
                                                    "weights and biases that will minimize some loss."))]
    tr = {1: "Xin chào.", 2: "Câu này chồng lên câu đầu một chút.",
          5: ("Vậy nếu bạn có dữ liệu huấn luyện như thế này, vốn tách được tuyến tính, và giờ bạn muốn "
              "tìm một bộ trọng số và hệ số chệch tối ưu để tối thiểu hoá loss.")}
    for layout in (LAYOUT, CueLayout(max_lines=2, max_chars=42, min_seconds=1.0, linger_seconds=0.8)):
        cues = build_cues(s, tr, G, layout)
        plain = [c.model_copy(update={"sid": None}) for c in cues]
        assert [c.sid for c in assign_sentence_ids(plain, s)] == [c.sid for c in cues]
    assert assign_sentence_ids(plain, []) == plain
