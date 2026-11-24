"""Đồng bộ dashboard lên Cloudflare R2 (add-cloud-dashboard D85–D90).

Mac là nơi duy nhất ghi: server đẩy `en.srt`, `vi.srt`, `cues.json` của video và danh sách video
(`index.json`) thẳng vào bucket R2 qua S3 API. Worker trên `workers.dev` chỉ đọc bucket.

Bố cục object (D89):

    index.json                  danh sách video (như `GET /videos`) + `synced_at`
    videos/<video_id>/en.srt    Content-Type, Content-Disposition lưu kèm object
    videos/<video_id>/vi.srt
    videos/<video_id>/cues.json

- Nội dung và header tính bằng đúng code của dashboard local (`list_videos`, `file_bytes`,
  `downloads.py`), nên file tải từ cloud giống file tải từ server local.
- Chỉ đọc cache, không bao giờ xoá object nào trên R2.
- `sync_after_write` không bao giờ ném lỗi: đẩy thất bại chỉ ghi cảnh báo, job và cache không đổi.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Protocol

from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.downloads import DOWNLOAD_MEDIA_TYPES, content_disposition, download_filename
from vietsub.export import EXPORT_FILES, file_bytes
from vietsub.library import list_videos

log = logging.getLogger(__name__)

INDEX_KEY = "index.json"
INDEX_CONTENT_TYPE = "application/json"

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


def index_payload(settings: Settings) -> dict[str, Any]:
    """Danh sách video như `GET /videos`, tính từ cache lúc này, cộng `synced_at` (D90).

    `active` luôn `False`: danh sách là ảnh chụp, trên cloud không có "Đang dịch"."""
    payload = list_videos(settings, active=lambda _: False).model_dump(mode="json")
    payload["synced_at"] = datetime.now().astimezone().isoformat()
    return payload


def sync_index(settings: Settings, store: ObjectStore) -> None:
    """Ghi lại `index.json` từ cache."""
    data = json.dumps(index_payload(settings), ensure_ascii=False).encode("utf-8")
    store.put(INDEX_KEY, data, content_type=INDEX_CONTENT_TYPE)


def push_files(settings: Settings, video_id: str, store: ObjectStore) -> bool:
    """Đẩy ba file của video (không ghi `index.json`). Chưa có `cues.json` → `False`, không đẩy gì."""
    cache = VideoCache(settings.cache_dir, video_id)
    if not cache.step_path("cues").is_file():
        return False
    # đọc đủ ba file trước khi gửi: cues.json hỏng thì không đẩy file nào
    contents = {name: file_bytes(cache, name, settings.cue_max_chars_per_line)
                for name in EXPORT_FILES}
    try:
        title = cache.load_meta().title
    except Exception:  # noqa: BLE001 — meta.json hỏng chỉ làm mất tiêu đề trong tên file (như api.py)
        title = None
    for name, data in contents.items():
        store.put(video_key(video_id, name), data, content_type=DOWNLOAD_MEDIA_TYPES[name],
                  content_disposition=content_disposition(download_filename(title, video_id, name)))
    return True


def sync_video(settings: Settings, video_id: str, store: ObjectStore) -> bool:
    """Đẩy ba file của video rồi mới ghi `index.json`, nên danh sách không trỏ tới file chưa có (D90)."""
    pushed = push_files(settings, video_id, store)
    sync_index(settings, store)
    return pushed


def sync_after_write(settings: Settings, video_id: str) -> None:
    """Gọi sau khi kết quả và `meta.json` của video đã ghi xong (D88).

    Đồng bộ tắt → không làm gì. Mọi lỗi chỉ ghi cảnh báo kèm video và lý do; không bao giờ ném.
    Secret chỉ nằm trong `SecretStr` và client, không có trong thông điệp lỗi."""
    if not settings.cloud_sync_enabled:
        return
    try:
        store = cloud_store(settings)
        if store is not None:
            sync_video(settings, video_id, store)
    except Exception as exc:  # noqa: BLE001 — đồng bộ không được làm hỏng job (spec)
        log.warning("Không đồng bộ được video %s lên Cloudflare R2: %s: %s",
                    video_id, type(exc).__name__, exc)
