"""Add transcripts, transcript_segments, highlight_candidates, and active job uniqueness index

Revision ID: 0002_transcripts_and_highlights
Revises: 0001_initial_media_and_jobs
Create Date: 2026-12-19 21:35:00+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_transcripts_and_highlights"
down_revision: Union[str, Sequence[str], None] = "0001_initial_media_and_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "transcripts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=True),
        sa.Column("full_text", sa.Text(), nullable=False),
        sa.Column("model_size", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed')",
            name="ck_transcripts_status_valid",
        ),
        sa.ForeignKeyConstraint(["media_id"], ["media.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("media_id", name="uq_transcripts_media_id"),
    )
    op.create_index("ix_transcripts_status", "transcripts", ["status"], unique=False)
    op.create_index("ix_transcripts_workspace_id", "transcripts", ["workspace_id"], unique=False)

    op.create_table(
        "transcript_segments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transcript_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("start_seconds", sa.Float(), nullable=False),
        sa.Column("end_seconds", sa.Float(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.CheckConstraint("start_seconds >= 0", name="ck_transcript_segments_start_non_negative"),
        sa.CheckConstraint(
            "end_seconds >= start_seconds",
            name="ck_transcript_segments_end_gte_start",
        ),
        sa.CheckConstraint(
            "sequence_number >= 0",
            name="ck_transcript_segments_seq_non_negative",
        ),
        sa.ForeignKeyConstraint(["transcript_id"], ["transcripts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "transcript_id",
            "sequence_number",
            name="uq_transcript_segments_transcript_seq",
        ),
    )
    op.create_index(
        "ix_transcript_segments_transcript_seq",
        "transcript_segments",
        ["transcript_id", "sequence_number"],
        unique=False,
    )

    op.create_table(
        "highlight_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("start_seconds", sa.Float(), nullable=False),
        sa.Column("end_seconds", sa.Float(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("scoring_method", sa.String(length=64), nullable=False),
        sa.Column("features_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "start_seconds >= 0",
            name="ck_highlight_candidates_start_non_negative",
        ),
        sa.CheckConstraint(
            "end_seconds > start_seconds",
            name="ck_highlight_candidates_end_gt_start",
        ),
        sa.CheckConstraint(
            "score >= 0.0 AND score <= 1.0",
            name="ck_highlight_candidates_score_range",
        ),
        sa.CheckConstraint("rank >= 1", name="ck_highlight_candidates_rank_positive"),
        sa.ForeignKeyConstraint(["media_id"], ["media.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "media_id",
            "scoring_method",
            "rank",
            name="uq_highlight_candidates_media_method_rank",
        ),
    )
    op.create_index(
        "ix_highlight_candidates_media_rank",
        "highlight_candidates",
        ["media_id", "rank"],
        unique=False,
    )
    op.create_index(
        "ix_highlight_candidates_workspace_media",
        "highlight_candidates",
        ["workspace_id", "media_id"],
        unique=False,
    )

    op.create_index(
        "ix_processing_jobs_active_media_type",
        "processing_jobs",
        ["media_id", "job_type"],
        unique=True,
        postgresql_where=sa.text("state IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("ix_processing_jobs_active_media_type", table_name="processing_jobs")

    op.drop_index("ix_highlight_candidates_workspace_media", table_name="highlight_candidates")
    op.drop_index("ix_highlight_candidates_media_rank", table_name="highlight_candidates")
    op.drop_table("highlight_candidates")

    op.drop_index("ix_transcript_segments_transcript_seq", table_name="transcript_segments")
    op.drop_table("transcript_segments")

    op.drop_index("ix_transcripts_workspace_id", table_name="transcripts")
    op.drop_index("ix_transcripts_status", table_name="transcripts")
    op.drop_table("transcripts")
