"""Hàng đợi job chạy nền trong cùng process (task 9.1, design D13).

- Một worker `asyncio` lấy job từ hàng đợi; pipeline (blocking) chạy qua `asyncio.to_thread`.
- Registry trong bộ nhớ; gửi trùng cho video đang có job chưa xong → trả lại job đó.
- Video đã có `cues.json` và không yêu cầu làm lại → job `done` ngay, không vào hàng đợi
  (trạng thái `done` suy từ cache, kể cả sau khi server khởi động lại).
- Hàng đợi chứa `JobSpec` theo loại (D32): `translate` → `Pipeline`; `retranslate` →
  `review_actions`. Mỗi video tối đa một job chưa xong, dùng chung cho mọi loại.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.key_store import KeyStore, redact, resolved_settings
from vietsub.llm import openai_error_message
from vietsub.models import JobKind, JobStatus
from vietsub.user_settings import with_user_choice

log = logging.getLogger(__name__)

# Tỉ trọng tiến độ theo bước → `progress` tổng tăng dần từ 0 đến 1.
STAGE_SPANS: dict[str, tuple[float, float]] = {
    "allowlist": (0.0, 0.0),
    "source": (0.0, 0.15),
    "sentences": (0.15, 0.17),
    "summary": (0.17, 0.2),
    "translation": (0.2, 0.97),
    "cues": (0.97, 1.0),
    "retranslate": (0.0, 1.0),
    "done": (1.0, 1.0),
}


class JobConflict(RuntimeError):
    """Video đang có job chưa xong — yêu cầu sửa dữ liệu bị từ chối (409)."""

    def __init__(self, job: JobStatus) -> None:
        self.job = job
        super().__init__(f"Video {job.video_id} đang có job {job.kind} chưa xong ({job.job_id})")


@dataclass(frozen=True)
class JobSpec:
    kind: JobKind
    video_id: str
    force: str | None = None
    ids: tuple[int, ...] = ()


@dataclass
class RunCallbacks:
    on_progress: Callable[[str, float], None]
    on_cost: Callable[[float], None]


# (video_id, force, callbacks) → chi phí cuối (USD). Raise khi lỗi.
Runner = Callable[[str, str | None, RunCallbacks], float]
# (spec, callbacks) → chi phí của riêng job. Raise khi lỗi.
ReviewRunner = Callable[[JobSpec, RunCallbacks], float]


def _with_store_keys(settings: Settings, store: KeyStore | None) -> Settings:
    return resolved_settings(store, settings) if store is not None else settings


def job_settings(settings: Settings, store: KeyStore | None) -> Settings:
    """Chụp một lần lúc job bắt đầu: key của mọi dịch vụ (kho key → `.env`, D117) và dịch vụ chép lời
    người dùng đã chọn (D211)."""
    return with_user_choice(_with_store_keys(settings, store))


def default_runner(settings: Settings, store: KeyStore | None = None) -> Runner:
    def run(video_id: str, force: str | None, cb: RunCallbacks) -> float:
        from vietsub.pipeline import Pipeline

        snapshot = job_settings(settings, store)

        holder: list[Pipeline] = []

        def progress(stage: str, value: float) -> None:
            cb.on_progress(stage, value)
            if holder:
                cb.on_cost(holder[0].meta.cost_usd)

        pipeline = Pipeline(snapshot, video_id, force=force, on_progress=progress)
        holder.append(pipeline)
        return pipeline.run().meta.cost_usd

    return run


def default_review_runner(settings: Settings, store: KeyStore | None = None) -> ReviewRunner:
    def run(spec: JobSpec, cb: RunCallbacks) -> float:
        from vietsub import review_actions

        if spec.kind == "retranslate":
            snapshot = job_settings(settings, store)
            return review_actions.retranslate(snapshot, spec.video_id, list(spec.ids), cb)
        raise ValueError(f"Loại job không hợp lệ: {spec.kind}")

    return run


class JobManager:
    def __init__(
        self,
        settings: Settings,
        runner: Runner | None = None,
        review_runner: ReviewRunner | None = None,
        *,
        key_store: KeyStore | None = None,
    ) -> None:
        self.settings = settings
        self.key_store = key_store
        self.runner = runner or default_runner(settings, key_store)
        self.review_runner = review_runner or default_review_runner(settings, key_store)
        self.jobs: dict[str, JobStatus] = {}
        self._active: dict[str, str] = {}  # video_id → job_id chưa xong
        self._queue: asyncio.Queue[tuple[str, JobSpec]] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- vòng đời --------------------------------------------------------------

    def start(self) -> None:
        if self._worker is None:
            self._loop = asyncio.get_running_loop()
            self._worker = self._loop.create_task(self._work())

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
        cache = VideoCache(self.settings.cache_dir, video_id)
        # Cache đầy đủ và mọi bước còn khớp → xong ngay. Có bước cũ (D75) thì chạy job để pipeline
        # tự làm lại từ bước đó; extension chỉ gửi yêu cầu này khi người dùng bấm (D76).
        if force is None and self.is_cached(video_id) and cache.stale_from(self.settings) is None:
            meta = cache.load_meta()
            job = JobStatus(job_id=job_id, video_id=video_id, status="done", stage="done",
                            progress=1.0, cost_usd=meta.cost_usd)
            self.jobs[job_id] = job
            return job
        return self._enqueue(JobSpec(kind="translate", video_id=video_id, force=force))

    def submit_review(self, spec: JobSpec) -> JobStatus:
        """Job `retranslate` (D32). Video có job chưa xong → `JobConflict`."""
        if spec.kind == "translate":
            raise ValueError("Dùng submit() cho job dịch")
        busy = self.active_job(spec.video_id)
        if busy is not None:
            raise JobConflict(busy)
        return self._enqueue(spec)

    def _enqueue(self, spec: JobSpec) -> JobStatus:
        job_id = uuid.uuid4().hex[:12]
        job = JobStatus(job_id=job_id, video_id=spec.video_id, kind=spec.kind, status="queued",
                        stage=None, progress=0.0)
        self.jobs[job_id] = job
        self._active[spec.video_id] = job_id
        self._put((job_id, spec))
        return job

    def _put(self, item: tuple[str, JobSpec]) -> None:
        """`asyncio.Queue` không an toàn đa luồng: endpoint sync chạy trong threadpool nên phải
        chuyển việc đưa vào hàng đợi về thread của event loop."""
        loop = self._loop
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if loop is not None and running is not loop and not loop.is_closed():
            loop.call_soon_threadsafe(self._queue.put_nowait, item)
        else:
            self._queue.put_nowait(item)

    def active_job(self, video_id: str) -> JobStatus | None:
        """Job chưa xong của video (mọi loại), dùng để trả 409 cho thao tác ghi (D32)."""
        active = self._active.get(video_id)
        return self.jobs[active] if active is not None else None

    def get(self, job_id: str) -> JobStatus | None:
        return self.jobs.get(job_id)

    # --- worker ----------------------------------------------------------------

    def _update_progress(self, job: JobStatus, stage: str, value: float) -> None:
        lo, hi = STAGE_SPANS.get(stage, (job.progress, job.progress))
        overall = lo + (hi - lo) * max(0.0, min(1.0, value))
        job.stage = stage
        job.progress = round(max(job.progress, overall), 4)  # chỉ tăng

    def _clean_error(self, exc: Exception) -> str:
        """Lỗi từ SDK có thể chứa một phần key: bỏ key trước khi lưu vào job/log (D117)."""
        try:
            # chỉ cần key: không đọc `settings.json`, tránh lặp lại cảnh báo khi file hỏng
            snapshot = _with_store_keys(self.settings, self.key_store)
        except Exception:  # noqa: BLE001 — kho key lỗi vẫn phải làm sạch theo mẫu
            snapshot = self.settings
        # `PipelineError` đã tự đổi; job dịch lại câu ném thẳng lỗi của SDK
        return redact(openai_error_message(exc) or str(exc), snapshot)

    async def _work(self) -> None:
        while True:
            job_id, spec = await self._queue.get()
            job = self.jobs[job_id]
            job.status = "running"
            cb = RunCallbacks(
                on_progress=lambda stage, p, job=job: self._update_progress(job, stage, p),
                on_cost=lambda c, job=job: setattr(job, "cost_usd", round(c, 6)),
            )
            try:
                if spec.kind == "translate":
                    cost = await asyncio.to_thread(self.runner, job.video_id, spec.force, cb)
                else:
                    cost = await asyncio.to_thread(self.review_runner, spec, cb)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # thông điệp nêu bước và nguyên nhân (PipelineError)
                message = self._clean_error(exc)
                log.warning("Job %s (%s) lỗi: %s", job_id, job.video_id, message)
                job.status = "error"
                job.message = message
            else:
                job.status = "done"
                job.stage = "done"
                job.progress = 1.0
                job.cost_usd = round(cost, 6)
            finally:
                self._active.pop(job.video_id, None)
                self._queue.task_done()
