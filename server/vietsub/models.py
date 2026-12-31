"""Cấu trúc dữ liệu trao đổi giữa các bước pipeline, cache và API (design D12, D16)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, field_validator, model_serializer

# Tăng khi đổi code ảnh hưởng tới đầu ra mà step_key không bắt được (vd. cách dựng prompt).
PIPELINE_VERSION = 2

TranscriptSource = Literal["manual_subs", "auto_captions", "transcribed"]
JobState = Literal["queued", "running", "done", "error"]
JobKind = Literal["translate", "retranslate", "voice_track"]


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


class KeepTerm(BaseModel):
    """Một thuật ngữ giữ nguyên tiếng Anh của video (D115). Không có nghĩa, không hiển thị.

    `reading`: phiên âm IPA giọng Anh (D126), lưu để dùng về sau; mục từ danh sách cho phép có
    `reading` rỗng.
    """

    en: str
    aliases: list[str] = Field(default_factory=list)
    reading: str = ""


class SummaryResult(BaseModel):
    """Kết quả bước `summary` (D114) — nội dung `summary.json`."""

    summary: str
    keep_terms: list[KeepTerm] = Field(default_factory=list)


class Cue(BaseModel):
    """Một cue hiển thị. `cues.json` cũ có `terms` → bị bỏ qua khi đọc (D116).

    `sid`: `id` của câu (`sentences.json`) sinh ra cue (D131); `None` (cache cũ) thì không ghi ra JSON.
    """

    model_config = ConfigDict(extra="ignore")

    id: int
    start: float
    end: float
    en: str
    vi: str
    sid: int | None = None

    @model_serializer(mode="wrap")
    def _drop_empty_sid(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if data.get("sid") is None:
            data.pop("sid", None)
        return data


WarningType = Literal["length_ratio", "english_word", "foreign_script", "speaker_label"]


class TranslationWarning(BaseModel):
    """Cảnh báo theo câu, không chặn kết quả, ghi vào `meta.warnings` (D27).

    - `length_ratio`: `ratio`;
    - `english_word`: `words` (cụm tiếng Anh);
    - `foreign_script`: `words` (đoạn chữ lạ); `speaker_label`: `label` (nhãn bị mất).
    """

    type: WarningType
    id: int
    ratio: float | None = None
    words: list[str] | None = None
    label: str | None = None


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
    """Nội dung `meta.json` / trường `meta` của `cues.json`.

    `meta.json` của phiên bản trước D116 có cảnh báo nghĩa thuật ngữ và cảnh báo `missing_term`:
    trường lạ bị bỏ qua, cảnh báo loại đã bỏ bị lọc khi đọc.
    """

    model_config = ConfigDict(extra="ignore")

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
    review_open: int = 0  # số câu còn vấn đề chưa bỏ qua (D27)
    pipeline_version: int = PIPELINE_VERSION
    step_keys: dict[str, str] = Field(default_factory=dict)
    # Token theo bước của kết quả hiện có trong cache; tổng tokens_* = tổng các bước.
    step_usage: dict[str, Usage] = Field(default_factory=dict)
    # Dịch vụ đã chép lời, dạng "<provider>/<model>" (D103); video cũ / không chép lời → None.
    transcriber: str | None = None
    transcriber_skipped: list[SkippedTranscriber] = Field(default_factory=list)

    @field_validator("warnings", mode="before")
    @classmethod
    def _drop_removed_warnings(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [w for w in value
                    if not (isinstance(w, dict) and w.get("type") == "missing_term")]
        return value


class VideoResult(BaseModel):
    """Nội dung `cues.json` (D16). Trường của phiên bản trước D116 bị bỏ qua khi đọc."""

    model_config = ConfigDict(extra="ignore")

    video_id: str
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
    code: str | None = None  # mã `VoiceError` khi job `voice_track` lỗi ở dịch vụ đọc (D193)
    cost_usd: float = 0.0


# ---------------------------------------------------------------------------
# Báo cáo kiểm tra bản dịch (D20, D31) — tính khi yêu cầu, không lưu cache
# ---------------------------------------------------------------------------

IssueType = Literal["length_ratio", "english_word", "foreign_script", "speaker_label"]


class ReviewIssue(BaseModel):
    """Một vấn đề có khoá riêng để bỏ qua (D27): một cụm hay một lý do của một câu."""

    key: str
    type: IssueType
    words: list[str] | None = None
    label: str | None = None
    ratio: float | None = None
    ignored: bool = False


class ReviewSentence(BaseModel):
    id: int
    start: float
    end: float
    en: str
    vi: str
    issues: list[ReviewIssue]


class ReviewEstimate(BaseModel):
    """Chi phí ước tính (USD) của thao tác trả phí (D31)."""

    retranslate_per_sentence_usd: float


class ReviewReport(BaseModel):
    video_id: str
    counts: dict[str, int]  # số CÂU có vấn đề loại đó chưa bỏ qua (D27)
    open: int  # số câu còn vấn đề chưa bỏ qua
    ignored: int  # số câu có vấn đề đã bỏ qua
    sentences: list[ReviewSentence]
    estimate: ReviewEstimate | None = None
    # chữ thường, sắp xếp
    allowlist: list[str] = Field(default_factory=list)  # file người dùng, không gồm BUILTIN_ALLOW
    builtin_allow: list[str] = Field(default_factory=list)
