"""Hàng đợi job theo loại (task 6.1, design D32)."""

from __future__ import annotations

import threading
import time
from typing import Any

import pytest

from tests.test_api import VID, ControlledRunner, make_client  # noqa: F401 — fixture
from vietsub.jobs import JobConflict, JobManager, JobSpec, RunCallbacks


class ControlledReviewRunner:
    def __init__(self, result: dict[str, Any] | None = None, fail: str | None = None) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.specs: list[JobSpec] = []
        self.result = result
        self.fail = fail

    def __call__(self, spec: JobSpec, cb: RunCallbacks) -> tuple[float, dict[str, Any] | None]:
        self.specs.append(spec)
        cb.on_progress(spec.kind, 0.5)
        self.started.set()
        assert self.release.wait(5)
        if self.fail:
            raise RuntimeError(self.fail)
        return 0.0042, self.result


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


def test_suggest_job_has_kind_and_result(make_manager: Any) -> None:
    review = ControlledReviewRunner(result={"items": [{"en": "linear layer", "vi": "lớp tuyến tính"}]})
    client, manager = make_manager(review)
    job = manager.submit_review(JobSpec(kind="suggest", video_id=VID, phrases=("linear layer",)))
    assert job.kind == "suggest" and job.status in ("queued", "running")  # worker có thể nhận ngay
    assert review.started.wait(5)
    running = manager.get(job.job_id)
    assert running.status == "running" and running.stage == "suggest" and running.progress == 0.5
    review.release.set()
    done = wait_job(manager, job.job_id, "done")
    assert done.result == {"items": [{"en": "linear layer", "vi": "lớp tuyến tính"}]}
    assert done.cost_usd == 0.0042
    body = client.get(f"/jobs/{job.job_id}").json()
    assert body["kind"] == "suggest" and body["result"]["items"][0]["vi"] == "lớp tuyến tính"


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
    assert "câu 152" in (failed.message or "") and failed.result is None
