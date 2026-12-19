"""Add clips table and scope active processing_jobs uniqueness for concurrent clip renders

Revision ID: 0003_clips
Revises: 0002_transcripts_and_highlights
Create Date: 2026-12-20 04:55:00+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_clips"
down_revision: Union[str, Sequence[str], None] = "0002_transcripts_and_highlights"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "clips",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("highlight_candidate_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("render_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("start_seconds", sa.Float(), nullable=False),
        sa.Column("end_seconds", sa.Float(), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("render_config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("start_seconds >= 0", name="ck_clips_start_non_negative"),
        sa.CheckConstraint("end_seconds > start_seconds", name="ck_clips_end_gt_start"),
        sa.CheckConstraint("duration_seconds > 0", name="ck_clips_duration_positive"),
        sa.CheckConstraint("width > 0 AND height > 0", name="ck_clips_dimensions_positive"),
        sa.CheckConstraint(
            "status IN ('queued', 'rendering', 'ready', 'failed')",
            name="ck_clips_status_valid",
        ),
        sa.ForeignKeyConstraint(["media_id"], ["media.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["highlight_candidate_id"], ["highlight_candidates.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["render_job_id"], ["processing_jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key", name="uq_clips_storage_key"),
    )
    op.create_index("ix_clips_workspace_created", "clips", ["workspace_id", "created_at"], unique=False)
    op.create_index("ix_clips_workspace_media", "clips", ["workspace_id", "media_id"], unique=False)
    op.create_index("ix_clips_render_job_id", "clips", ["render_job_id"], unique=False)
    op.create_index(
        "ix_clips_highlight_candidate_id",
        "clips",
        ["highlight_candidate_id"],
        unique=False,
    )
    op.create_index(
        "ix_clips_active_render_job",
        "clips",
        ["render_job_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'rendering') AND render_job_id IS NOT NULL"),
    )
    op.create_index(
        "ix_clips_active_highlight",
        "clips",
        ["media_id", "highlight_candidate_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('queued', 'rendering') AND highlight_candidate_id IS NOT NULL"
        ),
    )

    # Allow multiple concurrent clip.render jobs for different clips of the same media,
    # while keeping active transcription uniqueness per media.
    op.drop_index("ix_processing_jobs_active_media_type", table_name="processing_jobs")
    op.create_index(
        "ix_processing_jobs_active_media_type",
        "processing_jobs",
        ["media_id", "job_type"],
        unique=True,
        postgresql_where=sa.text(
            "state IN ('queued', 'running') AND job_type = 'media.transcribe_and_highlight'"
        ),
    )


def downgrade() -> None:
    op.drop_index("ix_processing_jobs_active_media_type", table_name="processing_jobs")
    op.create_index(
        "ix_processing_jobs_active_media_type",
        "processing_jobs",
        ["media_id", "job_type"],
        unique=True,
        postgresql_where=sa.text("state IN ('queued', 'running')"),
    )

    op.drop_index("ix_clips_active_highlight", table_name="clips")
    op.drop_index("ix_clips_active_render_job", table_name="clips")
    op.drop_index("ix_clips_highlight_candidate_id", table_name="clips")
    op.drop_index("ix_clips_render_job_id", table_name="clips")
    op.drop_index("ix_clips_workspace_media", table_name="clips")
    op.drop_index("ix_clips_workspace_created", table_name="clips")
    op.drop_table("clips")
