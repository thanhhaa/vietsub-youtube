"""Đồng bộ dashboard lên Cloudflare R2 (add-cloud-dashboard D85–D90).

Mac là nơi duy nhất ghi: server đẩy `en.srt`, `vi.srt`, `cues.json`, file giọng `vi.ogg` (nếu có) của video và danh
sách video (`index.json`) thẳng vào bucket R2 qua S3 API. Worker trên `workers.dev` chỉ đọc bucket.

Bố cục object (D89):

    index.json                  danh sách video (như `GET /videos`) + `synced_at`
    videos/<video_id>/en.srt    Content-Type, Content-Disposition lưu kèm object
    videos/<video_id>/vi.srt
    videos/<video_id>/cues.json
    videos/<video_id>/vi.ogg    file giọng Việt; đẩy sau khi tạo xong và trong `vietsub push` (D195)

- Nội dung và header tính bằng đúng code của dashboard local (`list_videos`, `downloads.py`), nên file
  tải từ cloud giống file tải từ server local.
- Không bao giờ xoá object nào trên R2. Chỉ đọc cache, trừ `voice/pushed.json`: khoá của bản `vi.ogg` đã đẩy thành công.
  `index.json` chỉ nêu `vi.ogg` khi bản trên máy đúng là bản đó, vì một lần đẩy lỗi để lại trên R2 bản cũ hoặc không có
  gì (add-voice-audio-file D202).
- `sync_after_write`, `sync_voice_track` không bao giờ ném lỗi: đẩy thất bại chỉ ghi cảnh báo, job và cache không đổi.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from vietsub.cache import VideoCache, atomic_write_json, read_json
from vietsub.config import Settings
from vietsub.downloads import (
    DOWNLOAD_MEDIA_TYPES, VOICE_FILE, content_disposition, download_bytes, download_filename,
)
from vietsub.export import EXPORT_FILES
from vietsub.library import list_videos
from vietsub.voice import voice_dir
from vietsub.voice_track import fresh_track

log = logging.getLogger(__name__)

INDEX_KEY = "index.json"
INDEX_CONTENT_TYPE = "application/json"
_index_lock = threading.Lock()  # job dịch và job giọng chạy song song (add-voice-audio-file D193)

# Giới hạn thời gian của client S3 (D86).
CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 10
MAX_RETRIES = 1  # mất mạng: một lệnh ghi lỗi sau khoảng (10 + 10) × 2 = 40 giây


class ObjectStore(Protocol):
    """Nơi lưu object. Chỉ có `put`: đồng bộ không bao giờ đọc hay xoá (D87)."""

    def put(self, key: str, data: bytes, *, content_type: str,
            content_disposition: str | None = None) -> None: ...


def r2_endpoint(account_id: str) -> str:
    return f"https://{account_id}.r2.cloudflarestorage.com"


class R2Store:
    """Bucket R2 qua S3 API bằng `boto3` (D86). `boto3` chỉ được import khi tạo store."""

    def __init__(self, *, account_id: str, access_key_id: str, secret_access_key: str,
                 bucket: str) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        # credentials truyền tường minh: không đọc ~/.aws hay biến AWS_* (D86)
        session = boto3.session.Session(
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
        )
        self.client: Any = session.client(
            "s3",
            endpoint_url=r2_endpoint(account_id),
            region_name="auto",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=Config(
                connect_timeout=CONNECT_TIMEOUT_SECONDS,
                read_timeout=READ_TIMEOUT_SECONDS,
                retries={"max_attempts": MAX_RETRIES, "mode": "standard"},
            ),
        )

    def put(self, key: str, data: bytes, *, content_type: str,
            content_disposition: str | None = None) -> None:
        params: dict[str, Any] = {"Bucket": self.bucket, "Key": key, "Body": data,
                                  "ContentType": content_type}
        if content_disposition is not None:
            params["ContentDisposition"] = content_disposition
        self.client.put_object(**params)


def cloud_store(settings: Settings) -> ObjectStore | None:
    """Store R2 theo cấu hình; `None` khi đồng bộ đang tắt (thiếu một trong bốn biến, D95)."""
    if not settings.cloud_sync_enabled:
        return None
    assert settings.r2_account_id and settings.r2_access_key_id and settings.r2_bucket
    assert settings.r2_secret_access_key is not None
    return R2Store(
        account_id=settings.r2_account_id,
        access_key_id=settings.r2_access_key_id,
        secret_access_key=settings.r2_secret_access_key.get_secret_value(),
        bucket=settings.r2_bucket,
    )


def video_key(video_id: str, name: str) -> str:
    return f"videos/{video_id}/{name}"


def _pushed_path(cache: VideoCache) -> Path:
    return voice_dir(cache) / "pushed.json"


def _target(settings: Settings) -> str:
    """Nơi đã đẩy: đổi bucket thì bản đẩy trước không còn tính."""
    return f"{settings.r2_account_id}/{settings.r2_bucket}"


def _voice_pushed(settings: Settings, video_id: str) -> bool:
    """`vi.ogg` trên R2 đúng là bản đang có trên máy."""
    cache = VideoCache(settings.cache_dir, video_id)
    info = fresh_track(cache)
    try:
        return info is not None and read_json(_pushed_path(cache)) == {"key": info.key, "target": _target(settings)}
    except (OSError, ValueError):
        return False


def index_payload(settings: Settings) -> dict[str, Any]:
    """Danh sách video như `GET /videos`, tính từ cache lúc này, cộng `synced_at` (D90).

    `active` luôn `False`: danh sách là ảnh chụp, trên cloud không có "Đang dịch". Khác bản local ở một điểm: `vi.ogg`
    chỉ có khi đã đẩy đúng bản hiện tại (D202)."""
    payload = list_videos(settings, active=lambda _: False).model_dump(mode="json")
    for video in payload["videos"]:
        if VOICE_FILE in video["files"] and not _voice_pushed(settings, video["video_id"]):
            video["files"].remove(VOICE_FILE)
    payload["synced_at"] = datetime.now().astimezone().isoformat()
    return payload


def sync_index(settings: Settings, store: ObjectStore) -> None:
    """Ghi lại `index.json` từ cache. Tính và ghi là một bước, để danh sách cũ không ghi đè danh sách mới hơn."""
    with _index_lock:
        data = json.dumps(index_payload(settings), ensure_ascii=False).encode("utf-8")
        store.put(INDEX_KEY, data, content_type=INDEX_CONTENT_TYPE)


def _push(settings: Settings, video_id: str, store: ObjectStore, names: Sequence[str]) -> bool:
    """Đẩy các file `names`, bỏ qua file giọng chưa có hoặc đã cũ. Chưa có `cues.json` → `False`, không đẩy gì."""
    cache = VideoCache(settings.cache_dir, video_id)
    if not cache.step_path("cues").is_file():
        return False
    voice = fresh_track(cache) if VOICE_FILE in names else None
    # đọc đủ các file trước khi gửi: cues.json hỏng thì không đẩy file nào
    contents = {name: download_bytes(cache, name, settings.cue_max_chars_per_line) for name in names}
    try:
        title = cache.load_meta().title
    except Exception:  # noqa: BLE001 — meta.json hỏng chỉ làm mất tiêu đề trong tên file (như api.py)
        title = None
    for name, data in contents.items():
        if data is None:
            continue
        if name == VOICE_FILE:  # trước khi gửi: lỗi giữa chừng thì không biết R2 đang giữ bản nào
            _pushed_path(cache).unlink(missing_ok=True)
        store.put(video_key(video_id, name), data, content_type=DOWNLOAD_MEDIA_TYPES[name],
                  content_disposition=content_disposition(download_filename(title, video_id, name)))
        if name == VOICE_FILE and voice is not None and voice.bytes == len(data):
            atomic_write_json(_pushed_path(cache), {"key": voice.key, "target": _target(settings)})
    return True


def push_files(settings: Settings, video_id: str, store: ObjectStore) -> bool:
    """Đẩy ba file phụ đề, và file giọng nếu còn khớp (không ghi `index.json`), cho `vietsub push`."""
    return _push(settings, video_id, store, (*EXPORT_FILES, VOICE_FILE))


def sync_video(settings: Settings, video_id: str, store: ObjectStore) -> bool:
    """Đẩy ba file phụ đề rồi mới ghi `index.json`, nên danh sách không trỏ tới file chưa có (D90)."""
    pushed = _push(settings, video_id, store, EXPORT_FILES)
    sync_index(settings, store)
    return pushed


def _sync_voice(settings: Settings, video_id: str, store: ObjectStore) -> None:
    _push(settings, video_id, store, (VOICE_FILE,))
    sync_index(settings, store)


def sync_after_write(settings: Settings, video_id: str) -> None:
    """Gọi sau khi kết quả và `meta.json` của video đã ghi xong (D88)."""
    _sync_quietly(settings, video_id, "video", sync_video)


def sync_voice_track(settings: Settings, video_id: str) -> None:
    """Gọi sau khi tạo xong file giọng: đẩy `vi.ogg` rồi ghi lại `index.json` (D195)."""
    _sync_quietly(settings, video_id, "file giọng của video", _sync_voice)


def _sync_quietly(settings: Settings, video_id: str, what: str,
                  sync: Callable[[Settings, str, ObjectStore], object]) -> None:
    """Đồng bộ tắt → không làm gì. Mọi lỗi chỉ ghi cảnh báo kèm video và lý do; không bao giờ ném.

    Secret chỉ nằm trong `SecretStr` và client, không có trong thông điệp lỗi."""
    if not settings.cloud_sync_enabled:
        return
    try:
        store = cloud_store(settings)
        if store is not None:
            sync(settings, video_id, store)
    except Exception as exc:  # noqa: BLE001 — đồng bộ không được làm hỏng job (spec)
        log.warning("Không đồng bộ được %s %s lên Cloudflare R2 (chạy `vietsub push %s` để thử lại): %s: %s",
                    what, video_id, video_id, type(exc).__name__, exc)
