from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def _json_type() -> JSON:
    """Use JSONB on PostgreSQL and standard JSON on SQLite/other dialects."""
    return JSON().with_variant(JSONB(), "postgresql")


PLAN_PUBLICATION_STATUSES = ("draft", "published", "archived")
SUPPORTED_CURRENCIES = ("USD", "PKR")
BILLING_INTERVALS = ("month", "year")
ENTITLEMENT_VALUE_TYPES = ("limit", "boolean", "string", "json")
SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due", "canceled", "expired")
WEBHOOK_PROCESSING_STATUSES = ("received", "processed", "failed", "ignored")


class Plan(Base):
    """SaaS subscription plan tier (e.g. Free, Creator, Pro, Studio)."""

    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint(
            "publication_status IN ('draft', 'published', 'archived')",
            name="ck_plans_publication_status_valid",
        ),
        Index("ix_plans_publication_sort", "publication_status", "sort_order"),
        Index(
            "uq_plans_single_default",
            "is_default",
            unique=True,
            postgresql_where=text("is_default IS TRUE"),
            sqlite_where=text("is_default = 1"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    publication_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft"
    )
    stripe_product_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _json_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    prices: Mapped[list["PlanPrice"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanPrice.version.asc()",
    )
    entitlements: Mapped[list["PlanEntitlement"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanEntitlement.feature_key.asc()",
    )


class PlanPrice(Base):
    """Versioned price record for a plan, currency, and billing interval."""

    __tablename__ = "plan_prices"
    __table_args__ = (
        CheckConstraint(
            "currency IN ('USD', 'PKR')",
            name="ck_plan_prices_currency_valid",
        ),
        CheckConstraint(
            "billing_interval IN ('month', 'year')",
            name="ck_plan_prices_interval_valid",
        ),
        CheckConstraint("unit_amount >= 0", name="ck_plan_prices_amount_non_negative"),
        CheckConstraint("version >= 1", name="ck_plan_prices_version_positive"),
        UniqueConstraint(
            "plan_id",
            "currency",
            "billing_interval",
            "version",
            name="uq_plan_prices_plan_curr_interval_ver",
        ),
        Index(
            "uq_plan_prices_current_active",
            "plan_id",
            "currency",
            "billing_interval",
            unique=True,
            postgresql_where=text("is_current IS TRUE"),
            sqlite_where=text("is_current = 1"),
        ),
        Index("ix_plan_prices_plan_id", "plan_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    billing_interval: Mapped[str] = mapped_column(String(16), nullable=False)
    unit_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    stripe_price_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True
    )
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    plan: Mapped["Plan"] = relationship(back_populates="prices")


class PlanEntitlement(Base):
    """Per-plan feature entitlement or numeric quota."""

    __tablename__ = "plan_entitlements"
    __table_args__ = (
        CheckConstraint(
            "value_type IN ('limit', 'boolean', 'string', 'json')",
            name="ck_plan_entitlements_value_type_valid",
        ),
        CheckConstraint(
            "limit_value IS NULL OR limit_value >= 0",
            name="ck_plan_entitlements_limit_non_negative",
        ),
        UniqueConstraint(
            "plan_id",
            "feature_key",
            name="uq_plan_entitlements_plan_feature",
        ),
        Index("ix_plan_entitlements_feature_key", "feature_key"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    feature_key: Mapped[str] = mapped_column(String(100), nullable=False)
    value_type: Mapped[str] = mapped_column(String(16), nullable=False)
    limit_value: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_unlimited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bool_value: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    config_json: Mapped[dict[str, Any] | None] = mapped_column(_json_type(), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    plan: Mapped["Plan"] = relationship(back_populates="entitlements")


class WorkspaceSubscription(Base):
    """Workspace-scoped subscription binding a workspace to a plan and price version."""

    __tablename__ = "workspace_subscriptions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'expired')",
            name="ck_workspace_subscriptions_status_valid",
        ),
        CheckConstraint(
            "billing_interval IN ('month', 'year')",
            name="ck_workspace_subscriptions_interval_valid",
        ),
        CheckConstraint(
            "currency IN ('USD', 'PKR')",
            name="ck_workspace_subscriptions_currency_valid",
        ),
        Index("ix_workspace_subscriptions_workspace_id", "workspace_id"),
        Index("ix_workspace_subscriptions_plan_id", "plan_id"),
        Index("ix_workspace_subscriptions_stripe_customer_id", "stripe_customer_id"),
        Index(
            "uq_workspace_subscriptions_one_live",
            "workspace_id",
            unique=True,
            postgresql_where=text("status IN ('trialing', 'active', 'past_due')"),
            sqlite_where=text("status IN ('trialing', 'active', 'past_due')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    plan_price_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("plan_prices.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    billing_interval: Mapped[str] = mapped_column(String(16), nullable=False, default="month")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True
    )
    last_stripe_event_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _json_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    plan: Mapped["Plan"] = relationship()
    plan_price: Mapped["PlanPrice | None"] = relationship()


class WorkspaceUsageCounter(Base):
    """Concurrency-safe aggregated usage counter per workspace, metric, and period."""

    __tablename__ = "workspace_usage_counters"
    __table_args__ = (
        CheckConstraint("used_value >= 0", name="ck_workspace_usage_counters_non_negative"),
        UniqueConstraint(
            "workspace_id",
            "metric_key",
            "period_start",
            name="uq_workspace_usage_counters_ws_metric_period",
        ),
        Index("ix_workspace_usage_counters_ws_metric", "workspace_id", "metric_key"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    metric_key: Mapped[str] = mapped_column(String(100), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_value: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class UsageLedgerEvent(Base):
    """Idempotent append-only ledger of quota consumption and release events."""

    __tablename__ = "usage_ledger_events"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_usage_ledger_events_ws_idempotency",
        ),
        Index("ix_usage_ledger_events_ws_metric_created", "workspace_id", "metric_key", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    subscription_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspace_subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    metric_key: Mapped[str] = mapped_column(String(100), nullable=False)
    delta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _json_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class BillingWebhookEvent(Base):
    """Idempotent inbox for future payment-provider webhook events (Stripe deferred)."""

    __tablename__ = "billing_webhook_events"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('received', 'processed', 'failed', 'ignored')",
            name="ck_billing_webhook_events_status_valid",
        ),
        UniqueConstraint(
            "provider",
            "external_event_id",
            name="uq_billing_webhook_events_provider_ext_id",
        ),
        Index("ix_billing_webhook_events_status_received", "processing_status", "received_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="stripe")
    external_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="received"
    )
    payload_json: Mapped[dict[str, Any]] = mapped_column(
        _json_type(), nullable=False, default=dict
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AdminAuditLog(Base):
    """Immutable audit trail for platform-admin billing and plan changes."""

    __tablename__ = "admin_audit_logs"
    __table_args__ = (
        Index("ix_admin_audit_logs_actor_created", "actor_user_id", "created_at"),
        Index("ix_admin_audit_logs_target", "target_type", "target_id"),
        Index("ix_admin_audit_logs_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    before_json: Mapped[dict[str, Any] | None] = mapped_column(_json_type(), nullable=True)
    after_json: Mapped[dict[str, Any] | None] = mapped_column(_json_type(), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _json_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
