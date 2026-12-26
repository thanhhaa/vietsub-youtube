"""Nối các bước pipeline (task 5.3, 6.3, design D2, D12, D18, D114, D115).

    allowlist (kiểm tra cú pháp) → source → sentences → summary → translation → cues

Bước có `step_key` khớp và file đầu ra tồn tại được bỏ qua. Khi một bước chạy lại, khoá
đã lưu của mọi bước sau bị xoá để chúng chạy lại theo. `translation.json` ghi dần theo
cụm nên lỗi giữa chừng chỉ phải dịch phần còn thiếu. Dịch lại video đã có bản dịch thì ghi dần vào
`translation.next.json`, đủ mọi câu mới thay bản cũ (fix-job-failure-handling D165).
Nguồn: phụ đề tác giả → (nếu bật) phụ đề tự sinh → transcription. Bước cuối `cues` ghi
`cues.json`, `en.srt`, `vi.srt`. `force=<stage>` chạy lại từ bước đó (task 8.1, D12).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from vietsub import cloud
from vietsub.cache import LEGACY_STEPS, STEPS, StepKeys, VideoCache, atomic_write_json, atomic_write_text, read_json
from vietsub.config import Settings
from vietsub.cost import CostTracker, Pricing
from vietsub.export import export_video
from vietsub.fetch import VideoSource, fetch_transcript
from vietsub.llm import LLMClient, openai_error_message
from vietsub.models import (
    PIPELINE_VERSION,
    KeepTerm,
    Meta,
    Segment,
    Sentence,
    SummaryResult,
    Usage,
    VideoResult,
)
from vietsub.resegment import CueLayout, build_cues
from vietsub.align import load_silences, snap_segments
from vietsub.segment import build_sentences
from vietsub.srt import to_srt
from vietsub.asr_base import ProviderContext, TranscribeProvider
from vietsub.transcribe import SILENCE_DB, AudioTools, Transcriber, ensure_full_audio, reset_audio_cache
from vietsub.summary import generate_summary
from vietsub.terms import TermLike, keep_list
from vietsub.translate import TranslateConfig, Translator
from vietsub.validate import BUILTIN_ALLOW, compute_review, compute_warnings, load_allowlist

log = logging.getLogger(__name__)

ProgressCallback = Callable[[str, float], None]

# Tên bước của `force` (API/CLI) → bước pipeline đầu tiên phải chạy lại (D12, D114). Bước nội bộ
# `summary` thuộc `translation` ở bên ngoài, nên làm lại từ `translation` tạo lại cả tóm tắt.
FORCE_STAGES: dict[str, str] = {
    "source": "source",
    "translation": "summary",
    "cues": "cues",
}
DEFAULT_FORCE = "translation"

# D165: bản dịch lại đang làm dở (`{key, items}`), và bản cũ của các câu nguồn đã đổi.
NEXT_TRANSLATION = "translation.next.json"
OLD_TRANSLATION = "translation.old.json"
NEXT_USAGE = "translation_next"


def parse_force(value: bool | str | None) -> str | None:
    """`None`/`False` → không làm lại; `True`/`""` → `translation`; tên bước hợp lệ → chính nó."""
    if value is None or value is False:
        return None
    if value is True or value == "":
        return DEFAULT_FORCE
    if isinstance(value, str) and value in FORCE_STAGES:
        return value
    raise ValueError(
        f"Bước làm lại không hợp lệ: {value!r} (chỉ nhận {', '.join(FORCE_STAGES)})"
    )


class PipelineError(RuntimeError):
    def __init__(self, stage: str, cause: BaseException) -> None:
        self.stage = stage
        super().__init__(f"Bước {stage} thất bại: {openai_error_message(cause) or cause}")


@dataclass
class PipelineResult:
    cache: VideoCache
    meta: Meta
    run_usage: Usage  # token của riêng lần chạy này
    run_cost_usd: float


def load_summary(cache: VideoCache) -> SummaryResult | None:
    """`summary.json` của video; chưa có (cache cũ, D121) → `None`."""
    path = cache.step_path("summary")
    if not path.exists():
        return None
    return SummaryResult.model_validate(cache.read_step("summary"))


def update_review_meta(
    meta: Meta,
    cache: VideoCache,
    settings: Settings,
    sentences: list[Sentence],
    translations: Mapping[int, str],
    auto_terms: Sequence[TermLike],
    allow: frozenset[str],
) -> None:
    """Ghi kết quả phát hiện ($0) vào meta: cảnh báo theo câu và số câu còn vấn đề chưa bỏ qua
    (D20, D27). `auto_terms`: danh sách tự động của video (ngoại lệ của "từ tiếng Anh", D115).
    Chỉ đọc `review_state.json`, không ghi (D28)."""
    meta.warnings = compute_warnings(sentences, translations, auto_terms, settings.min_length_ratio,
                                     allow=allow)
    meta.review_open = compute_review(
        cache.video_id, sentences, translations, warnings=meta.warnings, ignored=cache.load_ignored(),
    ).open


def translate_config(settings: Settings, video_id: str) -> TranslateConfig:
    """Cấu hình dịch dùng chung cho pipeline và dịch lại theo yêu cầu (D33, cùng `cache_key`)."""
    s = settings
    return TranslateConfig(
        model=s.translate_model,
        reasoning_effort=s.reasoning_effort,
        chunk_size=s.chunk_size,
        context_before=s.context_before,
        context_after=s.context_after,
        max_retries=s.max_retries,
        min_split_size=s.min_split_size,
        cache_key=f"vietsub-translate-{video_id}",
    )


def load_translation(cache: VideoCache) -> dict[int, str]:
    path = cache.step_path("translation")
    if not path.exists():
        return {}
    return {int(k): v for k, v in cache.read_step("translation").items()}


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        video_id: str,
        *,
        llm: LLMClient | None = None,
        source: VideoSource | None = None,
        on_progress: ProgressCallback | None = None,
        pricing: Pricing | None = None,
        transcriber: Transcriber | None = None,
        audio_tools: AudioTools | None = None,
        force: str | None = None,
        transcribe_providers: Mapping[str, TranscribeProvider | None] | None = None,
    ) -> None:
        self._force_from = STEPS.index(FORCE_STAGES[force]) if force else None
        self._transcriber = transcriber
        self._providers = transcribe_providers
        self._audio_tools = audio_tools
        self.settings = settings
        self.video_id = video_id
        self._llm = llm
        self._source = source
        self._on_progress = on_progress
        self.cache = VideoCache(settings.cache_dir, video_id)
        self.meta = self.cache.load_meta()
        self.run_usage = Usage()
        self.tracker = CostTracker(
            self.meta,
            model=settings.translate_model,
            transcribe_model=settings.transcribe_model,
            pricing=pricing,
        )

    # --- client tạo trễ: chạy lại toàn cache không cần key/mạng ---------------

    @property
    def llm(self) -> LLMClient:
        if self._llm is None:
            from vietsub.llm import OpenAILLM

            self._llm = OpenAILLM(self.settings.require_api_key())
        return self._llm

    @property
    def source(self) -> VideoSource:
        if self._source is None:
            from vietsub.fetch import YtDlpSource

            self._source = YtDlpSource()
        return self._source

    # --- tiện ích -------------------------------------------------------------

    def _progress(self, stage: str, value: float) -> None:
        if self._on_progress:
            self._on_progress(stage, value)

    def _save(self) -> None:
        self.cache.save_meta(self.meta)

    def _add_usage(self, step: str, usage: Usage) -> None:
        self.meta.step_usage[step] = self.meta.step_usage.get(step, Usage()) + usage
        self.run_usage = self.run_usage + usage
        self.tracker.add_usage(usage)
        self._save()

    def _reset_usage(self, step: str) -> None:
        """Bước trả phí chạy lại từ đầu: token của kết quả cũ không còn thuộc về cache."""
        legacy = LEGACY_STEPS if step == "summary" else ()
        for name in legacy:
            self.meta.step_keys.pop(name, None)
        if not self.meta.step_usage and (self.meta.tokens_in or self.meta.tokens_out):
            # meta cũ (trước khi ghi theo bước): không tách được → bỏ toàn bộ khi tạo lại tóm tắt
            if step == "summary":
                self.tracker.remove_usage(Usage(tokens_in=self.meta.tokens_in,
                                                tokens_cached=self.meta.tokens_cached,
                                                tokens_out=self.meta.tokens_out))
            return
        for name in (step, *legacy):
            old = self.meta.step_usage.pop(name, None)
            if old is not None:
                self.tracker.remove_usage(old)

    def _forced(self, step: str) -> bool:
        return self._force_from is not None and STEPS.index(step) >= self._force_from

    def _fresh(self, step: str, keys: Mapping[str, str]) -> bool:
        return not self._forced(step) and self.cache.is_fresh(step, keys, self.meta)

    def _mark_ran(self, step: str, keys: Mapping[str, str]) -> None:
        """Lưu khoá của bước vừa chạy. Bước sau tự lệch khoá nếu đầu ra của bước này đổi (D12)."""
        self.meta.step_keys[step] = keys[step]
        self._save()

    # --- các bước -------------------------------------------------------------

    def _step_source(self, keys: Mapping[str, str]) -> list[Segment]:
        if self._fresh("source", keys):
            return [Segment.model_validate(s) for s in self.cache.read_step("source")]
        if self._forced("source"):
            reset_audio_cache(self.cache.path("audio"))  # D12: làm lại từ source bỏ cả part_NN.json
        fetched = fetch_transcript(
            self.source,
            self.video_id,
            priority=self.settings.sub_lang_priority,
            allow_auto_captions=self.settings.allow_auto_captions,
            transcribe=self._transcribe,
        )
        if fetched.source != "transcribed":
            self.meta.transcriber = None
            self.meta.transcriber_skipped = []
            self.tracker.set_audio_minutes(0.0)
        self.cache.write_step("source", fetched.segments)
        self.meta.source = fetched.source
        self.meta.source_lang = fetched.source_lang
        self.meta.title = fetched.title
        self.meta.duration = fetched.duration
        self._mark_ran("source", keys)
        return fetched.segments

    def _transcribe(self, video_id: str, title: str | None) -> list[Segment]:
        """Chép lời bằng dịch vụ đầu tiên dùng được theo `VIETSUB_TRANSCRIBE_PROVIDERS` (D96–D99)."""
        from vietsub.asr_select import build_providers, transcribe_with_fallback

        s = self.settings
        if self._audio_tools is None:
            from vietsub.transcribe import FfmpegTools

            self._audio_tools = FfmpegTools()
        tools = self._audio_tools
        audio_dir = self.cache.path("audio")

        def download(d: Path) -> Path:
            return self.source.download_audio(video_id, d)

        providers = self._providers
        if providers is None:
            providers = build_providers(s, tools=tools, download=download, transcriber=self._transcriber)
        outcome = transcribe_with_fallback(
            s.transcribe_providers,
            providers,
            prepare_audio=lambda: ensure_full_audio(audio_dir, download=download, tools=tools),
            ctx=ProviderContext(audio_dir=audio_dir, title=title,
                                on_progress=lambda p: self._progress("source", p)),
        )
        self.meta.transcriber = outcome.result.name
        self.meta.transcriber_skipped = outcome.skipped
        self.tracker.set_audio_minutes(outcome.result.billed_seconds / 60)
        self._save()
        return outcome.result.segments

    def _silence_tools(self) -> AudioTools | None:
        """Công cụ đo khoảng lặng; chỉ tạo khi audio còn trong cache."""
        if self._audio_tools is None and (self.cache.path("audio") / "full.ogg").exists():
            from vietsub.transcribe import FfmpegTools

            self._audio_tools = FfmpegTools()
        return self._audio_tools

    def _step_sentences(self, keys: Mapping[str, str], segments: list[Segment]) -> list[Sentence]:
        if self._fresh("sentences", keys):
            return [Sentence.model_validate(s) for s in self.cache.read_step("sentences")]
        s = self.settings
        split_inner = self.meta.source == "transcribed" and s.split_transcribed_segments  # D25
        if split_inner and any(not seg.words for seg in segments):
            # D70: mảnh không có thời gian từ → bám ranh giới câu ước lượng vào khoảng lặng
            # (miễn phí, chỉ khi audio còn trong cache; không tải lại).
            silences = load_silences(self.cache.path("audio"), self._silence_tools(), SILENCE_DB,
                                     s.snap_min_silence_seconds)
            segments = snap_segments(segments, silences, window=s.snap_window_seconds,
                                     min_silence=s.snap_min_silence_seconds)
        sentences = build_sentences(
            segments,
            silence_gap_seconds=s.silence_gap_seconds,
            max_words=s.sentence_max_words,
            max_seconds=s.sentence_max_seconds,
            split_inner=split_inner,
        )
        self._set_aside_translation(sentences)
        self.cache.write_step("sentences", sentences)
        self._mark_ran("sentences", keys)
        return sentences

    def _set_aside_translation(self, sentences: list[Sentence]) -> None:
        """Câu nguồn đổi: số thứ tự câu không còn khớp bản dịch cũ, cất sang file riêng (D165)."""
        if not self._has_translation():
            return
        try:
            same = [Sentence.model_validate(s) for s in self.cache.read_step("sentences")] == sentences
        except (OSError, ValueError):
            same = False
        if not same:
            self.cache.step_path("translation").replace(self.cache.path(OLD_TRANSLATION))

    def _has_translation(self) -> bool:
        """Có bản dịch để giữ; file thiếu hoặc hỏng → không."""
        try:
            return bool(load_translation(self.cache))
        except (OSError, ValueError, AttributeError):
            return False

    def _step_summary(self, keys: Mapping[str, str], sentences: list[Sentence]) -> SummaryResult:
        """Tóm tắt chủ đề + danh sách thuật ngữ giữ nguyên tự động (D114). Không dùng lại dữ liệu
        nào của phiên bản trước (D121)."""
        if self._fresh("summary", keys):
            return SummaryResult.model_validate(self.cache.read_step("summary"))
        result, usage = generate_summary(
            self.llm,
            model=self.settings.translate_model,
            reasoning_effort=self.settings.reasoning_effort,
            transcript="\n".join(s.text for s in sentences),
            title=self.meta.title,
        )
        self._reset_usage("summary")  # sau khi có bản mới: lỗi thì tóm tắt cũ và token của nó còn nguyên
        self._add_usage("summary", usage)
        self.cache.write_step("summary", result)
        self._mark_ran("summary", keys)
        return result

    def _step_translation(
        self,
        keys: Mapping[str, str],
        sentences: list[Sentence],
        keep_terms: list[KeepTerm],
        summary: str,
    ) -> dict[int, str]:
        next_path = self.cache.path(NEXT_TRANSLATION)
        fresh = self._fresh("translation", keys)
        redo = not fresh and self._has_translation()  # đang thay một bản dịch đã có (D165)
        if fresh:
            done = load_translation(self.cache)
        else:
            done = self._load_next(keys["translation"]) if redo else {}
            if not done:
                self._reset_usage(NEXT_USAGE)
                next_path.unlink(missing_ok=True)
        if not fresh and not redo:
            self._reset_usage("translation")
            self.cache.write_step("translation", {})
            self._mark_ran("translation", keys)

        def save_chunk(result: dict[int, str]) -> None:
            done.update(result)
            items = {str(k): done[k] for k in sorted(done)}
            if redo:
                atomic_write_json(next_path, {"key": keys["translation"], "items": items})
            else:
                self.cache.write_step("translation", items)

        translator = Translator(
            client=self.llm if len(done) < len(sentences) else _NoCalls(),
            config=translate_config(self.settings, self.video_id),
            sentences=sentences,
            keep_terms=keep_terms,
            summary=summary,
            on_chunk=save_chunk,
            on_usage=lambda u: self._add_usage(NEXT_USAGE if redo else "translation", u),
            on_progress=lambda p: self._progress("translation", p),
        )
        translator.run(dict(done))
        if redo:
            self.cache.write_step("translation", {str(k): done[k] for k in sorted(done)})
            self._reset_usage("translation")
            self.meta.step_usage["translation"] = self.meta.step_usage.pop(NEXT_USAGE, Usage())
            self._mark_ran("translation", keys)
            next_path.unlink(missing_ok=True)
        return done

    def _load_next(self, key: str) -> dict[int, str]:
        """Phần dịch lại còn dở của lần trước; khoá khác (câu, tóm tắt, prompt hay cấu hình đã đổi) → rỗng."""
        try:
            data = read_json(self.cache.path(NEXT_TRANSLATION))
            return {int(k): str(v) for k, v in data["items"].items()} if data["key"] == key else {}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _step_cues(
        self,
        keys: Mapping[str, str],
        sentences: list[Sentence],
        translations: dict[int, str],
        keep_terms: list[KeepTerm],
    ) -> VideoResult:
        fresh = self._fresh("cues", keys)
        if fresh:
            result = VideoResult.model_validate(self.cache.read_step("cues"))
            result.meta = self.meta  # cue giữ nguyên; meta (chi phí, cảnh báo) luôn mới nhất
        else:
            s = self.settings
            layout = CueLayout(s.cue_max_lines, s.cue_max_chars_per_line, s.cue_min_seconds,
                               s.cue_linger_seconds)
            cues = build_cues(sentences, translations, keep_terms, layout)
            result = VideoResult(video_id=self.video_id, cues=cues, meta=self.meta)
        write_outputs(self.cache, result, self.settings.cue_max_chars_per_line, keep_terms,
                      export_dir=self.settings.export_dir)
        if not fresh:
            self._mark_ran("cues", keys)
        return result

    # --- chạy -----------------------------------------------------------------

    def run(self) -> PipelineResult:
        stage = "allowlist"
        try:
            # Danh sách cho phép đọc lúc dịch, không nằm trong khoá (D115). File hỏng → job lỗi sớm.
            user_allow = load_allowlist(self.settings.allowlist_path)
            keys = StepKeys(self.settings, self.cache)
            self.meta.model = self.settings.translate_model
            self.meta.pipeline_version = PIPELINE_VERSION

            stage = "source"
            self._progress(stage, 0.0)
            segments = self._step_source(keys)

            stage = "sentences"
            self._progress(stage, 0.0)
            sentences = self._step_sentences(keys, segments)

            # Tách bước `summary` khỏi `translation` trên thanh tiến độ: model đọc cả transcript, phải xong mới
            # dịch được câu đầu tiên (D128).
            stage = "summary"
            self._progress(stage, 0.0)
            summary = self._step_summary(keys, sentences)
            keep_terms = keep_list(summary.keep_terms, user_allow)

            stage = "translation"
            self._progress(stage, 0.0)
            translations = self._step_translation(keys, sentences, keep_terms, summary.summary)

            update_review_meta(self.meta, self.cache, self.settings, sentences, translations,
                               summary.keep_terms, BUILTIN_ALLOW | user_allow)
            self._save()

            stage = "cues"
            self._progress(stage, 0.0)
            self._step_cues(keys, sentences, translations, keep_terms)
            self._progress("done", 1.0)
        except PipelineError:
            raise
        except Exception as exc:
            self._save_safely()
            log.info("Bước %s lỗi: %s", stage, type(exc).__name__)  # thông báo có thể đã đổi sang câu tiếng Việt
            raise PipelineError(stage, exc) from exc

        # meta.json đã có khoá bước `cues` (_mark_ran) → danh sách trên cloud không báo nhầm là cũ (D88)
        cloud.sync_after_write(self.settings, self.video_id)
        if self.tracker.over_threshold(self.settings.cost_warn_usd):
            log.warning(
                "Chi phí video %s là $%.4f, vượt ngưỡng cảnh báo $%.2f.",
                self.video_id, self.meta.cost_usd, self.settings.cost_warn_usd,
            )
        from vietsub.cost import token_cost

        run_cost = token_cost(self.run_usage, self.settings.translate_model, self.tracker.pricing)
        return PipelineResult(
            cache=self.cache, meta=self.meta, run_usage=self.run_usage, run_cost_usd=round(run_cost, 6)
        )

    def _save_safely(self) -> None:
        if not self.cache.exists():
            return
        try:
            self._save()
        except OSError:  # pragma: no cover - chỉ để không che lỗi gốc
            log.exception("Không ghi được meta.json")


def write_outputs(
    cache: VideoCache,
    result: VideoResult,
    max_chars: int,
    keep_terms: Sequence[TermLike],
    *,
    export_dir: Path | None,
) -> None:
    """Ghi `cues.json`, `en.srt`, `vi.srt` (nguyên tử), rồi bản xuất vào `export_dir` (D53).

    Đây là điểm ghi kết quả duy nhất (pipeline, dịch lại), nên bản xuất luôn khớp cache.
    `keep_terms` chỉ dùng để không xuống dòng giữa thuật ngữ nhiều từ. Xuất lỗi chỉ ghi cảnh báo
    (`export_video`), không ném lỗi.
    """
    cache.write_step("cues", result)
    atomic_write_text(cache.path("en.srt"), to_srt(result.cues, "en", max_chars=max_chars, keep_terms=keep_terms))
    atomic_write_text(cache.path("vi.srt"), to_srt(result.cues, "vi", max_chars=max_chars, keep_terms=keep_terms))
    export_video(cache, export_dir, max_chars=max_chars)


class _NoCalls:
    """Client dùng khi bản dịch đã đủ — đảm bảo không tạo client thật (không cần key)."""

    def parse(self, **_: object) -> object:  # pragma: no cover - không bao giờ được gọi
        raise AssertionError("Không được gọi model khi bản dịch đã đầy đủ")


def run_pipeline(
    settings: Settings,
    video_id: str,
    *,
    llm: LLMClient | None = None,
    source: VideoSource | None = None,
    on_progress: ProgressCallback | None = None,
    pricing: Pricing | None = None,
    transcriber: Transcriber | None = None,
    audio_tools: AudioTools | None = None,
    force: str | None = None,
    transcribe_providers: Mapping[str, TranscribeProvider | None] | None = None,
) -> PipelineResult:
    return Pipeline(
        settings, video_id, llm=llm, source=source, on_progress=on_progress, pricing=pricing,
        transcriber=transcriber, audio_tools=audio_tools, force=force,
        transcribe_providers=transcribe_providers,
    ).run()
