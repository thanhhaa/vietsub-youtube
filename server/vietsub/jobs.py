"""Hàng đợi job chạy nền trong cùng process (task 9.1, design D13).

- Một worker `asyncio` lấy job từ hàng đợi; pipeline (blocking) chạy qua `asyncio.to_thread`.
- Registry trong bộ nhớ; gửi trùng cho video đang có job chưa xong → trả lại job đó.
- Video đã có `cues.json` và không yêu cầu làm lại → job `done` ngay, không vào hàng đợi
  (trạng thái `done` suy từ cache, kể cả sau khi server khởi động lại).
- Hàng đợi chứa `JobSpec` theo loại (D32): `translate` → `Pipeline`; `retranslate` →
  `review_actions`; `voice_track` → `voice_jobs`. Mỗi video tối đa một job chưa xong, dùng chung cho mọi loại.
- Job `voice_track` có hàng đợi và worker riêng, để video khác vẫn dịch được trong lúc tạo giọng (add-voice-audio-file
  D193). Yêu cầu dịch khi video đang tạo file giọng → `JobConflict`, không trả lại job giọng.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.key_store import KeyStore, redact, resolved_settings
from vietsub.llm import openai_error_message
from vietsub.models import JobKind, JobStatus
from vietsub.user_settings import with_user_choice
from vietsub.voice import VoiceError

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
    "voice": (0.0, 0.9),  # đọc từng câu (D194)
    "track": (0.9, 1.0),  # ghép và mã hoá file giọng
    "done": (1.0, 1.0),
}


KIND_LABELS: dict[JobKind, str] = {
    "translate": "dịch video",
    "retranslate": "dịch lại câu",
    "voice_track": "tạo file giọng Việt",
}


class JobConflict(RuntimeError):
    """Video đang có job chưa xong — yêu cầu mới bị từ chối (409). Thông báo hiện thẳng trong extension."""

    def __init__(self, job: JobStatus) -> None:
        self.job = job
        super().__init__(f"Video đang có việc khác chưa xong ({KIND_LABELS[job.kind]}). Hãy thử lại khi việc đó xong.")


@dataclass(frozen=True)
class JobSpec:
    kind: JobKind
    video_id: str
    force: str | None = None
    ids: tuple[int, ...] = ()
    confirmed_chars: int = 0  # số ký tự người dùng đã đồng ý trả phí (D192), chỉ cho `voice_track`


@dataclass
class RunCallbacks:
    on_progress: Callable[[str, float], None]
    on_cost: Callable[[float], None]
    stop: threading.Event = field(default_factory=threading.Event)  # bật khi server tắt: runner nên dừng sớm


# (video_id, force, callbacks) → chi phí cuối (USD). Raise khi lỗi.
Runner = Callable[[str, str | None, RunCallbacks], float]
# (spec, callbacks) → chi phí của riêng job. Raise khi lỗi. Dùng cho `retranslate` và `voice_track`.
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


_Queue = asyncio.Queue[tuple[str, JobSpec]]


class JobManager:
    def __init__(
        self,
        settings: Settings,
        runner: Runner | None = None,
        review_runner: ReviewRunner | None = None,
        *,
        voice_runner: ReviewRunner | None = None,
        key_store: KeyStore | None = None,
    ) -> None:
        self.settings = settings
        self.key_store = key_store
        self.runner = runner or default_runner(settings, key_store)
        self.review_runner = review_runner or default_review_runner(settings, key_store)
        # `create_app` gắn vào, vì job phải dùng chung `VoiceService` với endpoint `/voice` (D194)
        self.voice_runner = voice_runner
        self.jobs: dict[str, JobStatus] = {}
        self._active: dict[str, str] = {}  # video_id → job_id chưa xong
        self._running: dict[str, RunCallbacks] = {}  # job_id → callbacks của job đang chạy
        # Endpoint sync chạy trong threadpool: "video đang rảnh → đưa vào hàng đợi" phải là một bước.
        self._submit_lock = threading.Lock()
        self._queue: _Queue = asyncio.Queue()
        self._voice_queue: _Queue = asyncio.Queue()
        self._workers: list[asyncio.Task[None]] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- vòng đời --------------------------------------------------------------

    def start(self) -> None:
        if not self._workers:
            self._loop = asyncio.get_running_loop()
            self._workers = [self._loop.create_task(self._work(q)) for q in (self._queue, self._voice_queue)]

    async def stop(self) -> None:
        # Huỷ task không dừng được thread đang chạy runner, mà asyncio chờ thread đó khi đóng event loop.
        for cb in self._running.values():
            cb.stop.set()
        for worker in self._workers:
            worker.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers = []

    # --- API -------------------------------------------------------------------

    def is_cached(self, video_id: str) -> bool:
        return VideoCache(self.settings.cache_dir, video_id).step_path("cues").exists()

    def submit(self, video_id: str, force: str | None) -> JobStatus:
        """Job dịch; video đang có job dịch thì trả lại job đó, đang tạo file giọng → `JobConflict`."""
        with self._submit_lock:
            active = self.active_job(video_id)
            if active is not None:
                if active.kind == "voice_track":
                    raise JobConflict(active)
                return active
            cache = VideoCache(self.settings.cache_dir, video_id)
            # Cache đầy đủ và mọi bước còn khớp → xong ngay. Có bước cũ (D75) thì chạy job để pipeline
            # tự làm lại từ bước đó; extension chỉ gửi yêu cầu này khi người dùng bấm (D76).
            if force is None and self.is_cached(video_id) and cache.stale_from(self.settings) is None:
                job = JobStatus(job_id=uuid.uuid4().hex[:12], video_id=video_id, status="done", stage="done",
                                progress=1.0, cost_usd=cache.load_meta().cost_usd)
                self.jobs[job.job_id] = job
                return job
            return self._enqueue(JobSpec(kind="translate", video_id=video_id, force=force))

    def submit_exclusive(self, spec: JobSpec) -> JobStatus:
        """Job `retranslate` (D32) hoặc `voice_track` (D193). Video có job chưa xong → `JobConflict`."""
        if spec.kind == "translate":
            raise ValueError("Dùng submit() cho job dịch")
        with self._submit_lock:
            busy = self.active_job(spec.video_id)
            if busy is not None:
                raise JobConflict(busy)
            return self._enqueue(spec)

    def _enqueue(self, spec: JobSpec) -> JobStatus:
        """Người gọi giữ `_submit_lock`."""
        job_id = uuid.uuid4().hex[:12]
        job = JobStatus(job_id=job_id, video_id=spec.video_id, kind=spec.kind, status="queued",
                        stage=None, progress=0.0)
        self.jobs[job_id] = job
        self._active[spec.video_id] = job_id
        self._put(self._voice_queue if spec.kind == "voice_track" else self._queue, (job_id, spec))
        return job

    def _put(self, queue: _Queue, item: tuple[str, JobSpec]) -> None:
        """`asyncio.Queue` không an toàn đa luồng: endpoint sync chạy trong threadpool nên phải
        chuyển việc đưa vào hàng đợi về thread của event loop."""
        loop = self._loop
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if loop is not None and running is not loop and not loop.is_closed():
            loop.call_soon_threadsafe(queue.put_nowait, item)
        else:
            queue.put_nowait(item)

    def last_error(self, video_id: str, kind: JobKind) -> JobStatus | None:
        """Job gần nhất loại `kind` của video nếu nó đã lỗi; tạo job mới hoặc khởi động lại server thì hết (D201)."""
        latest = next((j for j in reversed(list(self.jobs.values())) if j.video_id == video_id and j.kind == kind), None)
        return latest if latest is not None and latest.status == "error" else None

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

    def _run(self, spec: JobSpec, cb: RunCallbacks) -> float:
        if spec.kind == "translate":
            return self.runner(spec.video_id, spec.force, cb)
        if spec.kind == "retranslate":
            return self.review_runner(spec, cb)
        if self.voice_runner is None:
            raise RuntimeError("JobManager chưa có voice_runner")
        return self.voice_runner(spec, cb)

    async def _work(self, queue: _Queue) -> None:
        while True:
            job_id, spec = await queue.get()
            job = self.jobs[job_id]
            job.status = "running"
            cb = RunCallbacks(
                on_progress=lambda stage, p, job=job: self._update_progress(job, stage, p),
                on_cost=lambda c, job=job: setattr(job, "cost_usd", round(c, 6)),
            )
            self._running[job_id] = cb
            cost, error = 0.0, None
            try:
                cost = await asyncio.to_thread(self._run, spec, cb)
            except Exception as exc:  # noqa: BLE001 — thông điệp nêu bước và nguyên nhân (PipelineError)
                error = exc
            finally:
                # trước khi đổi trạng thái: ai thấy job kết thúc thì gửi được việc mới cho video đó ngay
                self._running.pop(job_id, None)
                self._active.pop(job.video_id, None)
                queue.task_done()
            if error is not None:
                job.message = self._clean_error(error)
                job.code = error.code if isinstance(error, VoiceError) else None
                log.warning("Job %s (%s) lỗi: %s", job_id, job.video_id, job.message)
                job.status = "error"
            else:
                job.stage = "done"
                job.progress = 1.0
                job.cost_usd = round(cost, 6)
                job.status = "done"
