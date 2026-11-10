"""Test trên phụ đề tác giả thật của task 1.4 (không gọi mạng)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from vietsub.fetch import choose_subtitle_lang, fetch_manual_transcript, parse_json3, parse_vtt
from vietsub.segment import build_sentences

FIXTURES = Path(__file__).parent / "fixtures"
JSON3 = FIXTURES / "manual_6FkRvTtUc-o.json3"
VTT = FIXTURES / "manual_6FkRvTtUc-o.vtt"
LANG = "en-j3PyPqV-e1s"


def test_parse_real_json3_and_vtt_agree() -> None:
    a = parse_json3(JSON3.read_text(encoding="utf-8"))
    b = parse_vtt(VTT.read_text(encoding="utf-8"))
    assert len(a) == len(b) == 1342
    assert [s.text for s in a] == [s.text for s in b]
    assert all(abs(x.start - y.start) < 0.002 and abs(x.end - y.end) < 0.002 for x, y in zip(a, b))
    assert a[3].text == "SARA BEERY: So why are we all here?"
    assert all(s.text and "\n" not in s.text for s in a)
    assert all(s.end >= s.start for s in a)
    assert all(a[i].start <= a[i + 1].start for i in range(len(a) - 1))
    assert a[-1].end < 3652  # trong thời lượng video 3651 s (+ làm tròn)


def test_real_variant_selected_by_en_star_rule() -> None:
    assert choose_subtitle_lang([LANG], ["en", "en-US", "en-GB"]) == LANG


def test_fetch_real_fixture_via_fake_source() -> None:
    class Source:
        def extract_info(self, video_id: str) -> dict[str, Any]:
            return {"title": "Lec 01. Introduction to Deep Learning", "duration": 3651,
                    "subtitles": {LANG: [{"ext": "vtt", "url": "v"}, {"ext": "json3", "url": "j"}]},
                    "automatic_captions": {"en": [{"ext": "json3", "url": "auto"}]}}

        def fetch_text(self, url: str) -> str:
            assert url == "j"
            return JSON3.read_text(encoding="utf-8")

    result = fetch_manual_transcript(Source(), "6FkRvTtUc-o", ["en", "en-US", "en-GB"])
    assert (result.source, result.source_lang) == ("manual_subs", LANG)
    assert len(result.segments) == 1342


def test_real_fixture_sentences_within_limits() -> None:
    segs = parse_json3(JSON3.read_text(encoding="utf-8"))
    sents = build_sentences(segs, silence_gap_seconds=1.2, max_words=40, max_seconds=15)
    assert all(len(s.text.split()) <= 40 for s in sents)
    assert all(s.end - s.start <= 15 for s in sents)
    # không mất/thừa chữ nào
    assert " ".join(s.text for s in sents).split() == " ".join(s.text for s in segs).split()
    assert [s.id for s in sents] == list(range(1, len(sents) + 1))
    assert all(sents[i].end <= sents[i + 1].start + 1e-6 for i in range(len(sents) - 1))
    # đa số câu kết thúc bằng dấu câu (phụ đề tác giả có dấu câu)
    ended = sum(1 for s in sents if s.text.rstrip("\"')]").endswith((".", "?", "!")))
    assert ended / len(sents) > 0.8
