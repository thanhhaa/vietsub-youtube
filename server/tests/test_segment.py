from __future__ import annotations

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
