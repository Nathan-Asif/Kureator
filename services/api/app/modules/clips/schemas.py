from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.media.schemas import JobStatus, PaginationMeta


ClipStatus = Literal["queued", "rendering", "ready", "failed"]


class ClipCaptionConfig(BaseModel):
    enabled: bool = True
    font_name: str | None = Field(default=None, max_length=64)
    font_size: int | None = Field(default=None, ge=16, le=120)
    margin_v: int | None = Field(default=None, ge=20, le=600)
    max_chars_per_line: int | None = Field(default=None, ge=10, le=60)
    max_lines: int | None = Field(default=None, ge=1, le=4)


class ClipExportRequest(BaseModel):
    highlight_candidate_id: UUID
    title: str | None = Field(default=None, max_length=200)


class ClipCreateRequest(BaseModel):
    media_id: UUID
    highlight_candidate_id: UUID | None = None
    start_seconds: float | None = Field(default=None, ge=0.0)
    end_seconds: float | None = Field(default=None, gt=0.0)
    title: str | None = Field(default=None, max_length=200)
    captions: ClipCaptionConfig | None = None


class ClipItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    media_id: UUID
    highlight_candidate_id: UUID | None = None
    render_job_id: UUID | None = None
    title: str
    start_seconds: float
    end_seconds: float
    storage_key: str | None = None
    width: int
    height: int
    duration_seconds: float
    status: ClipStatus
    error_message: str | None = None
    render_config_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ClipJobAccepted(BaseModel):
    clip: ClipItem
    job: JobStatus


class PaginatedClipsResponse(BaseModel):
    items: list[ClipItem]
    pagination: PaginationMeta
