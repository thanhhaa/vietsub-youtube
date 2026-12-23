from __future__ import annotations

import re
from pathlib import Path

import pytest

from vietsub.models import Segment
from vietsub.transcribe import (
    PROMPT_MAX_CHARS,
    PUNCTUATION_PRIMER,
    PartTranscript,
    TranscriptionError,
    transcribe_audio,
)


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
    assert tr.calls[0][1] == f"{PUNCTUATION_PRIMER}\nIntro to LLMs"
    # đoạn sau nhận câu mẫu + tiêu đề + đuôi transcript đoạn trước (phương án 5, D74)
    assert tr.calls[1][1] == f"{PUNCTUATION_PRIMER}\nIntro to LLMs\np0 a p0 b"
    assert tr.calls[2][1].endswith("p1 a p1 b")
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
    assert build_prompt("Title", "") == f"{PUNCTUATION_PRIMER}\nTitle"
    assert build_prompt(None, "") == PUNCTUATION_PRIMER
    long_prev = " ".join(f"w{i}" for i in range(1000))
    p = build_prompt("Title", long_prev, max_chars=100)
    assert len(p) <= 100 and p.startswith(f"{PUNCTUATION_PRIMER}\nTitle\n") and p.endswith("w999")


def test_prompt_starts_with_punctuated_primer() -> None:
    """Scenario "Gợi ý có câu mẫu có dấu câu" (đoạn đầu: chưa có transcript trước)."""
    assert re.search(r"^[A-Z][^\n]*,[^\n]*\.", PUNCTUATION_PRIMER)
    assert build_prompt("Intro to LLMs", "").split("\n") == [PUNCTUATION_PRIMER, "Intro to LLMs"]


def test_prompt_second_part_lowercase_tail_cut_before_primer() -> None:
    """Scenario "Đoạn sau mang đuôi transcript không dấu câu": câu mẫu vẫn đứng đầu, rồi tiêu đề,
    rồi đuôi transcript (bị cắt trước) — tổng không vượt giới hạn."""
    prev = " ".join(["so we just keep going and then we stop"] * 200)
    p = build_prompt("Intro to LLMs", prev)
    lines = p.split("\n")
    assert lines[0] == PUNCTUATION_PRIMER and lines[1] == "Intro to LLMs"
    assert len(p) <= PROMPT_MAX_CHARS and prev.endswith(lines[2])


def test_prompt_long_title_near_limit_keeps_primer() -> None:
    title = " ".join(["Title"] * 200)[: PROMPT_MAX_CHARS - 5]
    p = build_prompt(title, "some previous words here")
    assert len(p) <= PROMPT_MAX_CHARS
    assert p.startswith(PUNCTUATION_PRIMER + "\nTitle")
    assert "previous" not in p  # đuôi transcript bị cắt trước tiêu đề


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


# --- align-cue-timing 2.2: thời gian từ (D66, D69) ------------------------------------------

from vietsub.transcribe import WORD_TIMESTAMPS, attach_all_words, attach_words  # noqa: E402


def test_attach_words_full_match_keeps_punctuation_and_case() -> None:
    seg = Segment(start=10.0, end=12.0, text="I don't know, Bob.")
    words = [("I", 10.0, 10.2), ("don't", 10.2, 10.5), ("know", 10.5, 10.9), ("Bob", 11.0, 11.4)]
    out = attach_words(seg, words)
    assert out.words is not None
    assert [(w.text, w.start, w.end, w.timed) for w in out.words] == [
        ("I", 10.0, 10.2, True), ("don't", 10.2, 10.5, True), ("know,", 10.5, 10.9, True),
        ("Bob.", 11.0, 11.4, True),
    ]
    assert " ".join(w.text for w in out.words) == seg.text


def test_attach_words_apostrophe_variants_and_dash_token() -> None:
    seg = Segment(start=0.0, end=3.0, text="— We’re here — state-of-the-art.")
    words = [("we're", 0.1, 0.4), ("here", 0.4, 0.8), ("state", 1.0, 1.2), ("of", 1.2, 1.3),
             ("the", 1.3, 1.4), ("art", 1.4, 1.8)]
    out = attach_words(seg, words)
    assert out.words is not None
    assert [w.text for w in out.words] == ["— We’re", "here —", "state-of-the-art."]
    assert (out.words[2].start, out.words[2].end) == (1.0, 1.8)


