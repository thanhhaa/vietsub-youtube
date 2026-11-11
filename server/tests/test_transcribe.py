from __future__ import annotations

from pathlib import Path

import pytest

from vietsub.models import Segment
from vietsub.transcribe import PartTranscript, TranscriptionError, transcribe_audio


class FakeTools:
    """`durations`: độ dài các đoạn mong đợi; mặc định có khoảng lặng ngay tại ranh giới giữa chúng."""

    def __init__(self, durations: list[float], silences: list[tuple[float, float]] | None = None,
                 size: int = 1000) -> None:
        self.durations = durations
        bounds, acc = [], 0.0
        for d in durations[:-1]:
            acc += d
            bounds.append(acc)
        self._silences = silences if silences is not None else [(b - 0.3, b + 0.3) for b in bounds]
        self.size = size
        self.normalized = 0
        self.splits = 0
        self.cuts: list[list[float]] = []

    def normalize(self, src: Path, dst: Path) -> None:
        self.normalized += 1
        dst.write_bytes(b"o" * self.size)

    def silences(self, path: Path, noise_db: float, min_seconds: float) -> list[tuple[float, float]]:
        return self._silences

    def split_at(self, src: Path, out_dir: Path, cuts: list[float]) -> list[Path]:
        self.splits += 1
        self.cuts.append(cuts)
        n = min(len(cuts) + 1, len(self.durations))
        parts = []
        for k in range(n):
            p = out_dir / f"part_{k:02d}.ogg"
            p.write_bytes(b"part")
            parts.append(p)
        return parts

    def duration(self, path: Path) -> float:
        if path.name == "full.ogg":
            return sum(self.durations)
        return self.durations[int(path.stem.split("_")[1])]


class FakeTranscriber:
    def __init__(self, durations: list[float], fail_at: int | None = None) -> None:
        self.durations = durations
        self.fail_at = fail_at
        self.calls: list[tuple[int, str | None]] = []

    def transcribe(self, path: Path, prompt: str | None) -> PartTranscript:
        k = int(path.stem.split("_")[1])
        self.calls.append((k, prompt))
        if k == self.fail_at:
            raise ConnectionError("đứt mạng")
        d = self.durations[k]
        return PartTranscript(
            segments=[Segment(start=0.0, end=5.0, text=f"p{k} a"),
                      Segment(start=5.0, end=d - 0.5, text=f"p{k} b")],
            billed_seconds=round(d),
        )


def downloader(calls: list[Path]):
    def download(d: Path) -> Path:
        calls.append(d)
        src = d / "source.webm"
        src.write_bytes(b"webm")
        return src
    return download


DUR = [600.4, 599.7, 312.1]


def run(tmp_path: Path, tools: FakeTools, tr: FakeTranscriber, dl: list[Path], chunk: int = 600,
        model: str = "whisper-1"):
    return transcribe_audio(tmp_path / "audio", download=downloader(dl), tools=tools, transcriber=tr,
                            model=model, chunk_seconds=chunk, prompt="Intro to LLMs")


def test_offsets_use_real_part_durations(tmp_path: Path) -> None:
    tools, tr, dl = FakeTools(DUR), FakeTranscriber(DUR), []
    out = run(tmp_path, tools, tr, dl)
    starts = [s.start for s in out.segments]
    assert starts == sorted(starts)
    assert [s.start for s in out.segments if s.text.endswith(" a")] == [0.0, 600.4, 1200.1]
    assert all(a.end <= b.start + 1e-6 for a, b in zip(out.segments, out.segments[1:]))
    assert out.audio_minutes == pytest.approx((600 + 600 + 312) / 60)
    assert [k for k, _ in tr.calls] == [0, 1, 2]
    assert tr.calls[0][1] == "Intro to LLMs"
    # đoạn sau nhận tiêu đề + đuôi transcript đoạn trước (phương án 5)
    assert tr.calls[1][1] == "Intro to LLMs\np0 a p0 b" and tr.calls[2][1].endswith("p1 a p1 b")
    assert tools.cuts == [[600.4, 1200.1]]
    assert len(dl) == 1 and not (tmp_path / "audio" / "source.webm").exists()
    assert (tmp_path / "audio" / "full.ogg").exists()


def test_resume_after_failure_only_calls_missing_parts(tmp_path: Path) -> None:
    durs = [600.0, 600.0, 600.0, 400.0]
    tools, dl = FakeTools(durs), []
    with pytest.raises(ConnectionError):
        run(tmp_path, tools, FakeTranscriber(durs, fail_at=2), dl)
    tr = FakeTranscriber(durs)
    out = run(tmp_path, tools, tr, dl)
    assert [k for k, _ in tr.calls] == [2, 3]   # chỉ đoạn 3–4
    assert out.called_parts == [2, 3]
    assert tools.normalized == 1 and tools.splits == 1 and len(dl) == 1
    assert out.segments[-1].end == pytest.approx(1800 + 399.5)


def test_cached_run_makes_no_calls(tmp_path: Path) -> None:
    tools, dl = FakeTools(DUR), []
    run(tmp_path, tools, FakeTranscriber(DUR), dl)
    tr = FakeTranscriber(DUR)
    out = run(tmp_path, tools, tr, dl)
    assert tr.calls == [] and out.called_parts == []
    assert out.audio_minutes == pytest.approx(1512 / 60)


