"""Voice sub: đọc bản dịch bằng Google Cloud Text-to-Speech (add-voice-sub D153–D156, D161, D162).

    <cache_dir>/<video_id>/voice/
      <sha256>.ogg   — giọng của một câu, tên theo phiên bản + giọng + định dạng + chữ được đọc
      usage.json     — {"chars": số ký tự đã gửi thành công}

Thư mục này nằm ngoài pipeline: không thuộc `STEPS`, không ảnh hưởng `stale_from` hay `force`. Một câu lấy chữ từ
`cues.json`, bỏ tiếng động và nhãn người nói, rồi tìm trong cache trước khi gọi dịch vụ. Lỗi đổi thành mã
`ErrorCode`; thông báo và log không bao giờ chứa key.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import threading
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, SecretStr, StrictInt

from vietsub.asr_base import HttpRequest, HttpResponse, TransientError, http_request
from vietsub.cache import VideoCache, atomic_write_json, read_json, sha256_text
from vietsub.config import Settings
from vietsub.cost import Pricing, load_pricing, speech_cost
from vietsub.export import _atomic_write_bytes
from vietsub.key_store import ENV_NAMES, KeyStore, missing_key_message, redact, resolve
from vietsub.providers import PROVIDERS, classify, reason_message
from vietsub.resegment import with_sentence_ids

log = logging.getLogger(__name__)

# --- Phần phụ thuộc Google ---------------------------------------------------------------------------
# Đã đối chiếu với API thật 2026-12-24 (task 1.1): `OGG_OPUS` với Chirp 3 HD chạy được, khoảng 4 KB mỗi giây.
VOICE_NAME = "vi-VN-Chirp3-HD-Achernar"  # hằng số, không cấu hình được (D162)
LANGUAGE_CODE = "vi-VN"
AUDIO_ENCODING = "OGG_OPUS"
AUDIO_MIME = "audio/ogg"
AUDIO_SUFFIX = ".ogg"
SYNTHESIZE_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
PRICE_KEY = "google/chirp3-hd"  # mục `speech` của pricing.yaml


def _synthesize_body(text: str) -> bytes:
    return json.dumps({
        "input": {"text": text},
        "voice": {"languageCode": LANGUAGE_CODE, "name": VOICE_NAME},
        "audioConfig": {"audioEncoding": AUDIO_ENCODING},
    }, ensure_ascii=False).encode("utf-8")


def _decode_audio(resp: HttpResponse) -> bytes | None:
    """Audio trong phản hồi 200; thân không đúng dạng hoặc audio rỗng → `None`."""
    try:
        return base64.b64decode(resp.json()["audioContent"], validate=True) or None
    except (ValueError, KeyError, TypeError, binascii.Error):
        return None


def _error_detail(resp: HttpResponse) -> str:
    """`error.message` của Google, chỉ để ghi log (người gọi phải che key)."""
    try:
        return str(resp.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return ""


# --- Cache, thời gian chờ, lỗi ------------------------------------------------------------------------
CACHE_VERSION = 1  # tăng khi muốn bỏ mọi giọng đã tạo
TIMEOUT_SECONDS = 20.0
MAX_ATTEMPTS = 2  # thử lại đúng một lần, không chờ (D161)

ErrorCode = Literal["no_key", "invalid_key", "api_disabled", "no_credit", "rate_limit", "timeout", "bad_response"]

_INVALID_KEY = (f"Key Google Cloud sai hoặc đã bị thu hồi: nhập lại ở tab \"Dịch vụ AI\" trong popup "
                f"hoặc sửa {ENV_NAMES['google']} trong server/.env.")
_TIMEOUT = f"Google Cloud không trả lời kịp (quá {TIMEOUT_SECONDS:g} giây) hoặc lỗi mạng."


class VoiceError(RuntimeError):
    """Không tạo được giọng; `code` là mã trả cho extension."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: ErrorCode = code


class SentenceNotFound(LookupError):
    """Video chưa có phụ đề, hoặc phụ đề không có câu được hỏi."""


