"""add-cloud-dashboard task 3.2, 3.3: module đồng bộ lên R2 (D86, D87, D89, D90)."""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import SERVER_URL, SettingsFactory
from tests.fakes import FakeLLM
from tests.test_api import ControlledRunner
from tests.test_pipeline import CountingSource, Responder
from tests.test_voice_track import write_track
from vietsub import cloud
from vietsub.api import create_app
from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.jobs import JobManager
from vietsub.models import JobStatus
from vietsub.pipeline import run_pipeline

A = "abc123def45"
B = "xyz987uvw65"
SECRET = "s3cr3t-value"
R2 = {"r2_account_id": "acc123", "r2_access_key_id": "AKID", "r2_secret_access_key": SECRET,
      "r2_bucket": "vietsub"}


class FakeStore:
    """Store giả: ghi lại mọi lần `put`. Không có `delete` — đồng bộ không được xoá gì."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.puts: list[dict[str, Any]] = []
        self.fail = fail
        self.attempts = 0

    def put(self, key: str, data: bytes, *, content_type: str,
            content_disposition: str | None = None) -> None:
        self.attempts += 1
        if self.fail is not None:
            raise self.fail
        self.puts.append({"key": key, "data": data, "content_type": content_type,
                          "content_disposition": content_disposition})

    @property
    def keys(self) -> list[str]:
        return [p["key"] for p in self.puts]

    def last(self, key: str) -> dict[str, Any]:
        return [p for p in self.puts if p["key"] == key][-1]


def translated(s: Settings, video_id: str, title: str | None = "Lec 1: Dot product | MIT") -> VideoCache:
    run_pipeline(s, video_id, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache = VideoCache(s.cache_dir, video_id)
    meta = cache.load_meta()
    meta.title = title
    cache.save_meta(meta)
    return cache


def snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


# --- 3.2: cloud_store / R2Store -------------------------------------------------------


def test_cloud_store_none_when_not_configured(settings: Settings, settings_factory: SettingsFactory) -> None:
    assert cloud.cloud_store(settings) is None
    assert cloud.cloud_store(settings_factory(**{**R2, "r2_bucket": None})) is None


def test_r2_store_client_endpoint_and_config(settings_factory: SettingsFactory) -> None:
    store = cloud.cloud_store(settings_factory(**R2))
    assert isinstance(store, cloud.R2Store)
    client = store.client
    assert client.meta.endpoint_url == "https://acc123.r2.cloudflarestorage.com"
    assert client.meta.region_name == "auto"
    cfg = client.meta.config
    assert (cfg.connect_timeout, cfg.read_timeout) == (10, 10)
    assert cfg.retries["total_max_attempts"] == 2  # lần đầu + tối đa 1 lần thử lại
    creds = client._request_signer._credentials
    assert (creds.access_key, creds.secret_key) == ("AKID", SECRET)


def test_r2_store_put_params(settings_factory: SettingsFactory) -> None:
    from botocore.stub import Stubber

    store = cloud.cloud_store(settings_factory(**R2))
    assert isinstance(store, cloud.R2Store)
    with Stubber(store.client) as stub:
        stub.add_response("put_object", {}, {
            "Bucket": "vietsub", "Key": f"videos/{A}/vi.srt", "Body": b"1\n",
            "ContentType": "application/x-subrip; charset=utf-8",
            "ContentDisposition": "attachment; filename=\"x.srt\"",
        })
        stub.add_response("put_object", {}, {
            "Bucket": "vietsub", "Key": "index.json", "Body": b"{}", "ContentType": "application/json",
        })
        store.put(f"videos/{A}/vi.srt", b"1\n", content_type="application/x-subrip; charset=utf-8",
                  content_disposition="attachment; filename=\"x.srt\"")
        store.put("index.json", b"{}", content_type="application/json")
        stub.assert_no_pending_responses()


# --- 3.3: sync_video / sync_index / sync_after_write -----------------------------------


def test_sync_video_order_and_files_match_api(settings: Settings) -> None:
    cache = translated(settings, A)
    cache.path("en.srt").unlink()  # cache rất cũ thiếu .srt: vẫn sinh từ cues.json như endpoint
    store = FakeStore()
    assert cloud.sync_video(settings, A, store) is True
    assert store.keys == [f"videos/{A}/cues.json", f"videos/{A}/en.srt", f"videos/{A}/vi.srt",
                          "index.json"]
    manager = JobManager(settings, runner=ControlledRunner())
    with TestClient(create_app(settings, manager), base_url=SERVER_URL) as client:
        for name in ("en.srt", "vi.srt", "cues.json"):
            r = client.get(f"/videos/{A}/files/{name}")
            put = store.last(f"videos/{A}/{name}")
            assert put["data"] == r.content, name
            assert put["content_type"] == r.headers["content-type"], name
            assert put["content_disposition"] == r.headers["content-disposition"], name
    assert not cache.path("en.srt").exists()  # đồng bộ không ghi vào cache


def test_index_matches_get_videos_without_running(settings: Settings) -> None:
    translated(settings, A)
    VideoCache(settings.cache_dir, B).dir.mkdir(parents=True)  # video dở dang, đang "dịch"
    store = FakeStore()
    cloud.sync_index(settings, store)
    index = json.loads(store.last("index.json")["data"])
    assert store.last("index.json")["content_type"] == "application/json"

    manager = JobManager(settings, runner=ControlledRunner())
    manager.active_job = lambda v: JobStatus(job_id="x", video_id=v, status="running")  # type: ignore[method-assign] — API báo mọi video đang chạy
    with TestClient(create_app(settings, manager), base_url=SERVER_URL) as client:
        api = client.get("/videos").json()
    assert {v["status"] for v in api["videos"]} == {"running"}

    synced_at = index.pop("synced_at")
    assert datetime.fromisoformat(synced_at).tzinfo is not None
    assert set(index) == set(api)
    assert index["totals"] == api["totals"]
    by_id = {v["video_id"]: v for v in index["videos"]}
    assert by_id[A]["status"] == "done" and by_id[B]["status"] == "incomplete"
    for got, want in zip(index["videos"], api["videos"], strict=True):
        assert {**got, "status": None} == {**want, "status": None}


def test_sync_after_write_disabled_does_nothing(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    translated(settings, A)
    monkeypatch.setattr(cloud, "cloud_store", lambda s: pytest.fail("không được tạo store"))
    cloud.sync_after_write(settings, A)


def test_sync_after_write_swallows_errors(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    s = settings_factory(**R2)
    translated(s, A)
    store = FakeStore(fail=RuntimeError("AccessDenied: R2 từ chối"))
    monkeypatch.setattr(cloud, "cloud_store", lambda _: store)
    with caplog.at_level(logging.WARNING):
        cloud.sync_after_write(s, A)  # không ném
    assert A in caplog.text and "AccessDenied" in caplog.text
    assert SECRET not in caplog.text


def test_first_put_failure_stops_sync(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Lệnh ghi đầu tiên lỗi (vd. quá thời gian chờ) thì dừng: không ghi file khác, không ghi index.json."""
    s = settings_factory(**R2)
    translated(s, A)
    store = FakeStore(fail=TimeoutError("Connect timeout on endpoint URL"))
    monkeypatch.setattr(cloud, "cloud_store", lambda _: store)
    with caplog.at_level(logging.WARNING):
        cloud.sync_after_write(s, A)
    assert store.attempts == 1
    assert store.puts == []
    assert A in caplog.text and "TimeoutError" in caplog.text


