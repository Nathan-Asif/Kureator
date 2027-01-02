from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-based application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "kureator-api"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/kureator"
    storage_root: str = "./storage"
    max_upload_size_bytes: int = 524_288_000  # 500 MiB default

    ffprobe_path: str = "ffprobe"
    ffprobe_timeout_seconds: int = 30

    # Host FFmpeg vertical clip rendering settings (M3-01)
    ffmpeg_path: str = "ffmpeg"
    ffmpeg_timeout_seconds: int = 300
    clip_render_crf: int = 23
    clip_render_preset: str = "medium"
    clip_output_width: int = 1080
    clip_output_height: int = 1920
    clip_audio_bitrate: str = "128k"
    clip_caption_font_name: str = "Arial"
    clip_caption_font_size: int = 56
    clip_caption_margin_v: int = 160
    clip_caption_max_chars_per_line: int = 28
    clip_caption_max_lines: int = 2

    # Highlight highlight-export (M4-03): aspect-preserving MP4 with optional watermark
    clip_export_crf: int = 20
    clip_export_preset: str = "medium"
    clip_export_audio_bitrate: str = "128k"
    clip_export_watermark_text: str = "Kureator"
    clip_export_watermark_font_file: str | None = None
    clip_export_max_resolution_height: int = 1080

    # Faster-Whisper transcription settings (M2-01, M4-01)
    transcription_extract_audio: bool = True
    whisper_model_size: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_language: str | None = None
    whisper_beam_size: int = 5
    whisper_vad_filter: bool = True

    # Native background worker settings (M2-01)
    worker_poll_interval_seconds: float = 2.0

    # Baseline highlight generation and ranking settings (M2-01, M4-02)
    highlight_window_seconds: float = 30.0
    highlight_stride_seconds: float = 10.0
    highlight_min_duration_seconds: float = 15.0
    highlight_max_duration_seconds: float = 60.0
    highlight_pause_threshold_seconds: float = 2.0
    highlight_max_overlap_ratio: float = 0.4
    highlight_max_candidates: int = 10
    highlight_weight_speech_density: float = 0.24
    highlight_weight_keyword_signals: float = 0.14
    highlight_weight_question_hook: float = 0.10
    highlight_weight_sentence_completeness: float = 0.14
    highlight_weight_opening_hook: float = 0.16
    highlight_weight_qa_pattern: float = 0.10
    highlight_weight_duration_fit: float = 0.12
    highlight_weight_repetition_filler: float = 0.18

    # Temporary development-only identity (disabled by default; never valid outside development)
    allow_dev_identity: bool = False
    dev_workspace_id: UUID | None = None
    dev_user_id: UUID | None = None

    # Authentication, JWT, cookie, CSRF, and rate limiting (M4)
    jwt_secret_key: str = "dev-only-insecure-secret-change-me-32-bytes"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "kureator-api"
    jwt_audience: str = "kureator-web"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14

    auth_cookie_secure: bool | None = None
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_domain: str | None = None
    auth_access_cookie_name: str = "kureator_access_token"
    auth_refresh_cookie_name: str = "kureator_refresh_token"
    auth_csrf_cookie_name: str = "kureator_csrf_token"
    auth_csrf_header_name: str = "X-CSRF-Token"

    auth_rate_limit_max_attempts: int = 10
    auth_rate_limit_window_seconds: int = 60

    # Stripe Sandbox configuration (M3-03A/B; test-mode keys only — live keys rejected)
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    frontend_base_url: str = "http://localhost:3000"
    stripe_checkout_lock_minutes: int = 15

    @property
    def cookie_secure(self) -> bool:
        """Return whether auth cookies must set the Secure flag."""
        if self.auth_cookie_secure is not None:
            return self.auth_cookie_secure
        return self.app_env == "production"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator(
        "dev_workspace_id",
        "dev_user_id",
        "whisper_language",
        "auth_cookie_domain",
        "stripe_secret_key",
        "stripe_webhook_secret",
        "clip_export_watermark_font_file",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, value: str | UUID | None) -> str | UUID | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
