from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FAKE_KEY
from tests.fakes import FakeLLM
from tests.test_pipeline import CountingSource, Responder
from vietsub.api import create_app
from vietsub.config import Settings
from vietsub.jobs import JobManager, RunCallbacks
from vietsub.pipeline import run_pipeline

VID = "abcdefghijk"
EXT = "abcdefghijklmnopabcdefghijklmnop"


class ControlledRunner:
    """Runner giả: báo tiến độ dịch rồi chờ `release` mới xong (hoặc lỗi)."""

    def __init__(self, fail: str | None = None) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.calls: list[tuple[str, str | None]] = []
        self.fail = fail

    def __call__(self, video_id: str, force: str | None, cb: RunCallbacks) -> float:
        self.calls.append((video_id, force))
        cb.on_progress("source", 1.0)
        cb.on_progress("translation", 0.25)
        cb.on_cost(0.05)
        self.started.set()
        assert self.release.wait(5)
        cb.on_progress("translation", 0.75)
        if self.fail:
            raise RuntimeError(self.fail)
        return 0.12


@pytest.fixture
def make_client(settings_factory: Any):
    clients: list[TestClient] = []

    def make(runner: Any = None, **overrides: Any) -> tuple[TestClient, Settings, JobManager]:
        s = settings_factory(extension_id=EXT, **overrides)
        manager = JobManager(s, runner=runner or ControlledRunner())
        c = TestClient(create_app(s, manager))
        c.__enter__()
        clients.append(c)
        return c, s, manager

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def wait_status(client: TestClient, job_id: str, want: str, timeout: float = 5) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/jobs/{job_id}").json()
        if body["status"] == want:
            return body
        time.sleep(0.02)
    raise AssertionError(f"job không tới trạng thái {want}: {body}")


def test_health(make_client: Any) -> None:
    client, s, _ = make_client()
    assert client.get("/health").json() == {"ok": True, "version": "0.1.0", "export_dir": str(s.export_dir)}


def test_health_export_dir_absolute_or_null(make_client: Any, tmp_path: Any) -> None:
    """add-export-dir 4.1 (D55): đường dẫn tuyệt đối, hoặc null khi tắt."""
    client, _, _ = make_client()
    body = client.get("/health").json()
    assert body["export_dir"] == str(tmp_path / "export")
    assert body["export_dir"].startswith("/")
    off, _, _ = make_client(export_dir=None)
    assert off.get("/health").json()["export_dir"] is None


def test_new_video_job_progresses_to_done(make_client: Any) -> None:
    runner = ControlledRunner()
    client, _, _ = make_client(runner)
    r = client.post("/jobs", json={"video_id": VID})
    assert r.status_code == 200 and r.json()["status"] in ("queued", "running")
    job_id = r.json()["job_id"]
    assert runner.started.wait(5)
    mid = wait_status(client, job_id, "running")
    assert mid["stage"] == "translation" and 0 < mid["progress"] < 1 and mid["cost_usd"] == 0.05
    runner.release.set()
    done = wait_status(client, job_id, "done")
    assert done["progress"] == 1.0 and done["cost_usd"] == 0.12 and done["message"] is None
    assert set(done) == {"kind", "status", "stage", "progress", "message", "cost_usd", "result"}
    assert done["kind"] == "translate" and done["result"] is None


def test_duplicate_submit_returns_same_job(make_client: Any) -> None:
    runner = ControlledRunner()
    client, _, _ = make_client(runner)
    a = client.post("/jobs", json={"video_id": VID}).json()["job_id"]
    assert runner.started.wait(5)
    b = client.post("/jobs", json={"video_id": VID}).json()["job_id"]
    assert a == b and len(runner.calls) == 1
    runner.release.set()
    wait_status(client, a, "done")


def test_progress_monotonic(make_client: Any) -> None:
    from vietsub.jobs import JobManager as JM
    from vietsub.models import JobStatus

    m = JM.__new__(JM)
    job = JobStatus(job_id="x", video_id=VID, status="running")
    seen = []
    for stage, p in [("source", 0.5), ("glossary", 1), ("translation", 0.1), ("translation", 0.0),
                     ("translation", 0.9), ("cues", 1)]:
        JM._update_progress(m, job, stage, p)
        seen.append(job.progress)
    assert seen == sorted(seen) and seen[-1] == 1.0


def test_job_error_reports_stage_and_cause(make_client: Any) -> None:
    runner = ControlledRunner(fail="Bước translation thất bại: hết quota")
    client, _, _ = make_client(runner)
    job_id = client.post("/jobs", json={"video_id": VID}).json()["job_id"]
    runner.release.set()
    body = wait_status(client, job_id, "error")
    assert body["message"] == "Bước translation thất bại: hết quota"
    # gửi lại sau lỗi tạo job mới
    runner2_job = client.post("/jobs", json={"video_id": VID}).json()["job_id"]
    assert runner2_job != job_id


def test_cached_video_done_immediately_and_subs(make_client: Any) -> None:
    runner = ControlledRunner()
    client, s, _ = make_client(runner)
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    r = client.post("/jobs", json={"video_id": VID}).json()
    assert r["status"] == "done" and runner.calls == []
    subs = client.get(f"/subs/{VID}")
    assert subs.status_code == 200 and subs.json()["video_id"] == VID and subs.json()["cues"]
    assert subs.json()["stale_from"] is None  # scenario "Kết quả khớp code hiện tại"


