from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.media.schemas import PaginationMeta


class FeatureDefinitionItem(BaseModel):
    key: str
    name: str
    description: str
    value_type: Literal["limit", "boolean", "string", "json"]
    unit: str | None = None
    reset_period: Literal["monthly", "lifetime", "none"]
    default_limit: int | None = None
    default_is_unlimited: bool = False
    default_bool: bool | None = None
    default_config: dict[str, Any] | None = None
    is_future_capability: bool = False


class PlanPriceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_id: UUID
    currency: Literal["USD", "PKR"]
    billing_interval: Literal["month", "year"]
    unit_amount: int
    version: int
    is_current: bool
    is_active: bool
    stripe_price_id: str | None = None
    effective_from: datetime
    retired_at: datetime | None = None
    created_at: datetime


class PlanEntitlementItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_id: UUID
    feature_key: str
    value_type: Literal["limit", "boolean", "string", "json"]
    limit_value: int | None = None
    is_unlimited: bool
    bool_value: bool | None = None
    config_json: dict[str, Any] | None = None
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class PlanItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    description: str | None = None
    sort_order: int
    is_default: bool
    is_active: bool
    publication_status: Literal["draft", "published", "archived"]
    stripe_product_id: str | None = None
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    prices: list[PlanPriceItem] = Field(default_factory=list)
    entitlements: list[PlanEntitlementItem] = Field(default_factory=list)


class AdminPlanCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int = Field(default=0, ge=0)
    is_default: bool = False
    is_active: bool = True
    publication_status: Literal["draft", "published", "archived"] = "draft"
    stripe_product_id: str | None = Field(default=None, max_length=255)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class AdminPlanUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int | None = Field(default=None, ge=0)
    is_default: bool | None = None
    is_active: bool | None = None
    stripe_product_id: str | None = Field(default=None, max_length=255)
    metadata_json: dict[str, Any] | None = None


class AdminPlanPublicationRequest(BaseModel):
    publication_status: Literal["draft", "published", "archived"]


class AdminPlanPriceCreateRequest(BaseModel):
    currency: Literal["USD", "PKR"]
    billing_interval: Literal["month", "year"]
    unit_amount: int = Field(ge=0)
    is_active: bool = True
    stripe_price_id: str | None = Field(default=None, max_length=255)


class AdminPlanEntitlementUpsertRequest(BaseModel):
    value_type: Literal["limit", "boolean", "string", "json"]
    limit_value: int | None = Field(default=None, ge=0)
    is_unlimited: bool = False
    bool_value: bool | None = None
    config_json: dict[str, Any] | None = None
    description: str | None = Field(default=None, max_length=255)


class ResolvedEntitlementItem(BaseModel):
    feature_key: str
    value_type: Literal["limit", "boolean", "string", "json"]
    limit_value: int | None = None
    is_unlimited: bool = False
    bool_value: bool | None = None
    config_json: dict[str, Any] | None = None
    unit: str | None = None
    reset_period: Literal["monthly", "lifetime", "none"]
    is_future_capability: bool = False
    used_value: int | None = None
    remaining_value: int | None = None


class WorkspaceBillingSummary(BaseModel):
    workspace_id: UUID
    subscription_id: UUID
    plan_id: UUID
    plan_price_id: UUID | None = None
    plan_code: str
    plan_name: str
    status: Literal["trialing", "active", "past_due", "canceled", "expired"]
    billing_interval: Literal["month", "year"]
    currency: Literal["USD", "PKR"]
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    canceled_at: datetime | None = None
    stripe_customer_id: str | None = None
    stripe_subscription_id: str | None = None
    entitlements: dict[str, ResolvedEntitlementItem]


class AdminAuditLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_user_id: UUID | None = None
    action: str
    target_type: str
    target_id: str
    before_json: dict[str, Any] | None = None
    after_json: dict[str, Any] | None = None
    metadata_json: dict[str, Any]
    created_at: datetime


class PaginatedAdminAuditLogsResponse(BaseModel):
    items: list[AdminAuditLogItem]
    pagination: PaginationMeta


class StripeStatusResponse(BaseModel):
    mode: Literal["sandbox", "invalid", "not_configured"]
    configured: bool
    api_key_configured: bool
    api_key_masked: str | None = None
    api_key_status: Literal[
        "valid_sandbox",
        "live_key_rejected",
        "invalid_format",
        "not_configured",
    ]
    webhook_secret_configured: bool
    webhook_secret_valid_prefix: bool
    sdk_installed: bool
    error_code: str | None = None
    error_message: str | None = None


