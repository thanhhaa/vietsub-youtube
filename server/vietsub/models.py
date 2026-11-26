"""Cấu trúc dữ liệu trao đổi giữa các bước pipeline, cache và API (design D12, D16)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, SerializerFunctionWrapHandler, model_serializer

# Tăng khi đổi code ảnh hưởng tới đầu ra mà step_key không bắt được (vd. cách dựng prompt).
PIPELINE_VERSION = 2

TranscriptSource = Literal["manual_subs", "auto_captions", "transcribed"]
GlossarySource = Literal["llm", "override"]
JobState = Literal["queued", "running", "done", "error"]
JobKind = Literal["translate", "retranslate", "suggest"]


class Word(BaseModel):
    """Một từ có thời gian (giây, tính theo toàn video) — lớp căn thời gian (align-cue-timing D65).

    `text` giữ dấu câu và chữ hoa như trong text của mảnh. `timed=False`: thời gian ước lượng
    theo tỉ lệ ký tự, không phải do dịch vụ trả về.
    """

    text: str
    start: float
    end: float
    timed: bool = True


class _OptionalWords(BaseModel):
    """Trường `words` (khai báo ở lớp con, đứng cuối) là `None` thì không ghi ra JSON, để cache
    không có thời gian từ giữ nguyên từng byte (D67)."""

    @model_serializer(mode="wrap")
    def _drop_empty_words(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if data.get("words") is None:
            data.pop("words", None)
        return data


class Segment(_OptionalWords):
    """Một mảnh transcript có timestamp (giây, tính theo toàn video)."""

    start: float
    end: float
    text: str
    words: list[Word] | None = None


class Sentence(_OptionalWords):
    """Câu tiếng Anh hoàn chỉnh sau khi ghép mảnh (D4). `words`: chỉ khi có thời gian từ thật."""

    id: int
    start: float
    end: float
    text: str
    words: list[Word] | None = None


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


WarningType = Literal["missing_term", "length_ratio", "english_word", "foreign_script", "speaker_label"]
WordAction = Literal["translate", "glossary"]
GlossReason = Literal["starts_english", "english_word", "self_term"]


class TranslationWarning(BaseModel):
    """Cảnh báo theo câu, không chặn kết quả, ghi vào `meta.warnings` (D27).

    - `missing_term`: `terms`; `length_ratio`: `ratio`;
    - `english_word`: `words` (cụm tiếng Anh) + `actions` (gợi ý mặc định theo từng cụm);
    - `foreign_script`: `words` (đoạn chữ lạ); `speaker_label`: `label` (nhãn bị mất).
    """

    type: WarningType
    id: int
    terms: list[str] | None = None
    ratio: float | None = None
    words: list[str] | None = None
    actions: list[WordAction] | None = None
    label: str | None = None


class GlossaryWarning(BaseModel):
    """Vấn đề nghĩa của một mục glossary (D24, D27)."""

    term: str
    reasons: list[GlossReason]
    words: list[str] = Field(default_factory=list)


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


SkipReason = Literal["missing_key", "auth", "no_credit"]


class SkippedTranscriber(BaseModel):
    """Dịch vụ transcription bị bỏ qua và lý do (add-transcribe-providers D103)."""

    provider: str
    reason: SkipReason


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
    glossary_warnings: list[GlossaryWarning] = Field(default_factory=list)
    review_open: int = 0  # số mục (câu/thuật ngữ) còn vấn đề chưa bỏ qua (D27)
    pipeline_version: int = PIPELINE_VERSION
    step_keys: dict[str, str] = Field(default_factory=dict)
    # Token theo bước của kết quả hiện có trong cache; tổng tokens_* = tổng các bước.
    step_usage: dict[str, Usage] = Field(default_factory=dict)
    # Dịch vụ đã chép lời, dạng "<provider>/<model>" (D103); video cũ / không chép lời → None.
    transcriber: str | None = None
    transcriber_skipped: list[SkippedTranscriber] = Field(default_factory=list)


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
    kind: JobKind = "translate"
    status: JobState
    stage: str | None = None
    progress: float = 0.0
    message: str | None = None
    cost_usd: float = 0.0
    result: dict[str, Any] | None = None  # kết quả job `suggest` (D32)


# ---------------------------------------------------------------------------
# Báo cáo kiểm tra bản dịch (D20, D31) — tính khi yêu cầu, không lưu cache
# ---------------------------------------------------------------------------

IssueType = Literal[
    "missing_term", "length_ratio", "english_word", "foreign_script", "speaker_label", "gloss"
]


class ReviewIssue(BaseModel):
    """Một vấn đề có khoá riêng để bỏ qua (D27): một cụm, một thuật ngữ hay một lý do."""

    key: str
    type: IssueType
    words: list[str] | None = None
    terms: list[str] | None = None
    label: str | None = None
    ratio: float | None = None
    actions: list[WordAction] | None = None
    reason: GlossReason | None = None
    ignored: bool = False


class ReviewSentence(BaseModel):
    id: int
    start: float
    end: float
    en: str
    vi: str
    issues: list[ReviewIssue]


class ReviewGlossaryItem(BaseModel):
    term: str
    vi: str
    source: GlossarySource
    issues: list[ReviewIssue]


class ReviewEstimate(BaseModel):
    """Chi phí ước tính (USD) của thao tác trả phí (D31)."""

    retranslate_per_sentence_usd: float
    suggest_base_usd: float
    suggest_per_phrase_usd: float


class ReviewConflict(BaseModel):
    """Một từ vừa trong danh sách cho phép của người dùng vừa có `từ: ~` (D44)."""

    allow: str
    excluded: str


class ReviewReport(BaseModel):
    video_id: str
    counts: dict[str, int]  # số MỤC (câu/thuật ngữ) có vấn đề loại đó chưa bỏ qua (D27)
    open: int  # số mục còn vấn đề chưa bỏ qua
    ignored: int  # số mục có vấn đề đã bỏ qua
    sentences: list[ReviewSentence]
    glossary: list[ReviewGlossaryItem]
    estimate: ReviewEstimate | None = None
    # D44 — chữ thường, sắp xếp; xung đột không phải vấn đề, không tính vào `counts`/`open`
    allowlist: list[str] = Field(default_factory=list)  # file người dùng, không gồm BUILTIN_ALLOW
    builtin_allow: list[str] = Field(default_factory=list)
    excluded: list[str] = Field(default_factory=list)
    conflicts: list[ReviewConflict] = Field(default_factory=list)
