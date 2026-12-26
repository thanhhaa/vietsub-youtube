"""Phần chung của các dịch vụ transcription (add-transcribe-providers D96–D98, D104).

- Phân loại lỗi (D97): `ProviderUnavailable` → chuyển dịch vụ kế tiếp; `TransientError` → chờ rồi
  gọi lại (D98); `TranscriptionError` → dừng job.
- `http_request`: gọi REST bằng `urllib` của thư viện chuẩn. Lỗi mạng và quá thời gian chờ thành
  `TransientError`; mọi phản hồi HTTP (kể cả 3xx/4xx/5xx) được trả về để client tự phân loại. Không đi theo
  chuyển hướng: `urllib` gửi lại nguyên header chứa key sang địa chỉ mới.
- `with_retries`: backoff 5 s × 3 mỗi lần, tôn trọng `Retry-After`, có giới hạn số lần gọi.
"""

from __future__ import annotations

import email.utils
import http.client
import json
import logging
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, TypeVar

from vietsub.models import Segment, SkipReason

log = logging.getLogger(__name__)

T = TypeVar("T")

# File trong `audio/` do các dịch vụ mới ghi (D99) — `reset_audio_cache` xoá cùng part_NN.*.
PROVIDER_FILES: tuple[str, ...] = (
    "deepgram.json",
    "revai.json", "revai.job.json",
    "assemblyai.json", "assemblyai.job.json",
)

RETRY_BASE_SECONDS = 5.0
RETRY_FACTOR = 3.0


class TranscriptionError(RuntimeError):
    """Lỗi dừng hẳn job transcription (không chuyển dịch vụ, không gọi lại)."""


class ProviderUnavailable(Exception):
    """Dịch vụ không dùng được cho tài khoản này: thiếu key, sai key, hết credit (D97)."""

    def __init__(self, provider: str, reason: SkipReason, detail: str = "") -> None:
        self.provider = provider
        self.reason = reason
        self.detail = detail
        super().__init__(f"{provider}: {reason}" + (f" ({detail})" if detail else ""))


class TransientError(Exception):
    """Lỗi tạm thời: quá thời gian chờ, lỗi mạng, 5xx, 429 do gọi quá nhanh (D97)."""

    def __init__(self, detail: str, retry_after: float | None = None) -> None:
        self.detail = detail
        self.retry_after = retry_after
        super().__init__(detail)


# ---------------------------------------------------------------------------
# HTTP (D104)
# ---------------------------------------------------------------------------


@dataclass
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))

    def text(self, limit: int = 300) -> str:
        return self.body[:limit].decode("utf-8", "replace")

    def header(self, name: str) -> str | None:
        lower = name.lower()
        for key, value in self.headers.items():
            if key.lower() == lower:
                return value
        return None


Opener = Callable[..., Any]
HttpRequest = Callable[..., HttpResponse]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Không tạo request mới cho 3xx → `urllib` ném `HTTPError` mang mã 3xx."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_open_without_redirect: Opener = urllib.request.build_opener(_NoRedirect).open


def http_request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    timeout: float,
    opener: Opener | None = None,
) -> HttpResponse:
    """Gửi một request; trả status, header, body. Lỗi mạng/quá thời gian chờ → `TransientError`; key có ký tự không
    gửi được trong header (vd. xuống dòng) → `ValueError` không chứa key.

    3xx được trả về như mọi mã lỗi khác. `opener`: thay hàm mở kết nối trong test.
    """
    open_url = opener or _open_without_redirect
    req = urllib.request.Request(url, data=body, method=method, headers=dict(headers or {}))
    try:
        with open_url(req, timeout=timeout) as resp:
            return HttpResponse(resp.status, dict(resp.headers.items()), resp.read())
    except urllib.error.HTTPError as exc:
        payload = exc.read() if exc.fp is not None else b""
        return HttpResponse(exc.code, dict(exc.headers.items()) if exc.headers else {}, payload)
    except (TimeoutError, socket.timeout) as exc:
        raise TransientError(f"quá thời gian chờ {timeout:g} s ({method} {_short(url)})") from exc
    except urllib.error.URLError as exc:
        raise TransientError(f"lỗi mạng: {exc.reason} ({method} {_short(url)})") from exc
    except (ConnectionError, http.client.HTTPException, OSError) as exc:
        raise TransientError(f"lỗi mạng: {exc} ({method} {_short(url)})") from exc
    except ValueError:
        # `http.client` ghi nguyên giá trị header (có key, đã escape nên `redact` không nhận ra) vào thông báo
        raise ValueError(f"key có ký tự không hợp lệ, vd. xuống dòng ({method} {_short(url)})") from None


def _short(url: str) -> str:
    return url.split("?", 1)[0]


def retry_after_seconds(resp: HttpResponse, now: Callable[[], float] = time.time) -> float | None:
    """Giá trị `Retry-After` (giây hoặc ngày giờ HTTP); không có/không đọc được → `None`."""
    value = resp.header("Retry-After")
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - now())


def transient_for_status(provider: str, resp: HttpResponse) -> TransientError | None:
    """429 và 5xx là lỗi tạm thời (D97); mã khác → `None` để client tự phân loại."""
    if resp.status == 429 or resp.status >= 500:
        return TransientError(f"{provider} HTTP {resp.status}: {resp.text()}",
                              retry_after=retry_after_seconds(resp))
    return None


# ---------------------------------------------------------------------------
# Gọi lại (D98)
# ---------------------------------------------------------------------------


def with_retries(
    call: Callable[[], T],
    *,
    provider: str,
    max_attempts: int,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Gọi `call`; gặp `TransientError` thì chờ 5 s, 15 s, 45 s… (ít nhất bằng `Retry-After`) rồi
    gọi lại, tối đa `max_attempts` lần. Lỗi khác đi thẳng ra ngoài. Vượt giới hạn →
    `TranscriptionError` nêu dịch vụ và lỗi cuối."""
    last: TransientError | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return call()
        except TransientError as exc:
            last = exc
            if attempt == max_attempts:
                break
            delay = RETRY_BASE_SECONDS * RETRY_FACTOR ** (attempt - 1)
            if exc.retry_after is not None:
                delay = max(delay, exc.retry_after)
            log.warning("%s: lỗi tạm thời (%s) — chờ %.0f s rồi gọi lại (lần %d/%d).",
                        provider, exc.detail, delay, attempt + 1, max_attempts)
            sleep(delay)
    raise TranscriptionError(
        f"{provider}: vẫn lỗi tạm thời sau {max_attempts} lần gọi — lỗi cuối: {last}"
    )


# ---------------------------------------------------------------------------
# Giao diện dịch vụ (D96)
# ---------------------------------------------------------------------------


@dataclass
class ProviderContext:
    """Thông tin một lần chép lời video, dùng chung cho mọi dịch vụ."""

    audio_dir: Path
    title: str | None = None
    on_progress: Callable[[float], None] | None = None


@dataclass
class ProviderResult:
    name: str               # "<provider>/<model>", ghi vào `meta.transcriber`
    segments: list[Segment]  # timestamp theo toàn video, có `words`
    billed_seconds: float


class TranscribeProvider(Protocol):
    name: str  # tên dịch vụ trong `VIETSUB_TRANSCRIBE_PROVIDERS`

    def transcribe(self, full_audio: Path, ctx: ProviderContext) -> ProviderResult: ...