def test_attach_words_count_mismatch_leaves_segment_without_words() -> None:
    seg = Segment(start=0.0, end=2.0, text="hello there world")
    assert attach_words(seg, [("hello", 0.0, 0.5), ("there", 0.5, 1.0)]).words is None
    assert attach_words(seg, [("hello", 0, .5), ("there", .5, 1), ("world", 1, 1.5), ("x", 1.5, 2)]).words is None
    assert attach_words(seg, [("hello", 0, .5), ("their", .5, 1), ("world", 1, 1.5)]).words is None


def test_attach_all_words_buckets_by_midpoint() -> None:
    segs = [Segment(start=0.0, end=2.0, text="one two"), Segment(start=2.0, end=4.0, text="three. Four")]
    words = [("one", 0.0, 0.8), ("two", 0.9, 2.2), ("three", 2.3, 2.9), ("four", 3.2, 3.9)]
    out, failed = attach_all_words(segs, words)
    assert failed == []
    assert [w.text for w in out[0].words or []] == ["one", "two"]
    assert [w.text for w in out[1].words or []] == ["three.", "Four"]
    out, failed = attach_all_words(segs, words[:3])
    assert failed == [1] and out[1].words is None and out[0].words is not None


class WordTranscriber(FakeTranscriber):
    """Mỗi đoạn: hai mảnh có từ (thời gian tương đối)."""

    def transcribe(self, path: Path, prompt: str | None) -> PartTranscript:
        k = int(path.stem.split("_")[1])
        self.calls.append((k, prompt))
        d = self.durations[k]
        segs = [Segment(start=0.0, end=5.0, text=f"P{k}, a."), Segment(start=5.0, end=d + 3, text="end")]
        words = [(f"p{k}", 0.2, 0.6), ("a", 0.7, 1.0), ("end", d - 1.0, d + 2.0)]
        return PartTranscript(segments=attach_all_words(segs, words)[0], billed_seconds=round(d))


def test_words_get_offset_and_clamp_across_parts(tmp_path: Path) -> None:
    """Scenario "Audio chia nhiều đoạn": đoạn đầu 600 s → mọi từ của đoạn 2 ≥ 600 s."""
    durs = [600.0, 300.0]
    tools, tr, dl = FakeTools(durs), WordTranscriber(durs), []
    out = run(tmp_path, tools, tr, dl)
    part2 = [w for s in out.segments[2:] for w in s.words or []]
    assert part2 and all(w.start >= 600.0 for w in part2)
    assert [(w.text, w.start, w.end) for w in out.segments[2].words or []] == [
        ("P1,", 600.2, 600.6), ("a.", 600.7, 601.0)]
    last = (out.segments[1].words or [])[-1]
    assert (last.start, last.end) == (599.0, 600.0)  # kẹp vào độ dài đoạn
    all_words = [w for s in out.segments for w in s.words or []]
    assert all(a.start <= b.start for a, b in zip(all_words, all_words[1:]))
    # part_NN.json lưu words; chạy lại từ cache cho cùng kết quả
    import json
    part0 = json.loads((tmp_path / "audio" / "part_00.json").read_text(encoding="utf-8"))
    assert part0["segments"][0]["words"][0]["text"] == "P0,"
    tr2 = WordTranscriber(durs)
    assert run(tmp_path, tools, tr2, dl).segments == out.segments and tr2.calls == []


