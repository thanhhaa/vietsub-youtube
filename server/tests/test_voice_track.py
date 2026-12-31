"""File giọng Việt trọn video (add-voice-audio-file 1.1–1.3, design D188–D191).

Giọng từng câu là âm thanh tổng hợp do ffmpeg tạo, không gọi Google. Test cần ffmpeg được bỏ qua khi máy không có (CI);
phần lịch đọc, khoá nội dung và xử lý lỗi tiến trình thì luôn chạy.

Tạo lại file mẫu của extension:  cd server && uv run --frozen python -m tests.test_voice_track
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from vietsub import voice_track
from vietsub.cache import VideoCache, atomic_write_json
from vietsub.config import Settings
from vietsub.transcribe import parse_silencedetect
from vietsub.voice import SentenceNotFound, audio_path, sentence_text, spoken_text, voice_dir
from vietsub.voice_track import (
    MAX_CATCH_UP, SAMPLE_RATE, TrackInfo, TrackSentence, VoiceTrackError, build_track, fresh_track, lay_out, track_key,
    track_path, track_sentences,
)

VID = "abc123def45"
ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "extension" / "tests" / "fixtures" / "voice-track.ogg"
SAMPLE_SEGMENTS = [[1, 0.5, 1.97], [2, 2.0, 3.2], [4, 5.0, 6.2]]
TOLERANCE = 0.05  # sai số tối đa của mốc (giây)

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="cần ffmpeg và ffprobe trong PATH")

Row = tuple[int, float, float, str]  # sid, đầu câu, cuối câu, chữ tiếng Việt


def write_cues(cache: VideoCache, rows: Sequence[Row], **extra: Any) -> None:
    cues = [{"id": i, "start": start, "end": end, "en": "x", "vi": vi, "sid": sid}
            for i, (sid, start, end, vi) in enumerate(rows, 1)]
    atomic_write_json(cache.step_path("cues"), {"video_id": VID, "cues": cues, "meta": {}, **extra})


def ffmpeg(*args: str) -> str:
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", *args], check=True, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stderr


def write_voice(cache: VideoCache, vi: str, seconds: float, *, hz: int = 440, tail: float = 0.0) -> None:
    """Giọng giả: tiếng bíp dài `seconds`, trong đó `tail` giây cuối im lặng; 24 kHz như giọng của Google."""
    text = spoken_text(vi)
    assert text is not None
    path = audio_path(cache, text)
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=24000:duration={seconds - tail:.3f}",
           "-af", f"apad=whole_dur={seconds:.3f}", "-c:a", "libopus", "-b:a", "32k", str(path))


def make_sample(cache: VideoCache) -> None:
    """Video mẫu: câu 1 phải đọc nhanh 1,2 lần, câu 2 đọc liền sau, câu 3 không có lời."""
    write_cues(cache, [(1, 0.5, 2, "Câu thứ nhất."), (2, 2, 3.5, "Câu thứ hai."), (3, 3.5, 5, "[nhạc]"),
                       (4, 5, 6.5, "Câu cuối cùng.")])
    write_voice(cache, "Câu thứ nhất.", 1.8, hz=330, tail=0.24)
    write_voice(cache, "Câu thứ hai.", 1.2, hz=440)
    write_voice(cache, "Câu cuối cùng.", 1.2, hz=550)


# --- Đo trên file thật ---------------------------------------------------------------------------------


def probe(path: Path) -> dict[str, Any]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True, encoding="utf-8").stdout
    data = json.loads(out)
    assert len(data["streams"]) == 1
    return data["streams"][0]


def read_tag(path: Path) -> dict[str, Any]:
    return json.loads(probe(path)["tags"]["VIETSUB"])


def heard(path: Path) -> list[tuple[float, float]]:
    """Các khoảng có tiếng trong file, đo bằng `silencedetect`."""
    end = decoded_seconds(path)
    silences = parse_silencedetect(ffmpeg("-i", str(path), "-af", "silencedetect=noise=-45dB:d=0.05", "-f", "null", "-"))
    edges = [0.0, *(t for pair in silences for t in pair), end]
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a > 0.01]


def decoded_seconds(path: Path) -> float:
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ar", "48000", "pipe:1"],
                         check=True, stdin=subprocess.DEVNULL, capture_output=True).stdout
    return len(pcm) / 2 / 48000


def assert_spans(found: Sequence[Sequence[float]], wanted: Sequence[Sequence[float]]) -> None:
    assert len(found) == len(wanted), found
    for got, want in zip(found, wanted):
        assert got == pytest.approx(want, abs=TOLERANCE)


@pytest.fixture
def cache(settings: Settings) -> VideoCache:
    return VideoCache(settings.cache_dir, VID)


# --- 1.1 lịch đọc --------------------------------------------------------------------------------------


def plan(*rows: tuple[int, float, float | None], start: float = 0.0) -> list[tuple[int, float, float, float]]:
    """`(sid, đầu câu, độ dài giọng)`, `None` là câu không lời → `(sid, bắt đầu, kết thúc, tốc độ)` tính bằng giây."""
    lengths = {sid: seconds for sid, _, seconds in rows}
    rates: dict[int, float] = {}

    def voice(sentence: TrackSentence, rate: float) -> bytes:
        rates[sentence.sid] = rate
        seconds = lengths[sentence.sid]
        assert seconds is not None, "không được hỏi giọng của câu không lời"
        return bytes(round(seconds * SAMPLE_RATE / rate) * 2)

    sentences = [TrackSentence(sid, at, at + 1, None if seconds is None else "x") for sid, at, seconds in rows]
    return [(c.sid, round(c.start / SAMPLE_RATE, 3), round(c.end / SAMPLE_RATE, 3), round(rates[c.sid], 3))
            for c in lay_out(sentences, voice)]


def test_sentence_with_room_reads_at_normal_speed() -> None:
    assert plan((12, 40, 3), (13, 45, 2)) == [(12, 40, 43, 1), (13, 45, 47, 1)]


def test_long_sentence_reads_just_fast_enough() -> None:
    assert plan((12, 40, 6), (13, 45, 2)) == [(12, 40, 45, 1.2), (13, 45, 47, 1)]


def test_over_limit_delays_next_sentence() -> None:
    (_, start, end, rate), after = plan((12, 40, 8), (13, 45, 2))
    assert (start, rate) == (40, MAX_CATCH_UP)
    assert after == (13, end, end + 2, 1)
    assert end - 45 == pytest.approx(1.154, abs=0.001)


def test_late_sentence_measures_room_from_actual_start() -> None:
    # Câu 13 bắt đầu trễ 1,154 giây nên chỉ còn 3,846 giây cho 4 giây giọng (extension cũng tính như vậy)
    assert plan((12, 40, 8), (13, 45, 4), (14, 50, 1))[1:] == [(13, 46.154, 50, 1.04), (14, 50, 51, 1)]


def test_sentence_already_past_next_start_reads_at_limit() -> None:
    (_, _, first_end, _), (_, start, _, rate), third = plan((1, 0, 13), (2, 5, 2.6), (3, 9, 1))
    assert (first_end, start, rate) == (10, 10, MAX_CATCH_UP)
    assert third[1] == 12


def test_silent_sentence_leaves_room_to_previous() -> None:
    # Khoảng trống của câu 19 tính tới câu 21, không phải tới câu 20 chỉ có tiếng động
    assert plan((19, 10, 6), (20, 12, None), (21, 16, 1)) == [(19, 10, 16, 1), (21, 16, 17, 1)]


def test_last_sentence_reads_at_normal_speed_even_when_late() -> None:
    assert plan((1, 0, 2.6), (2, 1, 30))[-1] == (2, 2, 32, 1)
    assert plan((1, 0, 9), (2, 1, None)) == [(1, 0, 9, 1)]


def test_limit_matches_extension() -> None:
    source = (ROOT / "extension" / "voice-sub.js").read_text(encoding="utf-8")
    match = re.search(r"MAX_CATCH_UP = ([\d.]+)", source)
    assert match and float(match.group(1)) == MAX_CATCH_UP


# --- 1.1 câu và khoá nội dung ---------------------------------------------------------------------------


ROWS: list[Row] = [(11, 0, 2, "SARA BEERY: Hôm nay ta học"), (11, 2, 4, "về mạng\nnơ-ron."), (12, 4, 6, "[nhạc]"),
                   (13, 6, 8.5, "Rồi [CƯỜI].")]


def key_of(cache: VideoCache, rows: Sequence[Row], **extra: Any) -> str:
    write_cues(cache, rows, **extra)
    return track_key(track_sentences(cache))


def test_sentences_read_same_text_as_voice_sub(cache: VideoCache) -> None:
    write_cues(cache, ROWS)
    sentences = track_sentences(cache)
    assert [(s.sid, s.start, s.end) for s in sentences] == [(11, 0, 4), (12, 4, 6), (13, 6, 8.5)]
    assert [s.text for s in sentences] == ["Hôm nay ta học về mạng nơ-ron.", None, "Rồi."]
    assert [s.text for s in sentences] == [spoken_text(sentence_text(cache, s.sid)) for s in sentences]


def test_key_changes_with_spoken_text_or_time(cache: VideoCache) -> None:
    base = key_of(cache, ROWS)
    changed: list[list[Row]] = [
        [*ROWS[:3], (13, 6, 8.5, "Rồi nhé.")],
        [*ROWS[:3], (13, 6.01, 8.5, "Rồi [CƯỜI].")],
        [*ROWS[:3], (13, 6, 8.6, "Rồi [CƯỜI].")],
        [*ROWS[:2], (12, 4.5, 6, "[nhạc]"), ROWS[3]],
        [*ROWS[:2], (12, 4, 6, "Có lời."), ROWS[3]],
        ROWS[:3],
    ]
    keys = [key_of(cache, rows) for rows in changed]
    assert len({base, *keys}) == len(changed) + 1


def test_new_voice_cache_version_makes_track_stale(cache: VideoCache, fake_ffmpeg: Callable[[str], None],
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    fake_ffmpeg("ok")
    ready_cache(cache, TWO)
    build_track(cache)
    assert fresh_track(cache) is not None
    monkeypatch.setattr(voice_track, "CACHE_VERSION", voice_track.CACHE_VERSION + 1)
    assert fresh_track(cache) is None


def test_key_ignores_other_fields(cache: VideoCache) -> None:
    base = key_of(cache, ROWS)
    assert key_of(cache, ROWS, meta={"tokens": 5}, terms=["x"]) == base
    # xuống dòng ở chỗ khác, tiếng động và nhãn người nói khác: chữ được đọc không đổi
    assert key_of(cache, [(11, 0, 2, "SARA BEERY: Hôm nay\nta"), (11, 2, 4, "học về mạng nơ-ron."),
                          (12, 4, 6, "[vỗ tay]"), (13, 6, 8.5, "Rồi.")]) == base
    data = json.loads(cache.step_path("cues").read_text(encoding="utf-8"))
    for cue in data["cues"]:
        cue["en"], cue["id"] = "khác", cue["id"] + 100
    atomic_write_json(cache.step_path("cues"), data)
    assert track_key(track_sentences(cache)) == base


@pytest.mark.parametrize("content", [None, "{", "[]", '{"cues": null}', '{"cues": [{"start": 0, "end": 1, "vi": "a"}]}'])
def test_unusable_cues_raise_sentence_not_found(cache: VideoCache, content: str | None) -> None:
    cache.dir.mkdir(parents=True)
    if content is not None:
        cache.step_path("cues").write_text(content, encoding="utf-8")
    with pytest.raises(SentenceNotFound):
        track_sentences(cache)
    assert fresh_track(cache) is None


# --- 1.2 lỗi tiến trình: ffmpeg giả, luôn chạy ------------------------------------------------------------

# Giải mã (có `pipe:1`) trả 0,1 giây; mã hoá (có `pipe:0`) và gắn tag (có `ffmetadata`) làm theo `MODE`.
FAKE_FFMPEG = """
import sys
mode, args = {mode!r}, sys.argv[1:]
def fail(text):
    sys.stderr.write(text); sys.stderr.flush(); sys.exit(1)
