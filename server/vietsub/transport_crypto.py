"""Giải mã key gửi từ popup (design D124).

Cặp khoá RSA 3072 bit của server chỉ nằm trong bộ nhớ, tạo mới mỗi lần server chạy (D138): nó chỉ bảo vệ
đường popup → server trong vài mili giây, không mã hoá dữ liệu nào được cất. Payload mã hoá bằng khoá của lần
chạy trước bị từ chối; popup lấy public key mới ở mỗi lần "Lưu". Public key xuất dạng SPKI DER base64 cho Web Crypto `importKey("spki", …)`. Popup mã hoá lai:
- `{provider, key, ts}` (JSON, `ts` = `Date.now()` tính bằng ms) mã hoá bằng AES-GCM 256, IV 12 byte;
  Web Crypto trả `ciphertext || tag` (tag 16 byte), đúng định dạng `AESGCM.decrypt` cần;
- khoá AES thô (32 byte) bọc bằng RSA-OAEP, MGF1 + SHA-256, không label.

Lỗi giải mã chỉ có thông báo chung, không bao giờ chứa payload hay key.
"""

from __future__ import annotations

import base64
import binascii
import json
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, ConfigDict, SecretStr

RSA_BITS = 3072
MAX_SKEW_MS = 5 * 60 * 1000  # chặn phát lại: `ts` lệch quá 5 phút bị từ chối
OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


class TransportError(ValueError):
    """Payload không dùng được. Thông báo cố định, không chứa dữ liệu của request."""


class EncryptedKey(BaseModel):
    """Body của `PUT /keys/{provider}`: ba chuỗi base64."""

    model_config = ConfigDict(extra="forbid")

    wrapped_key: str
    iv: str
    ciphertext: str


class _Plain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    key: str
    ts: int


def _b64(value: str, *, length: int | None = None) -> bytes:
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise TransportError("Payload không hợp lệ.") from None
    if length is not None and len(raw) != length:
        raise TransportError("Payload không hợp lệ.")
    return raw


class TransportKeys:
    """Cặp khoá vận chuyển: tạo khi được hỏi lần đầu, chỉ giữ trong bộ nhớ của instance này (D138)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._private: rsa.RSAPrivateKey | None = None

    def private_key(self) -> rsa.RSAPrivateKey:
        with self._lock:
            if self._private is None:
                self._private = rsa.generate_private_key(public_exponent=65537, key_size=RSA_BITS)
            return self._private

    def public_key_b64(self) -> str:
        der = self.private_key().public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return base64.b64encode(der).decode("ascii")

    def decrypt(self, provider: str, payload: EncryptedKey, *, now_ms: int | None = None) -> SecretStr:
        """Key gốc trong payload. Sai định dạng, sai tag, `provider` lệch, `ts` lệch quá 5 phút → lỗi."""
        wrapped = _b64(payload.wrapped_key)
        iv = _b64(payload.iv, length=12)
        ciphertext = _b64(payload.ciphertext)
        try:
            aes_key = self.private_key().decrypt(wrapped, OAEP)
            if len(aes_key) != 32:
                raise TransportError("Payload không hợp lệ.")
            plain = AESGCM(aes_key).decrypt(iv, ciphertext, None)
        except (ValueError, InvalidTag):
            raise TransportError("Payload không giải mã được.") from None
        try:
            data = _Plain.model_validate(json.loads(plain.decode("utf-8")))
        except (ValueError, UnicodeDecodeError):
            raise TransportError("Payload không hợp lệ.") from None
        if data.provider != provider:
            raise TransportError("Payload không dành cho dịch vụ này.")
        now = int(time.time() * 1000) if now_ms is None else now_ms
        if abs(now - data.ts) > MAX_SKEW_MS:
            raise TransportError("Payload đã hết hạn, hãy lưu lại.")
        key = data.key.strip()
        if not key:
            raise TransportError("Key rỗng.")
        return SecretStr(key)
