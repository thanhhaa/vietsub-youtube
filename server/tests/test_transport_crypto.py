"""Mã hoá key trên đường từ popup tới server (task 4.2, design D124).

`encrypt_like_webcrypto` làm đúng các bước của `popup-keys.js` (Web Crypto), nhưng bằng `cryptography`.
"""

from __future__ import annotations

import base64
import json
import os
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from vietsub.transport_crypto import OAEP, EncryptedKey, TransportError, TransportKeys

KEY = "sk-proj-AbCdEf123456"


def encrypt_like_webcrypto(public_b64: str, plain: dict[str, object]) -> EncryptedKey:
    public = serialization.load_der_public_key(base64.b64decode(public_b64))
    assert isinstance(public, rsa.RSAPublicKey)
    aes_key = AESGCM.generate_key(bit_length=256)
    iv = os.urandom(12)
    ciphertext = AESGCM(aes_key).encrypt(iv, json.dumps(plain).encode("utf-8"), None)
    wrapped = public.encrypt(aes_key, OAEP)
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return EncryptedKey(wrapped_key=b64(wrapped), iv=b64(iv), ciphertext=b64(ciphertext))


@pytest.fixture(scope="module")
def keys() -> TransportKeys:
    return TransportKeys()  # tạo RSA 3072 một lần cho cả module


def now_ms() -> int:
    return int(time.time() * 1000)


def test_roundtrip(keys: TransportKeys) -> None:
    payload = encrypt_like_webcrypto(keys.public_key_b64(), {"provider": "openai", "key": KEY, "ts": now_ms()})
    assert KEY not in payload.model_dump_json()
    assert keys.decrypt("openai", payload).get_secret_value() == KEY


def test_key_is_created_once_per_instance(keys: TransportKeys) -> None:
    """D138: cùng instance giữ một khoá; mỗi lần chạy (instance khác) có khoá mới."""
    first = keys.public_key_b64()
    assert keys.public_key_b64() == first
    assert TransportKeys().public_key_b64() != first
    public = serialization.load_der_public_key(base64.b64decode(first))
    assert isinstance(public, rsa.RSAPublicKey) and public.key_size == 3072


def test_payload_of_previous_run_rejected(keys: TransportKeys) -> None:
    """Scenario "Server khởi động lại": payload mã hoá bằng public key cũ không giải mã được."""
    payload = encrypt_like_webcrypto(keys.public_key_b64(), {"provider": "openai", "key": KEY, "ts": now_ms()})
    with pytest.raises(TransportError) as info:
        TransportKeys().decrypt("openai", payload)
    assert KEY not in str(info.value)


@pytest.mark.parametrize("field", ["wrapped_key", "iv", "ciphertext"])
def test_one_byte_changed_is_rejected(keys: TransportKeys, field: str) -> None:
    """Scenario "Payload hỏng"."""
    payload = encrypt_like_webcrypto(keys.public_key_b64(), {"provider": "openai", "key": KEY, "ts": now_ms()})
    raw = bytearray(base64.b64decode(getattr(payload, field)))
    raw[len(raw) // 2] ^= 0x01
    broken = payload.model_copy(update={field: base64.b64encode(bytes(raw)).decode("ascii")})
    with pytest.raises(TransportError) as info:
        keys.decrypt("openai", broken)
    message = str(info.value)
    assert KEY not in message and getattr(broken, field) not in message


def test_old_timestamp_rejected(keys: TransportKeys) -> None:
    payload = encrypt_like_webcrypto(keys.public_key_b64(),
                                     {"provider": "openai", "key": KEY, "ts": now_ms() - 10 * 60 * 1000})
    with pytest.raises(TransportError, match="hết hạn"):
        keys.decrypt("openai", payload)


def test_provider_mismatch_rejected(keys: TransportKeys) -> None:
    payload = encrypt_like_webcrypto(keys.public_key_b64(), {"provider": "deepgram", "key": KEY, "ts": now_ms()})
    with pytest.raises(TransportError):
        keys.decrypt("openai", payload)


def test_not_base64_rejected(keys: TransportKeys) -> None:
    with pytest.raises(TransportError):
        keys.decrypt("openai", EncryptedKey(wrapped_key="***", iv="AAAA", ciphertext="AAAA"))


def test_extra_fields_in_plain_rejected(keys: TransportKeys) -> None:
    payload = encrypt_like_webcrypto(keys.public_key_b64(),
                                     {"provider": "openai", "key": KEY, "ts": now_ms(), "x": 1})
    with pytest.raises(TransportError):
        keys.decrypt("openai", payload)
