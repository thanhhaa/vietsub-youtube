"""Lớp căn thời gian (align-cue-timing D65, D70) — task 3.1–3.3."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import SettingsFactory
from vietsub.align import load_silences, segment_words, snap_segment, snap_segments
from vietsub.cache import step_key
from vietsub.models import Segment, Word
from vietsub.segment import split_segments

# --- 3.1 segment_words ---------------------------------------------------------------------


def test_estimated_words_match_d25_split_point() -> None:
    seg = Segment(start=10.0, end=14.0, text="a conventional warehouse. So on wet days, we")
    words = segment_words(seg)
    assert [w.text for w in words] == seg.text.split()
    assert all(not w.timed for w in words)
    assert words[0].start == 10.0 and words[-1].end == 14.0
    assert all(a.end == b.start for a, b in zip(words, words[1:]))  # không có khoảng trống
    old_split = 10.0 + 4.0 * 25 / 43  # công thức D25 của split_segments trước thay đổi
    assert words[2].end == pytest.approx(old_split, abs=1e-3)
    assert words[3].start == words[2].end
    parts = split_segments([seg])
    assert parts[0].end == words[2].end and parts[1].start == words[3].start


def test_segment_words_prefers_service_words() -> None:
    timed = [Word(text="Hi.", start=0.2, end=0.5), Word(text="Yes", start=0.9, end=1.3)]
    seg = Segment(start=0.0, end=2.0, text="Hi. Yes", words=timed)
    assert segment_words(seg) == timed


# --- 3.2 khoảng lặng -------------------------------------------------------------------------


class CountingTools:
    def __init__(self, silences: list[tuple[float, float]]) -> None:
        self._s = silences
        self.calls = 0
        self.downloads = 0

    def silences(self, path: Path, noise_db: float, min_seconds: float) -> list[tuple[float, float]]:
        self.calls += 1
        assert path.name == "full.ogg"
        return self._s


def test_silences_cached_and_measured_once(tmp_path: Path) -> None:
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "full.ogg").write_bytes(b"o")
    tools = CountingTools([(1.0, 1.5), (3.0, 3.4)])
    assert load_silences(audio, tools, -30.0, 0.25) == [(1.0, 1.5), (3.0, 3.4)]
    assert load_silences(audio, tools, -30.0, 0.25) == [(1.0, 1.5), (3.0, 3.4)]
    assert tools.calls == 1
    saved = json.loads((audio / "silences.json").read_text(encoding="utf-8"))
    assert saved["params"] == {"noise_db": -30.0, "min_seconds": 0.25}
    load_silences(audio, tools, -30.0, 0.5)  # đổi ngưỡng → đo lại
    assert tools.calls == 2


def test_no_audio_returns_empty_without_tools_call(tmp_path: Path) -> None:
    tools = CountingTools([(1.0, 1.5)])
    assert load_silences(tmp_path / "audio", tools, -30.0, 0.25) == []
    assert tools.calls == 0 and not (tmp_path / "audio").exists()


def test_ffmpeg_error_falls_back_to_empty(tmp_path: Path) -> None:
    from vietsub.transcribe import TranscriptionError

    class Broken:
        def silences(self, *a: object) -> list:
            raise TranscriptionError("Không tìm thấy `ffmpeg`")

    (tmp_path / "full.ogg").write_bytes(b"o")
    assert load_silences(tmp_path, Broken(), -30.0, 0.25) == []


# --- 3.3 bám ranh giới vào khoảng lặng ---------------------------------------------------------

SEG = Segment(start=382.54, end=387.5,
              text="of slow down for a minute. And I thought, this is not our stop today. I didn't need")


def _bounds(seg: Segment) -> list[float]:
    """Thời điểm các ranh giới câu bên trong mảnh (từ kết thúc bằng dấu chấm)."""
    words = seg.words or segment_words(seg)
    return [w.end for w in words[:-1] if w.text.endswith(".")]


def test_snap_to_nearby_silence() -> None:
    """Scenario "Có khoảng lặng gần mốc ước lượng": 384.1 → 384.845."""
    est = _bounds(SEG)
    assert est[0] == pytest.approx(384.1, abs=0.1)
    out = snap_segment(SEG, [(384.61, 385.08)], window=1.0, min_silence=0.25)
    assert out.words is not None and all(not w.timed for w in out.words)
    assert _bounds(out)[0] == pytest.approx(384.845)
    words = out.words
    i = [w.text for w in words].index("minute.")
    assert words[i + 1].start == words[i].end == pytest.approx(384.845)
    assert words[0].start == SEG.start and words[-1].end == SEG.end  # ranh giới mảnh giữ nguyên
    assert _bounds(out)[1] == est[1]  # ranh giới không có khoảng lặng gần thì giữ
    assert all(a.end <= b.start + 1e-9 and a.start <= a.end for a, b in zip(words, words[1:]))
    assert " ".join(w.text for w in words) == SEG.text


def test_no_silence_in_window_keeps_estimate() -> None:
    """Scenario "Không có khoảng lặng trong cửa sổ"."""
    est = _bounds(SEG)
    out = snap_segment(SEG, [(380.0, 380.6), (386.9, 387.0)], window=1.0, min_silence=0.25)
    assert out == SEG and _bounds(out) == est


def test_short_silence_ignored_and_timed_segments_untouched() -> None:
    assert snap_segment(SEG, [(384.7, 384.8)], window=1.0, min_silence=0.25) == SEG
    timed = SEG.model_copy(update={"words": segment_words(SEG)})
    timed = timed.model_copy(update={"words": [w.model_copy(update={"timed": True}) for w in timed.words or []]})
    assert snap_segment(timed, [(384.61, 385.08)], window=1.0, min_silence=0.25) == timed


def test_no_audio_keeps_estimate() -> None:
    """Scenario "Audio không còn trong cache": không có khoảng lặng → giữ nguyên."""
    assert snap_segments([SEG], [], window=1.0, min_silence=0.25) == [SEG]


def test_snap_settings_in_sentences_key(settings_factory: SettingsFactory) -> None:
    inputs = {"source": "h"}
    prompts = {"summary_prompt": "S", "translate_prompt": "T"}
    a = step_key("sentences", settings_factory(), inputs, **prompts)
    assert a != step_key("sentences", settings_factory(snap_window_seconds=0.5), inputs, **prompts)
    assert a != step_key("sentences", settings_factory(snap_min_silence_seconds=0.4), inputs, **prompts)