def test_sync_after_write_real_r2_store_failure_hides_secret(
    settings_factory: SettingsFactory, caplog: pytest.LogCaptureFixture
) -> None:
    """R2Store thật, mạng bị chặn (fixture no_network): lỗi kết nối chỉ thành cảnh báo."""
    s = settings_factory(**R2)
    translated(s, A)
    with caplog.at_level(logging.WARNING):
        cloud.sync_after_write(s, A)
    assert A in caplog.text
    assert SECRET not in caplog.text


def test_sync_does_not_change_cache(settings: Settings) -> None:
    translated(settings, A)
    VideoCache(settings.cache_dir, B).dir.mkdir(parents=True)
    before = snapshot(settings.cache_dir)
    store = FakeStore()
    cloud.sync_video(settings, A, store)
    cloud.sync_video(settings, B, store)
    assert snapshot(settings.cache_dir) == before
    assert not hasattr(store, "delete")


def test_sync_video_without_cues_pushes_only_index(settings: Settings) -> None:
    VideoCache(settings.cache_dir, B).dir.mkdir(parents=True)
    store = FakeStore()
    assert cloud.sync_video(settings, B, store) is False
    assert store.keys == ["index.json"]


# --- add-voice-audio-file 2.4: file giọng (D195) ----------------------------------------


def voice_env(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch,
              **store_kw: Any) -> tuple[Settings, VideoCache, FakeStore]:
    s = settings_factory(**R2)
    store = FakeStore(**store_kw)
    monkeypatch.setattr(cloud, "cloud_store", lambda _: store)
    cache = translated(s, A)
    write_track(cache)
    store.puts.clear()
    store.attempts = 0
    return s, cache, store


def indexed_files(store: FakeStore) -> list[str]:
    index = json.loads(store.last("index.json")["data"])
    return next(v["files"] for v in index["videos"] if v["video_id"] == A)


