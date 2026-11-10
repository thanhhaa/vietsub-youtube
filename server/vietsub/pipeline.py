"""Nối các bước pipeline Phase 1 (task 5.3, design D10, D12, D18).

    overrides (kiểm tra cú pháp) → source → sentences → glossary_llm → translation

Bước có `step_key` khớp và file đầu ra tồn tại được bỏ qua. Khi một bước chạy lại, khoá
đã lưu của mọi bước sau bị xoá để chúng chạy lại theo. `translation.json` ghi dần theo
cụm nên lỗi giữa chừng chỉ phải dịch phần còn thiếu.
Chưa có bước `cues` và `force` (task 8.1).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from vietsub.cache import STEPS, VideoCache, compute_step_keys
from vietsub.config import Settings
from vietsub.cost import CostTracker, Pricing
from vietsub.fetch import VideoSource, fetch_manual_transcript
from vietsub.glossary import Overrides, generate_glossary, load_overrides, merge_glossary
from vietsub.llm import LLMClient
from vietsub.models import PIPELINE_VERSION, GlossaryLLMResult, GlossaryTerm, Meta, Segment, Sentence, Usage
from vietsub.segment import build_sentences
from vietsub.translate import TranslateConfig, Translator
from vietsub.validate import compute_warnings

log = logging.getLogger(__name__)

ProgressCallback = Callable[[str, float], None]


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
    ) -> None:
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

    def _mark_ran(self, step: str, keys: dict[str, str]) -> None:
        """Lưu khoá của bước vừa chạy, xoá khoá mọi bước sau để chúng chạy lại."""
        self.meta.step_keys[step] = keys[step]
        for later in STEPS[STEPS.index(step) + 1 :]:
            self.meta.step_keys.pop(later, None)
        self._save()

    # --- các bước -------------------------------------------------------------

    def _step_source(self, keys: dict[str, str]) -> list[Segment]:
        if self.cache.is_fresh("source", keys, self.meta):
            return [Segment.model_validate(s) for s in self.cache.read_step("source")]
        fetched = fetch_manual_transcript(
            self.source, self.video_id, self.settings.sub_lang_priority
        )
        self.cache.write_step("source", fetched.segments)
        self.meta.source = "manual_subs"
        self.meta.source_lang = fetched.source_lang
        self.meta.title = fetched.title
        self.meta.duration = fetched.duration
        self._mark_ran("source", keys)
        return fetched.segments

    def _step_sentences(self, keys: dict[str, str], segments: list[Segment]) -> list[Sentence]:
        if self.cache.is_fresh("sentences", keys, self.meta):
            return [Sentence.model_validate(s) for s in self.cache.read_step("sentences")]
        s = self.settings
        sentences = build_sentences(
            segments,
            silence_gap_seconds=s.silence_gap_seconds,
            max_words=s.sentence_max_words,
            max_seconds=s.sentence_max_seconds,
        )
        self.cache.write_step("sentences", sentences)
        self._mark_ran("sentences", keys)
        return sentences

    def _step_glossary(
        self, keys: dict[str, str], sentences: list[Sentence], overrides: Overrides
    ) -> GlossaryLLMResult:
        if self.cache.is_fresh("glossary_llm", keys, self.meta):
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
        keys: dict[str, str],
        sentences: list[Sentence],
        glossary: list[GlossaryTerm],
        summary: str,
    ) -> dict[int, str]:
        if self.cache.is_fresh("translation", keys, self.meta):
            done = load_translation(self.cache)
        else:
            done = {}
            self._reset_usage("translation")
            self.cache.write_step("translation", {})
            self._mark_ran("translation", keys)

        def save_chunk(result: dict[int, str]) -> None:
            done.update(result)
            self.cache.write_step("translation", {str(k): done[k] for k in sorted(done)})

        s = self.settings
        translator = Translator(
            client=self.llm if len(done) < len(sentences) else _NoCalls(),
            config=TranslateConfig(
                model=s.translate_model,
                reasoning_effort=s.reasoning_effort,
                chunk_size=s.chunk_size,
                context_before=s.context_before,
                context_after=s.context_after,
                max_retries=s.max_retries,
                min_split_size=s.min_split_size,
                cache_key=f"vietsub-translate-{self.video_id}",
            ),
            sentences=sentences,
            glossary=glossary,
            summary=summary,
            on_chunk=save_chunk,
            on_usage=lambda u: self._add_usage("translation", u),
            on_progress=lambda p: self._progress("translation", p),
        )
        translator.run(dict(done))
        return done

    # --- chạy -----------------------------------------------------------------

    def run(self) -> PipelineResult:
        stage = "overrides"
        try:
            overrides = load_overrides(self.settings.overrides_path)
            keys = compute_step_keys(self.settings)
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

            self.meta.warnings = compute_warnings(
                sentences, translations, glossary, self.settings.min_length_ratio
            )
            self._save()
            self._progress("done", 1.0)
        except PipelineError:
            raise
        except Exception as exc:
            self._save_safely()
            raise PipelineError(stage, exc) from exc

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
) -> PipelineResult:
    return Pipeline(
        settings, video_id, llm=llm, source=source, on_progress=on_progress, pricing=pricing
    ).run()