def test_config_change_resets_parts_but_keeps_audio(tmp_path: Path) -> None:
    tools, dl = FakeTools(DUR), []
    run(tmp_path, tools, FakeTranscriber(DUR), dl)
    tr = FakeTranscriber(DUR)
    run(tmp_path, tools, tr, dl, chunk=300)
    # mốc 300/900/1500 s không có khoảng lặng → gửi nguyên file
    assert tools.splits == 2 and tools.cuts[-1] == [] and len(tr.calls) == 1 and len(dl) == 1


def test_no_parts_is_error(tmp_path: Path) -> None:
    with pytest.raises(TranscriptionError):
        run(tmp_path, FakeTools([]), FakeTranscriber([]), [])


def test_segment_end_clamped_to_part_duration(tmp_path: Path) -> None:
    class Overshoot(FakeTranscriber):
        def transcribe(self, path: Path, prompt: str | None) -> PartTranscript:
            r = super().transcribe(path, prompt)
            r.segments[-1] = Segment(start=r.segments[-1].start, end=self.durations[0] + 0.07, text="x")
            return r

    durs = [40.007, 13.007]
    out = run(tmp_path, FakeTools(durs), Overshoot(durs), [], chunk=40)
    assert all(a.end <= b.start + 1e-6 for a, b in zip(out.segments, out.segments[1:]))
    assert out.segments[1].end == pytest.approx(40.007)


# --- chọn điểm cắt (D3: khoảng lặng gần mốc, dự phòng nguyên file) -------------

from vietsub import transcribe as tmod  # noqa: E402
from vietsub.transcribe import build_prompt, choose_cuts, parse_silencedetect, plan_cuts  # noqa: E402

SILENCE_LOG = """[silencedetect @ 0x1] silence_start: -0.002
[silencedetect @ 0x1] silence_end: 1.2 | silence_duration: 1.202
size=N/A time=00:10:00.00
[silencedetect @ 0x1] silence_start: 598.5
[silencedetect @ 0x1] silence_end: 600.1 | silence_duration: 1.6
[silencedetect @ 0x1] silence_start: 3000.0
"""


def test_parse_silencedetect() -> None:
    assert parse_silencedetect(SILENCE_LOG) == [(0.0, 1.2), (598.5, 600.1)]


def test_plan_cuts_prefers_longest_silence_in_window() -> None:
    sil = [(560.0, 560.6), (630.0, 632.0), (700.0, 705.0), (1190.0, 1190.8)]
    cuts, missing = plan_cuts(1500, sil, 600, window=60)
    assert cuts == [631.0, 1190.4] and missing == []      # (700–705) ngoài cửa sổ


def test_plan_cuts_reports_missing_boundaries() -> None:
    cuts, missing = plan_cuts(2200, [(598.0, 599.0)], 600, window=60)
    assert cuts == [598.5] and missing == [1200, 1800]


def test_short_video_not_split(tmp_path: Path) -> None:
    full = tmp_path / "full.ogg"; full.write_bytes(b"x")
    assert choose_cuts(full, FakeTools([480.0]), 600) == []   # video 8 phút


def test_missing_silence_small_file_sends_whole_file(tmp_path: Path) -> None:
    full = tmp_path / "full.ogg"; full.write_bytes(b"x" * 1000)
    tools = FakeTools([600.0, 600.0, 300.0], silences=[(599.0, 601.0)])
    assert choose_cuts(full, tools, 600) == []


def test_missing_silence_large_file_hard_cuts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                              caplog: pytest.LogCaptureFixture) -> None:
    import logging
    monkeypatch.setattr(tmod, "MAX_UPLOAD_BYTES", 500)
    full = tmp_path / "full.ogg"; full.write_bytes(b"x" * 1000)
    tools = FakeTools([600.0, 600.0, 300.0], silences=[(599.0, 601.0)])
    with caplog.at_level(logging.WARNING):
        assert choose_cuts(full, tools, 600) == [600.0, 1200]
    assert "cắt cứng" in caplog.text


def test_build_prompt_limits() -> None:
    assert build_prompt("Title", "") == "Title"
    assert build_prompt(None, "") is None
    long_prev = " ".join(f"w{i}" for i in range(1000))
    p = build_prompt("Title", long_prev, max_chars=100)
    assert p is not None and len(p) <= 100 and p.startswith("Title\n") and p.endswith("w999")


def test_plan_cuts_enforces_min_part_length() -> None:
    # cửa sổ rộng hơn nửa đoạn: khoảng lặng sát đầu file/điểm cắt trước không được chọn
    sil = [(0.0, 3.0), (22.0, 26.0), (41.0, 41.6), (85.0, 86.0)]
    cuts, missing = plan_cuts(93.0, sil, 40, window=60)
    assert cuts == [24.0, 63.0] or all(b - a >= 20 for a, b in zip([0.0, *cuts], [*cuts, 93.0]))
    assert all(b - a >= 20 for a, b in zip([0.0, *cuts], [*cuts, 93.0]))


def test_window_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tmod, "SPLIT_WINDOW_SECONDS", 1.0)
    cuts, missing = plan_cuts(1500, [(630.0, 632.0)], 600)
    assert cuts == [] and missing == [600, 1200]


def test_short_tail_merged_into_previous_part() -> None:
    cuts, missing = plan_cuts(93.0, [(40.79, 41.39)], 40, window=6)
    assert cuts == [41.09] and missing == []          # không có mốc 80 s (đuôi 13 s)
    cuts, missing = plan_cuts(1250.0, [(599.0, 601.0)], 600)
    assert cuts == [600.0] and missing == []          # đuôi 50 s sau mốc 1200 gộp vào đoạn 2
