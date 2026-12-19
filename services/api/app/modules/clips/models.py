from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.modules.media.models import utc_now


CLIP_STATUSES = ("queued", "rendering", "ready", "failed")


class Clip(Base):
    """Persisted rendered vertical clip record and render configuration."""

    __tablename__ = "clips"
    __table_args__ = (
        CheckConstraint("start_seconds >= 0", name="ck_clips_start_non_negative"),
        CheckConstraint("end_seconds > start_seconds", name="ck_clips_end_gt_start"),
        CheckConstraint("duration_seconds > 0", name="ck_clips_duration_positive"),
        CheckConstraint("width > 0 AND height > 0", name="ck_clips_dimensions_positive"),
        CheckConstraint(
            "status IN ('queued', 'rendering', 'ready', 'failed')",
            name="ck_clips_status_valid",
        ),
        Index("ix_clips_workspace_created", "workspace_id", "created_at"),
        Index("ix_clips_workspace_media", "workspace_id", "media_id"),
        Index("ix_clips_render_job_id", "render_job_id"),
        Index("ix_clips_highlight_candidate_id", "highlight_candidate_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("media.id", ondelete="CASCADE"),
        nullable=False,
    )
    highlight_candidate_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("highlight_candidates.id", ondelete="SET NULL"),
        nullable=True,
    )
    render_job_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("processing_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True, unique=True)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=1080)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=1920)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    render_config_json: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
