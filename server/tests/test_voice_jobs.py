"""Job tạo file giọng Việt (add-voice-audio-file 2.1, design D193–D195). Google giả, ffmpeg giả, không test nào ngủ."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.conftest import SERVER_URL, SettingsFactory
from tests.test_api import ControlledRunner
from tests.test_jobs import ControlledReviewRunner, wait_job
from tests.test_voice import KEY, VID, Reply, google_error, ok, write_cues
from tests.test_voice_track import fake_ffmpeg, leftovers  # noqa: F401 — fixture
from vietsub import voice_jobs, voice_track
from vietsub.api import create_app
from vietsub.asr_base import HttpResponse, TransientError
from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.jobs import JobConflict, JobManager, JobSpec, RunCallbacks
from vietsub.key_store import MemoryKeyStore
from vietsub.models import JobStatus
from vietsub.voice import VoiceService, audio_path, read_chars, voice_dir
from vietsub.voice_jobs import JobStopped, VoiceTrackJobs
from vietsub.voice_track import VoiceTrackError, track_path

EXT = "abcdefghijklmnopabcdefghijklmnop"
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}
URL = f"/subs/{VID}/voice-track"
OTHER = "zyxwvutsrqp"
NO_CREDIT = google_error(403, "BILLING_DISABLED")


class Google:
    """Thay `http_request`, gọi được từ nhiều luồng. `replies[chữ]` trả lần lượt rồi lặp lại phản hồi cuối;
    `credit` là số câu còn đọc được trước khi báo hết hạn mức; `on_call(chữ)` chạy ngoài khoá."""

    def __init__(self) -> None:
        self.texts: list[str] = []
        self.replies: dict[str, list[Reply]] = {}
        self.credit: int | None = None
        self.on_call: Callable[[str], None] = lambda text: None
        self._lock = threading.Lock()

    def __call__(self, method: str, url: str, *, headers: dict[str, str], body: bytes, timeout: float) -> HttpResponse:
        text = json.loads(body)["input"]["text"]
        with self._lock:
            self.texts.append(text)
            queue = self.replies.get(text)
            reply = (queue.pop(0) if len(queue) > 1 else queue[0]) if queue else ok(b"giong")
            if self.credit is not None:
                self.credit -= 1
                if self.credit < 0:
                    reply = NO_CREDIT
        self.on_call(text)
        if isinstance(reply, Exception):
            raise reply
        return reply


class App:
    def __init__(self, settings: Settings, key: str | None) -> None:
        store = MemoryKeyStore()
        if key:
            store.set("google", SecretStr(key), "t")
        self.settings, self.google, self.waits = settings, Google(), []
        self.runner = ControlledRunner()
        self.manager = JobManager(settings, runner=self.runner, review_runner=ControlledReviewRunner())
        self.client = TestClient(create_app(settings, self.manager, key_store=store, http=self.google),
                                 base_url=SERVER_URL)
        self.jobs: VoiceTrackJobs = self.manager.voice_runner.__self__  # type: ignore[union-attr]
        self.jobs.wait = self._no_wait

    def _no_wait(self, stop: threading.Event, seconds: float) -> bool:
        self.waits.append(seconds)
        return False

    def quote(self) -> dict[str, Any]:
        resp = self.client.get(URL, headers=ORIGIN)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def start(self) -> str:
        """Xác nhận đúng số ký tự đang thiếu."""
        resp = self.client.post(URL, json={"confirmed_chars": self.quote()["missing_chars"]}, headers=ORIGIN)
        assert resp.status_code == 200, resp.text
        return resp.json()["job_id"]

    def finish(self, job_id: str, want: str) -> dict[str, Any]:
        wait_job(self.manager, job_id, want)
        return self.client.get(f"/jobs/{job_id}").json()

    def files(self) -> list[str]:
        return next(v["files"] for v in self.client.get("/videos").json()["videos"] if v["video_id"] == VID)


@pytest.fixture
def make_app(settings_factory: SettingsFactory, fake_ffmpeg: Callable[[str], None]) -> Iterator[Callable[..., App]]:  # noqa: F811
    apps: list[App] = []
    fake_ffmpeg("ok")

    def make(key: str | None = KEY, **overrides: Any) -> App:
        app = App(settings_factory(**{"extension_id": EXT, **overrides}), key)
        app.client.__enter__()
        apps.append(app)
        return app

    yield make
    for app in apps:
        app.runner.release.set()
        app.manager.review_runner.release.set()  # type: ignore[attr-defined]
        app.client.__exit__(None, None, None)


@pytest.fixture
def app(make_app: Callable[..., App]) -> App:
    return make_app()


def numbered(count: int) -> dict[int, list[str]]:
    """Các câu có chữ khác nhau nhưng cùng độ dài: "Câu 100." … """
    return {n: [f"Câu {n}."] for n in range(100, 100 + count)}


# --- Tạo file ------------------------------------------------------------------------------------------


def test_job_reads_every_distinct_text_then_builds(app: App) -> None:
    """Hai câu trùng chữ chỉ gửi một lần; số ký tự báo trước đúng bằng số `usage.json` tăng thêm."""
    cache = write_cues(app.settings, {1: ["Xin chào", "các bạn."], 2: ["[nhạc]"], 3: ["Bắt đầu."], 4: ["Bắt đầu."]})
    quote = app.quote()
    chars = len("Xin chào các bạn.") + len("Bắt đầu.")
    assert quote == {"state": "none", "missing_chars": chars, "cost_usd": round(chars * 30 / 1e6, 6), "sentences": 3,
                     "job": None, "last_error": None}
    done = app.finish(app.start(), "done")
    assert sorted(app.google.texts) == ["Bắt đầu.", "Xin chào các bạn."]
    assert read_chars(cache) == chars
    assert done == {"kind": "voice_track", "status": "done", "stage": "done", "progress": 1.0, "message": None,
                    "code": None, "cost_usd": quote["cost_usd"]}
    assert app.quote() == {**quote, "state": "ready", "missing_chars": 0, "cost_usd": 0.0}
    resp = app.client.get(f"/videos/{VID}/files/vi.ogg")
    assert resp.status_code == 200 and resp.content == track_path(cache).read_bytes()
    assert not cache.meta_path.exists()  # chi phí giọng không cộng vào meta.json


def test_only_missing_sentences_are_sent(app: App) -> None:
    """Câu đã nghe bằng Voice sub không gửi lại; file giọng 0 byte tính là chưa có."""
    cache = write_cues(app.settings, {1: ["Một."], 2: ["Hai hai."], 3: ["Ba ba ba."]})
    assert app.client.post(f"/subs/{VID}/voice", json={"sid": 1}, headers=ORIGIN).status_code == 200
    audio_path(cache, "Hai hai.").write_bytes(b"")
    app.google.texts.clear()
    assert app.quote()["missing_chars"] == len("Hai hai.") + len("Ba ba ba.")
    app.finish(app.start(), "done")
    assert sorted(app.google.texts) == ["Ba ba ba.", "Hai hai."]


def test_all_voices_cached_needs_no_request_and_no_key(make_app: Callable[..., App]) -> None:
    """Scenario "Đã nghe hết video"."""
    app = make_app(key=None)
    cache = write_cues(app.settings, {1: ["Một."], 2: ["Hai."]})
    voice_dir(cache).mkdir()
    for text in ("Một.", "Hai."):
        audio_path(cache, text).write_bytes(b"giong")
    assert app.quote()["missing_chars"] == 0
    assert app.finish(app.start(), "done")["cost_usd"] == 0
    assert app.google.texts == [] and app.quote()["state"] == "ready"


def test_three_sentences_at_a_time(app: App) -> None:
    write_cues(app.settings, numbered(9))
    three = threading.Barrier(3, timeout=5)  # mỗi câu chờ đủ ba câu cùng gửi: ít luồng hơn thì vỡ
    lock, active, most = threading.Lock(), 0, 0

    def on_call(_: str) -> None:
        nonlocal active, most
        with lock:
            active += 1
            most = max(most, active)
        three.wait()
        with lock:
            active -= 1

    app.google.on_call = on_call
    app.finish(app.start(), "done")
    assert len(app.google.texts) == 9 and most == 3


def test_cost_counts_only_what_this_job_sent(settings: Settings, fake_ffmpeg: Callable[[str], None],  # noqa: F811
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """Câu được Voice sub tạo trong lúc job chạy không tính vào chi phí của job."""
    fake_ffmpeg("ok")
    monkeypatch.setattr(voice_jobs, "PARALLEL", 1)
    cache = write_cues(settings, {1: ["Một."], 2: ["Hai hai hai."]})
    jobs, google = make_jobs(settings)
    google.on_call = lambda text: void(audio_path(cache, "Hai hai hai.").write_bytes(b"giong"))
    costs: list[float] = []
    cost = jobs.run(JobSpec("voice_track", VID, confirmed_chars=100), RunCallbacks(lambda *_: None, costs.append))
    assert google.texts == ["Một."] and costs == [cost] == [jobs._voice.cost(len("Một."))]


def test_progress_starts_from_ready_sentences(settings: Settings, fake_ffmpeg: Callable[[str], None]) -> None:  # noqa: F811
    fake_ffmpeg("ok")
    cache = write_cues(settings, {1: ["Một."], 2: ["Hai."], 3: ["Hai."], 4: ["[nhạc]"], 5: ["Bốn."]})
    voice_dir(cache).mkdir()
    audio_path(cache, "Hai.").write_bytes(b"giong")
    jobs, _ = make_jobs(settings)
    manager, job = JobManager(settings), JobStatus(job_id="x", video_id=VID, status="running")
    seen: list[tuple[str, float]] = []

    def on_progress(stage: str, value: float) -> None:
        manager._update_progress(job, stage, value)
        seen.append((stage, job.progress))

    jobs.run(JobSpec("voice_track", VID, confirmed_chars=100), RunCallbacks(on_progress, lambda _: None))
    assert seen == [("voice", 0.45), ("voice", 0.675), ("voice", 0.9),
                    ("track", 0.925), ("track", 0.95), ("track", 0.975), ("track", 1.0)]


# --- Lỗi và thử lại (D194) -----------------------------------------------------------------------------


def test_out_of_credit_then_retry_sends_only_the_rest(app: App) -> None:
    """Scenario "Hết hạn mức giữa chừng"."""
    cache = write_cues(app.settings, numbered(30))
    app.google.credit = 10
    failed = app.finish(app.start(), "error")
    each = len("Câu 100.")
    assert failed["code"] == "no_credit" and failed["message"]
    assert failed["cost_usd"] == round(10 * each * 30 / 1e6, 6)  # phần đã tốn vẫn hiện
    assert len(app.google.texts) <= 10 + 3 and app.waits == []
    assert read_chars(cache) == 10 * each
    assert not track_path(cache).exists() and app.files() == ["en.srt", "vi.srt", "cues.json"]
    assert app.client.get(f"/videos/{VID}/files/vi.ogg").status_code == 404

    app.google.credit = None
    app.google.texts.clear()
    assert app.quote()["missing_chars"] == 20 * each
    app.finish(app.start(), "done")
    assert len(app.google.texts) == len(set(app.google.texts)) == 20
    assert read_chars(cache) == 30 * each


@pytest.mark.parametrize(("reply", "key", "code"), [
    (None, None, "no_key"),
    (google_error(400, "API_KEY_INVALID"), KEY, "invalid_key"),
    (google_error(403, "SERVICE_DISABLED"), KEY, "api_disabled"),
    (NO_CREDIT, KEY, "no_credit"),
])
def test_permanent_errors_stop_at_once(make_app: Callable[..., App], reply: Reply | None, key: str | None,
                                       code: str) -> None:
    app = make_app(key=key)
    write_cues(app.settings, numbered(20))
    if reply is not None:
        app.google.replies = {f"Câu {n}.": [reply] for n in range(100, 120)}
    job = app.finish(app.start(), "error")
    assert job["code"] == code and job["message"] and not job["message"].startswith("Câu ")
    assert app.waits == [] and len(app.google.texts) <= 3


@pytest.mark.parametrize("reply", [google_error(429), TransientError("quá giờ"), google_error(400), ok(b"")])
def test_temporary_error_is_retried(app: App, reply: Reply) -> None:
    write_cues(app.settings, {1: ["Một."]})
    twice = 2 if isinstance(reply, TransientError) else 1  # `synthesize` tự gọi lại ngay một lần (D161)
    app.google.replies = {"Một.": [reply] * 2 * twice + [ok()]}
    assert app.finish(app.start(), "done")["code"] is None
    assert app.waits == [5, 15] and len(app.google.texts) == 2 * twice + 1


@pytest.mark.parametrize(("reply", "code"), [
    (google_error(429), "rate_limit"), (TransientError("quá giờ"), "timeout"), (google_error(400), "bad_response"),
])
def test_repeated_error_names_the_sentence(app: App, reply: Reply, code: str) -> None:
    cache = write_cues(app.settings, {11: ["Một."], 12: ["Hai."]})
    app.google.replies = {"Hai.": [reply]}
    job = app.finish(app.start(), "error")
    assert job["code"] == code and job["message"].startswith("Câu 12: ")
    assert app.waits == [5, 15, 45]
    assert audio_path(cache, "Một.").exists() and not track_path(cache).exists()


def test_failure_wakes_waiting_sentence(app: App) -> None:
    """Một câu lỗi hẳn thì câu đang chờ thử lại dừng ngay, không gửi lại."""
    write_cues(app.settings, {1: ["Chờ."], 2: ["Hỏng."]})
    app.google.replies = {"Chờ.": [google_error(429)], "Hỏng.": [NO_CREDIT]}
    waiting, woken = threading.Event(), []

    def wait(stop: threading.Event, seconds: float) -> bool:
        waiting.set()
        woken.append(stop.wait(seconds))
        return woken[-1]

    app.jobs.wait = wait
    app.google.on_call = lambda text: void(text == "Hỏng." and waiting.wait(5))
    assert app.finish(app.start(), "error")["code"] == "no_credit"
    assert woken == [True] and sorted(app.google.texts) == ["Chờ.", "Hỏng."]


def test_missing_ffmpeg_costs_nothing(app: App, monkeypatch: pytest.MonkeyPatch) -> None:
    write_cues(app.settings, numbered(3))
    monkeypatch.setattr(voice_track, "_FFMPEG", ("khong-co-ffmpeg",))
    job = app.finish(app.start(), "error")
    assert "ffmpeg" in job["message"] and "cài bằng" in job["message"] and job["code"] is None
    assert app.google.texts == []


def test_encoding_failure_leaves_nothing_to_download(app: App, fake_ffmpeg: Callable[[str], None]) -> None:  # noqa: F811
    cache = write_cues(app.settings, numbered(3))
    fake_ffmpeg("late")
    job = app.finish(app.start(), "error")
    assert "loi luc dong file" in job["message"] and job["code"] is None
    assert not track_path(cache).exists() and leftovers(cache) == []
    fake_ffmpeg("ok")
    app.google.texts.clear()
    app.finish(app.start(), "done")
    assert app.google.texts == []


def test_more_text_than_confirmed_when_job_starts(settings: Settings, fake_ffmpeg: Callable[[str], None]) -> None:  # noqa: F811
    """Phụ đề đổi trong lúc job chờ trong hàng đợi: không gửi gì."""
    fake_ffmpeg("ok")
    write_cues(settings, {1: ["Một."]})
    jobs, google = make_jobs(settings)
    with pytest.raises(VoiceTrackError, match="4 ký tự.*3 ký tự"):
        jobs.run(JobSpec("voice_track", VID, confirmed_chars=3), RunCallbacks(lambda *_: None, lambda _: None))
    assert google.texts == []


# --- Cùng lúc với việc khác (D193) ---------------------------------------------------------------------


@pytest.fixture
def busy_app(app: App) -> Iterator[tuple[App, str]]:
    """Video `VID` đang tạo file giọng, dừng ở câu đầu tiên cho tới hết test."""
    write_cues(app.settings, {1: ["Một."], 2: ["Hai."]})
    release, started = threading.Event(), threading.Event()
    app.google.on_call = lambda _: void(started.set(), release.wait(10))
    job_id = app.start()
    assert started.wait(5)
    yield app, job_id
    release.set()
    wait_job(app.manager, job_id, "done")


def test_other_video_translates_meanwhile(busy_app: tuple[App, str]) -> None:
    app, job_id = busy_app
    other = app.client.post("/jobs", json={"video_id": OTHER}).json()["job_id"]
    assert app.runner.started.wait(5)
    app.runner.release.set()
    wait_job(app.manager, other, "done")
    assert app.manager.jobs[job_id].status == "running"
    # job giọng không phải "Đang dịch"
    video = next(v for v in app.client.get("/videos").json()["videos"] if v["video_id"] == VID)
    assert video["status"] == "done"


def test_last_error_until_next_attempt(app: App) -> None:
    """D201: popup mở lại sau khi job lỗi vẫn thấy lý do; tạo lại thì lỗi cũ hết."""
    write_cues(app.settings, {1: ["Một."]})
    assert app.quote()["last_error"] is None
    app.google.credit = 0
    failed = app.finish(app.start(), "error")
    quote = app.quote()
    assert quote["job"] is None and failed["code"] == "no_credit"
    assert quote["last_error"] == {"code": "no_credit", "message": failed["message"]}
    app.google.credit = None
    app.finish(app.start(), "done")
    assert app.quote()["last_error"] is None and app.quote()["state"] == "ready"


def test_same_video_rejects_other_jobs(busy_app: tuple[App, str]) -> None:
    app, job_id = busy_app
    calls = [
        app.client.post("/jobs", json={"video_id": VID}),
        app.client.post("/jobs", json={"video_id": VID, "force": True}),
        app.client.post(f"/subs/{VID}/review/retranslate", json={"ids": [1]}),
        app.client.post(URL, json={"confirmed_chars": 100}, headers=ORIGIN),
    ]
    for resp in calls:
        assert resp.status_code == 409 and set(resp.json()) == {"error", "message"}
        assert resp.json()["error"] == "busy" and "tạo file giọng Việt" in resp.json()["message"]
    assert list(app.manager.jobs) == [job_id] and app.runner.calls == []
    view = app.quote()["job"]
    assert view["job_id"] == job_id and view["kind"] == "voice_track" and view["status"] == "running"


def test_rejected_while_translating(app: App) -> None:
    """Scenario "Video đang dịch lại": báo bận trước khi so số ký tự; `job` không phải việc dịch."""
    write_cues(app.settings, {1: ["Một."]})
    job = app.manager.submit_exclusive(JobSpec("retranslate", VID, ids=(1,)))
    resp = app.client.post(URL, json={"confirmed_chars": 0}, headers=ORIGIN)
    assert resp.status_code == 409 and resp.json()["error"] == "busy" and "dịch lại câu" in resp.json()["message"]
    assert app.quote()["job"] is None
    assert list(app.manager.jobs) == [job.job_id] and app.google.texts == []


@pytest.mark.parametrize("other", ["voice_track", "translate"])
def test_two_requests_at_once_make_one_job(settings: Settings, other: str) -> None:
    """Hai luồng cùng thấy video rảnh thì vẫn chỉ một job. Bỏ khoá: cả hai qua được `both` và test đỏ."""
    manager = JobManager(settings)
    both = threading.Barrier(2)

    class Active(dict[str, str]):
        def get(self, key: str, default: Any = None) -> Any:
            value = super().get(key, default)
            try:
                both.wait(0.3)
            except threading.BrokenBarrierError:
                pass
            return value

    manager._active = Active()
    rejected: list[JobConflict] = []

    def submit(kind: str) -> None:
        try:
            if kind == "translate":
                manager.submit(VID, None)
            else:
                manager.submit_exclusive(JobSpec("voice_track", VID))
        except JobConflict as exc:
            rejected.append(exc)

    threads = [threading.Thread(target=submit, args=(kind,)) for kind in ("voice_track", other)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert len(manager.jobs) == 1 and len(rejected) == 1


# --- Tắt server giữa chừng -----------------------------------------------------------------------------


def test_server_stop_ends_job_waiting_to_retry(settings_factory: SettingsFactory, fake_ffmpeg: Callable[[str], None],  # noqa: F811
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    fake_ffmpeg("ok")
    monkeypatch.setattr(voice_jobs, "RETRY_DELAYS", (30.0,))
    app = App(settings_factory(extension_id=EXT), KEY)
    write_cues(app.settings, numbered(9))
    app.google.replies = {f"Câu {n}.": [google_error(429)] for n in range(100, 109)}
    waiting = threading.Barrier(4)  # ba luồng đọc và test

    def wait(stop: threading.Event, seconds: float) -> bool:
        waiting.wait(5)
        return stop.wait(seconds)

    app.jobs.wait = wait
    with app.client:
        app.start()
        waiting.wait(5)
        began = time.monotonic()
    # ra khỏi `with` là event loop đã đóng, tức đã chờ xong thread của job
    assert time.monotonic() - began < 10
    assert len(app.google.texts) == 3


def test_stop_while_building_leaves_no_file(settings: Settings, fake_ffmpeg: Callable[[str], None]) -> None:  # noqa: F811
    fake_ffmpeg("ok")
    cache = write_cues(settings, numbered(3))
    jobs, _ = make_jobs(settings)
    stop = threading.Event()
    steps: list[float] = []

    def on_progress(stage: str, value: float) -> None:
        if stage == "track":
            steps.append(value)
            stop.set()

    with pytest.raises(JobStopped):
        jobs.run(JobSpec("voice_track", VID, confirmed_chars=100), RunCallbacks(on_progress, lambda _: None, stop))
    assert len(steps) == 1 and not track_path(cache).exists() and leftovers(cache) == []


# --- Đẩy lên Cloudflare (D195) -------------------------------------------------------------------------


@pytest.mark.parametrize("fail", [None, ConnectionError("mất mạng")])
def test_cloud_push_never_fails_the_job(make_app: Callable[..., App], monkeypatch: pytest.MonkeyPatch,
                                        caplog: pytest.LogCaptureFixture, fail: Exception | None) -> None:
    """Scenario "Tạo xong file giọng" và "Mất mạng khi đẩy"."""
    from tests.test_cloud import R2, FakeStore
    from vietsub import cloud

    store = FakeStore(fail=fail)
    monkeypatch.setattr(cloud, "cloud_store", lambda _: store)
    app = make_app(**R2)
    write_cues(app.settings, {1: ["Một."]})
    app.finish(app.start(), "done")
    assert app.client.get(f"/videos/{VID}/files/vi.ogg").status_code == 200 and "vi.ogg" in app.files()
    if fail is None:
        assert store.keys == [f"videos/{VID}/vi.ogg", "index.json"]
    else:
        assert store.puts == [] and VID in caplog.text and "mất mạng" in caplog.text


# --- Dùng chung ----------------------------------------------------------------------------------------


def void(*_: Any) -> None:
    """Cho phép viết lambda gồm nhiều lời gọi."""


def make_jobs(settings: Settings) -> tuple[VoiceTrackJobs, Google]:
    store, google = MemoryKeyStore(), Google()
    store.set("google", SecretStr(KEY), "t")
    return VoiceTrackJobs(settings, VoiceService(settings, store, http=google)), google
