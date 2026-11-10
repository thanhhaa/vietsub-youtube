from __future__ import annotations

import pytest

from vietsub.ids import InvalidVideoId, is_valid_video_id, parse_video_id

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "value",
    [
        VID,
        f"  {VID}  ",
        f"https://www.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/watch?v={VID}&t=30s",
        f"https://www.youtube.com/watch?t=30s&v={VID}",
        f"https://www.youtube.com/watch?v={VID}&list=PLabc123&index=2",
        f"https://youtube.com/watch?v={VID}",
        f"https://m.youtube.com/watch?v={VID}",
        f"www.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}",
        f"https://youtu.be/{VID}?t=42",
        f"https://youtu.be/{VID}?si=abcdef&t=1m2s",
        f"https://www.youtube.com/embed/{VID}",
        f"https://www.youtube.com/live/{VID}?feature=share",
    ],
)
def test_parse_valid(value: str) -> None:
    assert parse_video_id(value) == VID


@pytest.mark.parametrize(
    "value",
    [
        "",
        "abc",
        "dQw4w9WgXcQX",  # 12 ký tự
        "dQw4w9WgXc!",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/watch?list=PLabc123",
        "https://www.youtube.com/channel/UC1234567890",
        f"https://example.com/watch?v={VID}",
        "https://youtu.be/",
    ],
)
def test_parse_invalid(value: str) -> None:
    with pytest.raises(InvalidVideoId):
        parse_video_id(value)


def test_is_valid_video_id() -> None:
    assert is_valid_video_id(VID)
    assert is_valid_video_id("a-b_c-d_e-f")
    assert not is_valid_video_id("a b c d e f")