def test_manifest_params_include_word_timestamps(tmp_path: Path) -> None:
    import json

    tools, dl = FakeTools(DUR), []
    run(tmp_path, tools, FakeTranscriber(DUR), dl)
    manifest = json.loads((tmp_path / "audio" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["params"]["word_timestamps"] is WORD_TIMESTAMPS is True


def test_old_manifest_without_word_param_resets_parts(tmp_path: Path) -> None:
    """Manifest cũ (trước D69) → đoạn bị chép lại khi chạy tới transcription (vd. --force=source)."""
    import json

    tools, dl = FakeTools(DUR), []
    run(tmp_path, tools, FakeTranscriber(DUR), dl)
    path = tmp_path / "audio" / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["params"]["word_timestamps"]
    path.write_text(json.dumps(data), encoding="utf-8")
    tr = FakeTranscriber(DUR)
    run(tmp_path, tools, tr, dl)
    assert [k for k, _ in tr.calls] == [0, 1, 2] and len(dl) == 1


def test_openai_transcriber_requests_word_timestamps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from types import SimpleNamespace

    from vietsub.transcribe import OpenAITranscriber

    captured: dict = {}

    def create(**kw: object) -> object:
        captured.update(kw)
        return SimpleNamespace(
            segments=[SimpleNamespace(start=0.0, end=2.0, text=" Hello, world. ")],
            words=[SimpleNamespace(word="Hello", start=0.1, end=0.5),
                   SimpleNamespace(word="world", start=0.6, end=1.1)],
            usage=SimpleNamespace(seconds=2), duration=2.0)

    tr = OpenAITranscriber("sk-test", "whisper-1")
    monkeypatch.setattr(tr._client.audio.transcriptions, "create", create)
    audio = tmp_path / "a.ogg"
    audio.write_bytes(b"x")
    out = tr.transcribe(audio, "Title")
    assert captured["timestamp_granularities"] == ["word", "segment"]
    assert captured["response_format"] == "verbose_json"
    assert [w.text for w in out.segments[0].words or []] == ["Hello,", "world."]


# --- add-transcribe-providers 4.4: reset_audio_cache xoá kết quả và mã job theo dịch vụ (D99) ---


def test_reset_audio_cache_removes_provider_files_keeps_full(tmp_path: Path) -> None:
    from vietsub.transcribe import reset_audio_cache

    audio = tmp_path / "audio"
    audio.mkdir()
    names = ["full.ogg", "part_00.ogg", "part_00.json", "manifest.json", "silences.json",
             "deepgram.json", "revai.json", "revai.job.json", "assemblyai.json", "assemblyai.job.json"]
    for name in names:
        (audio / name).write_bytes(b"x")
    reset_audio_cache(audio)
    assert sorted(p.name for p in audio.iterdir()) == ["full.ogg", "silences.json"]


def test_whisper_param_change_keeps_other_provider_results(tmp_path: Path) -> None:
    tools, dl = FakeTools(DUR), []
    run(tmp_path, tools, FakeTranscriber(DUR), dl)
    (tmp_path / "audio" / "deepgram.json").write_text("{}", encoding="utf-8")
    run(tmp_path, tools, FakeTranscriber(DUR), dl, chunk=300)
    assert (tmp_path / "audio" / "deepgram.json").exists()


def test_ensure_full_audio_downloads_once(tmp_path: Path) -> None:
    from vietsub.transcribe import ensure_full_audio

    tools, dl = FakeTools([30.0]), []
    full = ensure_full_audio(tmp_path / "audio", download=downloader(dl), tools=tools)
    assert full.name == "full.ogg" and full.exists() and not (tmp_path / "audio" / "source.webm").exists()
    ensure_full_audio(tmp_path / "audio", download=downloader(dl), tools=tools)
    assert len(dl) == 1 and tools.normalized == 1


# --- gợi ý cài ffmpeg theo hệ điều hành và bảng mã (add-cross-platform-key-store D144) -------


@pytest.mark.parametrize(("platform", "want", "unwanted"), [
    ("darwin", "brew install ffmpeg", "winget"),
    ("win32", "winget install", "brew"),
    ("linux", "apt install ffmpeg", "brew"),
])
def test_missing_ffmpeg_hint_matches_os(platform: str, want: str, unwanted: str,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "Thiếu ffmpeg trên Windows"."""
    from types import SimpleNamespace

    from vietsub import transcribe

    monkeypatch.setattr(transcribe, "sys", SimpleNamespace(platform=platform))
    with pytest.raises(TranscriptionError) as info:
        transcribe._run(["ffmpeg-khong-ton-tai-o-dau-ca"])
    assert want in str(info.value) and unwanted not in str(info.value)


def test_ffmpeg_output_is_read_as_utf8() -> None:
    import sys

    from vietsub.transcribe import _run

    code = "import sys; sys.stdout.buffer.write('Tiếng Việt'.encode() + b'\\xff')"
    assert _run([sys.executable, "-c", code]) == "Tiếng Việt\ufffd"
