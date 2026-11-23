from __future__ import annotations

import pytest

from vietsub.models import Segment
from vietsub.segment import build_sentences, ends_sentence


def seg(start: float, end: float, text: str) -> Segment:
    return Segment(start=start, end=end, text=text)


def test_sentence_split_across_segments() -> None:
    out = build_sentences([seg(1.0, 2.0, "We minimize the"), seg(2.0, 3.5, "loss with gradient descent.")])
    assert len(out) == 1
    assert out[0].text == "We minimize the loss with gradient descent."
    assert (out[0].start, out[0].end) == (1.0, 3.5)


def test_multiple_sentences_and_ids() -> None:
    out = build_sentences([
        seg(0, 1, "Hello everyone."),
        seg(1, 2, "Today we talk"),
        seg(2, 3, "about attention?"),
        seg(3, 4, "Yes!"),
    ])
    assert [s.text for s in out] == ["Hello everyone.", "Today we talk about attention?", "Yes!"]
    assert [s.id for s in out] == [1, 2, 3]


def test_abbreviation_and_decimal_do_not_end_sentence() -> None:
    out = build_sentences([
        seg(0, 1, "We use optimizers, e.g."),
        seg(1, 2, "Adam and SGD."),
        seg(2, 3, "The rate is 3."),
        seg(3, 4, "5 percent higher than Dr."),
        seg(4, 5, "Smith reported."),
    ])
    assert [s.text for s in out] == [
        "We use optimizers, e.g. Adam and SGD.",
        "The rate is 3. 5 percent higher than Dr. Smith reported.",
    ]


def test_ends_sentence_with_closing_quote() -> None:
    assert ends_sentence('he said "stop."', "Then")
    assert ends_sentence("(see above.)", "Then")
    assert not ends_sentence("the value 2.", "5 more")
    assert ends_sentence("version 2.", "Next")


def test_silence_gap_ends_sentence() -> None:
    out = build_sentences([seg(0, 1, "so this is"), seg(2.5, 3, "another idea")], silence_gap_seconds=1.2)
    assert [s.text for s in out] == ["so this is", "another idea"]
    out = build_sentences([seg(0, 1, "so this is"), seg(2.1, 3, "one idea")], silence_gap_seconds=1.2)
    assert [s.text for s in out] == ["so this is one idea"]


def test_missing_punctuation_breaks_at_longest_silence() -> None:
    # 6 mảnh × 3 từ = 18 từ > max 10. Khoảng lặng dài nhất trước giới hạn: giữa mảnh 2 và 3.
    segs = [
        seg(0.0, 1.0, "a b c"),
        seg(1.1, 2.0, "d e f"),
        seg(2.9, 3.5, "g h i"),   # lặng 0.9 s trước mảnh này
        seg(3.6, 4.5, "j k l"),
        seg(4.6, 5.5, "m n o"),
        seg(5.6, 6.5, "p q r"),
    ]
    out = build_sentences(segs, max_words=10, max_seconds=100)
    assert out[0].text == "a b c d e f"
    assert (out[0].start, out[0].end) == (0.0, 2.0)
    assert all(len(s.text.split()) <= 10 for s in out)
    assert " ".join(s.text for s in out) == " ".join(s.text for s in segs)


def test_max_seconds_limit() -> None:
    segs = [seg(i * 2.0, i * 2.0 + 1.9, f"w{i}") for i in range(20)]
    out = build_sentences(segs, max_words=100, max_seconds=15)
    assert all(s.end - s.start <= 15 for s in out)
    assert " ".join(s.text for s in out) == " ".join(s.text for s in segs)


def test_whitespace_and_empty_segments() -> None:
    out = build_sentences([seg(0, 1, "  hello\n world "), seg(1, 1.5, "   "), seg(1.5, 2, "again.")])
    assert [s.text for s in out] == ["hello world again."]
    assert build_sentences([]) == []


# --- add-translation-review 3.1: tách mảnh transcription (D25) ---------------------------

from vietsub.segment import split_segments  # noqa: E402


def test_split_segment_with_inner_sentence_boundary() -> None:
    segs = [Segment(start=10.0, end=14.0, text="a conventional warehouse. So on wet days, we"),
            Segment(start=14.0, end=16.0, text="store the bikes there.")]
    parts = split_segments(segs)
    assert [p.text for p in parts] == ["a conventional warehouse.", "So on wet days, we",
                                       "store the bikes there."]
    assert 10.0 < parts[0].end < 14.0
    assert parts[0].end == pytest.approx(10.0 + 4.0 * 25 / 43, abs=1e-3)
    assert parts[1].start == parts[0].end and parts[1].end == 14.0
    sentences = build_sentences(parts)
    assert [s.text for s in sentences] == ["a conventional warehouse.",
                                           "So on wet days, we store the bikes there."]
    assert sentences[0].start == 10.0 and 10.0 < sentences[0].end < 14.0
    assert sentences[1].start == parts[0].end and sentences[1].end == 16.0


def test_split_keeps_abbreviations_and_decimals() -> None:
    seg = Segment(start=0.0, end=3.0, text="e.g. a value of 3.5 is fine")
    assert split_segments([seg]) == [seg]
    seg2 = Segment(start=0.0, end=3.0, text="As Dr. Smith said, use approx. 3. 5 units")
    assert split_segments([seg2]) == [seg2]


