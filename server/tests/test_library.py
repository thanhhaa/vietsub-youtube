"""add-video-dashboard task 2.1, 2.2: quét cache thành danh sách video (D78–D81)."""

from __future__ import annotations

import hashlib
import os
from datetime import datetime
from pathlib import Path

import pytest

from tests.conftest import SettingsFactory
from tests.fakes import FakeLLM
from tests.test_pipeline import CountingSource, Responder
from tests.test_voice_track import write_cues, write_track
from vietsub.cache import VideoCache, atomic_write_json
from vietsub.config import Settings
from vietsub.library import list_videos
from vietsub.models import Meta
from vietsub.pipeline import run_pipeline

A = "abc123def45"
B = "xyz987uvw65"
C = "pz74r-4dGfQ"


def idle(_: str) -> bool:
    return False


def make_video(
    settings: Settings,
    video_id: str,
    *,
    meta: Meta | None = None,
    cues: bool = True,
    mtime: float | None = None,
) -> VideoCache:
    """Thư mục video tối thiểu: `meta.json` (nếu có) và `cues.json` (nếu `cues`)."""
    cache = VideoCache(settings.cache_dir, video_id)
    cache.dir.mkdir(parents=True, exist_ok=True)
    if meta is not None:
        cache.save_meta(meta)
    if cues:
        cache.write_step("cues", {"video_id": video_id, "glossary": [], "cues": [], "meta": {}})
    if mtime is not None:
        for p in [*cache.dir.iterdir(), cache.dir]:
            os.utime(p, (mtime, mtime))
    return cache


def by_id(settings: Settings, active=idle) -> dict[str, dict]:
    lib = list_videos(settings, active=active)
    return {v.video_id: v.model_dump(mode="json") for v in lib.videos}


