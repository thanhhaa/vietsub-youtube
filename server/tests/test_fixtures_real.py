"""Test trên phụ đề tự dựng theo cấu trúc phụ đề YouTube thật (không gọi mạng)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from vietsub.fetch import choose_subtitle_lang, fetch_transcript, parse_json3, parse_vtt
from vietsub.segment import build_sentences


def no_transcribe(video_id: str, title: str | None) -> list:
    raise AssertionError("không được gọi transcription")


FIXTURES = Path(__file__).parent / "fixtures"
JSON3 = FIXTURES / "manual_synthLect01.json3"
VTT = FIXTURES / "manual_synthLect01.vtt"
LANG = "en-synth-Trk01"


def test_parse_json3_and_vtt_agree() -> None:
    a = parse_json3(JSON3.read_text(encoding="utf-8"))
    b = parse_vtt(VTT.read_text(encoding="utf-8"))
    assert len(a) == len(b) == 294
    assert [s.text for s in a] == [s.text for s in b]
    assert all(abs(x.start - y.start) < 0.002 and abs(x.end - y.end) < 0.002 for x, y in zip(a, b))
    assert a[3].text == "MINA TORVALD: Can the back row hear the frogs?"
    assert all(s.text and "\n" not in s.text for s in a)
    assert all(s.end >= s.start for s in a)
    assert all(a[i].start <= a[i + 1].start for i in range(len(a) - 1))
    assert a[-1].end < 732  # trong thời lượng video 731 s (+ làm tròn)


def test_variant_selected_by_en_star_rule() -> None:
    assert choose_subtitle_lang([LANG], ["en", "en-US", "en-GB"]) == LANG


def test_fetch_manual_fixture_via_fake_source() -> None:
    class Source:
        def extract_info(self, video_id: str) -> dict[str, Any]:
            return {"title": "Synthetic: a small network that listens to frogs", "duration": 731,
                    "subtitles": {LANG: [{"ext": "vtt", "url": "v"}, {"ext": "json3", "url": "j"}]},
                    "automatic_captions": {"en": [{"ext": "json3", "url": "auto"}]}}

        def fetch_text(self, url: str) -> str:
            assert url == "j"
            return JSON3.read_text(encoding="utf-8")

    result = fetch_transcript(Source(), "synthLect01", priority=["en", "en-US", "en-GB"], allow_auto_captions=False, transcribe=no_transcribe)
    assert (result.source, result.source_lang) == ("manual_subs", LANG)
    assert len(result.segments) == 294


def test_manual_fixture_sentences_within_limits() -> None:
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


# --- task 6.2: ba loại nguồn trên fixture --------------------------------------

import json


class FixtureSource:
    """Phục vụ metadata + phụ đề từ fixture; url dạng fixture://<lang>.<ext>."""

    def __init__(self, info_name: str, caption_file: str | None = None) -> None:
        self.info = json.loads((FIXTURES / info_name).read_text(encoding="utf-8"))
        self.caption_file = caption_file
        self.fetched: list[str] = []

    def extract_info(self, video_id: str) -> dict[str, Any]:
        return self.info

    def fetch_text(self, url: str) -> str:
        self.fetched.append(url)
        assert self.caption_file is not None
        return (FIXTURES / self.caption_file).read_text(encoding="utf-8")


def fake_transcribe(calls: list[str]):
    def transcribe(video_id: str, title: str | None) -> list:
        from vietsub.models import Segment
        calls.append(video_id)
        return [Segment(start=0, end=2, text="transcribed")]
    return transcribe


def test_auto_only_fixture_option_off_transcribes() -> None:
    calls: list[str] = []
    src = FixtureSource("info_synthAuto01.json", "auto_synthAuto01.json3")
    r = fetch_transcript(src, "synthAuto01", priority=["en"], allow_auto_captions=False,
                         transcribe=fake_transcribe(calls))
    assert r.source == "transcribed" and calls == ["synthAuto01"] and src.fetched == []


def test_auto_only_fixture_option_on_uses_auto_captions() -> None:
    src = FixtureSource("info_synthAuto01.json", "auto_synthAuto01.json3")
    r = fetch_transcript(src, "synthAuto01", priority=["en"], allow_auto_captions=True,
                         transcribe=no_transcribe)
    assert (r.source, r.source_lang) == ("auto_captions", "en-orig")
    assert src.fetched == ["fixture://en-orig.json3"]
    # sau khi cắt chồng: các mảnh không còn chồng thời gian, có khoảng lặng thật để ngắt câu
    assert all(a.end <= b.start + 1e-6 for a, b in zip(r.segments, r.segments[1:]))
    assert r.segments[0].text.startswith("okay good evening")
    sents = build_sentences(r.segments)
    assert all(len(s.text.split()) <= 40 and s.end - s.start <= 15 for s in sents)


def test_no_subs_fixture_always_transcribes() -> None:
    for allow in (False, True):
        calls: list[str] = []
        r = fetch_transcript(FixtureSource("info_no_subs.json"), "noSubsVid01", priority=["en"],
                             allow_auto_captions=allow, transcribe=fake_transcribe(calls))
        assert r.source == "transcribed" and calls == ["noSubsVid01"]
