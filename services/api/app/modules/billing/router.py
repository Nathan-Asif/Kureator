from dataclasses import asdict
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.permissions import require_platform_admin, require_workspace_owner
from app.modules.billing.registry import list_feature_definitions
from app.modules.billing.schemas import (
    AdminAuditLogItem,
    AdminPlanCreateRequest,
    AdminPlanEntitlementUpsertRequest,
    AdminPlanPriceCreateRequest,
    AdminPlanPublicationRequest,
    AdminPlanUpdateRequest,
    AdminSubscriptionItem,
    CreateCheckoutSessionRequest,
    CreateCheckoutSessionResponse,
    CreatePortalSessionResponse,
    FeatureDefinitionItem,
    PaginatedAdminAuditLogsResponse,
    PaginatedAdminSubscriptionsResponse,
    PlanEntitlementItem,
    PlanItem,
    PlanPriceItem,
    StripeConnectionVerifyResponse,
    StripeStatusResponse,
    StripeSyncResponse,
    StripeWebhookResponse,
    WorkspaceBillingSummary,
    WorkspaceUsageSummaryResponse,
)
from app.modules.billing.stripe_checkout_service import (
    create_checkout_session,
    create_customer_portal_session,
    process_stripe_webhook_event,
    verify_and_construct_webhook_event,
)
from app.modules.billing.stripe_service import (
    get_stripe_status,
    sync_plans_to_stripe,
    verify_stripe_connection,
)
from app.modules.billing.service import (
    create_admin_plan,
    create_plan_price_version,
    delete_plan_entitlement,
    get_admin_plan,
    get_workspace_usage_summary,
    list_admin_audit_logs,
    list_admin_plans,
    list_admin_subscriptions,
    list_published_plans,
    resolve_workspace_entitlements,
    update_admin_plan,
    update_plan_publication,
    upsert_plan_entitlement,
)
from app.modules.media.schemas import PaginationMeta

router = APIRouter()


@router.get(
    "/billing/plans",
    tags=["Billing"],
    response_model=list[PlanItem],
    summary="List published subscription plans",
)
def get_published_plans(
    db: Session = Depends(get_db),
) -> list[PlanItem]:
    plans = list_published_plans(db)
    return [PlanItem.model_validate(plan) for plan in plans]