def ts(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def test_only_valid_video_dirs_listed(settings: Settings) -> None:
    make_video(settings, A, meta=Meta())
    make_video(settings, B, meta=Meta())
    (settings.cache_dir / ".tmp").mkdir()
    (settings.cache_dir / "short").mkdir()
    (settings.cache_dir / "có dấu cách!").mkdir()
    (settings.cache_dir / "abcdefghijk").write_text("file lẻ, không phải thư mục", encoding="utf-8")
    assert sorted(by_id(settings)) == [A, B]


def test_done_video_fields(settings: Settings) -> None:
    make_video(settings, A, meta=Meta(title="Intro to LLMs", duration=3588, source="transcribed",
                                      cost_usd=0.546765, review_open=95))
    v = list_videos(settings, active=idle).videos[0]
    assert v.video_id == A
    assert v.url == f"https://www.youtube.com/watch?v={A}"
    assert (v.title, v.duration, v.source, v.cost_usd, v.review_open, v.status) == (
        "Intro to LLMs", 3588, "transcribed", 0.546765, 95, "done")
    assert set(v.model_dump()) == {"video_id", "url", "title", "duration", "updated_at", "status",
                                   "source", "cost_usd", "voice_cost_usd", "review_open", "stale_from", "files"}
    assert v.files == ["en.srt", "vi.srt", "cues.json"]


def test_voice_file_listed_only_while_fresh(settings: Settings) -> None:
    """Scenario "Có file giọng"; file cũ thì không còn trong danh sách."""
    cache = make_video(settings, A, meta=Meta())
    write_cues(cache, [(1, 0, 2, "Một.")])
    write_track(cache)
    before = snapshot(settings.cache_dir)
    assert by_id(settings)[A]["files"] == ["en.srt", "vi.srt", "cues.json", "vi.ogg"]
    assert snapshot(settings.cache_dir) == before
    write_cues(cache, [(1, 0, 2, "Hai.")])
    assert by_id(settings)[A]["files"] == ["en.srt", "vi.srt", "cues.json"]


@pytest.mark.parametrize(("name", "content"), [
    ("voice/track.json", "{hỏng"), ("voice/track.json", "[]"), ("voice/track.json", '{"v": 1}'),
    ("cues.json", "{hỏng"), ("cues.json", '{"cues": [1]}'), ("cues.json", "[]"),
])
def test_broken_voice_track_does_not_break_list(settings: Settings, name: str, content: str) -> None:
    for video_id in (A, B):
        cache = make_video(settings, video_id, meta=Meta(title=video_id))
        write_cues(cache, [(1, 0, 2, "Một.")])
        write_track(cache)
    VideoCache(settings.cache_dir, A).path(name).write_text(content, encoding="utf-8")
    videos = by_id(settings)
    assert videos[A]["files"] == ["en.srt", "vi.srt", "cues.json"]
    assert videos[B]["files"] == ["en.srt", "vi.srt", "cues.json", "vi.ogg"]


def test_missing_meta(settings: Settings) -> None:
    cache = VideoCache(settings.cache_dir, A)
    (cache.dir / "audio").mkdir(parents=True)
    v = by_id(settings)[A]
    assert (v["title"], v["duration"], v["source"]) == (None, None, None)
    assert v["cost_usd"] == 0 and v["status"] == "incomplete"
    assert v["review_open"] is None and v["stale_from"] is None
    assert v["files"] == []


@pytest.mark.parametrize("broken", ["{hỏng", '{"source": "không-có-nguồn-này"}', "[]"])
def test_broken_meta_does_not_break_list(settings: Settings, broken: str) -> None:
    cache = make_video(settings, A, cues=False)
    cache.meta_path.write_text(broken, encoding="utf-8")
    make_video(settings, B, meta=Meta(title="Ổn", cost_usd=0.2))
    videos = by_id(settings)
    assert (videos[A]["title"], videos[A]["duration"], videos[A]["source"]) == (None, None, None)
    assert videos[A]["cost_usd"] == 0 and videos[A]["status"] == "incomplete"
    assert videos[B]["title"] == "Ổn" and videos[B]["cost_usd"] == 0.2


def test_active_job_means_running_even_with_cues(settings: Settings) -> None:
    make_video(settings, A, meta=Meta())
    make_video(settings, B, meta=Meta(), cues=False)
    videos = by_id(settings, active=lambda v: True)
    assert videos[A]["status"] == "running" and videos[B]["status"] == "running"
    assert by_id(settings, active=lambda v: v == B)[A]["status"] == "done"


def test_incomplete_video_has_no_review_or_stale(settings: Settings) -> None:
    cache = make_video(settings, A, meta=Meta(review_open=3), cues=False)
    atomic_write_json(cache.step_path("source"), [])
    v = by_id(settings)[A]
    assert v["status"] == "incomplete"
    assert v["review_open"] is None and v["stale_from"] is None


def test_sorted_newest_first_with_timezone(settings: Settings) -> None:
    make_video(settings, A, meta=Meta(), mtime=ts("2026-11-20T10:00:00"))
    make_video(settings, B, meta=Meta(), mtime=ts("2026-11-22T00:48:00"))
    make_video(settings, C, meta=Meta(), cues=False, mtime=ts("2026-11-21T09:00:00"))
    videos = list_videos(settings, active=idle).videos
    assert [v.video_id for v in videos] == [B, C, A]
    assert all(v.updated_at.tzinfo is not None for v in videos)
    assert videos[0].updated_at.timestamp() == ts("2026-11-22T00:48:00")


def test_updated_at_prefers_cues_then_meta_then_dir(settings: Settings) -> None:
    cache = make_video(settings, A, meta=Meta(), mtime=ts("2026-11-20T10:00:00"))
    os.utime(cache.step_path("cues"), (ts("2026-11-22T08:00:00"),) * 2)
    os.utime(cache.meta_path, (ts("2026-11-23T08:00:00"),) * 2)  # meta mới hơn nhưng không được dùng
    assert list_videos(settings, active=idle).videos[0].updated_at.timestamp() == ts("2026-11-22T08:00:00")
    cache.step_path("cues").unlink()
    assert list_videos(settings, active=idle).videos[0].updated_at.timestamp() == ts("2026-11-23T08:00:00")
    cache.meta_path.unlink()
    os.utime(cache.dir, (ts("2026-11-19T08:00:00"),) * 2)
    assert list_videos(settings, active=idle).videos[0].updated_at.timestamp() == ts("2026-11-19T08:00:00")


def test_totals(settings: Settings) -> None:
    make_video(settings, A, meta=Meta(duration=600, cost_usd=0.1))
    make_video(settings, B, meta=Meta(duration=900, cost_usd=0.2))
    make_video(settings, C, meta=Meta(cost_usd=0.05), cues=False)
    totals = list_videos(settings, active=idle).totals
    assert totals.count == 3 and totals.duration == 1500
    assert abs(totals.cost_usd - 0.35) <= 1e-9


def test_missing_cache_dir_is_empty(settings_factory: SettingsFactory, tmp_path: Path) -> None:
    s = settings_factory(cache_dir=tmp_path / "chưa-có")
    lib = list_videos(s, active=idle)
    assert lib.videos == [] and lib.totals.count == 0
    assert lib.totals.duration == 0 and lib.totals.cost_usd == 0
    assert not (tmp_path / "chưa-có").exists()


def snapshot(root: Path) -> dict[str, tuple[str, int]]:
    return {str(p.relative_to(root)): (hashlib.md5(p.read_bytes()).hexdigest() if p.is_file() else "dir",
                                       p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*"))}


def test_list_is_read_only(settings: Settings) -> None:
    run_pipeline(settings, A, llm=FakeLLM(Responder()), source=CountingSource(5))
    make_video(settings, B, meta=Meta(title="dở"), cues=False)
    (settings.cache_dir / B / "audio").mkdir()
    before = snapshot(settings.cache_dir)
    lib = list_videos(settings, active=idle)
    assert {v.video_id for v in lib.videos} == {A, B}
    assert snapshot(settings.cache_dir) == before


# --- 2.2: stale_from giống hệt VideoCache.stale_from ---------------------------------------


def test_stale_from_matches_video_cache(settings_factory: SettingsFactory) -> None:
    s = settings_factory()
    run_pipeline(s, A, llm=FakeLLM(Responder()), source=CountingSource(5))
    assert by_id(s)[A]["stale_from"] is None
    changed = settings_factory(sentence_max_words=s.sentence_max_words + 7)
    expected = VideoCache(changed.cache_dir, A).stale_from(changed)
    assert expected == "sentences"
    assert by_id(changed)[A]["stale_from"] == expected


def test_voice_cost_is_separate(settings: Settings) -> None:
    """D203: tiền tạo giọng tính theo `usage.json`, không cộng vào `cost_usd` hay tổng."""
    cache = make_video(settings, A, meta=Meta(cost_usd=0.1))
    make_video(settings, B, meta=Meta(cost_usd=0.2))
    (cache.dir / "voice").mkdir()
    atomic_write_json(cache.dir / "voice" / "usage.json", {"chars": 22_027})
    videos = by_id(settings)
    assert (videos[A]["voice_cost_usd"], videos[A]["cost_usd"]) == (0.66081, 0.1)
    assert videos[B]["voice_cost_usd"] == 0
    assert abs(list_videos(settings, active=idle).totals.cost_usd - 0.3) <= 1e-9