def test_voice_track_pushed_before_index_like_local(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scenario "Tạo xong file giọng": chỉ đẩy `vi.ogg` rồi `index.json`; nội dung và header như endpoint."""
    s, _, store = voice_env(settings_factory, monkeypatch)
    cloud.sync_voice_track(s, A)
    assert store.keys == [f"videos/{A}/vi.ogg", "index.json"]
    assert indexed_files(store) == ["en.srt", "vi.srt", "cues.json", "vi.ogg"]
    with TestClient(create_app(s, JobManager(s, runner=ControlledRunner())), base_url=SERVER_URL) as client:
        r = client.get(f"/videos/{A}/files/vi.ogg")
    put = store.last(f"videos/{A}/vi.ogg")
    assert r.status_code == 200 and put["data"] == r.content
    assert put["content_type"] == r.headers["content-type"] == "audio/ogg"
    assert put["content_disposition"] == r.headers["content-disposition"]


def test_stale_voice_track_leaves_index_without_link(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scenario "Dịch lại sau khi đã đẩy file giọng": đồng bộ sau dịch chỉ đẩy ba file phụ đề."""
    s, cache, store = voice_env(settings_factory, monkeypatch)
    cloud.sync_voice_track(s, A)
    store.puts.clear()
    cloud.sync_after_write(s, A)
    three = [f"videos/{A}/cues.json", f"videos/{A}/en.srt", f"videos/{A}/vi.srt", "index.json"]
    assert store.keys == three and "vi.ogg" in indexed_files(store)

    data = json.loads(cache.step_path("cues").read_text(encoding="utf-8"))
    data["cues"][0]["vi"] = "Câu đã dịch lại."
    cache.step_path("cues").write_text(json.dumps(data), encoding="utf-8")
    store.puts.clear()
    cloud.sync_after_write(s, A)
    assert store.keys == three and "vi.ogg" not in indexed_files(store)
    store.puts.clear()
    assert cloud.push_files(s, A, store) is True  # `vietsub push` cũng không đẩy file cũ
    assert store.keys == three[:3]


def test_voice_track_push_failure_is_only_a_warning(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Đẩy `vi.ogg` lỗi thì không ghi `index.json`: danh sách trên cloud không trỏ tới file chưa có."""
    s, _, store = voice_env(settings_factory, monkeypatch, fail=TimeoutError("Connect timeout on endpoint URL"))
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        cloud.sync_voice_track(s, A)  # không ném
    assert store.attempts == 1 and store.puts == []
    assert f"vietsub push {A}" in caplog.text and "file giọng" in caplog.text and SECRET not in caplog.text


def test_voice_track_sync_disabled_does_nothing(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cloud, "cloud_store", lambda s: pytest.fail("không được tạo store"))
    cloud.sync_voice_track(settings, A)


def test_two_jobs_never_leave_an_older_index(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Job dịch và job giọng chạy song song (D193): danh sách tính trước không được ghi đè danh sách tính sau."""
    s, cache, store = voice_env(settings_factory, monkeypatch)
    track = cache.dir / "voice" / "track.json"
    info = track.read_bytes()
    track.unlink()  # job dịch tính danh sách lúc file giọng chưa xong
    writing, voice_done = threading.Event(), threading.Event()
    put = store.put

    def slow_first_index(key: str, data: bytes, **kw: Any) -> None:
        if key == "index.json" and not writing.is_set():
            writing.set()
            voice_done.wait(0.5)  # không khoá thì job giọng ghi xong trong lúc này
        put(key, data, **kw)

    monkeypatch.setattr(store, "put", slow_first_index)
    translate = threading.Thread(target=cloud.sync_after_write, args=(s, A))
    translate.start()
    assert writing.wait(5)
    track.write_bytes(info)
    cloud.sync_voice_track(s, A)
    voice_done.set()
    translate.join(5)
    assert store.keys.count("index.json") == 2 and "vi.ogg" in indexed_files(store)


def test_index_lists_only_the_voice_track_that_is_on_r2(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D202: đẩy `vi.ogg` lỗi thì lần đồng bộ sau của video bất kỳ không đưa file chưa có, hay bản cũ, vào danh sách."""
    s, cache, store = voice_env(settings_factory, monkeypatch)

    def fail_then_sync() -> list[str]:
        store.fail = TimeoutError("mất mạng")
        cloud.sync_voice_track(s, A)
        store.fail = None
        cloud.sync_video(s, B, store)
        return indexed_files(store)

    assert "vi.ogg" not in fail_then_sync()  # R2 chưa có file
    assert cloud.push_files(s, A, store) is True  # `vietsub push` sửa được
    cloud.sync_index(s, store)
    assert "vi.ogg" in indexed_files(store)

    data = json.loads(cache.step_path("cues").read_text(encoding="utf-8"))
    data["cues"][0]["vi"] = "Câu đã dịch lại."
    cache.step_path("cues").write_text(json.dumps(data), encoding="utf-8")
    write_track(cache, b"OggS ban moi")
    assert "vi.ogg" not in fail_then_sync()  # R2 còn bản cũ
    cloud.sync_voice_track(s, A)
    assert "vi.ogg" in indexed_files(store) and store.last(f"videos/{A}/vi.ogg")["data"] == b"OggS ban moi"


def test_voice_track_pushed_to_another_bucket_does_not_count(
    settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    s, cache, store = voice_env(settings_factory, monkeypatch)
    cloud.sync_voice_track(s, A)
    assert "vi.ogg" in indexed_files(store)
    cloud.sync_index(settings_factory(**{**R2, "r2_bucket": "khac"}), store)
    assert "vi.ogg" not in indexed_files(store)
    (cache.dir / "voice" / "pushed.json").write_text("{hỏng", encoding="utf-8")
    cloud.sync_index(s, store)
    assert "vi.ogg" not in indexed_files(store)
