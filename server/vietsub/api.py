"""API server local (task 9.2, design D14).

| Method | Path | Mô tả |
|---|---|---|
| GET  | /health | `{ok: true, version, export_dir}` (`export_dir`: thư mục xuất tuyệt đối hoặc `null`) |
| POST | /jobs | `{video_id, force?}` → `{job_id, status}`; `force` sai → 422; đang tạo file giọng → 409 `{error: "busy", message}` (D193) |
| GET  | /jobs/{job_id} | `{kind, status, stage, progress, message, code, cost_usd}`; `code`: mã lỗi dịch vụ đọc của job `voice_track` |
| GET  | /subs/{video_id} | `cues.json` + `stale_from` (D75) hoặc 404; cue có `sid` (số thứ tự câu, D131) — cache cũ thiếu `sid` thì bổ sung từ `sentences.json`, chỉ trong phản hồi (D132) |
| GET  | /subs/{video_id}/review | báo cáo kiểm tra ($0, D31) hoặc 404 |
| POST | /subs/{video_id}/review/retranslate | `{ids}` → job `retranslate`; 422 id lạ/rỗng, 409 đang có job |
| POST | /subs/{video_id}/review/ignore | `{key, ignored}` → trả báo cáo |
| POST | /review/allowlist | `{word}` → `{ok, added}` |
| DELETE | /review/allowlist | `{word}` → `{ok, removed}`: gỡ từ (kể cả số ít/số nhiều), giữ dòng khác + comment, có `.bak` |
| GET  | /videos | `{videos, totals}`: mọi video trong cache, mới nhất trước; chỉ đọc (D78) |
| GET  | /videos/{video_id}/files/{name} | tải `en.srt` / `vi.srt` / `cues.json` / `vi.ogg` (attachment); 404 tên lạ, chưa dịch (D84), hoặc file giọng chưa có hay đã cũ (D191) |
| GET  | /dashboard | trang HTML tĩnh liệt kê video, gọi `/videos` cùng origin; kèm CSP (D77, D82) |
| POST | /lookup | `{text, sentence, src, tgt, model?}` → `{text, lemma, reading, part_of_speech, meaning, …}`; lỗi → `{error, message}` (D110) |
| POST | /subs/{video_id}/voice | `{sid}` → `{sid, mime, audio, cached, usage: {chars, cost_usd}}`: giọng đọc của một câu, `audio` là base64 hoặc `null` khi câu không có lời; lỗi → `{error, message}`; 404 câu lạ hoặc chưa dịch (add-voice-sub D154) |
| GET  | /subs/{video_id}/voice-track | `{state: none|stale|ready, missing_chars, cost_usd, sentences, job, last_error}`: tình trạng file giọng Việt và chi phí để tạo; `job` là job `voice_track` chưa xong hoặc `null`; `last_error` là `{code, message}` khi lần tạo gần nhất lỗi (D201), không thì `null`; không gọi mạng, 404 khi không có phụ đề dùng được (add-voice-audio-file D192) |
| POST | /subs/{video_id}/voice-track | `{confirmed_chars}` → `{job_id, status}`; 409 `{error: "chars_changed" | "busy", message}`; thiếu key và lỗi dịch vụ báo qua job (D192) |
| GET  | /keys | `{keys: [{provider, present, source, mask, updated_at}], dedicated_python, key_store: {label, available}, default_lookup_model, transcriber}` — không bao giờ có key đầy đủ (D108, D141); `transcriber`: `{selected, order, options: [{name, key_provider}]}` (add-transcriber-picker D213) |
| GET  | /keys/public-key | `{public_key}`: RSA 3072 SPKI base64 để popup mã hoá key (D124); khoá chỉ trong bộ nhớ, đổi sau mỗi lần khởi động (D138) |
| PUT  | /keys/{provider} | `{wrapped_key, iv, ciphertext}` → cất vào kho key của hệ điều hành, trả trạng thái; payload hỏng → 400; lỗi kho key → 503 |
| DELETE | /keys/{provider} | xoá mục trong kho key (key trong `server/.env` không xoá được), trả trạng thái; lỗi kho key → 503 |
| POST | /keys/{provider}/verify | gửi request đọc tới dịch vụ bằng key đang dùng → `{valid, reason, message, status}` (D109) |
| PUT  | /transcriber | `{provider}` (tên hoặc `null` = bỏ chọn) → lưu dịch vụ chép lời ưu tiên, trả đối tượng `transcriber`; 422 tên ngoài `VIETSUB_TRANSCRIBE_PROVIDERS`; không ghi được → 500 `{error: "settings_write_failed", message}` (D212, D213) |

Endpoint `/keys*`, `/transcriber`, `/lookup`, `/subs/{video_id}/voice` và `/subs/{video_id}/voice-track` chỉ nhận request có
`Origin: chrome-extension://<extension_id>`, hoặc (Chrome không gửi `Origin` cho GET/PUT/DELETE của extension) không có
`Origin` nhưng có `X-Vietsub-Extension: <extension_id>` và không cùng origin với server (D125); không thì 403
`{error: "extension_id_missing" | "forbidden_origin", message}`. Lỗi kho key: 503
`{error: "key_store_unavailable" | "key_store_error", message}` (D141).

Mọi request phải có `Host` là `127.0.0.1`, `localhost` hoặc `[::1]` (cổng bất kỳ); khác thì 400
`{error: "forbidden_host", message}` trước khi tới CORS và endpoint (D163).

CORS chỉ cho origin `chrome-extension://<extension_id>`; không bao giờ `*`.
Không phản hồi nào chứa API key (key chỉ nằm trong `Settings.openai_api_key`, `SecretStr`).
"""

