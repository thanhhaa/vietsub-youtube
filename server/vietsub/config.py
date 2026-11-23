"""Cấu hình vietsub, đọc từ biến môi trường (tiền tố `VIETSUB_`) và `server/.env`.

`OPENAI_API_KEY` là ngoại lệ duy nhất không có tiền tố. Key được giữ trong `SecretStr`
nên không bao giờ hiện ra trong `repr`/`str`/log.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = SERVER_DIR / ".env"

ReasoningEffort = Literal["minimal", "low", "medium", "high"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VIETSUB_",
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # --- Model / API -------------------------------------------------------
    openai_api_key: SecretStr | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    translate_model: str = "gpt-5.4-mini"
    transcribe_model: str = "whisper-1"
    reasoning_effort: ReasoningEffort = "low"
    cost_warn_usd: float = 2.0

    # --- Nguồn transcript (D2, D3) ----------------------------------------
    allow_auto_captions: bool = False
    sub_lang_priority: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["en", "en-US", "en-GB"]
    )
    audio_chunk_seconds: int = 600

    # --- Ghép câu (D4) ----------------------------------------------------
    silence_gap_seconds: float = 1.2
    sentence_max_words: int = 40
    sentence_max_seconds: float = 15.0
    # Tách mảnh transcription tại dấu kết thúc câu nằm giữa mảnh (D25).
    split_transcribed_segments: bool = True
    # Bám ranh giới câu ước lượng vào khoảng lặng của audio (align-cue-timing D70).
    snap_window_seconds: float = 1.0
    snap_min_silence_seconds: float = 0.25

    # --- Dịch (D5, D6) ----------------------------------------------------
    chunk_size: int = 40
    context_before: int = 5
    context_after: int = 3
    max_retries: int = 2
    min_split_size: int = 5
    term_retries: int = 1

    # --- Kiểm tra ---------------------------------------------------------
    min_length_ratio: float = 0.6

    # --- Cue (D11) --------------------------------------------------------
    cue_max_lines: int = 2
    cue_max_chars_per_line: int = 42
    cue_min_seconds: float = 1.0
    # Giữ cue cuối của câu thêm tối đa chừng này giây, không chồng câu sau (align-cue-timing D73).
    cue_linger_seconds: float = 0.5

    # --- Server (D14) -----------------------------------------------------
    host: str = "127.0.0.1"
    port: int = 8765
    extension_id: str = ""

    # --- Đường dẫn (D12, D10) ---------------------------------------------
    cache_dir: Path = Path("~/.vietsub/cache")
    overrides_path: Path = Path("~/.vietsub/glossary_overrides.yaml")
    allowlist_path: Path = Path("~/.vietsub/english_allowlist.yaml")
    # Thư mục xuất en.srt/vi.srt/cues.json theo <video_id>/ (add-export-dir D52); rỗng = tắt.
    export_dir: Path | None = Path("~/Documents/Vietsub")

    @field_validator("export_dir", mode="before")
    @classmethod
    def _empty_export_dir(cls, value: Any) -> Any:
        # pydantic hiểu "" là Path(".") (thư mục làm việc) — rỗng phải là "tắt"
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value

    @field_validator("sub_lang_priority", mode="before")
    @classmethod
    def _split_langs(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("cache_dir", "overrides_path", "allowlist_path", "export_dir", mode="after")
    @classmethod
    def _expand_user(cls, value: Path | None) -> Path | None:
        return value.expanduser() if value is not None else None

    def require_api_key(self) -> str:
        """Trả key dạng chuỗi cho client OpenAI; lỗi rõ ràng (không lộ giá trị) nếu thiếu."""
        if self.openai_api_key is None or not self.openai_api_key.get_secret_value():
            raise RuntimeError(
                "Chưa cấu hình OPENAI_API_KEY trong server/.env (xem docs/api-key.md)."
            )
        return self.openai_api_key.get_secret_value()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
