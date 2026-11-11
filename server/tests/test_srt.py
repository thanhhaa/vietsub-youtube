from __future__ import annotations

import re

from vietsub.models import Cue
from vietsub.srt import format_timestamp, to_srt


def test_format_timestamp() -> None:
    assert format_timestamp(0) == "00:00:00,000"
    assert format_timestamp(83.42) == "00:01:23,420"
    assert format_timestamp(3661.0015) == "01:01:01,002"
    assert format_timestamp(59.9996) == "00:01:00,000"
    assert format_timestamp(-0.2) == "00:00:00,000"


CUES = [
    Cue(id=1, start=83.42, end=87.1, en="We minimize the loss with gradient descent.",
        vi="Chúng ta tối thiểu hoá loss bằng gradient descent, rồi cập nhật trọng số."),
    Cue(id=2, start=87.1, end=88.5, en="", vi="Vâng."),
    Cue(id=3, start=3725.0, end=3727.25, en="Thanks.", vi="Cảm ơn."),
]


def test_srt_numbering_and_format() -> None:
    vi = to_srt(CUES, "vi")
    blocks = vi.strip().split("\n\n")
    assert [b.splitlines()[0] for b in blocks] == ["1", "2", "3"]
    assert blocks[0].splitlines()[1] == "00:01:23,420 --> 00:01:27,100"
    assert blocks[2].splitlines()[1] == "01:02:05,000 --> 01:02:07,250"
    assert all(len(line) <= 42 for b in blocks for line in b.splitlines()[2:])
    assert len(blocks[0].splitlines()) == 4  # 2 dòng chữ
    assert vi.endswith("\n") and "\n\n\n" not in vi


def test_srt_skips_empty_text_and_renumbers() -> None:
    en = to_srt(CUES, "en")
    assert [b.splitlines()[0] for b in en.strip().split("\n\n")] == ["1", "2"]
    assert re.findall(r"^\d\d:\d\d:\d\d,\d{3} --> \d\d:\d\d:\d\d,\d{3}$", en, re.M) == [
        "00:01:23,420 --> 00:01:27,100", "01:02:05,000 --> 01:02:07,250"]


def test_srt_empty() -> None:
    assert to_srt([], "vi") == ""
