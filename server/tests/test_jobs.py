"""Hàng đợi job theo loại (task 6.1, design D32)."""

from __future__ import annotations

import threading
import time
from typing import Any

import pytest

from tests.test_api import VID, ControlledRunner, make_client  # noqa: F401 — fixture
from vietsub.jobs import STAGE_SPANS, JobConflict, JobManager, JobSpec, RunCallbacks


class ControlledReviewRunner:
    def __init__(self, fail: str | None = None) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.specs: list[JobSpec] = []
        self.fail = fail

    def __call__(self, spec: JobSpec, cb: RunCallbacks) -> float:
        self.specs.append(spec)
        cb.on_progress(spec.kind, 0.5)
        self.started.set()
        assert self.release.wait(5)
        if self.fail:
            raise RuntimeError(self.fail)
        return 0.0042


def wait_job(manager: JobManager, job_id: str, want: str, timeout: float = 5) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = manager.get(job_id)
        if job is not None and job.status == want:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job không tới trạng thái {want}: {manager.get(job_id)}")


@pytest.fixture
def make_manager(make_client: Any):  # noqa: F811
    def make(review: ControlledReviewRunner | None = None, runner: ControlledRunner | None = None):
        client, settings, manager = make_client(runner or ControlledRunner())
        manager.review_runner = review or ControlledReviewRunner()
        return client, manager

    return make


def test_retranslate_rejected_while_translating(make_manager: Any) -> None:
    runner = ControlledRunner()
    client, manager = make_manager(runner=runner)
    job = client.post("/jobs", json={"video_id": VID}).json()
    assert runner.started.wait(5)
    n_jobs = len(manager.jobs)
    with pytest.raises(JobConflict) as exc:
        manager.submit_exclusive(JobSpec(kind="retranslate", video_id=VID, ids=(10,)))
    assert exc.value.job.job_id == job["job_id"]
    assert len(manager.jobs) == n_jobs and manager.review_runner.specs == []
    runner.release.set()
    wait_job(manager, job["job_id"], "done")


def test_retranslate_job_kind_progress_and_cost(make_manager: Any) -> None:
    review = ControlledReviewRunner()
    client, manager = make_manager(review)
    job = manager.submit_exclusive(JobSpec(kind="retranslate", video_id=VID, ids=(5,)))
    assert job.kind == "retranslate" and job.status in ("queued", "running")
    assert review.started.wait(5)
    running = manager.get(job.job_id)
    assert running.status == "running" and running.stage == "retranslate" and running.progress == 0.5
    review.release.set()
    done = wait_job(manager, job.job_id, "done")
    assert done.cost_usd == 0.0042
    body = client.get(f"/jobs/{job.job_id}").json()
    assert body["kind"] == "retranslate" and "result" not in body


def test_translate_submit_during_retranslate_returns_that_job(make_manager: Any) -> None:
    review = ControlledReviewRunner()
    client, manager = make_manager(review)
    job = manager.submit_exclusive(JobSpec(kind="retranslate", video_id=VID, ids=(1, 2)))
    assert review.started.wait(5)
    again = client.post("/jobs", json={"video_id": VID}).json()
    assert again["job_id"] == job.job_id
    assert manager.active_job(VID).kind == "retranslate"  # type: ignore[union-attr]
    review.release.set()
    wait_job(manager, job.job_id, "done")
    assert manager.active_job(VID) is None


def test_review_job_error_message(make_manager: Any) -> None:
    review = ControlledReviewRunner(fail="Không dịch được câu 152–152 (02:32–02:33): rỗng")
    _, manager = make_manager(review)
    job = manager.submit_exclusive(JobSpec(kind="retranslate", video_id=VID, ids=(152,)))
    review.release.set()
    failed = wait_job(manager, job.job_id, "error")
    assert "câu 152" in (failed.message or "")


# --- key của job: Keychain → .env, chụp lúc bắt đầu (task 4.5, D117) ------------------

from fastapi.testclient import TestClient  # noqa: E402
from pydantic import SecretStr  # noqa: E402