def test_subs_stale_from_sentences(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Scenario "Kết quả tạo bằng thuật toán ghép câu cũ": vẫn trả cue cũ, cờ là `sentences`."""
    from vietsub import cache as cache_mod
    from vietsub.cache import VideoCache

    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    on_disk = VideoCache(s.cache_dir, VID).read_step("cues")
    monkeypatch.setitem(cache_mod.STEP_VERSIONS, "sentences", cache_mod.STEP_VERSIONS["sentences"] + 1)
    body = client.get(f"/subs/{VID}").json()
    assert body["stale_from"] == "sentences"
    assert body["cues"] == on_disk["cues"]
    assert "stale_from" not in VideoCache(s.cache_dir, VID).read_step("cues")


def test_subs_stale_from_glossary_after_partial_run(make_client: Any) -> None:
    """Scenario "Cache dở dang sau lần chạy lỗi"."""
    from vietsub.cache import StepKeys, VideoCache

    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache = VideoCache(s.cache_dir, VID)
    old_cues = cache.read_step("cues")["cues"]
    sentences = cache.read_step("sentences")
    sentences[0]["text"] += " (mới)"
    cache.write_step("sentences", sentences)
    meta = cache.load_meta()
    meta.step_keys["sentences"] = StepKeys(s, cache)["sentences"]
    cache.save_meta(meta)
    body = client.get(f"/subs/{VID}").json()
    assert body["stale_from"] == "glossary" and body["cues"] == old_cues


def test_stale_cache_without_force_queues_job(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """D75/D76: "Làm mới" gửi POST /jobs không kèm force; cache cũ → chạy job (force=None)."""
    from vietsub import cache as cache_mod

    runner = ControlledRunner()
    client, s, _ = make_client(runner)
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    monkeypatch.setitem(cache_mod.STEP_VERSIONS, "sentences", cache_mod.STEP_VERSIONS["sentences"] + 1)
    job = client.post("/jobs", json={"video_id": VID}).json()
    assert job["status"] in ("queued", "running")
    assert runner.started.wait(5) and runner.calls[-1] == (VID, None)
    runner.release.set()
    wait_status(client, job["job_id"], "done")


def test_force_on_cached_video_queues_job(make_client: Any) -> None:
    runner = ControlledRunner()
    client, s, _ = make_client(runner)
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    for force, expected in [(True, "glossary"), ("translation", "translation")]:
        runner.release.clear(); runner.started.clear()
        job = client.post("/jobs", json={"video_id": VID, "force": force}).json()
        assert job["status"] in ("queued", "running")
        assert runner.started.wait(5) and runner.calls[-1] == (VID, expected)
        runner.release.set()
        wait_status(client, job["job_id"], "done")


@pytest.mark.parametrize("body", [
    {"video_id": "not valid!"},
    {"video_id": "short"},
    {"video_id": VID, "force": "abc"},
    {"video_id": VID, "force": 3},
    {},
])
def test_invalid_requests_422_and_no_job(make_client: Any, body: dict) -> None:
    runner = ControlledRunner()
    client, _, manager = make_client(runner)
    r = client.post("/jobs", json=body)
    assert r.status_code == 422
    assert manager.jobs == {} and runner.calls == []


def test_not_found(make_client: Any) -> None:
    client, _, _ = make_client()
    assert client.get("/jobs/khongco").status_code == 404
    assert client.get(f"/subs/{VID}").status_code == 404
    assert client.post(f"/subs/{VID}/reglossary").status_code == 404
    assert client.get("/subs/bad id").status_code == 422


def test_reglossary_endpoint(make_client: Any) -> None:
    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    s.overrides_path.write_text("loss: hàm đo mức sai lệch\n", encoding="utf-8")
    body = client.post(f"/subs/{VID}/reglossary").json()
    assert {g["en"]: g["source"] for g in body["glossary"]}["loss"] == "override"
    assert client.get(f"/subs/{VID}").json()["glossary"] == body["glossary"]


def test_cors_only_extension_origin(make_client: Any) -> None:
    client, _, _ = make_client()
    ok = client.get("/health", headers={"Origin": f"chrome-extension://{EXT}"})
    assert ok.headers.get("access-control-allow-origin") == f"chrome-extension://{EXT}"
    bad = client.get("/health", headers={"Origin": "https://www.youtube.com"})
    assert "access-control-allow-origin" not in bad.headers
    pre = client.options("/jobs", headers={"Origin": "https://evil.example",
                                           "Access-Control-Request-Method": "POST"})
    assert pre.headers.get("access-control-allow-origin") != "*"


# --- 9.3 không phản hồi nào chứa API key --------------------------------------------


def test_no_response_contains_api_key(make_client: Any) -> None:
    runner = ControlledRunner(fail="Bước source thất bại: lỗi mạng")
    client, s, _ = make_client(runner)
    key = s.require_api_key()
    assert key == FAKE_KEY
    run_pipeline(s, "zyxwvutsrqp", llm=FakeLLM(Responder()), source=CountingSource(5))
    responses = [
        client.get("/health"),
        client.get("/docs"),
        client.get("/openapi.json"),
        client.post("/jobs", json={"video_id": "zyxwvutsrqp"}),
        client.post("/jobs", json={"video_id": "bad"}),
        client.post("/jobs", json={"video_id": VID, "force": "x"}),
        client.get("/jobs/khongco"),
        client.get("/subs/zyxwvutsrqp"),
        client.post("/subs/zyxwvutsrqp/reglossary"),
        client.get(f"/subs/{VID}"),
    ]
    job = client.post("/jobs", json={"video_id": VID}).json()
    runner.release.set()
    wait_status(client, job["job_id"], "error")
    responses.append(client.get(f"/jobs/{job['job_id']}"))
    for r in responses:
        text = r.text + json.dumps(dict(r.headers))
        assert key not in text, r.url
        assert not re.search(r"sk-[A-Za-z0-9_-]{16,}", text), r.url
