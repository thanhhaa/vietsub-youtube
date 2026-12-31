"""Job tạo file giọng Việt trọn video (add-voice-audio-file D193–D195).

Ba bước: đọc các câu chưa có giọng (ba câu cùng lúc, qua đúng `VoiceService` của endpoint `/voice`), ghép thành
`track.ogg`, rồi đẩy lên Cloudflare nếu đồng bộ bật. Câu đã đọc nằm lại trong cache, nên tạo lại sau lỗi chỉ tốn phí cho
câu còn thiếu.

`RunCallbacks.stop` là cờ dừng chung của job: `JobManager` bật khi server tắt, còn job tự bật khi một câu lỗi. Mọi luồng
kiểm tra cờ trước khi gửi câu mới và chờ thử lại ngay trên cờ đó, nên không luồng nào ngủ hết 45 giây.
"""

from __future__ import annotations

import logging
import threading
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from pydantic import BaseModel

from vietsub import cloud
from vietsub.cache import VideoCache
from vietsub.config import Settings
from vietsub.jobs import JobSpec, RunCallbacks
from vietsub.voice import VoiceError, VoiceService
from vietsub.voice_track import (
    TrackSentence, TrackState, VoiceTrackError, build_track, missing_voices, require_ffmpeg, track_sentences,
    track_state,
)

log = logging.getLogger(__name__)

PARALLEL = 3
RETRY_DELAYS = (5.0, 15.0, 45.0)  # giây
RETRY_CODES = frozenset({"rate_limit", "timeout", "bad_response"})  # mã khác dừng job ngay


class TrackQuote(BaseModel):
    """Tình trạng file giọng và chi phí để tạo nó (D192)."""

    state: TrackState
    missing_chars: int
    cost_usd: float
    sentences: int  # số câu có lời


class JobStopped(RuntimeError):
    """Cờ dừng đã bật: server đang tắt, hoặc một câu khác đã lỗi."""

    def __init__(self) -> None:
        super().__init__("Việc tạo file giọng đã bị dừng")


class VoiceTrackJobs:
    """`wait(cờ dừng, số giây)` trả `True` khi cờ được bật trong lúc chờ; test thay để không phải chờ thật."""

    def __init__(self, settings: Settings, voice: VoiceService, *,
                 wait: Callable[[threading.Event, float], bool] = threading.Event.wait) -> None:
        self._settings = settings
        self._voice = voice
        self.wait = wait

    def quote(self, video_id: str) -> TrackQuote:
        """Chỉ đọc cache, không gọi mạng, không đọc kho key. `SentenceNotFound` khi không có phụ đề dùng được."""
        cache = VideoCache(self._settings.cache_dir, video_id)
        sentences = track_sentences(cache)
        chars = sum(map(len, missing_voices(cache, sentences)))
        return TrackQuote(state=track_state(cache), missing_chars=chars, cost_usd=self._voice.cost(chars),
                          sentences=sum(s.text is not None for s in sentences))

    def run(self, spec: JobSpec, cb: RunCallbacks) -> float:
        """Chạy job, trả chi phí của số ký tự job này đã gửi (USD)."""
        cache = VideoCache(self._settings.cache_dir, spec.video_id)
        require_ffmpeg()  # thiếu ffmpeg thì không được tốn phí đọc
        sentences = track_sentences(cache)
        missing = missing_voices(cache, sentences)
        chars = sum(map(len, missing))
        if chars > spec.confirmed_chars:  # phụ đề đổi trong lúc job chờ trong hàng đợi
            raise VoiceTrackError(f"Cần tạo giọng cho {chars} ký tự, nhiều hơn {spec.confirmed_chars} ký tự đã xác nhận: "
                                  "hãy xem lại chi phí rồi tạo lại")
        cost = self._read_missing(cache.video_id, sentences, missing, cb)

        def building(done: int, total: int) -> None:
            if cb.stop.is_set():
                raise JobStopped
            cb.on_progress("track", done / total)

        build_track(cache, building)
        if cb.stop.is_set():
            log.warning("Server tắt trước khi đẩy file giọng của video %s lên Cloudflare; nếu dùng đồng bộ thì chạy "
                        "`vietsub push %s`", spec.video_id, spec.video_id)
        else:
            cloud.sync_voice_track(self._settings, spec.video_id)
        return cost

    def _read_missing(self, video_id: str, sentences: Sequence[TrackSentence], missing: Mapping[str, int],
                      cb: RunCallbacks) -> float:
        """Đọc các chữ còn thiếu, trả chi phí đã tốn. Một câu lỗi thì các câu chưa gửi bị bỏ và lỗi đó được ném."""
        uses = Counter(s.text for s in sentences if s.text is not None)
        total = uses.total()
        ready = total - sum(uses[text] for text in missing)
        sent_chars = 0
        error: BaseException | None = None
        cb.on_progress("voice", ready / total if total else 0.0)
        with ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="voice-track") as pool:
            futures = {pool.submit(self._read, video_id, sid, cb.stop): text for text, sid in missing.items()}
            # Đi hết mọi future kể cả sau khi có lỗi: câu đang đọc dở vẫn tốn phí nên vẫn phải cộng.
            for future in as_completed(futures):
                failure = future.exception()
                if failure is not None:
                    if error is None or isinstance(error, JobStopped):
                        error = failure
                    continue
                text = futures[future]
                if future.result():
                    sent_chars += len(text)
                    cb.on_cost(self._voice.cost(sent_chars))
                ready += uses[text]
                cb.on_progress("voice", ready / total)
        if error is not None:
            raise error
        return self._voice.cost(sent_chars)

    def _read(self, video_id: str, sid: int, stop: threading.Event) -> bool:
        """Đọc một câu, thử lại lỗi tạm thời. `True` khi chính lần này gửi chữ đi, `False` khi giọng đã có sẵn."""
        try:
            for delay in (*RETRY_DELAYS, None):
                if stop.is_set():
                    raise JobStopped
                try:
                    return not self._voice.speak(video_id, sid).cached
                except VoiceError as exc:
                    if exc.code not in RETRY_CODES:
                        raise
                    if delay is None:
                        raise VoiceError(exc.code, f"Câu {sid}: {exc}") from None
                    log.info("Câu %s của video %s lỗi %s, thử lại sau %g giây", sid, video_id, exc.code, delay)
                if self.wait(stop, delay):
                    raise JobStopped
            raise AssertionError("vòng thử lại luôn kết thúc bằng return hoặc raise")
        except BaseException:
            stop.set()  # trước khi luồng này nhận câu kế tiếp: không câu nào được gửi thêm
            raise