def test_split_multiple_points_preserves_duration() -> None:
    seg = Segment(start=5.0, end=17.0, text='Right. Is it? "Yes!" (Okay.) 3 more to go')
    parts = split_segments([seg])
    assert [p.text for p in parts] == ["Right.", "Is it?", '"Yes!"', "(Okay.)", "3 more to go"]
    assert parts[0].start == 5.0 and parts[-1].end == 17.0
    assert all(a.end == b.start for a, b in zip(parts, parts[1:]))
    assert sum(p.end - p.start for p in parts) == pytest.approx(12.0)


# --- align-cue-timing 4.1: ghép câu trên luồng từ (D71) -----------------------------------

from vietsub.models import Word  # noqa: E402


def timed_seg(words: list[tuple[str, float, float]]) -> Segment:
    ws = [Word(text=t, start=s, end=e) for t, s, e in words]
    return Segment(start=ws[0].start, end=ws[-1].end, text=" ".join(w.text for w in ws), words=ws)


def test_sentence_boundary_from_word_times() -> None:
    """Scenario "Ranh giới câu theo thời gian từ"."""
    prev = timed_seg([("I", 386.6, 386.8), ("didn't", 386.8, 387.1), ("need", 387.1, 387.4)])
    seg = timed_seg([("tickets.", 387.5, 387.9), ("I", 388.3, 388.4), ("just", 388.4, 388.7),
                     ("calmly", 388.7, 389.2), ("waited", 389.2, 389.6), ("near", 389.6, 389.8),
                     ("them", 389.8, 391.9)])
    out = build_sentences([prev, seg], split_inner=True)
    assert [s.text for s in out] == ["I didn't need tickets.", "I just calmly waited near them"]
    assert (out[0].start, out[0].end) == (386.6, 387.9)
    assert out[1].start == 388.3
    assert out[0].words is not None and [w.text for w in out[0].words][-1] == "tickets."
    assert all(w.timed for w in out[1].words or [])


def test_lowercase_unpunctuated_cut_at_longest_word_gap() -> None:
    """Scenario "Transcript chữ thường không dấu câu": >40 từ, khoảng trống 0,6 s sau từ 23."""
    words, t = [], 0.0
    for i in range(1, 51):
        words.append((f"w{i}", t, t + 0.25))
        t += 0.25 + (0.6 if i == 23 else 0.05)
    segs = [timed_seg(words[a:a + 10]) for a in range(0, 50, 10)]  # từ 23 nằm giữa mảnh 3
    out = build_sentences(segs, max_words=40, max_seconds=100, split_inner=True)
    first, second = out[0], out[1]
    assert first.text.split() == [f"w{i}" for i in range(1, 24)]
    assert first.end == words[22][2]
    assert second.text.split()[0] == "w24" and second.start == words[23][1]
    assert " ".join(s.text for s in out) == " ".join(w for w, _, _ in words)


def test_long_pause_inside_segment_ends_sentence() -> None:
    """Scenario "Khoảng lặng dài giữa một mảnh": 1,5 s giữa từ 8 và từ 9."""
    words, t = [], 0.0
    for i in range(1, 13):
        words.append((f"w{i}", t, t + 0.3))
        t += 0.3 + (1.5 if i == 8 else 0.05)
    out = build_sentences([timed_seg(words)], silence_gap_seconds=1.2)
    assert [s.text.split()[-1] for s in out] == ["w8", "w12"]
    assert out[1].text.split()[0] == "w9"


def test_inner_end_needs_split_inner_for_punctuation() -> None:
    seg = timed_seg([("Right.", 5.0, 5.4), ("So", 5.5, 5.7), ("let's", 5.7, 6.0), ("begin", 6.0, 7.0)])
    assert len(build_sentences([seg])) == 1  # phụ đề tác giả / tắt D25: không tách bên trong mảnh
    assert [s.text for s in build_sentences([seg], split_inner=True)] == ["Right.", "So let's begin"]


def test_split_inner_on_estimated_segments_matches_old_flow() -> None:
    """Scenario "Mảnh transcription chứa ranh giới câu" — không có từ, chia theo tỉ lệ ký tự."""
    segs = [Segment(start=10.0, end=14.0, text="a conventional warehouse. So on wet days, we"),
            Segment(start=14.0, end=16.0, text="store the bikes there.")]
    out = build_sentences(segs, split_inner=True)
    assert [s.text for s in out] == ["a conventional warehouse.",
                                     "So on wet days, we store the bikes there."]
    assert out[0].end == pytest.approx(10.0 + 4.0 * 25 / 43, abs=1e-3)
    assert out[1].start == out[0].end and out[1].end == 16.0
    assert out[0].words is None and out[1].words is None  # chỉ ghi khi có từ thật
    assert build_sentences(split_segments(segs)) == out


def test_manual_subs_real_fixture_byte_identical(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Hồi quy: phụ đề tác giả thật ra `sentences.json` giống hệt bản tạo bằng code trước D71."""
    from pathlib import Path

    from vietsub.cache import atomic_write_json
    from vietsub.fetch import parse_json3

    fixtures = Path(__file__).parent / "fixtures"
    segs = parse_json3((fixtures / "manual_6FkRvTtUc-o.json3").read_text(encoding="utf-8"))
    atomic_write_json(tmp_path / "sentences.json", build_sentences(segs))
    golden = (fixtures / "golden_6FkRvTtUc-o_sentences.json").read_bytes()
    assert (tmp_path / "sentences.json").read_bytes() == golden
