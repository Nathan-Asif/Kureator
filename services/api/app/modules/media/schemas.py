from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


MediaStatus = Literal["pending", "processing", "ready", "failed"]
JobState = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class MediaItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    owner_user_id: UUID
    title: str
    source_type: str
    original_filename: str
    storage_key: str
    mime_type: str
    file_size_bytes: int
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    status: MediaStatus
    created_at: datetime
    updated_at: datetime


class JobStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    media_id: UUID
    workspace_id: UUID
    job_type: str
    state: JobState
    progress: int = Field(ge=0, le=100)
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class MediaUploadResponse(BaseModel):
    media: MediaItem
    job: JobStatus


class PaginationMeta(BaseModel):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total_items: int = Field(ge=0)
    total_pages: int = Field(ge=0)


class PaginatedMediaResponse(BaseModel):
    items: list[MediaItem]
    pagination: PaginationMeta