from __future__ import annotations

import logging
import re

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from starlette.types import ASGIApp, Receive, Scope, Send

from vietsub import __version__
from vietsub.cache import VideoCache, read_json
from vietsub.config import PROVIDER_KEY_ENV, Settings
from vietsub.downloads import DOWNLOAD_MEDIA_TYPES, content_disposition, download_bytes, download_filename
from vietsub.ids import is_valid_video_id
from vietsub.asr_base import HttpRequest
from vietsub.llm import LLMClient
from vietsub.lookup import LookupRequest, WordLookupError
from vietsub.jobs import JobConflict, JobManager, JobSpec
from vietsub.key_store import KeyStore, KeyStoreError, make_key_store, now_iso
from vietsub import key_store as ks
from vietsub import providers
from vietsub.transport_crypto import EncryptedKey, TransportError, TransportKeys
from vietsub.user_settings import SettingsWriteError, effective_order, load_transcriber, save_transcriber
from vietsub.library import VideoLibrary, list_videos
from vietsub.models import JobStatus
from vietsub.pipeline import parse_force
from vietsub.resegment import with_sentence_ids
from vietsub.validate import AllowlistError
from vietsub.voice import SentenceNotFound, VoiceError, VoiceRequest, VoiceService
from vietsub.voice_jobs import TrackQuote, VoiceTrackJobs

log = logging.getLogger(__name__)

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# Giá trị header `Host` được nhận (D163); IPv6 trong `Host` luôn có ngoặc vuông.
LOOPBACK_HOST_HEADER = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", re.IGNORECASE)
FORBIDDEN_HOST = "Server chỉ nhận request gửi tới 127.0.0.1 hoặc localhost."

EXTENSION_HEADER = "X-Vietsub-Extension"
EXTENSION_ID_MISSING = ("Server chưa đặt VIETSUB_EXTENSION_ID trong server/.env nên từ chối tab Dịch vụ AI, "
                        "tra từ, Voice sub và tạo file giọng.")
FORBIDDEN_ORIGIN = "Chỉ extension Vietsub được gọi endpoint này (VIETSUB_EXTENSION_ID khác ID của extension)."


class LoopbackHostMiddleware:
    """D163: chặn DNS rebinding. Tên miền lạ trỏ về 127.0.0.1 được trình duyệt coi là cùng origin nên CORS không chặn,
    nhưng `Host` vẫn là tên miền đó. Không dùng `TrustedHostMiddleware`: cách tách cổng của nó không chắc với `[::1]`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            hosts = [value.decode("latin-1") for name, value in scope["headers"] if name == b"host"]
            if len(hosts) != 1 or LOOPBACK_HOST_HEADER.fullmatch(hosts[0]) is None:
                log.warning("Từ chối %s %s: Host=%r", scope["method"], scope["path"], hosts)
                response = JSONResponse({"error": "forbidden_host", "message": FORBIDDEN_HOST}, status_code=400)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class ExtensionOriginError(Exception):
    """403 của D125, trả `{error, message}`: `extension_id_missing` hoặc `forbidden_origin`."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message

DASHBOARD_HTML = Path(__file__).parent / "static" / "dashboard.html"
# Trình duyệt chặn mọi tài nguyên không đến từ chính server, trừ ảnh thumbnail của YouTube (D82, D169,
# spec "Trang dashboard"). `cloud/src/worker.js` có bản giống hệt.
DASHBOARD_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                 "style-src 'self' 'unsafe-inline'; img-src 'self' https://i.ytimg.com")


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # gửi kèm `keys` → 422 (D117)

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
    code: str | None
    cost_usd: float


class RetranslateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[int]


class IgnoreRequest(BaseModel):
    key: str
    ignored: bool


class AllowRequest(BaseModel):
    word: str


class TranscriberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str | None  # bắt buộc có trường; `null` = theo thứ tự cấu hình (D213)


class VoiceTrackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmed_chars: Annotated[StrictInt, Field(ge=0)]  # số ký tự người dùng đã thấy giá và đồng ý


class TrackFailure(BaseModel):
    code: str | None
    message: str | None


class VoiceTrackView(TrackQuote):
    job: JobStatus | None
    last_error: TrackFailure | None  # lần tạo gần nhất đã lỗi, để popup mở lại vẫn nêu được lý do (D201)


def _check_video_id(video_id: str) -> None:
    if not is_valid_video_id(video_id):
        raise HTTPException(status_code=422, detail=f"ID video không hợp lệ: {video_id!r}")


def create_app(
    settings: Settings,
    manager: JobManager | None = None,
    *,
    key_store: KeyStore | None = None,
    http: HttpRequest | None = None,
    llm_factory: Callable[[str], LLMClient] | None = None,
) -> FastAPI:
    """`key_store`/`http`/`llm_factory`: thay kho key của hệ điều hành, `urllib` và OpenAI trong test."""
    store = key_store or make_key_store(settings)
    jobs = manager or JobManager(settings, key_store=store)
    voice = VoiceService(settings, store, http=http)
    voice_tracks = VoiceTrackJobs(settings, voice)
    if jobs.voice_runner is None:
        jobs.voice_runner = voice_tracks.run
    ks.drop_legacy_transport_key(store)
    transport = TransportKeys()
    extension_origin = f"chrome-extension://{settings.extension_id}" if settings.extension_id else None

    def require_extension_origin(request: Request) -> None:
        """D125: chỉ service worker của extension đã cấu hình.

        Có `Origin` → phải đúng origin extension. Chrome không gửi `Origin` cho GET/PUT/DELETE từ service worker có
        `host_permissions` (chỉ POST có), nên khi thiếu `Origin`: phải có header `X-Vietsub-Extension` = ID extension
        (trang web khác muốn gửi header này phải qua preflight CORS, bị chặn) và không phải request cùng origin với
        server (`Sec-Fetch-Site: same-origin`, tức trang `/dashboard`).
        """
        if extension_origin is None:
            log.warning("Từ chối %s %s: VIETSUB_EXTENSION_ID trống", request.method, request.url.path)
            raise ExtensionOriginError("extension_id_missing", EXTENSION_ID_MISSING)
        origin = request.headers.get("origin")
        if origin is not None:
            ok = origin == extension_origin
        else:
            ok = (request.headers.get(EXTENSION_HEADER) == settings.extension_id
                  and request.headers.get("sec-fetch-site") != "same-origin")
        if not ok:
            log.warning("Từ chối %s %s: Origin=%r, %s=%s, Sec-Fetch-Site=%r", request.method, request.url.path,
                        origin, EXTENSION_HEADER, "có" if request.headers.get(EXTENSION_HEADER) else "không có",
                        request.headers.get("sec-fetch-site"))
            raise ExtensionOriginError("forbidden_origin", FORBIDDEN_ORIGIN)

    def _provider(provider: str) -> str:
        if provider not in providers.PROVIDERS:
            raise HTTPException(status_code=404, detail=f"Không có dịch vụ {provider!r}")
        return provider

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        jobs.start()
        try:
            yield
        finally:
            await jobs.stop()

    app = FastAPI(title="vietsub", version=__version__, lifespan=lifespan)
    app.state.jobs = jobs
    app.state.key_store = store

    @app.exception_handler(ExtensionOriginError)
    async def origin_error(request: Request, exc: ExtensionOriginError) -> JSONResponse:
        return JSONResponse({"error": exc.code, "message": exc.message}, status_code=403)

    @app.exception_handler(KeyStoreError)
    async def key_store_error(request: Request, exc: KeyStoreError) -> JSONResponse:
        """D141: `key_store_unavailable` (không có kho) hoặc `key_store_error` (bị khoá, từ chối, báo lỗi)."""
        return JSONResponse({"error": exc.code, "message": str(exc)}, status_code=503)

    @app.exception_handler(SettingsWriteError)
    async def settings_write_error(request: Request, exc: SettingsWriteError) -> JSONResponse:
        """D212: không lưu được `settings.json`."""
        log.warning("%s", exc)
        return JSONResponse({"error": "settings_write_failed", "message": str(exc)}, status_code=500)

    @app.exception_handler(JobConflict)
    async def job_conflict(request: Request, exc: JobConflict) -> JSONResponse:
        return JSONResponse({"error": "busy", "message": str(exc)}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """422 không lặp lại giá trị đã gửi (`input`, `ctx`), để key gửi nhầm không bị trả về (D117)."""
        errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")}
                  for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)
    origins = [extension_origin] if extension_origin else []
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", EXTENSION_HEADER],
    )
    app.add_middleware(LoopbackHostMiddleware)  # thêm sau cùng = chạy trước CORS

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
                       message=job.message, code=job.code, cost_usd=job.cost_usd)

    @app.get("/subs/{video_id}")
    def get_subs(video_id: str) -> JSONResponse:
        _check_video_id(video_id)
        cache = VideoCache(settings.cache_dir, video_id)
        path = cache.step_path("cues")
        if not path.exists():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        # `stale_from` và `sid` bổ sung cho cache cũ chỉ có trong phản hồi; cues.json trên đĩa không đổi (D75, D132)
        data = read_json(path)
        if isinstance(data, dict) and "cues" in data:
            data = {**data, "cues": with_sentence_ids(cache, data["cues"])}
        return JSONResponse({**data, "stale_from": cache.stale_from(settings)})

    @app.get("/videos", response_model=VideoLibrary)
    def get_videos() -> VideoLibrary:
        def translating(video_id: str) -> bool:  # job tạo file giọng không phải "Đang dịch" (D193)
            job = jobs.active_job(video_id)
            return job is not None and job.kind != "voice_track"

        # chỉ đọc cache; trạng thái `running` lấy từ JobManager (D79)
        return list_videos(settings, active=translating)

    @app.get("/videos/{video_id}/files/{name}")
    def get_video_file(video_id: str, name: str) -> Response:
        _check_video_id(video_id)
        if name not in DOWNLOAD_MEDIA_TYPES:  # danh sách cố định: không đọc file nào khác (D84)
            raise HTTPException(status_code=404, detail=f"Không có file {name!r} để tải")
        cache = VideoCache(settings.cache_dir, video_id)
        if not cache.step_path("cues").is_file():
            raise HTTPException(status_code=404, detail="Video chưa có phụ đề")
        try:
            data = download_bytes(cache, name, settings.cue_max_chars_per_line)
        except Exception as exc:  # noqa: BLE001 — cues.json hỏng
            raise HTTPException(status_code=500, detail=f"Không đọc được {name}: {exc}") from exc
        if data is None:
            raise HTTPException(status_code=404, detail="Video chưa có file giọng, hoặc file đã cũ so với bản dịch")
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
            raise JobConflict(busy)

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
        job = jobs.submit_exclusive(JobSpec(kind="retranslate", video_id=video_id, ids=tuple(sorted(set(req.ids)))))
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

    # --- Key dịch vụ AI (D108, D109, D124, D125) ---------------------------------

    extension_only = [Depends(require_extension_origin)]

    def _openai_client(key: str) -> LLMClient:
        from vietsub.llm import OpenAILLM
        from vietsub.lookup import LOOKUP_TIMEOUT_SECONDS

        return OpenAILLM(key, timeout=LOOKUP_TIMEOUT_SECONDS, max_retries=0)

    lookup_client = llm_factory or _openai_client
    lookup_status = {"no_key": 400, "invalid_key": 502, "quota": 502, "rate_limit": 429,
                     "timeout": 504, "bad_response": 502}

    @app.post("/lookup", dependencies=extension_only)
    def post_lookup(req: LookupRequest) -> JSONResponse:
        """Tra từ (D110): key lấy theo kho key → `.env` ở mỗi lần tra; request không kèm key."""
        from vietsub.lookup import lookup

        key = ks.resolve(store, settings, "openai")
        try:
            result = lookup(req, api_key=key.get_secret_value() if key else None,
                            default_model=settings.translate_model, client_factory=lookup_client)
        except WordLookupError as exc:
            return JSONResponse({"error": exc.code, "message": str(exc)}, status_code=lookup_status[exc.code])
        return JSONResponse(result.model_dump())

    # --- Voice sub (add-voice-sub D154) -------------------------------------------

    voice_status = {"no_key": 400, "invalid_key": 502, "api_disabled": 502, "no_credit": 502, "rate_limit": 429,
                    "timeout": 504, "bad_response": 502}

    @app.post("/subs/{video_id}/voice", dependencies=extension_only)
    def post_voice(video_id: str, req: VoiceRequest) -> JSONResponse:
        _translated(video_id)
        try:
            result = voice.speak(video_id, req.sid)
        except SentenceNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except VoiceError as exc:
            return JSONResponse({"error": exc.code, "message": str(exc)}, status_code=voice_status[exc.code])
        return JSONResponse(result.model_dump())

    # --- File giọng Việt (add-voice-audio-file D192) --------------------------------

    def _track_quote(video_id: str) -> TrackQuote:
        _translated(video_id)
        try:
            return voice_tracks.quote(video_id)
        except SentenceNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/subs/{video_id}/voice-track", dependencies=extension_only, response_model=VoiceTrackView)
    def get_voice_track(video_id: str) -> VoiceTrackView:
        job = jobs.active_job(video_id)
        failed = jobs.last_error(video_id, "voice_track")
        return VoiceTrackView(**_track_quote(video_id).model_dump(),
                              job=job if job is not None and job.kind == "voice_track" else None,
                              last_error=TrackFailure(code=failed.code, message=failed.message) if failed else None)

    @app.post("/subs/{video_id}/voice-track", dependencies=extension_only, response_model=JobCreated)
    def post_voice_track(video_id: str, req: VoiceTrackRequest) -> JobCreated | JSONResponse:
        _translated(video_id)
        _not_busy(video_id)  # trước khi tính chi phí: đang dịch lại thì con số chưa ổn định
        quote = _track_quote(video_id)
        if quote.missing_chars > req.confirmed_chars:
            return JSONResponse({"error": "chars_changed", "message": (
                f"Bản dịch đã đổi: cần tạo giọng cho {quote.missing_chars} ký tự, nhiều hơn {req.confirmed_chars} ký tự "
                "đã xác nhận. Hãy xem lại chi phí.")}, status_code=409)
        job = jobs.submit_exclusive(JobSpec(kind="voice_track", video_id=video_id,
                                            confirmed_chars=req.confirmed_chars))
        return JobCreated(job_id=job.job_id, status=job.status)

    def _status(provider: str) -> dict[str, Any]:
        return ks.status(store, settings, provider).model_dump()

    key_provider = {env: name for name, env in ks.ENV_NAMES.items()}  # `whisper` dùng key của `openai` (D214)

    def _transcriber() -> dict[str, Any]:
        order = settings.transcribe_providers
        selected = load_transcriber(settings)
        return {"selected": selected, "order": effective_order(order, selected),
                "options": [{"name": n, "key_provider": key_provider[PROVIDER_KEY_ENV[n]]} for n in order]}

    @app.get("/keys", dependencies=extension_only)
    def get_keys() -> dict[str, Any]:
        return {"keys": [row.model_dump() for row in ks.status_all(store, settings)],
                "dedicated_python": ks.dedicated_python_status(),
                "key_store": {"label": store.label, "available": store.available},
                # model tra từ khi request không chỉ định (placeholder của ô model trong popup)
                "default_lookup_model": settings.translate_model,
                "transcriber": _transcriber()}

    @app.put("/transcriber", dependencies=extension_only)
    def put_transcriber(req: TranscriberRequest) -> dict[str, Any]:
        """Áp dụng cho job và lệnh dòng lệnh bắt đầu sau đó; dịch vụ chưa có key vẫn lưu được (D213)."""
        try:
            save_transcriber(settings, req.provider)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _transcriber()

    @app.get("/keys/public-key", dependencies=extension_only)
    def get_public_key() -> dict[str, str]:
        return {"public_key": transport.public_key_b64()}

    @app.put("/keys/{provider}", dependencies=extension_only)
    def put_key(provider: str, payload: EncryptedKey) -> dict[str, Any]:
        _provider(provider)
        try:
            key = transport.decrypt(provider, payload)
        except TransportError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        store.set(provider, key, now_iso())
        return _status(provider)

    @app.delete("/keys/{provider}", dependencies=extension_only)
    def delete_key(provider: str) -> dict[str, Any]:
        _provider(provider)
        store.delete(provider)
        return _status(provider)

    @app.post("/keys/{provider}/verify", dependencies=extension_only)
    def verify_key(provider: str) -> dict[str, Any]:
        _provider(provider)
        result = providers.verify(provider, ks.resolve(store, settings, provider), http=http)
        return {**result.model_dump(), "status": _status(provider)}

    return app
