"""Cấu hình vietsub, đọc từ biến môi trường (tiền tố `VIETSUB_`) và `server/.env`.

`OPENAI_API_KEY`, key của dịch vụ transcription (`DEEPGRAM_API_KEY`, `REVAI_ACCESS_TOKEN`,
`ASSEMBLYAI_API_KEY`) và key của Voice sub (`GOOGLE_TTS_API_KEY`) không có tiền tố. Key được giữ trong `SecretStr` nên không bao giờ hiện ra
trong `repr`/`str`/log.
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

# Dịch vụ transcription (add-transcribe-providers D106) → tên biến môi trường của key.
TRANSCRIBE_PROVIDERS: tuple[str, ...] = ("deepgram", "revai", "assemblyai", "whisper")
DEFAULT_TRANSCRIBE_PROVIDERS: list[str] = list(TRANSCRIBE_PROVIDERS)
PROVIDER_KEY_ENV: dict[str, str] = {
    "deepgram": "DEEPGRAM_API_KEY",
    "revai": "REVAI_ACCESS_TOKEN",
    "assemblyai": "ASSEMBLYAI_API_KEY",
    "whisper": "OPENAI_API_KEY",
}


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

    # --- Dịch vụ transcription (add-transcribe-providers D98, D106) -------
    deepgram_api_key: SecretStr | None = Field(default=None, validation_alias="DEEPGRAM_API_KEY")
    revai_access_token: SecretStr | None = Field(default=None, validation_alias="REVAI_ACCESS_TOKEN")
    assemblyai_api_key: SecretStr | None = Field(default=None, validation_alias="ASSEMBLYAI_API_KEY")
    # Thứ tự thử; rỗng → mặc định; tên lạ/trùng → lỗi cấu hình. Không nằm trong khoá bước (D102).
    transcribe_providers: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_TRANSCRIBE_PROVIDERS)
    )
    transcribe_max_attempts: int = Field(default=5, ge=1)
    transcribe_timeout_seconds: float = Field(default=600.0, gt=0)

    # --- Voice sub (add-voice-sub D160) -----------------------------------
    google_tts_api_key: SecretStr | None = Field(default=None, validation_alias="GOOGLE_TTS_API_KEY")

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
    # Kho key của dịch vụ AI (remove-glossary-add-word-lookup D108); bản cloud thêm giá trị mới.
    key_store: Literal["keychain"] = "keychain"

    # --- Đường dẫn (D12) -------------------------------------------------
    cache_dir: Path = Path("~/.vietsub/cache")
    allowlist_path: Path = Path("~/.vietsub/english_allowlist.yaml")
    # Thư mục xuất en.srt/vi.srt/cues.json theo <video_id>/ (add-export-dir D52); rỗng = tắt.
    export_dir: Path | None = Path("~/Documents/Vietsub")

    # --- Đồng bộ lên Cloudflare R2 (add-cloud-dashboard D95) ---------------
    # Đủ bốn giá trị thì bật; không có giá trị nào thì tắt; thiếu một phần thì tắt và cảnh báo.
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: SecretStr | None = None
    r2_bucket: str | None = None

    @field_validator("r2_account_id", "r2_access_key_id", "r2_secret_access_key", "r2_bucket",
                     mode="before")
    @classmethod
    def _empty_r2(cls, value: Any) -> Any:
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("deepgram_api_key", "revai_access_token", "assemblyai_api_key", "google_tts_api_key",
                     mode="before")
    @classmethod
    def _empty_key(cls, value: Any) -> Any:
        # key rỗng hoặc chỉ có khoảng trắng coi như thiếu (D106)
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("transcribe_providers", mode="before")
    @classmethod
    def _split_providers(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = [part.strip().lower() for part in value.split(",") if part.strip()]
        if isinstance(value, list) and not value:
            return list(DEFAULT_TRANSCRIBE_PROVIDERS)
        return value

    @field_validator("transcribe_providers", mode="after")
    @classmethod
    def _check_providers(cls, value: list[str]) -> list[str]:
        unknown = [name for name in value if name not in TRANSCRIBE_PROVIDERS]
        if unknown:
            raise ValueError(
                f"VIETSUB_TRANSCRIBE_PROVIDERS có dịch vụ không hỗ trợ: {', '.join(unknown)} "
                f"(chỉ nhận {', '.join(TRANSCRIBE_PROVIDERS)})"
            )
        duplicates = sorted({name for name in value if value.count(name) > 1})
        if duplicates:
            raise ValueError(f"VIETSUB_TRANSCRIBE_PROVIDERS khai báo trùng: {', '.join(duplicates)}")
        return value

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

    @field_validator("cache_dir", "allowlist_path", "export_dir", mode="after")
    @classmethod
    def _expand_user(cls, value: Path | None) -> Path | None:
        return value.expanduser() if value is not None else None

    def _r2_values(self) -> dict[str, str | None]:
        secret = self.r2_secret_access_key.get_secret_value() if self.r2_secret_access_key else None
        return {
            "VIETSUB_R2_ACCOUNT_ID": self.r2_account_id,
            "VIETSUB_R2_ACCESS_KEY_ID": self.r2_access_key_id,
            "VIETSUB_R2_SECRET_ACCESS_KEY": secret or None,
            "VIETSUB_R2_BUCKET": self.r2_bucket,
        }

    @property
    def cloud_sync_enabled(self) -> bool:
        """Đồng bộ lên R2 chỉ bật khi có đủ bốn giá trị `VIETSUB_R2_*` (D95)."""
        return all(self._r2_values().values())

    def missing_cloud_settings(self) -> list[str]:
        """Tên biến `VIETSUB_R2_*` còn thiếu khi cấu hình chỉ có một phần.

        Không có giá trị nào (chưa cấu hình) hoặc đủ cả bốn → danh sách rỗng."""
        values = self._r2_values()
        if not any(values.values()):
            return []
        return [name for name, value in values.items() if not value]

    def provider_key(self, provider: str) -> str | None:
        """Key của dịch vụ transcription dạng chuỗi; thiếu hoặc rỗng → `None` (D106)."""
        secret = {
            "deepgram": self.deepgram_api_key,
            "revai": self.revai_access_token,
            "assemblyai": self.assemblyai_api_key,
            "whisper": self.openai_api_key,
        }[provider]
        if secret is None:
            return None
        value = secret.get_secret_value().strip()
        return value or None

    def require_api_key(self) -> str:
        """Trả key dạng chuỗi cho client OpenAI; lỗi rõ ràng (không lộ giá trị) nếu thiếu."""
        if self.openai_api_key is None or not self.openai_api_key.get_secret_value():
            raise RuntimeError(
                "Chưa có key OpenAI: nhập ở tab \"Dịch vụ AI\" trong popup hoặc đặt OPENAI_API_KEY "
                "trong server/.env (xem docs/api-key.md)."
            )
        return self.openai_api_key.get_secret_value()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
