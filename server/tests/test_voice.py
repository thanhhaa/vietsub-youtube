"""Voice sub phía server (add-voice-sub 2.1–2.3, design D153–D156, D161). Google được thay bằng `FakeGoogle`."""

from __future__ import annotations

import base64
import json
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from tests.conftest import SettingsFactory
from vietsub.asr_base import HttpResponse, TransientError
from vietsub.cache import VideoCache, atomic_write_json
from vietsub.config import Settings
from vietsub.key_store import KeyStoreError, MemoryKeyStore
from vietsub.voice import (
    SYNTHESIZE_URL, VOICE_NAME, KeyedLocks, SentenceNotFound, VoiceError, VoiceService, read_chars, sentence_text,
    spoken_text, voice_dir,
)

VID = "abcdefghijk"
KEY = "test-google-SECRET123"

Reply = HttpResponse | Exception


def ok(audio: bytes = b"giong") -> HttpResponse:
    return HttpResponse(200, {}, json.dumps({"audioContent": base64.b64encode(audio).decode()}).encode())


def google_error(status: int, reason: str | None = None, message: str = "lỗi") -> HttpResponse:
    details = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}] if reason else []
    return HttpResponse(status, {}, json.dumps(
        {"error": {"code": status, "message": message, "details": details}}).encode())


class FakeGoogle:
    """Thay `http_request`: trả lần lượt `replies`, hết thì đọc lại chữ thành audio "tts:<chữ>"."""

    def __init__(self, *replies: Reply, on_call: Callable[[], None] | None = None) -> None:
        self.replies, self.on_call = list(replies), on_call
        self.calls: list[dict[str, Any]] = []

    def __call__(self, method: str, url: str, *, headers: dict[str, str], body: bytes, timeout: float) -> HttpResponse:
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": json.loads(body),
                           "timeout": timeout})
        if self.on_call:
            self.on_call()
        reply = self.replies.pop(0) if self.replies else ok(f"tts:{self.texts[-1]}".encode())
        if isinstance(reply, Exception):
            raise reply
        return reply

    @property
    def texts(self) -> list[str]:
        return [c["body"]["input"]["text"] for c in self.calls]


def write_cues(settings: Settings, sentences: dict[int, list[str]], *, sid: bool = True) -> VideoCache:
    """`cues.json` tự dựng: mỗi câu một danh sách cue, mỗi cue dài 2 giây."""
    cache = VideoCache(settings.cache_dir, VID)
    cues: list[dict[str, Any]] = []
    starts: dict[int, float] = {}
    for number, parts in sentences.items():
        for vi in parts:
            start = len(cues) * 2.0
            starts.setdefault(number, start)
            cues.append({"id": len(cues) + 1, "start": start, "end": start + 2.0, "en": "x", "vi": vi,
                         **({"sid": number} if sid else {})})
    atomic_write_json(cache.step_path("cues"), {"video_id": VID, "cues": cues, "meta": {}})
    atomic_write_json(cache.step_path("sentences"), [
        {"id": n, "start": s, "end": s + 2.0 * len(sentences[n]), "text": "x"} for n, s in starts.items()])
    return cache


@pytest.fixture
def service(settings: Settings) -> Callable[..., VoiceService]:
    def make(http: FakeGoogle, key: str | None = KEY) -> VoiceService:
        store = MemoryKeyStore()
        if key:
            store.set("google", SecretStr(key), "t")
        return VoiceService(settings, store, http=http)

    return make


def audio_files(cache: VideoCache) -> list[Path]:
    return sorted(voice_dir(cache).glob("*.ogg"))


def decoded(audio: str | None) -> str:
    assert audio is not None
    return base64.b64decode(audio).decode()


# --- 2.1 chữ của câu -------------------------------------------------------------------------------


def test_sentence_text_joins_cues_of_sentence(settings: Settings) -> None:
    cache = write_cues(settings, {11: ["Câu trước."], 12: ["Hôm nay ta học", "về mạng\nnơ-ron ", "nhiều lớp."],
                                  13: ["Câu sau."]})
    assert sentence_text(cache, 12) == "Hôm nay ta học về mạng nơ-ron nhiều lớp."


def test_sentence_text_old_cache_without_sid(settings: Settings) -> None:
    """Cache cũ thiếu `sid` → bổ sung từ `sentences.json`, file trên đĩa không đổi (D132)."""
    cache = write_cues(settings, {1: ["Một,", "hai."], 2: ["Ba."]}, sid=False)
    before = cache.step_path("cues").read_bytes()
    assert sentence_text(cache, 1) == "Một, hai." and sentence_text(cache, 2) == "Ba."
    assert cache.step_path("cues").read_bytes() == before
    cache.step_path("sentences").unlink()
    with pytest.raises(SentenceNotFound):
        sentence_text(cache, 1)


