from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vietsub.models import Segment
from vietsub.fetch import (
    SourceError,
    VideoUnavailable,
    YouTubeBlocked,
    YtDlpSource,
    choose_subtitle_lang,
    fetch_transcript,
    parse_json3,
    parse_vtt,
)


def no_transcribe(video_id: str, title: str | None) -> list:
    raise AssertionError("không được gọi transcription")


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
    result = fetch_transcript(src, "abcdefghijk", priority=["en", "en-US", "en-GB"], allow_auto_captions=False, transcribe=no_transcribe)
    assert src.fetched == ["en-US.json3"]
    assert (result.source, result.source_lang, result.title, result.duration) == (
        "manual_subs", "en-US", "Lecture", 3600.0)
    assert len(result.segments) == 3


def test_fetch_only_en_au() -> None:
    src = FakeSource({"subtitles": {"en-AU": [{"ext": "vtt", "url": "au.vtt"}]}}, {"au.vtt": VTT})
    assert fetch_transcript(src, "abcdefghijk", priority=["en", "en-US", "en-GB"], allow_auto_captions=False, transcribe=no_transcribe).source_lang == "en-AU"


AUTO_INFO = {"title": "Talk", "duration": 600, "subtitles": {},
             "automatic_captions": {"en": tracks("auto-en"), "en-orig": tracks("auto-orig"), "fr": tracks("fr")}}


def test_auto_captions_only_option_off_goes_to_transcription() -> None:
    calls: list[tuple[str, str | None]] = []

    def transcribe(video_id: str, title: str | None) -> list[Segment]:
        calls.append((video_id, title))
        return [Segment(start=0, end=1, text="hello")]

    src = FakeSource(AUTO_INFO)
    result = fetch_transcript(src, "abcdefghijk", priority=["en"], allow_auto_captions=False,
                              transcribe=transcribe)
    assert (result.source, result.source_lang) == ("transcribed", None)
    assert calls == [("abcdefghijk", "Talk")]
    assert src.fetched == []


def test_auto_captions_only_option_on_uses_en_orig() -> None:
    src = FakeSource(AUTO_INFO, {"auto-orig.json3": JSON3})
    result = fetch_transcript(src, "abcdefghijk", priority=["en"], allow_auto_captions=True,
                              transcribe=no_transcribe)
    assert (result.source, result.source_lang) == ("auto_captions", "en-orig")
    assert src.fetched == ["auto-orig.json3"]


def test_manual_wins_over_auto_even_when_option_on() -> None:
    info = {**AUTO_INFO, "subtitles": {"en-GB": tracks("en-GB")}}
    src = FakeSource(info, {"en-GB.json3": JSON3})
    result = fetch_transcript(src, "abcdefghijk", priority=["en"], allow_auto_captions=True,
                              transcribe=no_transcribe)
    assert (result.source, result.source_lang) == ("manual_subs", "en-GB")


def test_no_subtitles_at_all_goes_to_transcription_even_when_option_on() -> None:
    src = FakeSource({"title": "T", "subtitles": {}, "automatic_captions": {}})
    result = fetch_transcript(src, "abcdefghijk", priority=["en"], allow_auto_captions=True,
                              transcribe=lambda v, t: [Segment(start=0, end=1, text="x")])
    assert result.source == "transcribed"


def test_empty_transcription_is_error() -> None:
    from vietsub.fetch import SourceError

    src = FakeSource({"subtitles": {}})
    with pytest.raises(SourceError, match="không có nội dung"):
        fetch_transcript(src, "abcdefghijk", priority=["en"], allow_auto_captions=False,
                         transcribe=lambda v, t: [])


def test_clip_overlaps() -> None:
    from vietsub.fetch import clip_overlaps

    segs = [Segment(start=0.16, end=4.24, text="a"), Segment(start=2.28, end=6.4, text="b"),
            Segment(start=7.0, end=8.0, text="c")]
    assert [(s.start, s.end) for s in clip_overlaps(segs)] == [(0.16, 2.28), (2.28, 6.4), (7.0, 8.0)]


def test_unavailable_video_propagates() -> None:
    src = FakeSource(VideoUnavailable("Không truy cập được video abcdefghijk"))
    with pytest.raises(VideoUnavailable, match="Không truy cập được video"):
        fetch_transcript(src, "abcdefghijk", priority=["en"], allow_auto_captions=False, transcribe=no_transcribe)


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


# --- fix-job-failure-handling D167: YouTube tạm chặn mạng ---------------------------------------------

BOT = ("ERROR: [youtube] abcdefghijk: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies "
       "for the authentication.")


def _source(exc: Exception) -> YtDlpSource:
    class Ydl:
        def extract_info(self, url: str, download: bool) -> dict[str, Any]:
            raise exc

        def urlopen(self, url: str) -> Any:
            raise exc

    src = YtDlpSource()
    src._ydl = Ydl()
    return src


@pytest.mark.parametrize("text", [BOT, "ERROR: unable to download: HTTP Error 429: Too Many Requests"])
def test_blocked_by_youtube_is_explained(text: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import yt_dlp
    from yt_dlp.utils import DownloadError

    def download(self: Any, url: str, download: bool = True) -> Any:
        raise DownloadError(text)

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", download)
    for call in (lambda: _source(DownloadError(text)).extract_info("abcdefghijk"),
                 lambda: _source(RuntimeError(text)).fetch_text("https://x.test/sub"),
                 lambda: YtDlpSource().download_audio("abcdefghijk", tmp_path)):
        with pytest.raises(YouTubeBlocked) as info:
            call()
        message = str(info.value)
        assert "tạm chặn mạng" in message and "đổi sang mạng khác" in message
        assert "uv lock" not in message and "cookies" not in message


def test_other_source_errors_keep_their_message() -> None:
    from yt_dlp.utils import DownloadError

    with pytest.raises(SourceError, match="uv lock --upgrade-package yt-dlp") as info:
        _source(DownloadError("ERROR: unable to extract player")).extract_info("abcdefghijk")
    assert not isinstance(info.value, YouTubeBlocked)
    with pytest.raises(VideoUnavailable):
        _source(DownloadError("ERROR: Private video")).extract_info("abcdefghijk")
    with pytest.raises(OSError, match="đứt mạng"):
        _source(OSError("đứt mạng")).fetch_text("u")
