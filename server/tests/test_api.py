from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FAKE_KEY, SERVER_URL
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
        c = TestClient(create_app(s, manager), base_url=SERVER_URL)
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
    assert Path(body["export_dir"]).is_absolute()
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
    assert set(done) == {"kind", "status", "stage", "progress", "message", "code", "cost_usd"}
    assert done["kind"] == "translate" and done["code"] is None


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
    for stage, p in [("source", 0.5), ("sentences", 1), ("translation", 0.1), ("translation", 0.0),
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
    assert "glossary" not in subs.json() and all("terms" not in c for c in subs.json()["cues"])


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


def test_subs_stale_from_translation_after_partial_run(make_client: Any) -> None:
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
    assert body["stale_from"] == "translation" and body["cues"] == old_cues


def test_subs_of_cache_before_glossary_removal(make_client: Any) -> None:
    """Scenario "Cache tạo trước khi bỏ glossary": cue cũ (thời gian, EN, VI), `stale_from` = translation."""
    import json

    from vietsub.cache import VideoCache

    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache = VideoCache(s.cache_dir, VID)
    cache.step_path("summary").unlink()
    cache.path("glossary_llm.json").write_text('{"summary": "s", "terms": []}', encoding="utf-8")
    raw = cache.read_step("cues")
    raw["glossary"] = [{"en": "loss", "vi": "hàm mất mát", "aliases": [], "source": "llm"}]
    for c in raw["cues"]:
        c["terms"] = ["loss"]
    cache.step_path("cues").write_text(json.dumps(raw), encoding="utf-8")
    body = client.get(f"/subs/{VID}").json()
    assert body["stale_from"] == "translation" and body["cues"][0]["vi"]


def _strip_sids(s: Settings) -> tuple[Any, list[int], bytes]:
    """Giả lập cache dịch trước add-sentence-shortcuts: cues.json không có `sid`."""
    from vietsub.cache import VideoCache

    cache = VideoCache(s.cache_dir, VID)
    raw = cache.read_step("cues")
    sids = [c.pop("sid") for c in raw["cues"]]
    cache.step_path("cues").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    return cache, sids, cache.step_path("cues").read_bytes()


def test_subs_adds_sid_for_old_cache(make_client: Any) -> None:
    """add-sentence-shortcuts 1.2 (D132): cache cũ → `sid` đúng nhóm câu, chỉ trong phản hồi."""
    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache, sids, before = _strip_sids(s)
    assert sids == sorted(sids) and len(set(sids)) > 1
    body = client.get(f"/subs/{VID}").json()
    assert [c["sid"] for c in body["cues"]] == sids
    assert body["stale_from"] is None
    assert cache.step_path("cues").read_bytes() == before


def test_subs_without_sentences_json_returns_cues_without_sid(make_client: Any) -> None:
    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache, _, _ = _strip_sids(s)
    cache.step_path("sentences").unlink()
    r = client.get(f"/subs/{VID}")
    assert r.status_code == 200 and r.json()["cues"]
    assert all("sid" not in c for c in r.json()["cues"])
    cache.step_path("sentences").write_text("{hỏng", encoding="utf-8")
    r = client.get(f"/subs/{VID}")
    assert r.status_code == 200 and all("sid" not in c for c in r.json()["cues"])


def test_subs_new_cache_keeps_sid_from_disk(make_client: Any) -> None:
    from vietsub.cache import VideoCache

    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    on_disk = VideoCache(s.cache_dir, VID).read_step("cues")["cues"]
    assert all("sid" in c for c in on_disk)
    assert client.get(f"/subs/{VID}").json()["cues"] == on_disk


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
    for force, expected in [(True, "translation"), ("translation", "translation")]:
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
    {"video_id": VID, "force": "glossary"},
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
    assert client.get("/subs/bad id").status_code == 422


def test_removed_glossary_endpoints_404(make_client: Any) -> None:
    """D116: ba endpoint glossary bị xoá → 404 kể cả với video đã dịch."""
    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    assert client.post(f"/subs/{VID}/reglossary").status_code == 404
    assert client.post(f"/subs/{VID}/review/suggest", json={"phrases": ["loss"]}).status_code == 404
    assert client.post(f"/subs/{VID}/review/glossary",
                       json={"terms": [], "exclude": ["loss"]}).status_code == 404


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


# --- add-video-dashboard 3.1: GET /videos -------------------------------------------


def test_videos_empty_cache(make_client: Any) -> None:
    client, _, _ = make_client()
    r = client.get("/videos")
    assert r.status_code == 200
    assert r.json() == {"videos": [], "totals": {"count": 0, "duration": 0, "cost_usd": 0}}


def test_videos_done_video_fields(make_client: Any) -> None:
    from datetime import datetime

    client, s, manager = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    body = client.get("/videos").json()
    assert body["totals"]["count"] == 1
    (v,) = body["videos"]
    assert set(v) == {"video_id", "url", "title", "duration", "updated_at", "status", "source",
                      "cost_usd", "voice_cost_usd", "review_open", "stale_from", "files"}
    assert sorted(v["files"]) == ["cues.json", "en.srt", "vi.srt"]
    assert v["video_id"] == VID and v["url"] == f"https://www.youtube.com/watch?v={VID}"
    assert v["status"] == "done" and v["stale_from"] is None
    assert isinstance(v["review_open"], int) and v["cost_usd"] == body["totals"]["cost_usd"]
    assert re.search(r"[+-]\d\d:\d\d$|Z$", v["updated_at"])  # ISO 8601 kèm độ lệch múi giờ
    assert datetime.fromisoformat(v["updated_at"]).tzinfo is not None
    assert manager.jobs == {}  # chỉ đọc: không tạo job


def test_videos_running_while_job_active(make_client: Any) -> None:
    runner = ControlledRunner()
    client, s, _ = make_client(runner)
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    job = client.post("/jobs", json={"video_id": VID, "force": True}).json()
    assert runner.started.wait(5)
    assert client.get("/videos").json()["videos"][0]["status"] == "running"
    runner.release.set()
    wait_status(client, job["job_id"], "done")
    assert client.get("/videos").json()["videos"][0]["status"] == "done"


def test_videos_stale_from_matches_subs(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from vietsub import cache as cache_mod

    client, s, _ = make_client()
    run_pipeline(s, VID, llm=FakeLLM(Responder()), source=CountingSource(5))
    monkeypatch.setitem(cache_mod.STEP_VERSIONS, "sentences", cache_mod.STEP_VERSIONS["sentences"] + 1)
    subs = client.get(f"/subs/{VID}").json()["stale_from"]
    assert subs == "sentences"
    assert client.get("/videos").json()["videos"][0]["stale_from"] == subs


# --- add-video-dashboard 4.2: GET /dashboard ----------------------------------------


def test_dashboard_html_with_csp(make_client: Any) -> None:
    client, s, manager = make_client()
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    csp = r.headers["content-security-policy"]
    # Chỉ ảnh được đến từ một host ngoài (D169); các chỉ thị khác vẫn chỉ cho chính server.
    assert dict(d.strip().split(" ", 1) for d in csp.split(";")) == {
        "default-src": "'self'",
        "script-src": "'self' 'unsafe-inline'",
        "style-src": "'self' 'unsafe-inline'",
        "img-src": "'self' https://i.ytimg.com",
    }
    assert r.headers["cache-control"] == "no-cache"  # không hiện bản cũ sau khi cập nhật server
    assert "fetch(\"/videos\"" in r.text
    assert manager.jobs == {} and not s.cache_dir.exists()  # chỉ đọc


def test_dashboard_loads_only_thumbnails_externally(make_client: Any) -> None:
    client, _, _ = make_client()
    text = client.get("/dashboard").text
    urls = re.findall(r"https?://[^\s\"'<>)]*", text)
    allowed = ("https://www.youtube.com/watch?v=", "https://i.ytimg.com/vi/")
    assert all(u.startswith(allowed) for u in urls), urls
    assert "innerHTML" not in text and "outerHTML" not in text and "insertAdjacentHTML" not in text
    assert "document.write" not in text


def test_dashboard_packaged_with_vietsub() -> None:
    from importlib.resources import files

    page = files("vietsub") / "static" / "dashboard.html"
    assert page.is_file() and "<!doctype html>" in page.read_text(encoding="utf-8")


# --- add-video-dashboard 4.5: GET /videos/{id}/files/{name} (D84) --------------------


def _translated_with_title(s: Settings, video_id: str, title: str | None) -> Any:
    from vietsub.cache import VideoCache

    run_pipeline(s, video_id, llm=FakeLLM(Responder()), source=CountingSource(5))
    cache = VideoCache(s.cache_dir, video_id)
    meta = cache.load_meta()
    meta.title = title
    cache.save_meta(meta)
    return cache


def _filename_star(header: str) -> str:
    from urllib.parse import unquote

    assert header.startswith("attachment;")
    return unquote(header.split("filename*=UTF-8''", 1)[1])


def test_download_files(make_client: Any) -> None:
    client, s, manager = make_client()
    cache = _translated_with_title(s, VID, "Lec 1: Dot product | MIT")
    for name in ("en.srt", "vi.srt", "cues.json"):
        r = client.get(f"/videos/{VID}/files/{name}")
        assert r.status_code == 200, name
        assert r.content == cache.path(name).read_bytes()
        cd = r.headers["content-disposition"]
        assert _filename_star(cd) == f"Lec 1： Dot product ｜ MIT [{VID}].{name}"
        assert 'filename="Lec 1_ Dot product _ MIT [' in cd  # dự phòng ASCII
    assert client.get(f"/videos/{VID}/files/cues.json").headers["content-type"].startswith("application/json")
    assert manager.jobs == {}


def test_download_without_title_or_with_broken_meta(make_client: Any) -> None:
    client, s, _ = make_client()
    cache = _translated_with_title(s, VID, None)
    r = client.get(f"/videos/{VID}/files/cues.json")
    assert _filename_star(r.headers["content-disposition"]) == f"{VID}.cues.json"
    cache.meta_path.write_text("{hỏng", encoding="utf-8")
    r = client.get(f"/videos/{VID}/files/vi.srt")
    assert r.status_code == 200 and _filename_star(r.headers["content-disposition"]) == f"{VID}.vi.srt"


@pytest.mark.parametrize("path, status", [
    (f"/videos/{VID}/files/meta.json", 404),
    (f"/videos/{VID}/files/source.json", 404),
    (f"/videos/{VID}/files/..%2Fmeta.json", 404),
    (f"/videos/{VID}/files/%2E%2E", 404),
    ("/videos/bad id/files/vi.srt", 422),
    ("/videos/zyxwvutsrqp/files/vi.srt", 404),  # chưa dịch
])
def test_download_rejects(make_client: Any, path: str, status: int) -> None:
    client, s, _ = make_client()
    _translated_with_title(s, VID, "x")
    (s.cache_dir / "zyxwvutsrqp").mkdir()
    assert client.get(path).status_code == status


def test_download_missing_srt_regenerated_like_export(make_client: Any, tmp_path: Any) -> None:
    from vietsub.export import export_video

    client, s, _ = make_client()
    cache = _translated_with_title(s, VID, "T")
    cache.path("en.srt").unlink()
    body = client.get(f"/videos/{VID}/files/en.srt")
    assert body.status_code == 200
    assert not cache.path("en.srt").exists()  # không ghi vào cache
    export_video(cache, tmp_path / "out", max_chars=s.cue_max_chars_per_line)
    assert body.content == (tmp_path / "out" / VID / "en.srt").read_bytes()


def test_list_and_downloads_are_read_only(make_client: Any) -> None:
    from tests.test_library import make_video, snapshot
    from vietsub.models import Meta

    client, s, manager = make_client()
    cache = _translated_with_title(s, VID, "Xong")
    _translated_with_title(s, "zyxwvutsrqp", "Thiếu srt").path("vi.srt").unlink()
    make_video(s, "pz74r-4dGfQ", meta=Meta(title="dở"), cues=False)
    before = snapshot(s.cache_dir)
    assert client.get("/videos").status_code == 200
    for vid in (VID, "zyxwvutsrqp", "pz74r-4dGfQ"):
        for name in ("en.srt", "vi.srt", "cues.json"):
            client.get(f"/videos/{vid}/files/{name}")
    assert client.get("/dashboard").status_code == 200
    assert snapshot(s.cache_dir) == before and manager.jobs == {}
    assert cache.path("vi.srt").exists()
