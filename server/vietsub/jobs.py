"""Hàng đợi job chạy nền trong cùng process (task 9.1, design D13).

- Một worker `asyncio` lấy job từ hàng đợi; pipeline (blocking) chạy qua `asyncio.to_thread`.
- Registry trong bộ nhớ; gửi trùng cho video đang có job chưa xong → trả lại job đó.
- Video đã có `cues.json` và không yêu cầu làm lại → job `done` ngay, không vào hàng đợi
  (trạng thái `done` suy từ cache, kể cả sau khi server khởi động lại).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.models import JobStatus

log = logging.getLogger(__name__)

# Tỉ trọng tiến độ theo bước → `progress` tổng tăng dần từ 0 đến 1.
STAGE_SPANS: dict[str, tuple[float, float]] = {
    "overrides": (0.0, 0.0),
    "source": (0.0, 0.15),
    "sentences": (0.15, 0.17),
    "glossary": (0.17, 0.25),
    "translation": (0.25, 0.97),
    "cues": (0.97, 1.0),
    "done": (1.0, 1.0),
}


@dataclass
class RunCallbacks:
    on_progress: Callable[[str, float], None]
    on_cost: Callable[[float], None]


# (video_id, force, callbacks) → chi phí cuối (USD). Raise khi lỗi.
Runner = Callable[[str, str | None, RunCallbacks], float]


def default_runner(settings: Settings) -> Runner:
    def run(video_id: str, force: str | None, cb: RunCallbacks) -> float:
        from vietsub.pipeline import Pipeline

        holder: list[Pipeline] = []

        def progress(stage: str, value: float) -> None:
            cb.on_progress(stage, value)
            if holder:
                cb.on_cost(holder[0].meta.cost_usd)

        pipeline = Pipeline(settings, video_id, force=force, on_progress=progress)
        holder.append(pipeline)
        return pipeline.run().meta.cost_usd

    return run


class JobManager:
    def __init__(self, settings: Settings, runner: Runner | None = None) -> None:
        self.settings = settings
        self.runner = runner or default_runner(settings)
        self.jobs: dict[str, JobStatus] = {}
        self._active: dict[str, str] = {}  # video_id → job_id chưa xong
        self._queue: asyncio.Queue[tuple[str, str | None]] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None

    # --- vòng đời --------------------------------------------------------------

    def start(self) -> None:
        if self._worker is None:
            self._worker = asyncio.get_running_loop().create_task(self._work())

    async def stop(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
            self._worker = None

    # --- API -------------------------------------------------------------------

    def is_cached(self, video_id: str) -> bool:
        return VideoCache(self.settings.cache_dir, video_id).step_path("cues").exists()

    def submit(self, video_id: str, force: str | None) -> JobStatus:
        active = self._active.get(video_id)
        if active is not None:
            return self.jobs[active]
        job_id = uuid.uuid4().hex[:12]
        if force is None and self.is_cached(video_id):
            meta = VideoCache(self.settings.cache_dir, video_id).load_meta()
            job = JobStatus(job_id=job_id, video_id=video_id, status="done", stage="done",
                            progress=1.0, cost_usd=meta.cost_usd)
            self.jobs[job_id] = job
            return job
        job = JobStatus(job_id=job_id, video_id=video_id, status="queued", stage=None, progress=0.0)
        self.jobs[job_id] = job
        self._active[video_id] = job_id
        self._queue.put_nowait((job_id, force))
        return job

    def get(self, job_id: str) -> JobStatus | None:
        return self.jobs.get(job_id)

    # --- worker ----------------------------------------------------------------

    def _update_progress(self, job: JobStatus, stage: str, value: float) -> None:
        lo, hi = STAGE_SPANS.get(stage, (job.progress, job.progress))
        overall = lo + (hi - lo) * max(0.0, min(1.0, value))
        job.stage = stage
        job.progress = round(max(job.progress, overall), 4)  # chỉ tăng

    async def _work(self) -> None:
        while True:
            job_id, force = await self._queue.get()
            job = self.jobs[job_id]
            job.status = "running"
            cb = RunCallbacks(
                on_progress=lambda stage, p, job=job: self._update_progress(job, stage, p),
                on_cost=lambda c, job=job: setattr(job, "cost_usd", round(c, 6)),
            )
            try:
                cost = await asyncio.to_thread(self.runner, job.video_id, force, cb)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # thông điệp nêu bước và nguyên nhân (PipelineError)
                log.warning("Job %s (%s) lỗi: %s", job_id, job.video_id, exc)
                job.status = "error"
                job.message = str(exc)
            else:
                job.status = "done"
                job.stage = "done"
                job.progress = 1.0
                job.cost_usd = round(cost, 6)
            finally:
                self._active.pop(job.video_id, None)
                self._queue.task_done()