from tests.conftest import SERVER_URL, SettingsFactory  # noqa: E402
from vietsub.api import create_app  # noqa: E402
from vietsub.key_store import MemoryKeyStore  # noqa: E402

EXT = "abcdefghijklmnopabcdefghijklmnop"


class KeyRecordingPipeline:
    """Thay `Pipeline`: ghi key OpenAI mà job nhận, chờ `release` rồi xong."""

    keys: list[str] = []
    started = threading.Event()
    release = threading.Event()

    def __init__(self, settings: Any, video_id: str, **_: Any) -> None:
        self.settings = settings

    def run(self) -> Any:
        KeyRecordingPipeline.keys.append(self.settings.require_api_key())
        KeyRecordingPipeline.started.set()
        assert KeyRecordingPipeline.release.wait(5)
        return type("R", (), {"meta": type("M", (), {"cost_usd": 0.0})()})()


@pytest.fixture
def key_jobs(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch):
    import vietsub.pipeline

    KeyRecordingPipeline.keys = []
    KeyRecordingPipeline.started = threading.Event()
    KeyRecordingPipeline.release = threading.Event()
    monkeypatch.setattr(vietsub.pipeline, "Pipeline", KeyRecordingPipeline)
    store = MemoryKeyStore()
    settings = settings_factory(extension_id=EXT, openai_api_key=SecretStr("sk-env-A"))
    client = TestClient(create_app(settings, key_store=store), base_url=SERVER_URL)
    client.__enter__()
    yield client, store
    KeyRecordingPipeline.release.set()
    client.__exit__(None, None, None)


def test_job_uses_keychain_key_over_env(key_jobs: Any) -> None:
    """Scenario "Keychain ưu tiên hơn .env": fake client nhận B."""
    client, store = key_jobs
    store.set("openai", SecretStr("sk-chain-B"), "t")
    job = client.post("/jobs", json={"video_id": VID}).json()
    assert KeyRecordingPipeline.started.wait(5)
    KeyRecordingPipeline.release.set()
    manager = client.app.state.jobs
    wait_job(manager, job["job_id"], "done")
    assert KeyRecordingPipeline.keys == ["sk-chain-B"]


def test_key_change_during_job_does_not_affect_it(key_jobs: Any) -> None:
    client, store = key_jobs
    store.set("openai", SecretStr("sk-chain-B"), "t")
    job = client.post("/jobs", json={"video_id": VID}).json()
    assert KeyRecordingPipeline.started.wait(5)
    store.set("openai", SecretStr("sk-chain-C"), "t2")  # đổi key khi job đang chạy
    KeyRecordingPipeline.release.set()
    wait_job(client.app.state.jobs, job["job_id"], "done")
    assert KeyRecordingPipeline.keys == ["sk-chain-B"]


def test_job_falls_back_to_env(key_jobs: Any) -> None:
    client, _ = key_jobs
    KeyRecordingPipeline.release.set()
    job = client.post("/jobs", json={"video_id": VID}).json()
    wait_job(client.app.state.jobs, job["job_id"], "done")
    assert KeyRecordingPipeline.keys == ["sk-env-A"]


@pytest.mark.parametrize(("path", "payload"), [
    ("/jobs", {"video_id": VID, "keys": {"openai": "sk-test-SECRET123"}}),
    (f"/subs/{VID}/review/retranslate", {"ids": [1], "keys": {"openai": "sk-test-SECRET123"}}),
])
def test_request_with_keys_field_rejected(key_jobs: Any, path: str, payload: dict[str, Any]) -> None:
    """Scenario "Yêu cầu có trường key": 422, phản hồi không lặp lại giá trị."""
    client, _ = key_jobs
    if path.startswith("/subs"):
        from vietsub.cache import VideoCache

        cache = VideoCache(client.app.state.jobs.settings.cache_dir, VID)
        cache.write_step("sentences", [])
        cache.step_path("cues").write_text("{}", encoding="utf-8")
    resp = client.post(path, json=payload)
    assert resp.status_code == 422 and "SECRET123" not in resp.text
    assert client.app.state.jobs.jobs == {}


