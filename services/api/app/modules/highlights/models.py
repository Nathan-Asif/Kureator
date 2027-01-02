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
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.media.models import utc_now


TRANSCRIPT_STATUSES = ("pending", "processing", "ready", "failed")


class Transcript(Base):
    """Persisted media transcript metadata and full text."""

    __tablename__ = "transcripts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed')",
            name="ck_transcripts_status_valid",
        ),
        UniqueConstraint("media_id", name="uq_transcripts_media_id"),
        Index("ix_transcripts_workspace_id", "workspace_id"),
        Index("ix_transcripts_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    media_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("media.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    language: Mapped[str | None] = mapped_column(String(32), nullable=True)
    full_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_size: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="transcript",
        cascade="all, delete-orphan",
        order_by="TranscriptSegment.sequence_number",
    )


class TranscriptSegment(Base):
    """Timestamped transcript segment belonging to a Transcript."""

    __tablename__ = "transcript_segments"
    __table_args__ = (
        CheckConstraint("start_seconds >= 0", name="ck_transcript_segments_start_non_negative"),
        CheckConstraint(
            "end_seconds >= start_seconds",
            name="ck_transcript_segments_end_gte_start",
        ),
        CheckConstraint(
            "sequence_number >= 0",
            name="ck_transcript_segments_seq_non_negative",
        ),
        UniqueConstraint(
            "transcript_id",
            "sequence_number",
            name="uq_transcript_segments_transcript_seq",
        ),
        Index(
            "ix_transcript_segments_transcript_seq",
            "transcript_id",
            "sequence_number",
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    transcript_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=False,
    )
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)

    transcript: Mapped[Transcript] = relationship(back_populates="segments")


class HighlightCandidate(Base):
    """Ranked highlight candidate derived from transcript and timing features."""

    __tablename__ = "highlight_candidates"
    __table_args__ = (
        CheckConstraint("start_seconds >= 0", name="ck_highlight_candidates_start_non_negative"),
        CheckConstraint(
            "end_seconds > start_seconds",
            name="ck_highlight_candidates_end_gt_start",
        ),
        CheckConstraint(
            "score >= 0.0 AND score <= 1.0",
            name="ck_highlight_candidates_score_range",
        ),
        CheckConstraint("rank >= 1", name="ck_highlight_candidates_rank_positive"),
        UniqueConstraint(
            "media_id",
            "scoring_method",
            "rank",
            name="uq_highlight_candidates_media_method_rank",
        ),
        Index("ix_highlight_candidates_media_rank", "media_id", "rank"),
        Index("ix_highlight_candidates_workspace_media", "workspace_id", "media_id"),
        Index("ix_highlight_candidates_transcript_id", "transcript_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    media_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("media.id", ondelete="CASCADE"),
        nullable=False,
    )
    transcript_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transcripts.id", ondelete="SET NULL"),
        nullable=True,
    )
    workspace_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    scoring_method: Mapped[str] = mapped_column(String(64), nullable=False)
    features_json: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
