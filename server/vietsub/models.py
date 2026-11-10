"""Cấu trúc dữ liệu trao đổi giữa các bước pipeline, cache và API (design D12, D16)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# Tăng khi đổi code ảnh hưởng tới đầu ra mà step_key không bắt được (vd. cách dựng prompt).
PIPELINE_VERSION = 2

TranscriptSource = Literal["manual_subs", "auto_captions", "transcribed"]
GlossarySource = Literal["llm", "override"]
JobState = Literal["queued", "running", "done", "error"]


class Segment(BaseModel):
    """Một mảnh transcript có timestamp (giây, tính theo toàn video)."""

    start: float
    end: float
    text: str


class Sentence(BaseModel):
    """Câu tiếng Anh hoàn chỉnh sau khi ghép mảnh (D4)."""

    id: int
    start: float
    end: float
    text: str


class GlossaryTerm(BaseModel):
    """Một mục glossary chưa gắn nguồn (dạng trả về của lượt 1 hoặc file ghi đè)."""

    en: str
    vi: str
    aliases: list[str] = Field(default_factory=list)


class GlossaryEntry(GlossaryTerm):
    """Mục glossary đã trộn, có nguồn `llm` hoặc `override`."""

    source: GlossarySource


class GlossaryLLMResult(BaseModel):
    """Kết quả lượt 1 (D5) — nội dung `glossary_llm.json`."""

    summary: str
    terms: list[GlossaryTerm]


class Cue(BaseModel):
    id: int
    start: float
    end: float
    en: str
    vi: str
    terms: list[str] = Field(default_factory=list)


class TranslationWarning(BaseModel):
    """Cảnh báo không chặn kết quả, ghi vào `meta.warnings`."""

    type: Literal["missing_term", "length_ratio"]
    id: int
    terms: list[str] | None = None
    ratio: float | None = None


class Usage(BaseModel):
    """Token của một hoặc nhiều lần gọi model."""

    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            tokens_in=self.tokens_in + other.tokens_in,
            tokens_cached=self.tokens_cached + other.tokens_cached,
            tokens_out=self.tokens_out + other.tokens_out,
        )


class Meta(BaseModel):
    """Nội dung `meta.json` / trường `meta` của `cues.json`."""

    model: str | None = None
    source: TranscriptSource | None = None
    source_lang: str | None = None
    title: str | None = None
    duration: float | None = None
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    audio_minutes: float = 0.0
    cost_usd: float = 0.0
    warnings: list[TranslationWarning] = Field(default_factory=list)
    pipeline_version: int = PIPELINE_VERSION
    step_keys: dict[str, str] = Field(default_factory=dict)
    # Token theo bước của kết quả hiện có trong cache; tổng tokens_* = tổng các bước.
    step_usage: dict[str, Usage] = Field(default_factory=dict)


class VideoResult(BaseModel):
    """Nội dung `cues.json` (D16)."""

    video_id: str
    glossary: list[GlossaryEntry]
    cues: list[Cue]
    meta: Meta


class JobStatus(BaseModel):
    """Trạng thái job trả về từ `GET /jobs/{job_id}` (D14)."""

    job_id: str
    video_id: str
    status: JobState
    stage: str | None = None
    progress: float = 0.0
    message: str | None = None
    cost_usd: float = 0.0
