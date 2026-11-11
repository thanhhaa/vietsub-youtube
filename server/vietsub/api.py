"""API server local (task 9.2, design D14).

| Method | Path | Mô tả |
|---|---|---|
| GET  | /health | `{ok: true, version}` |
| POST | /jobs | `{video_id, force?}` → `{job_id, status}`; `force` sai → 422 |
| GET  | /jobs/{job_id} | `{status, stage, progress, message, cost_usd}` |
| GET  | /subs/{video_id} | `cues.json` hoặc 404 |
| POST | /subs/{video_id}/reglossary | áp lại glossary ghi đè, trả `cues.json` mới |

CORS chỉ cho origin `chrome-extension://<extension_id>`; không bao giờ `*`.
Không phản hồi nào chứa API key (key chỉ nằm trong `Settings.openai_api_key`, `SecretStr`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from vietsub import __version__
from vietsub.cache import VideoCache, read_json
from vietsub.config import Settings
from vietsub.ids import is_valid_video_id
from vietsub.jobs import JobManager
from vietsub.pipeline import PipelineError, parse_force, reglossary

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class JobRequest(BaseModel):
    video_id: str
    force: bool | str | None = None


class JobCreated(BaseModel):
    job_id: str
    status: str


class JobView(BaseModel):
    status: str
    stage: str | None
    progress: float
    message: str | None
    cost_usd: float


def _check_video_id(video_id: str) -> None:
    if not is_valid_video_id(video_id):
        raise HTTPException(status_code=422, detail=f"ID video không hợp lệ: {video_id!r}")


def create_app(settings: Settings, manager: JobManager | None = None) -> FastAPI:
    jobs = manager or JobManager(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        jobs.start()
        try:
            yield
        finally:
            await jobs.stop()

    app = FastAPI(title="vietsub", version=__version__, lifespan=lifespan)
    app.state.jobs = jobs
    origins = [f"chrome-extension://{settings.extension_id}"] if settings.extension_id else []
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__}

    @app.post("/jobs", response_model=JobCreated)
    def create_job(req: JobRequest) -> JobCreated:
        _check_video_id(req.video_id)
        try:
            force = parse_force(req.force)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        job = jobs.submit(req.video_id, force)
        return JobCreated(job_id=job.job_id, status=job.status)

    @app.get("/jobs/{job_id}", response_model=JobView)
    def get_job(job_id: str) -> JobView:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        return JobView(status=job.status, stage=job.stage, progress=job.progress,
                       message=job.message, cost_usd=job.cost_usd)

    @app.get("/subs/{video_id}")
    def get_subs(video_id: str) -> JSONResponse:
        _check_video_id(video_id)
        path = VideoCache(settings.cache_dir, video_id).step_path("cues")
        if not path.exists():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        return JSONResponse(read_json(path))

    @app.post("/subs/{video_id}/reglossary")
    def post_reglossary(video_id: str) -> JSONResponse:
        _check_video_id(video_id)
        if not VideoCache(settings.cache_dir, video_id).step_path("cues").exists():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        try:
            result = reglossary(settings, video_id)
        except PipelineError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return JSONResponse(result.model_dump(mode="json"))

    return app
