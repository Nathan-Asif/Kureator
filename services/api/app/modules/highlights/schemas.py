from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.media.schemas import JobStatus, PaginationMeta


TranscriptStatus = Literal["pending", "processing", "ready", "failed"]


class TranscribeRequest(BaseModel):
    force: bool = Field(
        default=False,
        description="If true, re-run transcription even if a ready transcript already exists.",
    )


class TranscribeJobAccepted(BaseModel):
    media_id: UUID
    job: JobStatus


class TranscriptSegmentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    transcript_id: UUID
    sequence_number: int = Field(ge=0)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    text: str


class TranscriptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    media_id: UUID
    workspace_id: UUID
    language: str | None = None
    full_text: str
    model_size: str | None = None
    provider: str | None = None
    processing_duration_ms: int | None = None
    status: TranscriptStatus
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    segments: list[TranscriptSegmentItem] = Field(default_factory=list)


class TranscriptionStateResponse(BaseModel):
    media_id: UUID
    active: bool
    job: JobStatus | None = None
    transcript: TranscriptResponse | None = None


class HighlightGenerationJobAccepted(BaseModel):
    media_id: UUID
    job: JobStatus


class HighlightGenerationStateResponse(BaseModel):
    media_id: UUID
    active: bool
    transcript_ready: bool
    highlights_count: int = Field(ge=0)
    job: JobStatus | None = None


class HighlightCandidateItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    media_id: UUID
    transcript_id: UUID | None = None
    workspace_id: UUID
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(gt=0.0)
    score: float = Field(ge=0.0, le=1.0)
    rank: int = Field(ge=1)
    explanation: str
    scoring_method: str
    features_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class PaginatedHighlightsResponse(BaseModel):
    items: list[HighlightCandidateItem]
    pagination: PaginationMeta
