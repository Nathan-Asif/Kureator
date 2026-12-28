"""Add SaaS billing foundation tables and seed Free/Creator/Pro/Studio plans

Revision ID: 0005_billing_foundation
Revises: 0004_auth_workspaces_rbac
Create Date: 2026-12-29 02:35:00+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.modules.billing.seed import SEED_PLANS, _SEED_TIMESTAMP, _seed_uuid

# revision identifiers, used by Alembic.
revision: str = "0005_billing_foundation"
down_revision: Union[str, Sequence[str], None] = "0004_auth_workspaces_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    plans_table = op.create_table(
        "plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("publication_status", sa.String(length=32), nullable=False),
        sa.Column("stripe_product_id", sa.String(length=255), nullable=True),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "publication_status IN ('draft', 'published', 'archived')",
            name="ck_plans_publication_status_valid",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("stripe_product_id"),
    )
    op.create_index(
        "ix_plans_publication_sort",
        "plans",
        ["publication_status", "sort_order"],
        unique=False,
    )
    op.create_index(
        "uq_plans_single_default",
        "plans",
        ["is_default"],
        unique=True,
        postgresql_where=sa.text("is_default IS TRUE"),
        sqlite_where=sa.text("is_default = 1"),
    )

    plan_prices_table = op.create_table(
        "plan_prices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("billing_interval", sa.String(length=16), nullable=False),
        sa.Column("unit_amount", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("stripe_price_id", sa.String(length=255), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('USD', 'PKR')", name="ck_plan_prices_currency_valid"),
        sa.CheckConstraint(
            "billing_interval IN ('month', 'year')",
            name="ck_plan_prices_interval_valid",
        ),
        sa.CheckConstraint("unit_amount >= 0", name="ck_plan_prices_amount_non_negative"),
        sa.CheckConstraint("version >= 1", name="ck_plan_prices_version_positive"),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stripe_price_id"),
        sa.UniqueConstraint(
            "plan_id",
            "currency",
            "billing_interval",
            "version",
            name="uq_plan_prices_plan_curr_interval_ver",
        ),
    )
    op.create_index("ix_plan_prices_plan_id", "plan_prices", ["plan_id"], unique=False)
    op.create_index(
        "uq_plan_prices_current_active",
        "plan_prices",
        ["plan_id", "currency", "billing_interval"],
        unique=True,
        postgresql_where=sa.text("is_current IS TRUE"),
        sqlite_where=sa.text("is_current = 1"),
    )

    plan_entitlements_table = op.create_table(
        "plan_entitlements",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("feature_key", sa.String(length=100), nullable=False),
        sa.Column("value_type", sa.String(length=16), nullable=False),
        sa.Column("limit_value", sa.BigInteger(), nullable=True),
        sa.Column("is_unlimited", sa.Boolean(), nullable=False),
        sa.Column("bool_value", sa.Boolean(), nullable=True),
        sa.Column(
            "config_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "value_type IN ('limit', 'boolean', 'string', 'json')",
            name="ck_plan_entitlements_value_type_valid",
        ),
        sa.CheckConstraint(
            "limit_value IS NULL OR limit_value >= 0",
            name="ck_plan_entitlements_limit_non_negative",
        ),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id", "feature_key", name="uq_plan_entitlements_plan_feature"),
    )
    op.create_index(
        "ix_plan_entitlements_feature_key",
        "plan_entitlements",
        ["feature_key"],
        unique=False,
    )

    op.create_table(
        "workspace_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_price_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("billing_interval", sa.String(length=16), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'expired')",
            name="ck_workspace_subscriptions_status_valid",
        ),
        sa.CheckConstraint(
            "billing_interval IN ('month', 'year')",
            name="ck_workspace_subscriptions_interval_valid",
        ),
        sa.CheckConstraint(
            "currency IN ('USD', 'PKR')",
            name="ck_workspace_subscriptions_currency_valid",
        ),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["plan_price_id"], ["plan_prices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stripe_subscription_id"),
    )
    op.create_index(
        "ix_workspace_subscriptions_workspace_id",
        "workspace_subscriptions",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_workspace_subscriptions_plan_id",
        "workspace_subscriptions",
        ["plan_id"],
        unique=False,
    )
    op.create_index(
        "uq_workspace_subscriptions_one_live",
        "workspace_subscriptions",
        ["workspace_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('trialing', 'active', 'past_due')"),
        sqlite_where=sa.text("status IN ('trialing', 'active', 'past_due')"),
    )

    op.create_table(
        "workspace_usage_counters",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("metric_key", sa.String(length=100), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_value", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("used_value >= 0", name="ck_workspace_usage_counters_non_negative"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "metric_key",
            "period_start",
            name="uq_workspace_usage_counters_ws_metric_period",
        ),
    )
    op.create_index(
        "ix_workspace_usage_counters_ws_metric",
        "workspace_usage_counters",
        ["workspace_id", "metric_key"],
        unique=False,
    )

    op.create_table(
        "usage_ledger_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("metric_key", sa.String(length=100), nullable=False),
        sa.Column("delta", sa.BigInteger(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["subscription_id"], ["workspace_subscriptions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_usage_ledger_events_ws_idempotency",
        ),
    )
    op.create_index(
        "ix_usage_ledger_events_ws_metric_created",
        "usage_ledger_events",
        ["workspace_id", "metric_key", "created_at"],
        unique=False,
    )

    op.create_table(
        "billing_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("external_event_id", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False),
        sa.Column(
            "payload_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "processing_status IN ('received', 'processed', 'failed', 'ignored')",
            name="ck_billing_webhook_events_status_valid",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider",
            "external_event_id",
            name="uq_billing_webhook_events_provider_ext_id",
        ),
    )
    op.create_index(
        "ix_billing_webhook_events_status_received",
        "billing_webhook_events",
        ["processing_status", "received_at"],
        unique=False,
    )

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column(
            "before_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "after_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_admin_audit_logs_actor_created",
        "admin_audit_logs",
        ["actor_user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_admin_audit_logs_target",
        "admin_audit_logs",
        ["target_type", "target_id"],
        unique=False,
    )
    op.create_index(
        "ix_admin_audit_logs_created_at",
        "admin_audit_logs",
        ["created_at"],
        unique=False,
    )

    # Seed the 4 canonical plans, their USD/PKR monthly/yearly prices, and entitlements.
    plan_rows = []
    price_rows = []
    entitlement_rows = []
    for spec in SEED_PLANS:
        plan_id = _seed_uuid(f"plan:{spec.code}")
        plan_rows.append(
            {
                "id": plan_id,
                "code": spec.code,
                "name": spec.name,
                "description": spec.description,
                "sort_order": spec.sort_order,
                "is_default": spec.is_default,
                "is_active": True,
                "publication_status": spec.publication_status,
                "stripe_product_id": None,
                "metadata_json": {"seeded": True},
                "created_at": _SEED_TIMESTAMP,
                "updated_at": _SEED_TIMESTAMP,
            }
        )
        for price_spec in spec.prices:
            price_rows.append(
                {
                    "id": _seed_uuid(
                        f"price:{spec.code}:{price_spec.currency}:{price_spec.billing_interval}:v1"
                    ),
                    "plan_id": plan_id,
                    "currency": price_spec.currency,
                    "billing_interval": price_spec.billing_interval,
                    "unit_amount": price_spec.unit_amount,
                    "version": 1,
                    "is_current": True,
                    "is_active": True,
                    "stripe_price_id": None,
                    "effective_from": _SEED_TIMESTAMP,
                    "retired_at": None,
                    "created_at": _SEED_TIMESTAMP,
                }
            )
        for ent_spec in spec.entitlements:
            entitlement_rows.append(
                {
                    "id": _seed_uuid(f"entitlement:{spec.code}:{ent_spec.feature_key}"),
                    "plan_id": plan_id,
                    "feature_key": ent_spec.feature_key,
                    "value_type": ent_spec.value_type,
                    "limit_value": ent_spec.limit_value,
                    "is_unlimited": ent_spec.is_unlimited,
                    "bool_value": ent_spec.bool_value,
                    "config_json": ent_spec.config_json,
                    "description": ent_spec.description,
                    "created_at": _SEED_TIMESTAMP,
                    "updated_at": _SEED_TIMESTAMP,
                }
            )

    op.bulk_insert(plans_table, plan_rows)
    op.bulk_insert(plan_prices_table, price_rows)
    op.bulk_insert(plan_entitlements_table, entitlement_rows)


def downgrade() -> None:
    op.drop_index("ix_admin_audit_logs_created_at", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_target", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_actor_created", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")

    op.drop_index("ix_billing_webhook_events_status_received", table_name="billing_webhook_events")
    op.drop_table("billing_webhook_events")

    op.drop_index("ix_usage_ledger_events_ws_metric_created", table_name="usage_ledger_events")
    op.drop_table("usage_ledger_events")

    op.drop_index("ix_workspace_usage_counters_ws_metric", table_name="workspace_usage_counters")
    op.drop_table("workspace_usage_counters")

    op.drop_index("uq_workspace_subscriptions_one_live", table_name="workspace_subscriptions")
    op.drop_index("ix_workspace_subscriptions_plan_id", table_name="workspace_subscriptions")
    op.drop_index("ix_workspace_subscriptions_workspace_id", table_name="workspace_subscriptions")
    op.drop_table("workspace_subscriptions")

    op.drop_index("ix_plan_entitlements_feature_key", table_name="plan_entitlements")
    op.drop_table("plan_entitlements")

    op.drop_index("uq_plan_prices_current_active", table_name="plan_prices")
    op.drop_index("ix_plan_prices_plan_id", table_name="plan_prices")
    op.drop_table("plan_prices")

    op.drop_index("uq_plans_single_default", table_name="plans")
    op.drop_index("ix_plans_publication_sort", table_name="plans")
    op.drop_table("plans")