if "pipe:1" in args:
    sys.stdout.buffer.write(b"\\x01\\x00" * 4800)
elif "pipe:0" in args:
    if mode == "die":
        sys.stdin.buffer.read(1000)
        open(args[-1], "wb").write(b"do dang")
        fail("x" * 300000 + "het cho dia")
    data = sys.stdin.buffer.read()
    if mode == "late":
        fail("loi luc dong file")
    open(args[-1], "wb").write(data)
else:
    if mode == "tag":
        fail("tag hong")
    open(args[-1], "wb").write(open(args[args.index("-i") + 1], "rb").read())
"""


@pytest.fixture
def fake_ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    def use(mode: str) -> None:
        script = tmp_path / "fake_ffmpeg.py"
        script.write_text(FAKE_FFMPEG.format(mode=mode), encoding="utf-8")
        monkeypatch.setattr(voice_track, "_FFMPEG", (sys.executable, str(script)))

    return use


def ready_cache(cache: VideoCache, rows: Sequence[Row]) -> None:
    """Phụ đề kèm file giọng có nội dung bất kỳ (chỉ dùng với ffmpeg giả)."""
    write_cues(cache, rows)
    voice_dir(cache).mkdir(parents=True, exist_ok=True)
    for sentence in track_sentences(cache):
        if sentence.text is not None:
            audio_path(cache, sentence.text).write_bytes(b"giong")


def write_track(cache: VideoCache, data: bytes = b"OggS\x00\xff giong") -> bytes:
    """`track.ogg` có nội dung bất kỳ nhưng khớp phụ đề hiện tại, không cần ffmpeg."""
    track_path(cache).parent.mkdir(parents=True, exist_ok=True)
    track_path(cache).write_bytes(data)
    atomic_write_json(voice_dir(cache) / "track.json",
                      TrackInfo(v=1, key=track_key(track_sentences(cache)), bytes=len(data), duration=1.0))
    return data


def leftovers(cache: VideoCache) -> list[str]:
    return sorted(p.name for p in voice_dir(cache).iterdir() if p.name.startswith("."))


TWO: list[Row] = [(1, 0, 2, "Một."), (2, 60, 62, "Hai.")]


def test_build_writes_track_then_info(cache: VideoCache, fake_ffmpeg: Callable[[str], None]) -> None:
    fake_ffmpeg("ok")
    ready_cache(cache, TWO)
    steps: list[tuple[int, int]] = []
    info = build_track(cache, lambda done, total: steps.append((done, total)))
    assert steps == [(1, 2), (2, 2)]
    # PCM ghi vào bộ mã hoá: giọng 0,1 giây ở giây 0 và 60, giữa là im lặng
    pcm = track_path(cache).read_bytes()
    voice, second = b"\x01\x00" * 4800, 60 * SAMPLE_RATE * 2
    assert len(pcm) == second + len(voice)
    assert pcm.startswith(voice) and pcm.endswith(voice) and not any(pcm[len(voice):second])
    assert json.loads((voice_dir(cache) / "track.json").read_text(encoding="utf-8")) == {
        "v": 1, "key": track_key(track_sentences(cache)), "bytes": len(pcm), "duration": 60.1}
    assert fresh_track(cache) == info
    assert leftovers(cache) == []


@pytest.mark.parametrize(("mode", "message"), [("die", "het cho dia"), ("late", "loi luc dong file"), ("tag", "tag hong")])
def test_ffmpeg_failure_keeps_old_track(cache: VideoCache, fake_ffmpeg: Callable[[str], None], mode: str,
                                        message: str) -> None:
    fake_ffmpeg(mode)
    ready_cache(cache, TWO)
    with pytest.raises(VoiceTrackError, match=message) as error:
        build_track(cache)
    assert len(str(error.value)) < 1000
    assert not track_path(cache).exists() and leftovers(cache) == []

    fake_ffmpeg("ok")
    build_track(cache)
    old = track_path(cache).read_bytes()
    fake_ffmpeg(mode)
    with pytest.raises(VoiceTrackError):
        build_track(cache)
    assert track_path(cache).read_bytes() == old
    assert fresh_track(cache) is not None  # phụ đề chưa đổi: file cũ vẫn dùng được
    assert leftovers(cache) == []


def test_error_in_the_middle_stops_encoder(cache: VideoCache, fake_ffmpeg: Callable[[str], None],
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    fake_ffmpeg("ok")
    ready_cache(cache, TWO)
    started: list[subprocess.Popen[bytes]] = []
    real = subprocess.Popen

    def popen(command: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        process = real(command, **kwargs)
        if "pipe:0" in command:
            started.append(process)
        return process

    def interrupt(done: int, total: int) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess, "Popen", popen)
    with pytest.raises(KeyboardInterrupt):
        build_track(cache, interrupt)
    assert len(started) == 1 and started[0].returncode is not None
    assert not track_path(cache).exists() and leftovers(cache) == []


def test_crash_between_two_files_is_never_fresh(cache: VideoCache, fake_ffmpeg: Callable[[str], None],
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """Dừng ngay sau khi thay `track.ogg`: file mới không được mang khoá cũ, kể cả khi phụ đề quay về như cũ."""
    fake_ffmpeg("ok")
    ready_cache(cache, TWO)
    build_track(cache)
    changed: list[Row] = [TWO[0], (2, 60, 62, "Hai khác.")]  # cùng dung lượng với bản cũ
    ready_cache(cache, changed)
    assert fresh_track(cache) is None

    def crash(*_: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(voice_track, "atomic_write_json", crash)
        with pytest.raises(KeyboardInterrupt):
            build_track(cache)
    assert track_path(cache).exists()
    for rows in (changed, TWO):
        write_cues(cache, rows)
        assert fresh_track(cache) is None


def test_fresh_only_while_cues_and_file_match(cache: VideoCache, fake_ffmpeg: Callable[[str], None]) -> None:
    fake_ffmpeg("ok")
    ready_cache(cache, TWO)
    assert fresh_track(cache) is None
    build_track(cache)
    write_cues(cache, TWO, meta={"warnings": ["đổi mục kiểm tra"]})
    cache.set_ignored("muc-1", True)
    assert fresh_track(cache) is not None
    write_cues(cache, [TWO[0], (2, 60, 62, "Hai, dịch lại.")])
    assert fresh_track(cache) is None
    write_cues(cache, TWO)
    assert fresh_track(cache) is not None
    track_path(cache).unlink()
    assert fresh_track(cache) is None


def test_fresh_does_not_read_cues_without_info(cache: VideoCache, monkeypatch: pytest.MonkeyPatch) -> None:
    write_cues(cache, TWO)
    monkeypatch.setattr(voice_track, "track_sentences", lambda _: pytest.fail("không được đọc phụ đề"))
    assert fresh_track(cache) is None


@pytest.mark.parametrize("audio", [None, b""])
def test_missing_voice_is_an_error(cache: VideoCache, fake_ffmpeg: Callable[[str], None], audio: bytes | None) -> None:
    fake_ffmpeg("ok")
    ready_cache(cache, TWO)
    path = audio_path(cache, "Hai.")
    path.unlink()
    if audio is not None:
        path.write_bytes(audio)
    with pytest.raises(VoiceTrackError, match="Câu 2 chưa có giọng"):
        build_track(cache)


def test_no_spoken_sentence_is_an_error(cache: VideoCache) -> None:
    write_cues(cache, [(1, 0, 2, "[nhạc]")])
    with pytest.raises(VoiceTrackError, match="không có câu nào có lời"):
        build_track(cache)


def test_missing_ffmpeg_names_install_command(cache: VideoCache, monkeypatch: pytest.MonkeyPatch) -> None:
    ready_cache(cache, TWO)
    monkeypatch.setattr(voice_track, "_FFMPEG", ("vietsub-khong-co-lenh-nay",))
    with pytest.raises(VoiceTrackError, match="Không tìm thấy `ffmpeg` — cài bằng"):
        build_track(cache)
    assert not track_path(cache).exists() and leftovers(cache) == []


# --- 1.2 file thật --------------------------------------------------------------------------------------


@needs_ffmpeg
def test_track_holds_voices_at_sentence_starts(cache: VideoCache) -> None:
    """Đủ chỗ, không lời, tăng tốc 1,2×, vượt trần và câu cuối, đo trên file do ffmpeg tạo."""
    write_cues(cache, [(12, 4, 8, "Đủ chỗ."), (13, 9, 11, "[nhạc]"), (14, 12, 17, "Hơi dài."), (15, 17, 22, "Quá dài."),
                       (16, 22, 24, "Bị trễ."), (17, 30, 31, "Câu cuối.")])
    # 0,3 giây im lặng ở cuối giọng tách được hai câu đọc liền nhau
    for vi, seconds in {"Đủ chỗ.": 3, "Hơi dài.": 6, "Quá dài.": 8, "Bị trễ.": 2, "Câu cuối.": 2.5}.items():
        write_voice(cache, vi, seconds, tail=0.3)
    info = build_track(cache)

    late = 17 + 8 / 1.3
    wanted = [(4, 7, 1), (12, 17, 1.2), (17, late, 1.3), (late, late + 2, 1), (30, 32.5, 1)]
    tag = read_tag(track_path(cache))
    assert (tag["v"], tag["video_id"]) == (1, VID)
    assert [s[0] for s in tag["segments"]] == [12, 14, 15, 16, 17]
    assert_spans([s[1:] for s in tag["segments"]], [(a, b) for a, b, _ in wanted])
    assert_spans(heard(track_path(cache)), [(a, b - 0.3 / rate) for a, b, rate in wanted])
    assert late - 22 == pytest.approx(1.15, abs=0.01)

    stream = probe(track_path(cache))
    assert (stream["codec_name"], stream["channels"], stream["sample_rate"]) == ("opus", 1, "48000")
    assert decoded_seconds(track_path(cache)) == pytest.approx(32.5, abs=TOLERANCE)
    assert info.duration == pytest.approx(32.5, abs=TOLERANCE)
    assert info.bytes == track_path(cache).stat().st_size
    assert fresh_track(cache) == info


@needs_ffmpeg
def test_speed_up_keeps_pitch(cache: VideoCache) -> None:
    write_cues(cache, [(1, 0, 3, "Dài."), (2, 3, 4, "Sau.")])
    write_voice(cache, "Dài.", 3.9, hz=440)
    write_voice(cache, "Sau.", 0.5)
    build_track(cache)
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-t", "1", "-i", str(track_path(cache)), "-f", "s16le",
                          "pipe:1"], check=True, stdin=subprocess.DEVNULL, capture_output=True).stdout
    samples = memoryview(pcm).cast("h")
    crossings = sum(1 for a, b in zip(samples, samples[1:]) if a < 0 <= b)
    assert crossings == pytest.approx(440, abs=8)  # đọc nhanh kiểu đổi cao độ sẽ cho khoảng 572


@needs_ffmpeg
def test_many_tight_sentences_do_not_accumulate_error(cache: VideoCache) -> None:
    """60 câu liền nhau, câu nào cũng phải đọc nhanh: câu cuối vẫn đúng giờ như câu đầu."""
    count, step = 60, 1.37
    seconds = [1.45, 1.6, 1.7]  # nhanh 1,06×, 1,17× và 1,24×
    write_cues(cache, [(i, i * step, (i + 1) * step, f"Giọng {i % 3}.") for i in range(count)])
    for kind, length in enumerate(seconds):
        write_voice(cache, f"Giọng {kind}.", length, tail=0.2)
    build_track(cache)
    segments = read_tag(track_path(cache))["segments"]
    spans = heard(track_path(cache))
    assert len(segments) == len(spans) == count
    for i, ((sid, start, _), (from_, _)) in enumerate(zip(segments, spans)):
        assert sid == i
        assert start == pytest.approx(i * step, abs=0.02)
        assert from_ == pytest.approx(i * step, abs=TOLERANCE)
    assert all(a[2] <= b[1] for a, b in zip(segments, segments[1:]))


@needs_ffmpeg
@pytest.mark.parametrize("count", [950, 2500])
def test_large_tag_reads_back(cache: VideoCache, monkeypatch: pytest.MonkeyPatch, count: int) -> None:
    """950 câu tương đương video 72 phút; 2.500 câu cho tag dài hơn giới hạn dòng lệnh của Windows (32.767 ký tự)."""
    write_cues(cache, [(i, 100 + i * 0.05, 100 + i * 0.05 + 0.04, "Một.") for i in range(count)])
    write_voice(cache, "Một.", 0.5)
    monkeypatch.setattr(voice_track, "_decode", lambda path, sid, rate: b"\x00\x10" * (SAMPLE_RATE // 25))
    build_track(cache)
    raw = probe(track_path(cache))["tags"]["VIETSUB"]
    assert len(raw) > (32_767 if count == 2500 else 18_000)
    assert " " not in raw
    segments = json.loads(raw)["segments"]
    assert len(segments) == count
    for i, (sid, start, end) in enumerate(segments):
        assert (sid, start, end) == (i, round(100 + i * 0.05, 2), round(100 + i * 0.05 + 0.04, 2))
    assert decoded_seconds(track_path(cache)) == pytest.approx(100 + count * 0.05 - 0.01, abs=TOLERANCE)


@needs_ffmpeg
def test_broken_voice_names_sentence(cache: VideoCache) -> None:
    write_cues(cache, TWO)
    write_voice(cache, "Một.", 1)
    audio_path(cache, "Hai.").write_bytes(b"khong phai am thanh")
    with pytest.raises(VoiceTrackError, match="giọng câu 2"):
        build_track(cache)
    assert not track_path(cache).exists() and leftovers(cache) == []


# --- 1.3 file mẫu cho extension --------------------------------------------------------------------------


def test_sample_file_is_small_and_tagged() -> None:
    """Chạy cả khi không có ffmpeg: tag của file mẫu nằm gọn trong một trang Ogg."""
    data = SAMPLE.read_bytes()
    assert data.startswith(b"OggS") and len(data) < 50_000
    tag = json.dumps({"v": 1, "video_id": VID, "segments": SAMPLE_SEGMENTS}, separators=(",", ":"))
    assert f"VIETSUB={tag}".encode() in data


@needs_ffmpeg
def test_sample_file_matches_build(cache: VideoCache) -> None:
    make_sample(cache)
    build_track(cache)
    assert read_tag(SAMPLE) == {"v": 1, "video_id": VID, "segments": SAMPLE_SEGMENTS}
    for path in (SAMPLE, track_path(cache)):
        assert_spans(read_tag(path)["segments"], SAMPLE_SEGMENTS)  # bản ffmpeg khác có thể lệch vài mẫu
        assert_spans(heard(path), [(0.5, 1.8), (2, 3.2), (5, 6.2)])  # câu 1 có 0,2 giây lặng ở cuối


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        sample = VideoCache(Path(folder), VID)
        make_sample(sample)
        build_track(sample)
        shutil.copyfile(track_path(sample), SAMPLE)
    print(f"{SAMPLE}: {SAMPLE.stat().st_size} byte")