def test_job_error_message_redacts_key(key_jobs: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, store = key_jobs
    store.set("openai", SecretStr("sk-test-SECRET123"), "t")

    def boom(self: Any) -> Any:
        raise RuntimeError("Error code: 401 - Incorrect API key provided: sk-test-SECRET123")

    monkeypatch.setattr(KeyRecordingPipeline, "run", boom)
    job = client.post("/jobs", json={"video_id": VID}).json()
    done = wait_job(client.app.state.jobs, job["job_id"], "error")
    assert "SECRET123" not in (done.message or "")
    assert "SECRET123" not in client.get(f"/jobs/{job['job_id']}").text


def test_stage_spans_cover_pipeline_in_order() -> None:
    """D128: bước `summary` có khoảng riêng giữa `sentences` và `translation`, tiến độ liền mạch 0 → 1."""
    order = ["source", "sentences", "summary", "translation", "cues"]
    spans = [STAGE_SPANS[s] for s in order]
    assert spans[0][0] == 0.0 and spans[-1][1] == 1.0
    for (_, hi), (lo, _) in zip(spans, spans[1:]):
        assert hi == lo
    assert all(lo < hi for lo, hi in spans)


@pytest.mark.parametrize(("status", "body", "expected"), [
    (401, {"message": "Your API key has expired."}, "OpenAI từ chối key"),
    (429, {"message": "quota", "code": "insufficient_quota", "type": "insufficient_quota"}, "hết credit"),
    (429, {"message": "Rate limit reached", "code": "rate_limit_exceeded"}, "giới hạn tốc độ"),
    (0, {}, "Không kết nối được OpenAI"),
])
def test_job_message_explains_openai_error(make_manager: Any, status: int, body: dict, expected: str) -> None:
    """fix-job-failure-handling D167: job dịch lại câu ném thẳng lỗi của SDK."""
    import openai

    from tests.test_lookup import KEY, _openai_status, httpx

    _client, manager = make_manager()
    if status:
        cls = openai.AuthenticationError if status == 401 else openai.RateLimitError
        exc: Exception = _openai_status(cls, status, {**body, "message": f"{body['message']} {KEY}"})
    else:
        exc = openai.APIConnectionError(message=f"Connection error {KEY}",
                                        request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
    text = manager._clean_error(exc)
    assert expected in text and KEY not in text


# --- dịch vụ chép lời đã chọn (add-transcriber-picker 1.2, D211) -------------------------

from pathlib import Path  # noqa: E402

from vietsub.cache import VideoCache  # noqa: E402
from vietsub.config import Settings  # noqa: E402
from vietsub.jobs import default_review_runner, job_settings  # noqa: E402
from vietsub.user_settings import save_transcriber, settings_path  # noqa: E402

DEFAULT_ORDER = ["deepgram", "revai", "assemblyai", "whisper"]
REVAI_FIRST = ["revai", "deepgram", "assemblyai", "whisper"]
ORIGIN = {"Origin": f"chrome-extension://{EXT}"}


@pytest.mark.parametrize("store", [None, MemoryKeyStore()], ids=["không có kho key", "có kho key"])
def test_job_settings_apply_choice(settings: Settings, store: MemoryKeyStore | None) -> None:
    assert job_settings(settings, store).transcribe_providers == DEFAULT_ORDER
    save_transcriber(settings, "revai")
    assert job_settings(settings, store).transcribe_providers == REVAI_FIRST
    assert settings.transcribe_providers == DEFAULT_ORDER
    save_transcriber(settings, None)
    assert job_settings(settings, store).transcribe_providers == DEFAULT_ORDER


def test_retranslate_job_survives_broken_settings_file(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    from vietsub import review_actions

    settings_path(settings).write_text("{hỏng", encoding="utf-8")
    seen: list[list[str]] = []
    monkeypatch.setattr(review_actions, "retranslate",
                        lambda s, *_: (seen.append(s.transcribe_providers), 0.0)[1])
    cb = RunCallbacks(on_progress=lambda *_: None, on_cost=lambda _: None)
    default_review_runner(settings)(JobSpec(kind="retranslate", video_id=VID, ids=(1,)), cb)
    assert seen == [DEFAULT_ORDER]


@pytest.mark.parametrize("with_store", [False, True], ids=["không có kho key", "có kho key"])
def test_choice_applies_to_next_job_not_running_one(settings_factory: SettingsFactory, with_store: bool,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "Job kế tiếp dùng lựa chọn mới" và "Đổi lựa chọn khi job đang chạy"."""
    import vietsub.pipeline

    started, release = threading.Event(), threading.Event()
    seen: list[tuple[str, str, list[str]]] = []

    class OrderPipeline:
        def __init__(self, settings: Any, video_id: str, **_: Any) -> None:
            self.settings, self.video_id = settings, video_id
            self.meta = type("M", (), {"cost_usd": 0.0})()

        def run(self) -> Any:
            seen.append((self.video_id, "bắt đầu", list(self.settings.transcribe_providers)))
            started.set()
            assert release.wait(5)
            seen.append((self.video_id, "kết thúc", list(self.settings.transcribe_providers)))
            return self

    monkeypatch.setattr(vietsub.pipeline, "Pipeline", OrderPipeline)
    s = settings_factory(extension_id=EXT)
    store = MemoryKeyStore()
    manager = JobManager(s, key_store=store if with_store else None)
    with TestClient(create_app(s, manager, key_store=store), base_url=SERVER_URL) as client:
        first = client.post("/jobs", json={"video_id": VID}).json()["job_id"]
        assert started.wait(5)
        assert client.put("/transcriber", json={"provider": "revai"}, headers=ORIGIN).status_code == 200
        second = client.post("/jobs", json={"video_id": "bbbbbbbbbbb"}).json()["job_id"]
        release.set()
        wait_job(manager, first, "done")
        wait_job(manager, second, "done")
    assert seen == [(VID, "bắt đầu", DEFAULT_ORDER), (VID, "kết thúc", DEFAULT_ORDER),
                    ("bbbbbbbbbbb", "bắt đầu", REVAI_FIRST), ("bbbbbbbbbbb", "kết thúc", REVAI_FIRST)]


@pytest.fixture
def transcribe_job(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch):
    """Chạy job thật (`default_runner` + `Pipeline`) cho video không có phụ đề tác giả; chỉ dịch vụ chép lời, YouTube,
    ffmpeg và mô hình là giả. Trả `(meta, {tên dịch vụ: số lần được gọi})`."""
    import vietsub.pipeline
    from tests.fakes import FakeLLM
    from tests.test_asr_select import FakeProvider
    from tests.test_pipeline import AutoOnlySource, Responder
    from tests.test_transcribe import FakeTools
    from vietsub import asr_select

    real_pipeline = vietsub.pipeline.Pipeline

    def run(choice: str | None, *, errors: dict[str, BaseException] | None = None, raw: str | None = None,
            **overrides: Any) -> tuple[Any, dict[str, int]]:
        keys = {"deepgram_api_key": "dg-test-key", "revai_access_token": "rev-test-key",
                "assemblyai_api_key": "aai-test-key"}
        s = settings_factory(**{"extension_id": EXT, **keys, **overrides})
        fakes = {name: FakeProvider(name, (errors or {}).get(name)) for name in DEFAULT_ORDER}
        monkeypatch.setattr(asr_select, "build_providers", lambda cfg, **_: {
            name: fakes[name] if cfg.provider_key(name) else None for name in cfg.transcribe_providers})
        monkeypatch.setattr(vietsub.pipeline, "Pipeline", lambda cfg, video_id, **kw: real_pipeline(
            cfg, video_id, llm=FakeLLM(Responder()), source=AutoOnlySource(5), audio_tools=FakeTools([30.0]), **kw))
        if raw is not None:
            settings_path(s).write_text(raw, encoding="utf-8")
        with TestClient(create_app(s, key_store=MemoryKeyStore()), base_url=SERVER_URL) as client:
            if choice is not None:
                assert client.put("/transcriber", json={"provider": choice}, headers=ORIGIN).status_code == 200
            job = client.post("/jobs", json={"video_id": VID}).json()
            wait_job(client.app.state.jobs, job["job_id"], "done")  # type: ignore[attr-defined]
        return VideoCache(s.cache_dir, VID).load_meta(), {n: len(p.calls) for n, p in fakes.items()}

    return run


def test_pipeline_uses_chosen_provider(transcribe_job: Any) -> None:
    """Scenario "Job kế tiếp dùng lựa chọn mới": Rev.ai được gọi, Deepgram thì không."""
    meta, calls = transcribe_job("revai")
    assert meta.transcriber == "revai/m" and meta.transcriber_skipped == []
    assert calls == {"deepgram": 0, "revai": 1, "assemblyai": 0, "whisper": 0}


def test_pipeline_falls_back_when_chosen_has_no_credit(transcribe_job: Any) -> None:
    """Scenario "Dịch vụ ưu tiên hết credit"."""
    from vietsub.asr_base import ProviderUnavailable

    meta, calls = transcribe_job("assemblyai", errors={"assemblyai": ProviderUnavailable("assemblyai", "no_credit")})
    assert meta.transcriber == "deepgram/m"
    assert [s.model_dump() for s in meta.transcriber_skipped] == [{"provider": "assemblyai", "reason": "no_credit"}]
    assert calls == {"deepgram": 1, "revai": 0, "assemblyai": 1, "whisper": 0}


def test_pipeline_skips_chosen_provider_without_key(transcribe_job: Any) -> None:
    """Scenario "Dịch vụ ưu tiên không còn key"."""
    meta, calls = transcribe_job("revai", revai_access_token=None)
    assert meta.transcriber == "deepgram/m" and calls["revai"] == 0


def test_pipeline_ignores_choice_removed_from_env(transcribe_job: Any) -> None:
    """Scenario "Dịch vụ bị gỡ khỏi cấu hình"."""
    meta, calls = transcribe_job(None, raw='{"transcriber": "revai"}', transcribe_providers=["deepgram", "whisper"])
    assert meta.transcriber == "deepgram/m" and calls["revai"] == 0


def test_pipeline_runs_with_broken_settings_file(transcribe_job: Any, caplog: pytest.LogCaptureFixture,
                                                 tmp_path: Path) -> None:
    """Scenario "File cài đặt hỏng"."""
    meta, _ = transcribe_job(None, raw="{hỏng")
    assert meta.transcriber == "deepgram/m" and str(tmp_path / "settings.json") in caplog.text


@pytest.mark.parametrize("with_store", [False, True], ids=["không có kho key", "có kho key"])
def test_failed_job_reads_settings_file_once(settings_factory: SettingsFactory, monkeypatch: pytest.MonkeyPatch,
                                             caplog: pytest.LogCaptureFixture, with_store: bool) -> None:
    """Làm sạch lỗi của job không đọc `settings.json`: cảnh báo không lặp, key trong lỗi vẫn bị che."""
    import vietsub.pipeline

    def boom(*_: Any, **__: Any) -> Any:
        raise RuntimeError("lỗi có rv-SECRET-123")

    monkeypatch.setattr(vietsub.pipeline, "Pipeline", boom)
    s = settings_factory(revai_access_token="rv-SECRET-123")
    settings_path(s).write_text("{hỏng", encoding="utf-8")
    manager = JobManager(s, key_store=MemoryKeyStore() if with_store else None)
    with TestClient(create_app(s, manager, key_store=MemoryKeyStore()), base_url=SERVER_URL) as client:
        job = client.post("/jobs", json={"video_id": VID}).json()
        failed = wait_job(manager, job["job_id"], "error")
    assert failed.message == "lỗi có ****"
    assert caplog.text.count(str(settings_path(s))) == 1
