"""Danh sách video trong cache cho dashboard (add-video-dashboard D78–D81).

Chỉ đọc: không tạo, sửa hay xoá file nào trong cache, không tạo job, không gọi mạng.
Mọi giá trị lấy từ nơi phần còn lại của server đang dùng: `meta.json` (qua `Meta`),
`VideoCache.stale_from` và hàm `active` do API truyền vào (từ `JobManager`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from vietsub.cache import VideoCache, read_json
from vietsub.config import Settings
from vietsub.cost import load_pricing
from vietsub.downloads import available_files
from vietsub.ids import is_valid_video_id
from vietsub.models import Meta, TranscriptSource
from vietsub.voice import voice_cost

log = logging.getLogger(__name__)

VideoStatus = Literal["done", "running", "incomplete"]

YOUTUBE_WATCH_URL = "https://www.youtube.com/watch?v="


class VideoSummary(BaseModel):
    """Một video trong cache (spec "Thông tin từng video")."""

    video_id: str
    url: str
    title: str | None = None
    duration: float | None = None  # giây
    updated_at: datetime  # có múi giờ (D80)
    status: VideoStatus
    source: TranscriptSource | None = None
    cost_usd: float = 0.0  # dịch và chép lời
    voice_cost_usd: float = 0.0  # tạo giọng Việt, không nằm trong `cost_usd` (D203)
    review_open: int | None = None  # chỉ có khi đã có cues.json
    stale_from: str | None = None  # chỉ tính khi đã có cues.json (D81)
    files: list[str] = []  # file tải được qua /videos/{id}/files/{name}; rỗng khi chưa có cues.json (D84)


class VideoTotals(BaseModel):
    count: int = 0
    duration: float = 0.0  # tổng thời lượng đã biết, giây
    cost_usd: float = 0.0  # kể cả video dở dang


class VideoLibrary(BaseModel):
    videos: list[VideoSummary]
    totals: VideoTotals


def _load_meta(cache: VideoCache) -> Meta | None:
    """`Meta` của video; thiếu file, JSON hỏng hay sai schema → `None` (D78)."""
    if not cache.meta_path.is_file():
        return None
    try:
        return Meta.model_validate(read_json(cache.meta_path))
    except Exception as exc:  # noqa: BLE001 — một video hỏng không được làm hỏng cả danh sách
        log.warning("Bỏ qua meta.json không đọc được của video %s: %s", cache.video_id, exc)
        return None


def _mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone()


def _updated_at(cache: VideoCache) -> datetime:
    """mtime của `cues.json`, nếu không có thì `meta.json`, cuối cùng là thư mục (D80)."""
    for path in (cache.step_path("cues"), cache.meta_path):
        if path.is_file():
            return _mtime(path)
    return _mtime(cache.dir)


def list_videos(settings: Settings, *, active: Callable[[str], bool]) -> VideoLibrary:
    """Quét `settings.cache_dir`, mỗi thư mục con có tên là ID video hợp lệ là một mục.

    `active(video_id)` → `True` khi server đang có job chưa xong cho video (D79).
    """
    cache_dir = settings.cache_dir
    entries = sorted(cache_dir.iterdir()) if cache_dir.is_dir() else []
    prompts: dict[str, str] | None = None
    pricing = load_pricing()
    videos: list[VideoSummary] = []

    for entry in entries:
        if not entry.is_dir() or not is_valid_video_id(entry.name):
            continue
        cache = VideoCache(cache_dir, entry.name)
        meta = _load_meta(cache)
        has_cues = cache.step_path("cues").is_file()

        status: VideoStatus
        if active(cache.video_id):
            status = "running"
        elif has_cues:
            status = "done"
        else:
            status = "incomplete"

        review_open: int | None = None
        stale_from: str | None = None
        if has_cues:
            if prompts is None:  # đọc prompt một lần cho cả danh sách (D81)
                from vietsub.summary import summary_prompt_text
                from vietsub.translate import translate_prompt_text

                prompts = {
                    "summary_prompt": summary_prompt_text(),
                    "translate_prompt": translate_prompt_text(),
                }
            review_open = meta.review_open if meta is not None else None
            stale_from = cache.stale_from(settings, **prompts)

        videos.append(VideoSummary(
            video_id=cache.video_id,
            url=f"{YOUTUBE_WATCH_URL}{cache.video_id}",
            title=meta.title if meta is not None else None,
            duration=meta.duration if meta is not None else None,
            updated_at=_updated_at(cache),
            status=status,
            source=meta.source if meta is not None else None,
            cost_usd=meta.cost_usd if meta is not None else 0.0,
            voice_cost_usd=voice_cost(cache, pricing),
            review_open=review_open,
            stale_from=stale_from,
            files=available_files(cache) if has_cues else [],
        ))

    videos.sort(key=lambda v: v.updated_at, reverse=True)
    totals = VideoTotals(
        count=len(videos),
        duration=sum(v.duration for v in videos if v.duration is not None),
        cost_usd=sum(v.cost_usd for v in videos),
    )
    return VideoLibrary(videos=videos, totals=totals)
