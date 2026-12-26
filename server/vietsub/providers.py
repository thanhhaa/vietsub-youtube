"""Năm dịch vụ AI app đang dùng và request kiểm tra key (design D109, add-voice-sub D160).

Request kiểm tra là request đọc, không tạo job hay request tốn phí. Đã đối chiếu tài liệu chính thức
(2026-11-26):
- OpenAI `GET /v1/models`, `Authorization: Bearer <key>`; 401 = key sai; 429 với code
  `credit_balance_exhausted` (hoặc type `insufficient_quota`) = hết credit, 429 khác = giới hạn tốc độ.
- Deepgram `GET /v1/projects`, `Authorization: Token <key>` (tài liệu không ghi mã lỗi key sai; 401/403
  coi là key sai).
- Rev.ai `GET /speechtotext/v1/account`, `Authorization: Bearer <token>`; 401 = token sai. Không dựa
  vào `balance_seconds` (đã deprecated, luôn trả 0).
- AssemblyAI `GET /v2/transcript?limit=1`, `Authorization: <key>` (không có `Bearer`); 401 = key sai.
- Google Cloud Text-to-Speech `GET /v1/voices?languageCode=vi-VN`, `X-Goog-Api-Key: <key>`: chỉ đọc danh sách giọng.
  Lý do lỗi nằm ở `error.details[].reason` (xem `GOOGLE_REASONS`).

Gọi bằng `urllib` (`asr_base.http_request`) như các adapter ASR. Kết quả và thông báo không bao giờ
chứa key hay nội dung phản hồi của dịch vụ.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, SecretStr

from vietsub.asr_base import HttpRequest, HttpResponse, TransientError, http_request


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    key_kind: str
    check_url: str
    auth: Callable[[str], dict[str, str]]


PROVIDER_LIST: tuple[Provider, ...] = (
    Provider("openai", "OpenAI", "API key", "https://api.openai.com/v1/models",
             lambda key: {"Authorization": f"Bearer {key}"}),
    Provider("deepgram", "Deepgram", "API key", "https://api.deepgram.com/v1/projects",
             lambda key: {"Authorization": f"Token {key}"}),
    Provider("revai", "Rev.ai", "Access token", "https://api.rev.ai/speechtotext/v1/account",
             lambda key: {"Authorization": f"Bearer {key}"}),
    Provider("assemblyai", "AssemblyAI", "API key", "https://api.assemblyai.com/v2/transcript?limit=1",
             lambda key: {"Authorization": key}),
    # Key đi trong header, không trong URL, để không lọt vào log hay thông báo lỗi có URL.
    Provider("google", "Google Cloud", "API key",
             "https://texttospeech.googleapis.com/v1/voices?languageCode=vi-VN",
             lambda key: {"X-Goog-Api-Key": key}),
)
PROVIDERS: dict[str, Provider] = {p.id: p for p in PROVIDER_LIST}
PROVIDER_IDS: tuple[str, ...] = tuple(PROVIDERS)

VERIFY_TIMEOUT_SECONDS = 15.0
# Mã 429 nghĩa là hết credit / vượt hạn mức chi tiêu (không phải giới hạn tốc độ).
OPENAI_NO_CREDIT = frozenset({
    "credit_balance_exhausted", "insufficient_quota",
    "organization_spend_limit_exceeded", "project_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
})

Reason = Literal["ok", "no_key", "invalid_key", "api_disabled", "no_credit", "rate_limit", "network", "error"]

# `error.details[].reason` của Google (`google.rpc.ErrorInfo`) → lý do của app (add-voice-sub D160). `API_KEY_INVALID`
# đã đối chiếu với API thật (2026-12-24); hai tên kia CHƯA, khác thì chỉ sửa bảng này và `_google_reasons`.
GOOGLE_REASONS: dict[str, Reason] = {
    "API_KEY_INVALID": "invalid_key",
    "SERVICE_DISABLED": "api_disabled",
    "BILLING_DISABLED": "no_credit",
}

MESSAGES: dict[str, str] = {
    "ok": "Key hợp lệ.",
    "no_key": "Chưa có key.",
    "invalid_key": "Key sai hoặc đã bị thu hồi.",
    "api_disabled": "Dịch vụ chưa được bật cho tài khoản của key.",
    "no_credit": "Tài khoản hết credit hoặc vượt hạn mức chi tiêu.",
    "rate_limit": "Dịch vụ đang giới hạn tốc độ, thử lại sau ít phút.",
    "network": "Lỗi mạng, không kết nối được dịch vụ.",
}
# Thông báo riêng của một dịch vụ, khi câu chung không chỉ đúng chỗ cần sửa.
PROVIDER_MESSAGES: dict[tuple[str, str], str] = {
    ("google", "api_disabled"): "Dự án Google Cloud của key chưa bật Cloud Text-to-Speech API: vào APIs & Services → "
                                "Library, bật API này, chờ vài phút rồi thử lại.",
    ("google", "no_credit"): "Dự án Google Cloud của key chưa bật thanh toán (billing).",
}


class VerifyResult(BaseModel):
    provider: str
    valid: bool
    reason: Reason
    message: str


def label(provider: str) -> str:
    return PROVIDERS[provider].label


def _openai_error(resp: HttpResponse) -> tuple[str, str]:
    try:
        err = json.loads(resp.body.decode("utf-8", "replace")).get("error") or {}
    except (ValueError, AttributeError):
        err = {}
    if not isinstance(err, dict):
        return "", ""
    return str(err.get("code") or ""), str(err.get("type") or "")


def _google_reasons(resp: HttpResponse) -> list[str]:
    """Mọi `error.details[].reason` trong phản hồi lỗi; thân không đúng dạng → danh sách rỗng."""
    try:
        details = json.loads(resp.body.decode("utf-8", "replace"))["error"]["details"]
    except (ValueError, KeyError, TypeError):
        return []
    if not isinstance(details, list):
        return []
    return [d["reason"] for d in details if isinstance(d, dict) and isinstance(d.get("reason"), str)]


def classify(provider: str, resp: HttpResponse) -> Reason:
    """Lý do của một phản hồi HTTP, dùng cho mọi endpoint của dịch vụ (không chỉ request kiểm tra key)."""
    if 200 <= resp.status < 300:
        return "ok"
    if provider == "google":
        for name in _google_reasons(resp):
            if name in GOOGLE_REASONS:
                return GOOGLE_REASONS[name]
    if resp.status in (401, 403):
        return "invalid_key"
    if resp.status == 402:
        return "no_credit"
    if resp.status == 429:
        if provider == "openai":
            code, kind = _openai_error(resp)
            if code in OPENAI_NO_CREDIT or kind in OPENAI_NO_CREDIT:
                return "no_credit"
        return "rate_limit"
    return "error"


def reason_message(provider: str, reason: Reason, status: int | None = None) -> str:
    """Thông báo cho người dùng; không chứa key hay nội dung phản hồi của dịch vụ."""
    message = PROVIDER_MESSAGES.get((provider, reason)) or MESSAGES.get(reason)
    if message:
        return message
    return f"Dịch vụ trả lỗi HTTP {status}." if status is not None else "Dịch vụ trả lỗi."


def verify(provider: str, key: SecretStr | None, *, http: HttpRequest | None = None,
           timeout: float = VERIFY_TIMEOUT_SECONDS) -> VerifyResult:
    """Gửi request kiểm tra bằng `key`; không có key → `no_key` mà không gọi mạng."""
    spec = PROVIDERS[provider]
    if key is None:
        return VerifyResult(provider=provider, valid=False, reason="no_key", message=MESSAGES["no_key"])
    send = http or http_request
    try:
        resp = send("GET", spec.check_url, headers=spec.auth(key.get_secret_value()), timeout=timeout)
    except TransientError:
        return VerifyResult(provider=provider, valid=False, reason="network", message=MESSAGES["network"])
    except ValueError:  # key có ký tự không gửi được trong header
        return VerifyResult(provider=provider, valid=False, reason="invalid_key", message=MESSAGES["invalid_key"])
    reason = classify(provider, resp)
    return VerifyResult(provider=provider, valid=reason == "ok", reason=reason,
                        message=reason_message(provider, reason, resp.status))
