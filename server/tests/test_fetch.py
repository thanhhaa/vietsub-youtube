from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vietsub.fetch import (
    NoManualSubtitles,
    VideoUnavailable,
    choose_subtitle_lang,
    fetch_manual_transcript,
    parse_json3,
    parse_vtt,
)

FIXTURES = Path(__file__).parent / "fixtures"

JSON3 = json.dumps({"events": [
    {"tStartMs": 0, "dDurationMs": 500},
    {"tStartMs": 1000, "dDurationMs": 1000, "segs": [{"utf8": "We minimize the"}]},
    {"tStartMs": 2000, "dDurationMs": 1500, "segs": [{"utf8": "loss with "}, {"utf8": "gradient\ndescent."}]},
    {"tStartMs": 3500, "dDurationMs": 100, "segs": [{"utf8": "\n"}]},
    {"tStartMs": 4000, "dDurationMs": 2000, "segs": [{"utf8": "Q&amp;A &gt; later"}]},
]})

VTT = """WEBVTT
Kind: captions
Language: en

1
00:00:01.000 --> 00:00:02.000 align:start position:0%
We minimize the

00:00:02.000 --> 00:00:03.500
<c>loss</c> with gradient
descent.

01:00:00.250 --> 01:00:01.000
Bye &amp; thanks
"""


class FakeSource:
    def __init__(self, info: dict[str, Any] | Exception, texts: dict[str, str] | None = None) -> None:
        self.info = info
        self.texts = texts or {}
        self.fetched: list[str] = []

    def extract_info(self, video_id: str) -> dict[str, Any]:
        if isinstance(self.info, Exception):
            raise self.info
        return self.info

    def fetch_text(self, url: str) -> str:
        self.fetched.append(url)
        return self.texts[url]


def tracks(lang: str) -> list[dict[str, str]]:
    return [{"ext": "srv1", "url": f"{lang}.srv1"}, {"ext": "vtt", "url": f"{lang}.vtt"},
            {"ext": "json3", "url": f"{lang}.json3"}]


def test_parse_json3() -> None:
    segs = parse_json3(JSON3)
    assert [(s.start, s.end, s.text) for s in segs] == [
        (1.0, 2.0, "We minimize the"),
        (2.0, 3.5, "loss with gradient descent."),
        (4.0, 6.0, "Q&A > later"),
    ]


def test_parse_vtt() -> None:
    segs = parse_vtt(VTT)
    assert [(s.start, s.end, s.text) for s in segs] == [
        (1.0, 2.0, "We minimize the"),
        (2.0, 3.5, "loss with gradient descent."),
        (3600.25, 3601.0, "Bye & thanks"),
    ]


@pytest.mark.parametrize(
    ("available", "expected"),
    [
        (["en-US", "en-GB"], "en-US"),
        (["en-GB", "en-US"], "en-US"),
        (["en-GB", "fr"], "en-GB"),
        (["en-AU"], "en-AU"),
        (["en-NZ", "en-AU"], "en-AU"),
        (["en", "en-US"], "en"),
        (["fr", "de"], None),
    ],
)
def test_choose_lang(available: list[str], expected: str | None) -> None:
    assert choose_subtitle_lang(available, ["en", "en-US", "en-GB"]) == expected


def test_fetch_prefers_json3_and_records_lang() -> None:
    info = {"title": "Lecture", "duration": 3600,
            "subtitles": {"en-US": tracks("en-US"), "en-GB": tracks("en-GB"), "live_chat": []},
            "automatic_captions": {"en": tracks("auto")}}
    src = FakeSource(info, {"en-US.json3": JSON3})
    result = fetch_manual_transcript(src, "abcdefghijk", ["en", "en-US", "en-GB"])
    assert src.fetched == ["en-US.json3"]
    assert (result.source, result.source_lang, result.title, result.duration) == (
        "manual_subs", "en-US", "Lecture", 3600.0)
    assert len(result.segments) == 3


def test_fetch_only_en_au() -> None:
    src = FakeSource({"subtitles": {"en-AU": [{"ext": "vtt", "url": "au.vtt"}]}}, {"au.vtt": VTT})
    assert fetch_manual_transcript(src, "abcdefghijk", ["en", "en-US", "en-GB"]).source_lang == "en-AU"


def test_auto_captions_only_is_phase1_error() -> None:
    src = FakeSource({"subtitles": {}, "automatic_captions": {"en": tracks("auto")}})
    with pytest.raises(NoManualSubtitles, match="chưa hỗ trợ video không có phụ đề tác giả"):
        fetch_manual_transcript(src, "abcdefghijk", ["en"])
    assert src.fetched == []


def test_unavailable_video_propagates() -> None:
    src = FakeSource(VideoUnavailable("Không truy cập được video abcdefghijk"))
    with pytest.raises(VideoUnavailable, match="Không truy cập được video"):
        fetch_manual_transcript(src, "abcdefghijk", ["en"])


def test_ytdlp_errors_mapped(monkeypatch: pytest.MonkeyPatch) -> None:
    from yt_dlp.utils import DownloadError

    from vietsub.fetch import SourceError, YtDlpSource

    src = YtDlpSource()

    def raise_private(*a: Any, **k: Any) -> Any:
        raise DownloadError("ERROR: [youtube] abcdefghijk: Private video. Sign in if you've been granted access")

    monkeypatch.setattr(src._ydl, "extract_info", raise_private)
    with pytest.raises(VideoUnavailable, match="Không truy cập được video"):
        src.extract_info("abcdefghijk")

    def raise_other(*a: Any, **k: Any) -> Any:
        raise DownloadError("ERROR: HTTP Error 500")

    monkeypatch.setattr(src._ydl, "extract_info", raise_other)
    with pytest.raises(SourceError) as info:
        src.extract_info("abcdefghijk")
    assert not isinstance(info.value, VideoUnavailable)
    assert "upgrade-package yt-dlp" in str(info.value)