def test_sentence_text_unknown_sentence_or_video(settings: Settings) -> None:
    with pytest.raises(SentenceNotFound):
        sentence_text(VideoCache(settings.cache_dir, VID), 1)
    cache = write_cues(settings, {1: ["Một."]})
    with pytest.raises(SentenceNotFound):
        sentence_text(cache, 9999)
    cache.step_path("cues").write_text("{hỏng", encoding="utf-8")
    with pytest.raises(SentenceNotFound):
        sentence_text(cache, 1)


@pytest.mark.parametrize(("text", "spoken"), [
    ("[CƯỜI] SARA BEERY: Được rồi.", "Được rồi."),
    ("(Sami) Tuyệt.", "Tuyệt."),
    ("[TIẾNG KÉT] [TIẾNG CLICK]", None),
    ("(ví dụ) thử cách này", "(ví dụ) thử cách này"),
    # nhãn: đầu câu, sau dấu kết câu, sau gạch ngang, nhiều nhãn liền nhau
    ("Đúng. KHÁN GIẢ: Vì sao?", "Đúng. Vì sao?"),
    ("Ừ. SARA BEERY: Tiếp nào.", "Ừ. Tiếp nào."),
    ("Rồi thì-- SARA BEERY: Ý bạn là gì?", "Rồi thì-- Ý bạn là gì?"),
    ("(Lan) Vâng. (Minh Anh) Tôi nghĩ vậy.", "Vâng. Tôi nghĩ vậy."),
    ("KHÁN GIẢ: [KHÔNG NGHE RÕ] SARA BEERY: Xin lỗi?", "Xin lỗi?"),
    ("DR. SMITH: Chào.", "Chào."), ("NGƯỜI NÓI 2: Chào.", "Chào."), ("JULIANA: Chào.", "Chào."),
    ("SARA BEERY:", None),
    # dấu hai chấm và ngoặc của lời nói thường
    ("Lưu ý: tắt máy.", "Lưu ý: tắt máy."), ("LƯU Ý: tắt máy.", "LƯU Ý: tắt máy."),
    ("API: giao diện lập trình.", "API: giao diện lập trình."),
    ("HTTP API: cách gọi.", "HTTP API: cách gọi."), ("Yann LeCun nói: đúng.", "Yann LeCun nói: đúng."),
    ("Tỉ lệ 3:1.", "Tỉ lệ 3:1."), ("Ở đây (Hà Nội) trời mưa.", "Ở đây (Hà Nội) trời mưa."),
    ("(A) là đáp án.", "(A) là đáp án."),
    # chỉ số mảng không phải tiếng động
    ("Với mọi index [i] [j], DP[i-1][j] bằng không.", "Với mọi index [i] [j], DP[i-1][j] bằng không."),
    ("Tuyệt lắm [CƯỜI].", "Tuyệt lắm."), ("Nào [vỗ tay] bắt đầu", "Nào bắt đầu"),
    ("♪ ♪", None), ("...", None), ("", None),
])
def test_spoken_text(text: str, spoken: str | None) -> None:
    assert spoken_text(text) == spoken


def test_spoken_text_decomposed_vietnamese() -> None:
    import unicodedata

    assert spoken_text(unicodedata.normalize("NFD", "KHÁN GIẢ: Được.")) == "Được."


# --- 2.2 gọi Google ---------------------------------------------------------------------------------


def test_request_voice_and_format(settings: Settings, service: Any) -> None:
    write_cues(settings, {12: ["[CƯỜI] SARA BEERY:", "Được rồi."]})
    http = FakeGoogle(ok(b"\x00ogg\xff"))
    result = service(http).speak(VID, 12)
    assert base64.b64decode(result.audio) == b"\x00ogg\xff"
    assert (result.sid, result.mime, result.cached) == (12, "audio/ogg", False)
    assert http.calls == [{
        "method": "POST", "url": SYNTHESIZE_URL, "timeout": 20.0,
        "headers": {"Content-Type": "application/json", "X-Goog-Api-Key": KEY},
        "body": {"input": {"text": "Được rồi."}, "voice": {"languageCode": "vi-VN", "name": VOICE_NAME},
                 "audioConfig": {"audioEncoding": "OGG_OPUS"}},
    }]
    assert VOICE_NAME == "vi-VN-Chirp3-HD-Achernar" and KEY not in SYNTHESIZE_URL