class StripeConnectionVerifyResponse(BaseModel):
    connected: bool
    mode: Literal["sandbox"]
    account_id: str | None = None
    country: str | None = None
    default_currency: str | None = None
    livemode: bool
    checked_at: datetime


class StripePriceSyncResult(BaseModel):
    price_id: UUID
    currency: Literal["USD", "PKR"]
    billing_interval: Literal["month", "year"]
    unit_amount: int
    version: int
    stripe_price_id: str | None = None
    status: Literal["created", "already_synced", "skipped", "failed"]
    reason: str | None = None
    error: str | None = None


class StripePlanSyncResult(BaseModel):
    plan_id: UUID
    plan_code: str
    plan_name: str
    publication_status: Literal["draft", "published", "archived"]
    stripe_product_id: str | None = None
    product_status: Literal["created", "already_synced", "skipped", "failed"]
    reason: str | None = None
    error: str | None = None
    prices: list[StripePriceSyncResult] = Field(default_factory=list)


class StripeSyncSummary(BaseModel):
    products_created: int
    products_existing: int
    prices_created: int
    prices_existing: int
    skipped: int
    failed: int


class StripeSyncResponse(BaseModel):
    status: Literal["synced", "partial_failure", "failed"]
    synced_at: datetime
    summary: StripeSyncSummary
    plans: list[StripePlanSyncResult]


class CreateCheckoutSessionRequest(BaseModel):
    """Client selects trusted local IDs only; Stripe IDs and amounts are resolved server-side."""

    plan_id: UUID
    plan_price_id: UUID


class CreateCheckoutSessionResponse(BaseModel):
    checkout_url: str
    session_id: str
    plan_id: UUID
    plan_price_id: UUID
    currency: Literal["USD", "PKR"]
    billing_interval: Literal["month", "year"]


class CreatePortalSessionResponse(BaseModel):
    portal_url: str


class StripeWebhookResponse(BaseModel):
    received: bool = True
    event_id: str
    event_type: str
    status: Literal["processed", "ignored", "duplicate", "failed"]


class AdminSubscriptionItem(BaseModel):
    id: UUID
    workspace_id: UUID
    workspace_name: str
    workspace_slug: str
    plan_id: UUID
    plan_code: str
    plan_name: str
    plan_price_id: UUID | None = None
    price_version: int | None = None
    unit_amount: int | None = None
    status: Literal["trialing", "active", "past_due", "canceled", "expired"]
    billing_interval: Literal["month", "year"]
    currency: Literal["USD", "PKR"]
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    canceled_at: datetime | None = None
    stripe_customer_id: str | None = None
    stripe_subscription_id: str | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedAdminSubscriptionsResponse(BaseModel):
    items: list[AdminSubscriptionItem]
    pagination: PaginationMeta


class UsageMetricSummary(BaseModel):
    feature_key: str
    label: str
    unit: str | None = None
    reset_period: Literal["monthly", "lifetime", "none"]
    used_value: int
    limit_value: int | None = None
    remaining_value: int | None = None
    is_unlimited: bool = False
    percent_used: float = 0.0
    is_operational: bool = True
    status_note: str | None = None


class EntitlementLimitSummary(BaseModel):
    feature_key: str
    label: str
    value_type: Literal["limit", "boolean", "string", "json"]
    limit_value: int | None = None
    is_unlimited: bool = False
    bool_value: bool | None = None
    config_json: dict[str, Any] | None = None
    unit: str | None = None
    is_operational: bool = True
    status_note: str | None = None


class WorkspaceUsageSummaryResponse(BaseModel):
    workspace_id: UUID
    subscription_id: UUID
    plan_id: UUID
    plan_code: str
    plan_name: str
    status: Literal["trialing", "active", "past_due", "canceled", "expired"]
    billing_interval: Literal["month", "year"]
    currency: Literal["USD", "PKR"]
    period_start: datetime
    period_end: datetime
    reset_at: datetime
    cancel_at_period_end: bool
    canceled_at: datetime | None = None
    storage: UsageMetricSummary
    processing_minutes: UsageMetricSummary
    exports: UsageMetricSummary
    kuro_credits: UsageMetricSummary
    limits: list[EntitlementLimitSummary]