@router.get(
    "/billing/subscription",
    tags=["Billing"],
    response_model=WorkspaceBillingSummary,
    summary="Get current workspace subscription, entitlements, and usage",
)
def get_workspace_billing_summary(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> WorkspaceBillingSummary:
    return resolve_workspace_entitlements(db, workspace_id=auth.workspace_id)


@router.get(
    "/billing/usage",
    tags=["Billing"],
    response_model=WorkspaceUsageSummaryResponse,
    summary="Get workspace usage counters, limits, and entitlement summary",
)
def get_workspace_usage(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> WorkspaceUsageSummaryResponse:
    return get_workspace_usage_summary(db, workspace_id=auth.workspace_id)


@router.post(
    "/billing/checkout-session",
    tags=["Billing"],
    response_model=CreateCheckoutSessionResponse,
    summary="Create a Stripe Sandbox Checkout Session for a published paid plan (workspace owner only)",
)
def create_billing_checkout_session(
    payload: CreateCheckoutSessionRequest,
    auth: AuthContext = Depends(require_workspace_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CreateCheckoutSessionResponse:
    return create_checkout_session(
        db,
        settings,
        workspace_id=auth.workspace_id,
        user_id=auth.user_id,
        plan_id=payload.plan_id,
        plan_price_id=payload.plan_price_id,
    )


@router.post(
    "/billing/portal-session",
    tags=["Billing"],
    response_model=CreatePortalSessionResponse,
    summary="Create a Stripe Sandbox Customer Portal session (workspace owner only)",
)
def create_billing_portal_session(
    auth: AuthContext = Depends(require_workspace_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CreatePortalSessionResponse:
    return create_customer_portal_session(
        db,
        settings,
        workspace_id=auth.workspace_id,
    )


@router.post(
    "/billing/webhooks/stripe",
    tags=["Billing"],
    response_model=StripeWebhookResponse,
    summary="Public Stripe Sandbox webhook endpoint (signature-verified raw body)",
)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StripeWebhookResponse:
    raw_body = await request.body()
    event = verify_and_construct_webhook_event(raw_body, stripe_signature, settings)
    return process_stripe_webhook_event(db, settings, event=event)


@router.get(
    "/admin/billing/features",
    tags=["Admin", "Billing"],
    response_model=list[FeatureDefinitionItem],
    summary="List registered billing features and entitlements (platform_admin only)",
)
def admin_list_features(
    include_future: bool = Query(default=True),
    _admin: AuthContext = Depends(require_platform_admin),
) -> list[FeatureDefinitionItem]:
    return [
        FeatureDefinitionItem(**asdict(item))
        for item in list_feature_definitions(include_future=include_future)
    ]


@router.get(
    "/admin/billing/plans",
    tags=["Admin", "Billing"],
    response_model=list[PlanItem],
    summary="List all plans with full price history and entitlements (platform_admin only)",
)
def admin_list_plans(
    _admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[PlanItem]:
    plans = list_admin_plans(db)
    return [PlanItem.model_validate(plan) for plan in plans]


@router.post(
    "/admin/billing/plans",
    tags=["Admin", "Billing"],
    status_code=status.HTTP_201_CREATED,
    response_model=PlanItem,
    summary="Create a new billing plan (platform_admin only)",
)
def admin_create_plan(
    payload: AdminPlanCreateRequest,
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PlanItem:
    plan = create_admin_plan(db, actor_user_id=admin.user_id, payload=payload)
    return PlanItem.model_validate(plan)


@router.get(
    "/admin/billing/plans/{plan_id}",
    tags=["Admin", "Billing"],
    response_model=PlanItem,
    summary="Get a billing plan with price history and entitlements (platform_admin only)",
)
def admin_get_plan(
    plan_id: UUID,
    _admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PlanItem:
    plan = get_admin_plan(db, plan_id=plan_id)
    return PlanItem.model_validate(plan)


@router.patch(
    "/admin/billing/plans/{plan_id}",
    tags=["Admin", "Billing"],
    response_model=PlanItem,
    summary="Update billing plan metadata (platform_admin only)",
)
def admin_update_plan(
    plan_id: UUID,
    payload: AdminPlanUpdateRequest,
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PlanItem:
    plan = update_admin_plan(
        db,
        actor_user_id=admin.user_id,
        plan_id=plan_id,
        payload=payload,
    )
    return PlanItem.model_validate(plan)


@router.patch(
    "/admin/billing/plans/{plan_id}/publication",
    tags=["Admin", "Billing"],
    response_model=PlanItem,
    summary="Update billing plan publication status (platform_admin only)",
)
def admin_update_plan_publication(
    plan_id: UUID,
    payload: AdminPlanPublicationRequest,
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PlanItem:
    plan = update_plan_publication(
        db,
        actor_user_id=admin.user_id,
        plan_id=plan_id,
        payload=payload,
    )
    return PlanItem.model_validate(plan)


@router.post(
    "/admin/billing/plans/{plan_id}/prices",
    tags=["Admin", "Billing"],
    status_code=status.HTTP_201_CREATED,
    response_model=PlanPriceItem,
    summary="Create a new versioned plan price while preserving history (platform_admin only)",
)
def admin_create_plan_price(
    plan_id: UUID,
    payload: AdminPlanPriceCreateRequest,
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PlanPriceItem:
    price = create_plan_price_version(
        db,
        actor_user_id=admin.user_id,
        plan_id=plan_id,
        payload=payload,
    )
    return PlanPriceItem.model_validate(price)


@router.put(
    "/admin/billing/plans/{plan_id}/entitlements/{feature_key}",
    tags=["Admin", "Billing"],
    response_model=PlanEntitlementItem,
    summary="Upsert a plan entitlement or quota (platform_admin only)",
)
def admin_upsert_plan_entitlement(
    plan_id: UUID,
    feature_key: str,
    payload: AdminPlanEntitlementUpsertRequest,
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PlanEntitlementItem:
    entitlement = upsert_plan_entitlement(
        db,
        actor_user_id=admin.user_id,
        plan_id=plan_id,
        feature_key=feature_key,
        payload=payload,
    )
    return PlanEntitlementItem.model_validate(entitlement)


@router.delete(
    "/admin/billing/plans/{plan_id}/entitlements/{feature_key}",
    tags=["Admin", "Billing"],
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a plan entitlement override (platform_admin only)",
)
def admin_delete_plan_entitlement(
    plan_id: UUID,
    feature_key: str,
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> None:
    delete_plan_entitlement(
        db,
        actor_user_id=admin.user_id,
        plan_id=plan_id,
        feature_key=feature_key,
    )


@router.get(
    "/admin/billing/audit-logs",
    tags=["Admin", "Billing"],
    response_model=PaginatedAdminAuditLogsResponse,
    summary="List billing admin audit logs (platform_admin only)",
)
def admin_list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PaginatedAdminAuditLogsResponse:
    items, total_items, total_pages = list_admin_audit_logs(
        db, page=page, page_size=page_size
    )
    return PaginatedAdminAuditLogsResponse(
        items=[AdminAuditLogItem.model_validate(item) for item in items],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/admin/billing/subscriptions",
    tags=["Admin", "Billing"],
    response_model=PaginatedAdminSubscriptionsResponse,
    summary="List workspace subscriptions with plan and Stripe metadata (platform_admin only)",
)
def admin_list_subscriptions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Literal["trialing", "active", "past_due", "canceled", "expired"] | None = Query(
        default=None, alias="status"
    ),
    search: str | None = Query(default=None),
    _admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PaginatedAdminSubscriptionsResponse:
    items, total_items, total_pages = list_admin_subscriptions(
        db,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
        search=search,
    )
    return PaginatedAdminSubscriptionsResponse(
        items=[AdminSubscriptionItem.model_validate(item) for item in items],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/admin/billing/stripe/status",
    tags=["Admin", "Billing"],
    response_model=StripeStatusResponse,
    summary="Get masked Stripe Sandbox configuration status (platform_admin only)",
)
def admin_get_stripe_status(
    _admin: AuthContext = Depends(require_platform_admin),
    settings: Settings = Depends(get_settings),
) -> StripeStatusResponse:
    return get_stripe_status(settings)


@router.post(
    "/admin/billing/stripe/verify",
    tags=["Admin", "Billing"],
    response_model=StripeConnectionVerifyResponse,
    summary="Verify Stripe Sandbox API connectivity (platform_admin only)",
)
def admin_verify_stripe_connection(
    _admin: AuthContext = Depends(require_platform_admin),
    settings: Settings = Depends(get_settings),
) -> StripeConnectionVerifyResponse:
    return verify_stripe_connection(settings)


@router.post(
    "/admin/billing/stripe/sync",
    tags=["Admin", "Billing"],
    response_model=StripeSyncResponse,
    summary="Idempotently sync published paid plans and prices to Stripe Sandbox (platform_admin only)",
)
def admin_sync_stripe_catalog(
    admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StripeSyncResponse:
    return sync_plans_to_stripe(
        db,
        settings,
        actor_user_id=admin.user_id,
    )