@pytest.mark.parametrize("first", [TransientError("quá giờ"), google_error(503)])
def test_retry_once_then_success(settings: Settings, service: Any, first: Reply) -> None:
    write_cues(settings, {1: ["Chào."]})
    http = FakeGoogle(first, ok())
    assert service(http).speak(VID, 1).audio is not None
    assert len(http.calls) == 2


ERRORS: list[tuple[list[Reply], str, int]] = [
    ([google_error(400, "API_KEY_INVALID", f"API key not valid: {KEY}")], "invalid_key", 1),
    ([google_error(403, "SERVICE_DISABLED", f"disabled {KEY}")], "api_disabled", 1),
    ([google_error(403, "BILLING_DISABLED")], "no_credit", 1),
    ([google_error(429, message=f"quota {KEY}")], "rate_limit", 1),
    ([TransientError(f"lỗi mạng {KEY}")] * 2, "timeout", 2),
    ([google_error(500, message=KEY)] * 2, "bad_response", 2),
    ([google_error(400, message=f"voice không hỗ trợ {KEY}")], "bad_response", 1),
    ([HttpResponse(200, {}, b"<html>")], "bad_response", 1),
    ([HttpResponse(200, {}, b"[]")], "bad_response", 1),
    ([HttpResponse(200, {}, b'{"audioContent": "@@"}')], "bad_response", 1),
    ([ok(b"")], "bad_response", 1),
    # http.client báo key có xuống dòng bằng ValueError chứa nguyên key
    ([ValueError(f"Invalid header value b'{KEY}'")], "invalid_key", 1),
]


@pytest.mark.parametrize(("replies", "code", "calls"), ERRORS)
def test_errors_have_code_and_never_leak_key(
    settings: Settings, service: Any, caplog: pytest.LogCaptureFixture, replies: list[Reply], code: str, calls: int,
) -> None:
    """Lỗi cũng không ghi file giọng và không cộng ký tự (2.3)."""
    cache = write_cues(settings, {1: ["Chào."]})
    http = FakeGoogle(*replies)
    with caplog.at_level(logging.DEBUG), pytest.raises(VoiceError) as info:
        service(http).speak(VID, 1)
    assert info.value.code == code and len(http.calls) == calls
    assert info.value.__suppress_context__ or info.value.__context__ is None
    assert "SECRET123" not in str(info.value) + caplog.text
    assert audio_files(cache) == [] and read_chars(cache) == 0


def test_unknown_error_detail_is_logged(settings: Settings, service: Any, caplog: pytest.LogCaptureFixture) -> None:
    write_cues(settings, {1: ["Chào."]})
    with pytest.raises(VoiceError):
        service(FakeGoogle(google_error(400, message="Unsupported audio encoding"))).speak(VID, 1)
    assert "Unsupported audio encoding" in caplog.text


def test_no_key(settings: Settings, service: Any) -> None:
    """Scenario "Chưa có key": nêu cả hai chỗ đặt key, không gọi mạng."""
    write_cues(settings, {1: ["Chào."]})
    http = FakeGoogle()
    with pytest.raises(VoiceError) as info:
        service(http, key=None).speak(VID, 1)
    assert info.value.code == "no_key" and http.calls == []
    assert "Dịch vụ AI" in str(info.value) and "GOOGLE_TTS_API_KEY" in str(info.value)


def test_env_key_used_when_store_fails(settings_factory: SettingsFactory) -> None:
    class Locked(MemoryKeyStore):
        def get(self, provider: str) -> SecretStr | None:
            raise KeyStoreError("kho đang khoá")

    s = settings_factory(google_tts_api_key=SecretStr(KEY))
    write_cues(s, {1: ["Chào."]})
    http = FakeGoogle()
    assert VoiceService(s, Locked(), http=http).speak(VID, 1).audio is not None
    assert http.calls[0]["headers"]["X-Goog-Api-Key"] == KEY


# --- 2.3 cache, lượng dùng, khoá -----------------------------------------------------------------------


def test_cached_sentence_needs_no_key_and_no_request(settings: Settings, service: Any) -> None:
    """Scenario "Nghe lại" (server khởi động lại) và "Nghe lại không tăng"."""
    cache = write_cues(settings, {1: ["Chào bạn."]})
    first = service(FakeGoogle()).speak(VID, 1)
    http = FakeGoogle()
    again = service(http, key=None).speak(VID, 1)
    assert http.calls == [] and again.cached and again.audio == first.audio
    assert again.usage == first.usage and first.usage.chars == len("Chào bạn.")
    assert len(audio_files(cache)) == 1


