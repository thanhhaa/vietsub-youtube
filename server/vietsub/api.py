"""API server local (task 9.2, design D14).

| Method | Path | Mô tả |
|---|---|---|
| GET  | /health | `{ok: true, version, export_dir}` (`export_dir`: thư mục xuất tuyệt đối hoặc `null`) |
| POST | /jobs | `{video_id, force?}` → `{job_id, status}`; `force` sai → 422 |
| GET  | /jobs/{job_id} | `{status, stage, progress, message, cost_usd}` |
| GET  | /subs/{video_id} | `cues.json` + `stale_from` (D75) hoặc 404 |
| GET  | /subs/{video_id}/review | báo cáo kiểm tra ($0, D31) hoặc 404 |
| POST | /subs/{video_id}/review/retranslate | `{ids}` → job `retranslate`; 422 id lạ/rỗng, 409 đang có job |
| POST | /subs/{video_id}/review/ignore | `{key, ignored}` → trả báo cáo |
| POST | /review/allowlist | `{word}` → `{ok, added}` |
| DELETE | /review/allowlist | `{word}` → `{ok, removed}`: gỡ từ (kể cả số ít/số nhiều), giữ dòng khác + comment, có `.bak` |
| GET  | /videos | `{videos, totals}`: mọi video trong cache, mới nhất trước; chỉ đọc (D78) |
| GET  | /videos/{video_id}/files/{name} | tải `en.srt` / `vi.srt` / `cues.json` (attachment); 404 tên lạ hoặc chưa dịch (D84) |
| GET  | /dashboard | trang HTML tĩnh liệt kê video, gọi `/videos` cùng origin; kèm CSP (D77, D82) |

CORS chỉ cho origin `chrome-extension://<extension_id>`; không bao giờ `*`.
Không phản hồi nào chứa API key (key chỉ nằm trong `Settings.openai_api_key`, `SecretStr`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from vietsub import __version__
from vietsub.cache import VideoCache, read_json
from vietsub.config import Settings
from vietsub.downloads import DOWNLOAD_MEDIA_TYPES, content_disposition, download_filename
from vietsub.ids import is_valid_video_id
from vietsub.jobs import JobConflict, JobManager, JobSpec
from vietsub.library import VideoLibrary, list_videos
from vietsub.pipeline import parse_force
from vietsub.validate import AllowlistError

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

DASHBOARD_HTML = Path(__file__).parent / "static" / "dashboard.html"
# Trình duyệt chặn mọi tài nguyên không đến từ chính server (D82, spec "Trang dashboard").
DASHBOARD_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                 "style-src 'self' 'unsafe-inline'; img-src 'self'")


class JobRequest(BaseModel):
    video_id: str
    force: bool | str | None = None


class JobCreated(BaseModel):
    job_id: str
    status: str


class JobView(BaseModel):
    kind: str
    status: str
    stage: str | None
    progress: float
    message: str | None
    cost_usd: float


class RetranslateRequest(BaseModel):
    ids: list[int]


class IgnoreRequest(BaseModel):
    key: str
    ignored: bool


class AllowRequest(BaseModel):
    word: str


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
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        # thư mục xuất để popup hiển thị (add-export-dir D55); null = tắt
        export_dir = str(settings.export_dir) if settings.export_dir is not None else None
        return {"ok": True, "version": __version__, "export_dir": export_dir}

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
        return JobView(kind=job.kind, status=job.status, stage=job.stage, progress=job.progress,
                       message=job.message, cost_usd=job.cost_usd)

    @app.get("/subs/{video_id}")
    def get_subs(video_id: str) -> JSONResponse:
        _check_video_id(video_id)
        cache = VideoCache(settings.cache_dir, video_id)
        path = cache.step_path("cues")
        if not path.exists():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        # `stale_from` chỉ có trong phản hồi; cues.json trên đĩa và bản xuất không có (D75)
        return JSONResponse({**read_json(path), "stale_from": cache.stale_from(settings)})

    @app.get("/videos", response_model=VideoLibrary)
    def get_videos() -> VideoLibrary:
        # chỉ đọc cache; trạng thái `running` lấy từ JobManager (D79)
        return list_videos(settings, active=lambda v: jobs.active_job(v) is not None)

    @app.get("/videos/{video_id}/files/{name}")
    def get_video_file(video_id: str, name: str) -> Response:
        from vietsub.export import file_bytes

        _check_video_id(video_id)
        if name not in DOWNLOAD_MEDIA_TYPES:  # danh sách cố định: không đọc file nào khác (D84)
            raise HTTPException(status_code=404, detail=f"Không có file {name!r} để tải")
        cache = VideoCache(settings.cache_dir, video_id)
        if not cache.step_path("cues").is_file():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        try:
            data = file_bytes(cache, name, settings.cue_max_chars_per_line)
        except Exception as exc:  # noqa: BLE001 — cues.json hỏng
            raise HTTPException(status_code=500, detail=f"Không đọc được {name}: {exc}") from exc
        try:
            title = cache.load_meta().title
        except Exception:  # noqa: BLE001 — meta.json hỏng chỉ làm mất tiêu đề trong tên file
            title = None
        return Response(data, media_type=DOWNLOAD_MEDIA_TYPES[name], headers={
            "Content-Disposition": content_disposition(download_filename(title, video_id, name)),
        })

    @app.get("/dashboard", include_in_schema=False)
    def get_dashboard() -> FileResponse:
        return FileResponse(DASHBOARD_HTML, media_type="text/html; charset=utf-8",
                            # no-cache: trình duyệt luôn hỏi lại (ETag) → không hiện trang cũ sau khi cập nhật
                            headers={"Content-Security-Policy": DASHBOARD_CSP, "Cache-Control": "no-cache"})

    # --- Kiểm tra bản dịch (D31) ------------------------------------------------

    from vietsub import review_actions

    def _translated(video_id: str) -> VideoCache:
        _check_video_id(video_id)
        cache = VideoCache(settings.cache_dir, video_id)
        if not cache.step_path("cues").exists():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        return cache

    def _not_busy(video_id: str) -> None:
        busy = jobs.active_job(video_id)
        if busy is not None:
            raise HTTPException(status_code=409, detail=f"Video đang có job {busy.kind} chưa xong "
                                                        f"({busy.job_id})")

    def _report(video_id: str) -> JSONResponse:
        try:
            report = review_actions.build_report(settings, video_id)
        except review_actions.NotTranslated as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AllowlistError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return JSONResponse(report.model_dump(mode="json"))

    @app.get("/subs/{video_id}/review")
    def get_review(video_id: str) -> JSONResponse:
        _translated(video_id)
        return _report(video_id)

    @app.post("/subs/{video_id}/review/retranslate", response_model=JobCreated)
    def post_retranslate(video_id: str, req: RetranslateRequest) -> JobCreated:
        cache = _translated(video_id)
        known = {int(x["id"]) for x in cache.read_step("sentences")}
        unknown = sorted(set(req.ids) - known)
        if not req.ids or unknown:
            raise HTTPException(status_code=422, detail=(
                f"Id câu không có trong video: {unknown}" if unknown else "Danh sách câu rỗng"))
        try:
            job = jobs.submit_review(JobSpec(kind="retranslate", video_id=video_id,
                                             ids=tuple(sorted(set(req.ids)))))
        except JobConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JobCreated(job_id=job.job_id, status=job.status)

    @app.post("/subs/{video_id}/review/ignore")
    def post_ignore(video_id: str, req: IgnoreRequest) -> JSONResponse:
        cache = _translated(video_id)
        if not req.key.strip() or len(req.key) > 500:
            raise HTTPException(status_code=422, detail="Khoá vấn đề không hợp lệ")
        _not_busy(video_id)
        cache.set_ignored(req.key.strip(), req.ignored)
        return _report(video_id)

    @app.post("/review/allowlist")
    def post_allowlist(req: AllowRequest) -> dict[str, Any]:
        """Thêm một từ vào danh sách cho phép. Chỉ áp dụng cho lần kiểm tra/dịch sau (D115)."""
        from vietsub.allowlist_writer import add_allowed_word

        word = " ".join(req.word.split())
        if not word or len(word) > 100:
            raise HTTPException(status_code=422, detail="Từ không hợp lệ")
        try:
            added = add_allowed_word(settings.allowlist_path, word)
        except AllowlistError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return {"ok": True, "added": added}

    @app.delete("/review/allowlist")
    def delete_allowlist(req: AllowRequest) -> dict[str, Any]:
        """Gỡ một từ khỏi danh sách cho phép (spec translation-review "Danh sách từ tiếng Anh được
        cho phép"). Chỉ áp dụng cho lần kiểm tra/dịch sau (D115)."""
        from vietsub.allowlist_writer import remove_allowed_words

        word = " ".join(req.word.split())
        if not word or len(word) > 100:
            raise HTTPException(status_code=422, detail="Từ không hợp lệ")
        try:
            removed = remove_allowed_words(settings.allowlist_path, [word])
        except AllowlistError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return {"ok": True, "removed": removed}

    return app