class VoiceRequest(BaseModel):
    """Chỉ có số thứ tự câu: endpoint không đọc được văn bản tuỳ ý (D154)."""

    model_config = ConfigDict(extra="forbid")

    sid: StrictInt


class VoiceUsage(BaseModel):
    chars: int
    cost_usd: float


class VoiceResult(BaseModel):
    sid: int
    mime: str
    audio: str | None  # base64; `None` khi câu không có lời
    cached: bool
    usage: VoiceUsage


# --- Chữ của câu (D153) --------------------------------------------------------------------------------


def sentence_text(cache: VideoCache, sid: int) -> str:
    """Chữ tiếng Việt của câu `sid`: `vi` của các cue cùng câu, theo thứ tự trong `cues.json`."""
    try:
        data = read_json(cache.step_path("cues"))
    except FileNotFoundError:
        raise SentenceNotFound("Video chưa có phụ đề") from None
    except (OSError, ValueError) as exc:
        log.warning("Không đọc được cues.json của %s: %s", cache.video_id, type(exc).__name__)
        raise SentenceNotFound("Không đọc được phụ đề của video") from None
    cues = with_sentence_ids(cache, data.get("cues") if isinstance(data, dict) else None)
    parts = [str(c.get("vi") or "") for c in cues if isinstance(c, dict) and c.get("sid") == sid] \
        if isinstance(cues, list) else []
    if not parts:
        raise SentenceNotFound(f"Phụ đề không có câu {sid}")
    return " ".join(" ".join(parts).split())


# Chỗ một lượt nói có thể bắt đầu: đầu câu, sau tiếng động đã bỏ ("\n"), sau dấu kết câu hoặc gạch ngang.
_TURN = re.compile(r"^|\n *|[.?!…][\"”’»)]* |(?:--|[—–]) *|(?<!\S)- ")
_BRACKET = re.compile(r"(?<!\w)\[([^\[\]]*)\]")
_PAREN_LABEL = re.compile(r"\(([^()]{1,60})\):? *")
_COLON_LABEL = re.compile(r"([^\s:()]+(?: [^\s:()]+){0,4}):(?=\s|$) *")
_TWO_LETTERS = re.compile(r"[^\W\d_]{2}")
# Viết hoa toàn bộ kèm dấu hai chấm nhưng là lời nói, không phải tên người nói.
_NOT_SPEAKERS = frozenset({"LƯU Ý", "CHÚ Ý", "VÍ DỤ", "CẢNH BÁO", "KẾT LUẬN", "TÓM LẠI"})
_INITIAL_OR_TITLE = re.compile(r"[A-Z]\.|(?:DR|MR|MRS|MS|PROF)\.?")
# "API:", "CUDA:" cũng viết hoa toàn bộ; nhãn một từ ngắn hơn mức này không phân biệt được nên giữ lại.
_MIN_SINGLE_LABEL = 5


def _drop_sound(m: re.Match[str]) -> str:
    # "[i] [j]" là chỉ số được đọc trong bài giảng lập trình, không phải tiếng động
    return "\n" if _TWO_LETTERS.search(m.group(1)) else m.group(0)


def _has_vowel(word: str) -> bool:
    return any(ch in "AEIOUY" for ch in unicodedata.normalize("NFD", word))


def _is_colon_label(label: str) -> bool:
    """Tên người nói viết hoa toàn bộ: "SARA BEERY", "NGƯỜI NÓI 2"; không phải "API", "HTTP API", "Lưu ý"."""
    if label in _NOT_SPEAKERS:
        return False
    names: list[str] = []
    for word in label.split(" "):
        if word.isdigit() or word == "&":
            continue
        if _INITIAL_OR_TITLE.fullmatch(word):
            names.append(word)
            continue
        bare = re.sub(r"['’\-]", "", word)
        if not bare or not all(ch.isalpha() and ch.isupper() for ch in bare):
            return False  # gồm cả "Ừ." trong "Ừ. SARA BEERY:": đó là lời nói, nhãn bắt đầu sau dấu chấm
        if len(bare) > 1 and not _has_vowel(bare):
            return False  # HTTP, GPT… là từ viết tắt, không phải tên
        names.append(bare)
    return len(names) > 1 or (len(names) == 1 and len(names[0]) >= _MIN_SINGLE_LABEL)


