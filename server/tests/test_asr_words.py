"""add-transcribe-providers 3.1, 3.2: lọc từ đệm và chia mảnh từ thời gian từ (D100, D101)."""

from __future__ import annotations

from vietsub.asr_words import drop_fillers, normalize_words, words_to_segments
from vietsub.segment import build_sentences


def _words(text: str, start: float = 0.0, step: float = 0.5) -> list[tuple[str, float, float]]:
    return [(tok, round(start + i * step, 3), round(start + i * step + 0.4, 3))
            for i, tok in enumerate(text.split())]


def _text(words: list[tuple[str, float, float]]) -> str:
    return " ".join(w[0] for w in words)


# --- 3.1 lọc từ đệm (requirement "Lọc từ đệm, giữ nguyên dạng nói tắt") ---------------------


def test_contractions_are_kept() -> None:
    """Scenario "Dạng nói tắt được giữ"."""
    words = _words("I'm gonna be honest, I kinda wanna stop.")
    out = drop_fillers(words)
    assert out == words
    assert all(w in _text(out) for w in ("gonna", "kinda", "wanna"))


def test_fillers_dropped_and_times_kept() -> None:
    """Scenario "Từ đệm bị bỏ": "Um, so I, uh, think it works." → "So I, think it works."."""
    words = _words("Um, so I, uh, think it works.")
    out = drop_fillers(words)
    assert _text(out) == "So I, think it works."
    kept = {w[0].lower(): (w[1], w[2]) for w in words}
    for text, start, end in out:
        assert (start, end) == kept[text.lower()]


def test_filler_variants_and_meaningful_words() -> None:
    words = _words("Umm I think, uhh, we uhm erm UH should. Uh-huh, oh, hmm, yes.")
    assert _text(drop_fillers(words)) == "I think, we should. Uh-huh, oh, hmm, yes."


def test_filler_at_sentence_start_after_period_capitalizes_next() -> None:
    assert _text(drop_fillers(_words("It works. Uh, then we stop. And uh, we go."))) == (
        "It works. Then we stop. And we go.")


def test_lowercase_filler_mid_sentence_does_not_capitalize() -> None:
    assert _text(drop_fillers(_words("so um the model"))) == "so the model"


def test_filler_at_end_of_transcript() -> None:
    assert _text(drop_fillers(_words("That is it, um."))) == "That is it,"
    assert drop_fillers(_words("Uh.")) == []
    assert drop_fillers([]) == []


# --- 3.2 words_to_segments (D100) ---------------------------------------------------------


def test_segments_cut_at_sentence_end_with_timed_words() -> None:
    words = _words("Is it big? Yes. We use e.g. Adam here. Done")
    segs = words_to_segments(words, max_words=40)
    assert [s.text for s in segs] == ["Is it big?", "Yes.", "We use e.g. Adam here.", "Done"]
    for s in segs:
        assert s.words is not None and all(w.timed for w in s.words)
        assert s.start == s.words[0].start and s.end == s.words[-1].end
        assert " ".join(w.text for w in s.words) == s.text
    assert segs[1].start == 1.5 and segs[1].end == 1.9


def test_long_sentence_split_at_max_words() -> None:
    words = _words(" ".join(f"w{i}" for i in range(25)) + ".")
    segs = words_to_segments(words, max_words=10)
    assert [len(s.words or []) for s in segs] == [10, 10, 5]
    assert segs[-1].text.endswith("w24.")


def test_times_made_monotonic_and_empty_dropped() -> None:
    segs = words_to_segments([("A", 1.0, 1.2), ("", 1.2, 1.3), ("b", 0.9, 0.8), ("c.", 2.0, 2.5)], 40)
    assert len(segs) == 1
    w = segs[0].words or []
    assert [x.text for x in w] == ["A", "b", "c."]
    assert [(x.start, x.end) for x in w] == [(1.0, 1.2), (1.0, 1.0), (2.0, 2.5)]


def test_build_sentences_on_provider_segments() -> None:
    words = _words("Um, I'm gonna be honest. Is it, uh, big? We use e.g. Adam. Yes.")
    segs = normalize_words(words, max_words=40)
    sentences = build_sentences(segs, max_words=40, split_inner=True)
    assert [s.text for s in sentences] == [
        "I'm gonna be honest.", "Is it, big?", "We use e.g. Adam.", "Yes."]
    assert all(s.words and all(w.timed for w in s.words) for s in sentences)
    assert sentences[0].start == 0.5  # thời gian bắt đầu từ "I'm", không phải "Um,"
