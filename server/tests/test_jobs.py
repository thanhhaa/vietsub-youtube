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
        manager.submit_review(JobSpec(kind="retranslate", video_id=VID, ids=(10,)))
    assert exc.value.job.job_id == job["job_id"]
    assert len(manager.jobs) == n_jobs and manager.review_runner.specs == []
    runner.release.set()
    wait_job(manager, job["job_id"], "done")


def test_retranslate_job_kind_progress_and_cost(make_manager: Any) -> None:
    review = ControlledReviewRunner()
    client, manager = make_manager(review)
    job = manager.submit_review(JobSpec(kind="retranslate", video_id=VID, ids=(5,)))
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
    job = manager.submit_review(JobSpec(kind="retranslate", video_id=VID, ids=(1, 2)))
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
    job = manager.submit_review(JobSpec(kind="retranslate", video_id=VID, ids=(152,)))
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