def _is_paren_label(label: str) -> bool:
    """1–3 từ đều viết hoa chữ đầu: "(Sami)", không phải "(ví dụ)" hay "(A)"."""
    words = label.split()
    return 1 <= len(words) <= 3 and all(w[0].isupper() for w in words) and _TWO_LETTERS.search(label) is not None


def _find_label(text: str) -> tuple[int, int] | None:
    """Vị trí nhãn người nói đầu tiên đứng ở đầu một lượt nói."""
    for turn in _TURN.finditer(text):
        for pattern, is_label in ((_PAREN_LABEL, _is_paren_label), (_COLON_LABEL, _is_colon_label)):
            m = pattern.match(text, turn.end())
            if m and is_label(m.group(1)):
                return m.span()
    return None


def spoken_text(text: str) -> str | None:
    """Phần lời nói của câu: bỏ tiếng động trong ngoặc vuông và nhãn người nói. Không còn chữ nào → `None`."""
    out = _BRACKET.sub(_drop_sound, " ".join(unicodedata.normalize("NFC", text).split()))
    while (span := _find_label(out)) is not None:
        out = out[:span[0]] + out[span[1]:]
    out = re.sub(r"(?<=\S) *\n[ \n]*(?=[.,;:!?…])", "", out)  # "rồi [CƯỜI]." → "rồi."
    out = " ".join(out.split())
    return out if any(ch.isalnum() for ch in out) else None


# --- Gọi dịch vụ (D161) --------------------------------------------------------------------------------


def synthesize(text: str, key: SecretStr, *, settings: Settings, http: HttpRequest) -> bytes:
    """Audio của `text`. Lỗi mạng, quá giờ và 5xx được thử lại một lần; mọi lỗi thành `VoiceError`."""
    headers = {"Content-Type": "application/json", **PROVIDERS["google"].auth(key.get_secret_value())}
    resp: HttpResponse | None = None
    for _ in range(MAX_ATTEMPTS):
        try:
            resp = http("POST", SYNTHESIZE_URL, headers=headers, body=_synthesize_body(text), timeout=TIMEOUT_SECONDS)
        except TransientError:
            resp = None
            continue
        except ValueError:
            # key có ký tự không gửi được trong header (xem `http_request`)
            log.warning("Tạo giọng lỗi (invalid_key): key có ký tự không hợp lệ")
            raise VoiceError("invalid_key", _INVALID_KEY) from None
        if resp.status < 500:
            break
    if resp is None:
        log.warning("Tạo giọng lỗi (timeout)")
        raise VoiceError("timeout", _TIMEOUT)
    reason = classify("google", resp) if resp.status < 500 else "error"
    if reason == "ok":
        audio = _decode_audio(resp)
        if audio is not None:
            return audio
        log.warning("Tạo giọng lỗi (bad_response): phản hồi HTTP %s không có audio", resp.status)
        raise VoiceError("bad_response", "Google Cloud trả kết quả không đúng dạng.")
    with_key = settings.model_copy(update={"google_tts_api_key": key})
    log.warning("Tạo giọng lỗi (%s): HTTP %s %s", reason, resp.status, redact(_error_detail(resp), with_key)[:300])
    if reason == "invalid_key":
        raise VoiceError("invalid_key", _INVALID_KEY)
    if reason == "rate_limit":
        raise VoiceError("rate_limit", "Google Cloud đang giới hạn tốc độ, thử lại sau ít phút.")
    if reason == "api_disabled" or reason == "no_credit":
        raise VoiceError(reason, reason_message("google", reason))
    raise VoiceError("bad_response", f"Google Cloud trả lỗi HTTP {resp.status}.")


# --- Cache và lượng dùng (D155) ------------------------------------------------------------------------


