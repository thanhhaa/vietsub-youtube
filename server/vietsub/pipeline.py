"""Nối các bước pipeline (task 5.3, 6.3, design D2, D10, D12, D18).

    overrides (kiểm tra cú pháp) → source → sentences → glossary_llm → translation → cues

Bước có `step_key` khớp và file đầu ra tồn tại được bỏ qua. Khi một bước chạy lại, khoá
đã lưu của mọi bước sau bị xoá để chúng chạy lại theo. `translation.json` ghi dần theo
cụm nên lỗi giữa chừng chỉ phải dịch phần còn thiếu.
Nguồn: phụ đề tác giả → (nếu bật) phụ đề tự sinh → transcription. Bước cuối `cues` ghi
`cues.json`, `en.srt`, `vi.srt`. `force=<stage>` chạy lại từ bước đó (task 8.1, D12).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from vietsub import cloud
from vietsub.cache import STEPS, StepKeys, VideoCache, atomic_write_text
from vietsub.config import Settings
from vietsub.cost import CostTracker, Pricing
from vietsub.export import export_video
from vietsub.fetch import VideoSource, fetch_transcript
from vietsub.glossary import Overrides, generate_glossary, load_overrides, merge_glossary
from vietsub.llm import LLMClient
from vietsub.models import PIPELINE_VERSION, GlossaryEntry, GlossaryLLMResult, GlossaryTerm, Meta, VideoResult, Segment, Sentence, Usage
from vietsub.resegment import CueLayout, build_cues
from vietsub.align import load_silences, snap_segments
from vietsub.segment import build_sentences
from vietsub.srt import to_srt
from vietsub.asr_base import ProviderContext, TranscribeProvider
from vietsub.transcribe import SILENCE_DB, AudioTools, Transcriber, ensure_full_audio, reset_audio_cache
from vietsub.translate import TranslateConfig, Translator
from vietsub.validate import allowed_words, compute_review, compute_warnings, gloss_issues

log = logging.getLogger(__name__)

ProgressCallback = Callable[[str, float], None]

# Tên bước của `force` (API/CLI) → bước pipeline đầu tiên phải chạy lại (D12, chốt OQ3).
FORCE_STAGES: dict[str, str] = {
    "source": "source",
    "glossary": "glossary_llm",
    "translation": "translation",
    "cues": "cues",
}
DEFAULT_FORCE = "glossary"


def parse_force(value: bool | str | None) -> str | None:
    """`None`/`False` → không làm lại; `True`/`""` → `glossary`; tên bước hợp lệ → chính nó."""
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
        super().__init__(f"Bước {stage} thất bại: {cause}")


@dataclass
class PipelineResult:
    cache: VideoCache
    meta: Meta
    run_usage: Usage  # token của riêng lần chạy này
    run_cost_usd: float


def update_review_meta(
    meta: Meta,
    cache: VideoCache,
    settings: Settings,
    sentences: list[Sentence],
    translations: Mapping[int, str],
    glossary: list[GlossaryEntry],
    overrides: Overrides,
    allow: frozenset[str],
) -> None:
    """Ghi kết quả phát hiện ($0) vào meta: cảnh báo theo câu, theo thuật ngữ và số vấn đề
    chưa bỏ qua (D20, D27). Chỉ đọc `review_state.json`, không ghi (D28)."""
    meta.warnings = compute_warnings(sentences, translations, glossary, settings.min_length_ratio,
                                     allow=allow, excluded=overrides.excluded)
    meta.glossary_warnings = gloss_issues(glossary, allow)
    meta.review_open = compute_review(
        cache.video_id, sentences, translations, glossary, warnings=meta.warnings,
        glossary_warnings=meta.glossary_warnings, ignored=cache.load_ignored(),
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
        term_retries=s.term_retries,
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
        if not self.meta.step_usage and (self.meta.tokens_in or self.meta.tokens_out):
            # meta cũ (trước khi ghi theo bước): không tách được → bỏ toàn bộ khi làm lại glossary
            if step == "glossary_llm":
                self.tracker.remove_usage(Usage(tokens_in=self.meta.tokens_in,
                                                tokens_cached=self.meta.tokens_cached,
                                                tokens_out=self.meta.tokens_out))
            return
        old = self.meta.step_usage.pop(step, None)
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
        self.cache.write_step("sentences", sentences)
        self._mark_ran("sentences", keys)
        return sentences

    def _step_glossary(
        self, keys: Mapping[str, str], sentences: list[Sentence], overrides: Overrides
    ) -> GlossaryLLMResult:
        if self._fresh("glossary_llm", keys):
            return GlossaryLLMResult.model_validate(self.cache.read_step("glossary_llm"))
        self._reset_usage("glossary_llm")
        result, usage = generate_glossary(
            self.llm,
            model=self.settings.translate_model,
            reasoning_effort=self.settings.reasoning_effort,
            transcript="\n".join(s.text for s in sentences),
            overrides=overrides.terms,
            title=self.meta.title,
            excluded=overrides.excluded,
        )
        self._add_usage("glossary_llm", usage)
        self.cache.write_step("glossary_llm", result)
        self._mark_ran("glossary_llm", keys)
        return result

    def _step_translation(
        self,
        keys: Mapping[str, str],
        sentences: list[Sentence],
        glossary: list[GlossaryTerm],
        summary: str,
    ) -> dict[int, str]:
        if self._fresh("translation", keys):
            done = load_translation(self.cache)
        else:
            done = {}
            self._reset_usage("translation")
            self.cache.write_step("translation", {})
            self._mark_ran("translation", keys)

        def save_chunk(result: dict[int, str]) -> None:
            done.update(result)
            self.cache.write_step("translation", {str(k): done[k] for k in sorted(done)})

        translator = Translator(
            client=self.llm if len(done) < len(sentences) else _NoCalls(),
            config=translate_config(self.settings, self.video_id),
            sentences=sentences,
            glossary=glossary,
            summary=summary,
            on_chunk=save_chunk,
            on_usage=lambda u: self._add_usage("translation", u),
            on_progress=lambda p: self._progress("translation", p),
        )
        translator.run(dict(done))
        return done

    def _step_cues(
        self,
        keys: Mapping[str, str],
        sentences: list[Sentence],
        translations: dict[int, str],
        glossary: list[GlossaryEntry],
    ) -> VideoResult:
        fresh = self._fresh("cues", keys)
        if fresh:
            result = VideoResult.model_validate(self.cache.read_step("cues"))
            result.meta = self.meta  # cue giữ nguyên; meta (chi phí, cảnh báo) luôn mới nhất
        else:
            s = self.settings
            layout = CueLayout(s.cue_max_lines, s.cue_max_chars_per_line, s.cue_min_seconds,
                               s.cue_linger_seconds)
            cues = build_cues(sentences, translations, glossary, layout)
            result = VideoResult(video_id=self.video_id, glossary=glossary, cues=cues, meta=self.meta)
        write_outputs(self.cache, result, self.settings.cue_max_chars_per_line, glossary,
                      export_dir=self.settings.export_dir)
        if not fresh:
            self._mark_ran("cues", keys)
        return result

    # --- chạy -----------------------------------------------------------------

    def run(self) -> PipelineResult:
        stage = "overrides"
        try:
            overrides = load_overrides(self.settings.overrides_path)
            allow = allowed_words(self.settings.allowlist_path)
            keys = StepKeys(self.settings, self.cache)
            self.meta.model = self.settings.translate_model
            self.meta.pipeline_version = PIPELINE_VERSION

            stage = "source"
            self._progress(stage, 0.0)
            segments = self._step_source(keys)

            stage = "sentences"
            self._progress(stage, 0.0)
            sentences = self._step_sentences(keys, segments)

            stage = "glossary"
            self._progress(stage, 0.0)
            glossary_llm = self._step_glossary(keys, sentences, overrides)
            glossary = merge_glossary(
                glossary_llm.terms,
                overrides.terms,
                texts=[s.text for s in sentences],
                excluded=overrides.excluded,
            )

            stage = "translation"
            self._progress(stage, 0.0)
            translations = self._step_translation(keys, sentences, glossary, glossary_llm.summary)

            update_review_meta(self.meta, self.cache, self.settings, sentences, translations,
                               glossary, overrides, allow)
            self._save()

            stage = "cues"
            self._progress(stage, 0.0)
            self._step_cues(keys, sentences, translations, glossary)
            self._progress("done", 1.0)
        except PipelineError:
            raise
        except Exception as exc:
            self._save_safely()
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
    glossary: list[GlossaryEntry],
    *,
    export_dir: Path | None,
) -> None:
    """Ghi `cues.json`, `en.srt`, `vi.srt` (nguyên tử), rồi bản xuất vào `export_dir` (D53).

    Đây là điểm ghi kết quả duy nhất (pipeline, reglossary, dịch lại), nên bản xuất luôn khớp cache.
    Xuất lỗi chỉ ghi cảnh báo (`export_video`), không ném lỗi.
    """
    cache.write_step("cues", result)
    atomic_write_text(cache.path("en.srt"), to_srt(result.cues, "en", max_chars=max_chars, glossary=glossary))
    atomic_write_text(cache.path("vi.srt"), to_srt(result.cues, "vi", max_chars=max_chars, glossary=glossary))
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


def reglossary(settings: Settings, video_id: str) -> VideoResult:
    """Áp lại glossary ghi đè mới nhất cho video đã dịch — không gọi dịch vụ trả phí nào.

    Câu và cue giữ nguyên; chỉ glossary, danh sách thuật ngữ của cue và cảnh báo được cập nhật.
    """
    from vietsub.resegment import reassign_terms

    cache = VideoCache(settings.cache_dir, video_id)
    if not cache.step_path("cues").exists():
        raise PipelineError("reglossary", FileNotFoundError(
            f"Video {video_id} chưa có cues.json trong cache — chạy `vietsub run` trước."))
    try:
        overrides = load_overrides(settings.overrides_path)
        allow = allowed_words(settings.allowlist_path)
        meta = cache.load_meta()
        sentences = [Sentence.model_validate(x) for x in cache.read_step("sentences")]
        translations = load_translation(cache)
        llm = GlossaryLLMResult.model_validate(cache.read_step("glossary_llm"))
        glossary = merge_glossary(llm.terms, overrides.terms, texts=[s.text for s in sentences],
                                  excluded=overrides.excluded)
        old = VideoResult.model_validate(cache.read_step("cues"))
        cues = reassign_terms(old.cues, sentences, translations, glossary)
        update_review_meta(meta, cache, settings, sentences, translations, glossary, overrides,
                           allow)
        cache.save_meta(meta)
        result = VideoResult(video_id=video_id, glossary=glossary, cues=cues, meta=meta)
        write_outputs(cache, result, settings.cue_max_chars_per_line, glossary,
                      export_dir=settings.export_dir)
    except PipelineError:
        raise
    except Exception as exc:
        raise PipelineError("reglossary", exc) from exc
    cloud.sync_after_write(settings, video_id)  # meta đã lưu trước write_outputs (D88)
    return result
