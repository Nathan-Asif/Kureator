"""Add highlight candidate transcript association and active highlight-job uniqueness

Revision ID: 0008_highlight_generation
Revises: 0007_transcription_metadata
Create Date: 2027-01-02 18:00:00+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008_highlight_generation"
down_revision: Union[str, Sequence[str], None] = "0007_transcription_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("highlight_candidates") as batch_op:
        batch_op.add_column(
            sa.Column("transcript_id", postgresql.UUID(as_uuid=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_highlight_candidates_transcript_id_transcripts",
            "transcripts",
            ["transcript_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index(
        "ix_highlight_candidates_transcript_id",
        "highlight_candidates",
        ["transcript_id"],
        unique=False,
    )
    op.create_index(
        "ix_processing_jobs_active_highlights",
        "processing_jobs",
        ["media_id", "job_type"],
        unique=True,
        postgresql_where=sa.text(
            "state IN ('queued', 'running') AND job_type = 'media.generate_highlights'"
        ),
    )


def downgrade() -> None:
    op.drop_index("ix_processing_jobs_active_highlights", table_name="processing_jobs")
    op.drop_index("ix_highlight_candidates_transcript_id", table_name="highlight_candidates")
    with op.batch_alter_table("highlight_candidates") as batch_op:
        batch_op.drop_constraint(
            "fk_highlight_candidates_transcript_id_transcripts",
            type_="foreignkey",
        )
        batch_op.drop_column("transcript_id")