class KeyedLocks:
    """Khoá theo tên, dùng giữa các thread; khoá không còn ai giữ hay chờ thì được bỏ."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, tuple[threading.Lock, int]] = {}

    def __len__(self) -> int:
        return len(self._locks)

    @contextmanager
    def hold(self, name: str) -> Iterator[None]:
        with self._guard:
            lock, users = self._locks.get(name, (threading.Lock(), 0))
            self._locks[name] = (lock, users + 1)
        try:
            with lock:
                yield
        finally:
            with self._guard:
                users = self._locks[name][1] - 1
                if users:
                    self._locks[name] = (lock, users)
                else:
                    del self._locks[name]


def voice_dir(cache: VideoCache) -> Path:
    return cache.path("voice")


def audio_path(cache: VideoCache, text: str) -> Path:
    digest = sha256_text("|".join((str(CACHE_VERSION), VOICE_NAME, AUDIO_ENCODING, text)))
    return voice_dir(cache) / f"{digest}{AUDIO_SUFFIX}"


def read_chars(cache: VideoCache) -> int:
    """Số ký tự đã gửi thành công của video; `usage.json` thiếu hoặc hỏng → 0."""
    try:
        data: Any = read_json(voice_dir(cache) / "usage.json")
    except (OSError, ValueError):
        return 0
    chars = data.get("chars") if isinstance(data, dict) else None
    return chars if type(chars) is int and chars > 0 else 0


def voice_cost(cache: VideoCache, pricing: Pricing) -> float:
    """Chi phí ước tính (USD) của mọi ký tự đã gửi cho video, cả lúc nghe Voice sub lẫn lúc tạo file giọng."""
    return round(speech_cost(read_chars(cache), PRICE_KEY, pricing), 6)


class VoiceService:
    """Giữ khoá cho cả vòng đời server; an toàn khi nhiều thread cùng gọi `speak`."""

    def __init__(self, settings: Settings, store: KeyStore, *, http: HttpRequest | None = None,
                 pricing: Pricing | None = None) -> None:
        self._settings = settings
        self._store = store
        self._http = http or http_request
        self._pricing = pricing or load_pricing()
        self._audio_locks = KeyedLocks()
        self._usage_lock = threading.Lock()

    def speak(self, video_id: str, sid: int) -> VoiceResult:
        """Giọng của câu `sid`: từ cache, hoặc tạo mới. `SentenceNotFound` / `VoiceError` khi không được."""
        cache = VideoCache(self._settings.cache_dir, video_id)
        text = spoken_text(sentence_text(cache, sid))
        if text is None:
            return self._result(cache, sid, None, cached=False)
        path = audio_path(cache, text)
        with self._audio_locks.hold(str(path)):  # request trùng chờ ở đây rồi lấy từ cache
            audio = path.read_bytes() if path.is_file() else b""
            if audio:
                return self._result(cache, sid, audio, cached=True)
            key = resolve(self._store, self._settings, "google")
            if key is None:
                raise VoiceError("no_key", missing_key_message("google"))
            path.parent.mkdir(parents=True, exist_ok=True)  # không ghi được thì lỗi trước khi tốn phí
            audio = synthesize(text, key, settings=self._settings, http=self._http)
            _atomic_write_bytes(path, audio)
            self._add_chars(cache, len(text))
        return self._result(cache, sid, audio, cached=False)

    def cost(self, chars: int) -> float:
        """Chi phí ước tính (USD) để đọc `chars` ký tự."""
        return round(speech_cost(chars, PRICE_KEY, self._pricing), 6)

    def _add_chars(self, cache: VideoCache, chars: int) -> None:
        with self._usage_lock:
            atomic_write_json(voice_dir(cache) / "usage.json", {"chars": read_chars(cache) + chars})

    def _result(self, cache: VideoCache, sid: int, audio: bytes | None, *, cached: bool) -> VoiceResult:
        chars = read_chars(cache)
        return VoiceResult(
            sid=sid, mime=AUDIO_MIME, audio=base64.b64encode(audio).decode("ascii") if audio else None, cached=cached,
            usage=VoiceUsage(chars=chars, cost_usd=self.cost(chars)),
        )