def test_changed_sentence_is_recreated_others_cached(settings: Settings, service: Any) -> None:
    """Scenario "Dịch lại một câu": chỉ câu đổi chữ gọi dịch vụ."""
    write_cues(settings, {151: ["Câu một."], 152: ["Chữ cũ."], 153: ["Câu ba."]})
    http = FakeGoogle()
    voice = service(http)
    for sid in (151, 152, 153):
        voice.speak(VID, sid)
    write_cues(settings, {151: ["Câu một."], 152: ["Chữ mới."], 153: ["Câu ba."]})
    assert [voice.speak(VID, sid).cached for sid in (151, 152, 153)] == [True, False, True]
    assert decoded(voice.speak(VID, 152).audio) == "tts:Chữ mới."
    assert http.texts == ["Câu một.", "Chữ cũ.", "Câu ba.", "Chữ mới."]


def test_two_requests_for_same_sentence_call_once(settings: Settings, service: Any) -> None:
    """Scenario "Hai request cùng lúc": request thứ hai chờ khoá trong lúc lần gọi đầu chưa xong."""
    write_cues(settings, {1: ["Chào."]})
    entered, release = threading.Event(), threading.Event()

    def wait() -> None:
        entered.set()
        assert release.wait(5)

    http = FakeGoogle(on_call=wait)
    voice = service(http)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(voice.speak, VID, 1)
        assert entered.wait(5)
        second = pool.submit(voice.speak, VID, 1)
        deadline = threading.Event()
        for _ in range(500):  # đợi request thứ hai vào hàng chờ của khoá
            if [users for _, users in voice._audio_locks._locks.values()] == [2]:
                break
            deadline.wait(0.01)
        else:
            pytest.fail("request thứ hai không chờ khoá")
        release.set()
        results = [first.result(5), second.result(5)]
    assert len(http.calls) == 1
    assert [r.cached for r in results] == [False, True] and results[0].audio == results[1].audio
    assert results[1].usage.chars == len("Chào.")
    assert len(voice._audio_locks) == 0  # khoá không tích lại


def test_waiting_request_retries_after_failure(settings: Settings, service: Any) -> None:
    write_cues(settings, {1: ["Chào."]})
    voice = service(FakeGoogle(google_error(429)))
    with pytest.raises(VoiceError):
        voice.speak(VID, 1)
    assert len(voice._audio_locks) == 0
    assert voice.speak(VID, 1).cached is False


def test_parallel_sentences_all_counted(settings: Settings, service: Any) -> None:
    sentences = {n: [f"Câu số {n}."] for n in range(1, 21)}
    write_cues(settings, sentences)
    voice = service(FakeGoogle())
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: voice.speak(VID, n), sentences))
    assert voice.speak(VID, 1).usage.chars == sum(len(v[0]) for v in sentences.values())


def test_keyed_locks_do_not_block_other_names() -> None:
    locks = KeyedLocks()
    with locks.hold("a"), locks.hold("b"):
        assert len(locks) == 2
    assert len(locks) == 0


def test_usage_counts_only_sent_text(settings: Settings, service: Any) -> None:
    write_cues(settings, {1: ["SARA BEERY: Được."], 2: ["[CƯỜI]"]})
    http = FakeGoogle()
    voice = service(http)
    assert voice.speak(VID, 1).usage.chars == len("Được.")
    silent = voice.speak(VID, 2)
    assert silent.audio is None and silent.cached is False and silent.usage.chars == len("Được.")
    assert len(http.calls) == 1


@pytest.mark.parametrize("content", ["{hỏng", "[]", '{"chars": "x"}', '{"chars": -5}', '{"chars": true}'])
def test_broken_usage_counts_from_zero(settings: Settings, service: Any, content: str) -> None:
    cache = write_cues(settings, {1: ["Chào."]})
    voice_dir(cache).mkdir()
    (voice_dir(cache) / "usage.json").write_text(content, encoding="utf-8")
    assert service(FakeGoogle()).speak(VID, 1).usage.chars == len("Chào.")


def test_cost_from_pricing(settings: Settings, service: Any) -> None:
    """Scenario "Xem chi phí": 12.345 ký tự → 0,37035 USD."""
    cache = write_cues(settings, {1: ["[CƯỜI]"]})
    atomic_write_json(voice_dir(cache) / "usage.json", {"chars": 12345})
    usage = service(FakeGoogle()).speak(VID, 1).usage
    assert usage.chars == 12345 and usage.cost_usd == pytest.approx(0.37035)
