"""Add transcription provider and processing metadata columns to transcripts

Revision ID: 0007_transcription_metadata
Revises: 0006_stripe_checkout_lifecycle
Create Date: 2027-01-02 12:00:00+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007_transcription_metadata"
down_revision: Union[str, Sequence[str], None] = "0006_stripe_checkout_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("transcripts", sa.Column("provider", sa.String(length=64), nullable=True))
    op.add_column(
        "transcripts",
        sa.Column("processing_duration_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "transcripts",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("transcripts", "completed_at")
    op.drop_column("transcripts", "processing_duration_ms")
    op.drop_column("transcripts", "provider")
