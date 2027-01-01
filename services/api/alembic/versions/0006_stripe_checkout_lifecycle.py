"""Add Stripe webhook ordering column and customer index to workspace_subscriptions

Revision ID: 0006_stripe_checkout_lifecycle
Revises: 0005_billing_foundation
Create Date: 2027-01-01 16:00:00+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006_stripe_checkout_lifecycle"
down_revision: Union[str, Sequence[str], None] = "0005_billing_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workspace_subscriptions",
        sa.Column(
            "last_stripe_event_created_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_workspace_subscriptions_stripe_customer_id",
        "workspace_subscriptions",
        ["stripe_customer_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_workspace_subscriptions_stripe_customer_id",
        table_name="workspace_subscriptions",
    )
    op.drop_column("workspace_subscriptions", "last_stripe_event_created_at")
