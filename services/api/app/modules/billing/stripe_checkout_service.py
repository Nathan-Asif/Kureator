from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import ApiError
from app.modules.auth.models import User
from app.modules.billing.models import (
    BillingWebhookEvent,
    Plan,
    PlanPrice,
    WorkspaceSubscription,
    utc_now,
)
from app.modules.billing.schemas import (
    CreateCheckoutSessionResponse,
    CreatePortalSessionResponse,
    StripeWebhookResponse,
)
from app.modules.billing.service import provision_default_workspace_subscription
from app.modules.billing.stripe_service import (
    STRIPE_CURRENCY_RULES,
    _attr,
    _is_free_plan,
    _is_sdk_installed,
    _map_stripe_exception,
    _sanitize_error_message,
    get_stripe_client,
    validate_stripe_sandbox_config,
)
from app.modules.workspaces.models import Workspace

_LIVE_SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due")
_HANDLED_WEBHOOK_EVENTS = frozenset(
    {
        "checkout.session.completed",
        "checkout.session.expired",
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
        "invoice.paid",
        "invoice.payment_failed",
    }
)
_STRIPE_TO_LOCAL_STATUS = {
    "trialing": "trialing",
    "active": "active",
    "past_due": "past_due",
    "unpaid": "past_due",
    "canceled": "canceled",
    "incomplete_expired": "expired",
}


def _safe_frontend_base_url(settings: Settings) -> str:
    return settings.frontend_base_url.rstrip("/")


def _ts_to_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return None


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _extract_event_dict(event: Any) -> dict[str, Any]:
    if isinstance(event, dict):
        return event
    to_dict = getattr(event, "to_dict_recursive", None)
    if callable(to_dict):
        return dict(to_dict())
    return {
        "id": _attr(event, "id"),
        "type": _attr(event, "type"),
        "livemode": _attr(event, "livemode", False),
        "created": _attr(event, "created"),
        "data": _attr(event, "data", {}),
    }


def _lock_live_subscription(db: Session, workspace_id: UUID) -> WorkspaceSubscription:
    """Return the workspace's live subscription row, locking it on PostgreSQL."""
    stmt = select(WorkspaceSubscription).where(
        WorkspaceSubscription.workspace_id == workspace_id,
        WorkspaceSubscription.status.in_(_LIVE_SUBSCRIPTION_STATUSES),
    )
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()

    sub = db.execute(stmt).scalar_one_or_none()
    if sub is not None:
        return sub

    sub = provision_default_workspace_subscription(db, workspace_id=workspace_id, commit=True)
    stmt = select(WorkspaceSubscription).where(WorkspaceSubscription.id == sub.id)
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar_one()


def _find_workspace_stripe_customer_id(db: Session, workspace_id: UUID) -> str | None:
    return db.execute(
        select(WorkspaceSubscription.stripe_customer_id)
        .where(
            WorkspaceSubscription.workspace_id == workspace_id,
            WorkspaceSubscription.stripe_customer_id.is_not(None),
        )
        .order_by(WorkspaceSubscription.updated_at.desc(), WorkspaceSubscription.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def _pending_checkout_is_active(sub: WorkspaceSubscription, now: datetime) -> bool:
    pending = (sub.metadata_json or {}).get("pending_checkout")
    if not isinstance(pending, dict):
        return False
    raw_expires = pending.get("expires_at")
    if not isinstance(raw_expires, str):
        return False
    try:
        expires_at = datetime.fromisoformat(raw_expires.replace("Z", "+00:00"))
    except ValueError:
        return False
    return (_normalize_utc(expires_at) or now) > now


def _clear_pending_checkout(sub: WorkspaceSubscription) -> None:
    meta = dict(sub.metadata_json or {})
    if "pending_checkout" in meta:
        meta.pop("pending_checkout", None)
        sub.metadata_json = meta


def _checkout_idempotency_key(
    workspace_id: UUID,
    plan_price_id: UUID,
    now: datetime,
    lock_minutes: int,
) -> str:
    bucket_seconds = max(60, lock_minutes * 60)
    bucket = int(now.timestamp()) // bucket_seconds
    return f"kureator:checkout:{workspace_id}:{plan_price_id}:{bucket}"


def validate_webhook_secret(settings: Settings) -> str:
    raw = settings.stripe_webhook_secret
    if not raw or not raw.strip():
        raise ApiError(
            status_code=503,
            code="STRIPE_WEBHOOK_SECRET_NOT_CONFIGURED",
            message="STRIPE_WEBHOOK_SECRET is not configured in the backend environment.",
        )
    secret = raw.strip()
    if not secret.startswith("whsec_") or len(secret) < 12:
        raise ApiError(
            status_code=503,
            code="STRIPE_WEBHOOK_SECRET_INVALID",
            message="STRIPE_WEBHOOK_SECRET has an invalid format; expected a whsec_ signing secret.",
        )
    return secret


def verify_and_construct_webhook_event(
    payload: bytes,
    sig_header: str | None,
    settings: Settings,
) -> dict[str, Any]:
    """Verify raw-body Stripe webhook signature before parsing or processing any payload."""
    webhook_secret = validate_webhook_secret(settings)
    if not sig_header or not sig_header.strip():
        raise ApiError(
            status_code=400,
            code="STRIPE_WEBHOOK_SIGNATURE_MISSING",
            message="Missing Stripe-Signature header.",
        )
    if not _is_sdk_installed():
        raise ApiError(
            status_code=503,
            code="STRIPE_SDK_NOT_INSTALLED",
            message="The official Stripe Python SDK is not installed.",
        )

    import stripe

    try:
        constructed = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig_header.strip(),
            secret=webhook_secret,
        )
    except Exception as exc:
        raise ApiError(
            status_code=400,
            code="STRIPE_WEBHOOK_SIGNATURE_INVALID",
            message="Invalid Stripe webhook signature.",
        ) from exc

    event_dict = _extract_event_dict(constructed)
    if event_dict.get("livemode") is True:
        raise ApiError(
            status_code=400,
            code="STRIPE_LIVE_EVENT_REJECTED",
            message="Live-mode Stripe webhook events are rejected in Sandbox mode.",
        )
    return event_dict


def get_or_create_stripe_customer(
    db: Session,
    settings: Settings,
    *,
    workspace: Workspace,
    user_email: str | None,
    current_subscription: WorkspaceSubscription,
    client: Any | None = None,
) -> str:
    """Safely reuse or create a Stripe Sandbox Customer for the workspace."""
    existing_customer_id = current_subscription.stripe_customer_id or _find_workspace_stripe_customer_id(
        db, workspace.id
    )
    if existing_customer_id:
        if not current_subscription.stripe_customer_id:
            current_subscription.stripe_customer_id = existing_customer_id
            current_subscription.updated_at = utc_now()
            db.flush()
        return existing_customer_id

    stripe_client = client if client is not None else get_stripe_client(settings)
    if client is not None:
        validate_stripe_sandbox_config(settings)

    params: dict[str, Any] = {
        "name": workspace.name,
        "metadata": {
            "kureator_workspace_id": str(workspace.id),
            "kureator_workspace_slug": workspace.slug,
        },
    }
    if user_email:
        params["email"] = user_email

    try:
        created = stripe_client.customers.create(
            params=params,
            options={"idempotency_key": f"kureator:workspace:{workspace.id}:customer:v1"},
        )
    except ApiError:
        raise
    except Exception as exc:
        raise _map_stripe_exception(exc, action="Stripe customer creation") from exc

    if _attr(created, "livemode", False) is True:
        raise ApiError(
            status_code=400,
            code="STRIPE_LIVE_KEY_REJECTED",
            message="Stripe returned a live-mode customer. Only Sandbox mode is allowed.",
        )

    customer_id = _attr(created, "id")
    if not customer_id:
        raise ApiError(
            status_code=502,
            code="STRIPE_API_ERROR",
            message="Stripe did not return a customer ID.",
        )

    current_subscription.stripe_customer_id = str(customer_id)
    current_subscription.updated_at = utc_now()
    db.flush()
    return str(customer_id)


def create_checkout_session(
    db: Session,
    settings: Settings,
    *,
    workspace_id: UUID,
    user_id: UUID,
    plan_id: UUID,
    plan_price_id: UUID,
    client: Any | None = None,
) -> CreateCheckoutSessionResponse:
    """Create a Stripe-hosted subscription Checkout Session using trusted local IDs only."""
    stripe_client = client if client is not None else get_stripe_client(settings)
    if client is not None:
        validate_stripe_sandbox_config(settings)

    now = utc_now()
    workspace = db.execute(select(Workspace).where(Workspace.id == workspace_id)).scalar_one_or_none()
    if workspace is None:
        raise ApiError(status_code=404, code="WORKSPACE_NOT_FOUND", message="Workspace not found.")

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    user_email = user.email if user is not None else None

    plan = db.execute(
        select(Plan).options(selectinload(Plan.prices)).where(Plan.id == plan_id)
    ).scalar_one_or_none()
    if plan is None:
        raise ApiError(status_code=404, code="PLAN_NOT_FOUND", message="Billing plan not found.")
    if plan.publication_status != "published" or not plan.is_active:
        raise ApiError(
            status_code=400,
            code="PLAN_NOT_AVAILABLE",
            message="Only active, published plans are eligible for checkout.",
        )
    if _is_free_plan(plan):
        raise ApiError(
            status_code=400,
            code="FREE_PLAN_CHECKOUT_NOT_ALLOWED",
            message="The Free plan does not require Stripe Checkout.",
        )

    price = next((p for p in plan.prices if p.id == plan_price_id), None)
    if price is None:
        raise ApiError(
            status_code=404,
            code="PLAN_PRICE_NOT_FOUND",
            message="Selected price does not belong to the specified plan.",
        )
    if not price.is_current or not price.is_active:
        raise ApiError(
            status_code=400,
            code="PLAN_PRICE_NOT_CURRENT",
            message="Selected plan price is no longer active or current.",
        )
    if price.unit_amount <= 0:
        raise ApiError(
            status_code=400,
            code="FREE_PLAN_CHECKOUT_NOT_ALLOWED",
            message="Zero-amount prices cannot invoke Stripe Checkout.",
        )
    if price.currency not in STRIPE_CURRENCY_RULES:
        raise ApiError(
            status_code=400,
            code="UNSUPPORTED_CURRENCY",
            message=f"Currency '{price.currency}' is not supported for Stripe Checkout.",
        )
    if not price.stripe_price_id:
        raise ApiError(
            status_code=400,
            code="PRICE_NOT_SYNCED_TO_STRIPE",
            message="Selected plan price has not been synchronized to Stripe Sandbox yet.",
        )

    sub = _lock_live_subscription(db, workspace_id)

    if sub.stripe_subscription_id and sub.status in ("trialing", "active"):
        raise ApiError(
            status_code=409,
            code="SUBSCRIPTION_ALREADY_ACTIVE",
            message=(
                "This workspace already has an active paid subscription. "
                "Use Manage Billing (Stripe Customer Portal) to change or cancel your plan."
            ),
        )

    if _pending_checkout_is_active(sub, now):
        raise ApiError(
            status_code=409,
            code="CHECKOUT_IN_PROGRESS",
            message=(
                "A checkout session is already in progress for this workspace. "
                "Complete or cancel it, or wait a few minutes before retrying."
            ),
        )

    customer_id = get_or_create_stripe_customer(
        db,
        settings,
        workspace=workspace,
        user_email=user_email,
        current_subscription=sub,
        client=stripe_client,
    )

    base_url = _safe_frontend_base_url(settings)
    success_url = f"{base_url}/dashboard/billing?checkout=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{base_url}/dashboard/billing?checkout=canceled"

    metadata = {
        "kureator_workspace_id": str(workspace.id),
        "kureator_user_id": str(user_id),
        "kureator_plan_id": str(plan.id),
        "kureator_plan_code": plan.code,
        "kureator_plan_price_id": str(price.id),
        "kureator_price_version": str(price.version),
    }
    idempotency_key = _checkout_idempotency_key(
        workspace.id, price.id, now, settings.stripe_checkout_lock_minutes
    )

    try:
        session = stripe_client.checkout.sessions.create(
            params={
                "mode": "subscription",
                "customer": customer_id,
                "client_reference_id": str(workspace.id),
                "line_items": [{"price": price.stripe_price_id, "quantity": 1}],
                "success_url": success_url,
                "cancel_url": cancel_url,
                "allow_promotion_codes": False,
                "metadata": metadata,
                "subscription_data": {"metadata": metadata},
            },
            options={"idempotency_key": idempotency_key},
        )
    except ApiError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise _map_stripe_exception(exc, action="checkout session creation") from exc

    if _attr(session, "livemode", False) is True:
        db.rollback()
        raise ApiError(
            status_code=400,
            code="STRIPE_LIVE_KEY_REJECTED",
            message="Stripe returned a live-mode checkout session. Only Sandbox mode is allowed.",
        )

    session_id = _attr(session, "id")
    checkout_url = _attr(session, "url")
    if not session_id or not checkout_url:
        db.rollback()
        raise ApiError(
            status_code=502,
            code="STRIPE_API_ERROR",
            message="Stripe did not return a valid Checkout Session URL.",
        )

    meta = dict(sub.metadata_json or {})
    meta["pending_checkout"] = {
        "session_id": str(session_id),
        "plan_id": str(plan.id),
        "plan_price_id": str(price.id),
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=settings.stripe_checkout_lock_minutes)).isoformat(),
    }
    sub.metadata_json = meta
    sub.updated_at = now
    db.commit()

    return CreateCheckoutSessionResponse(
        checkout_url=str(checkout_url),
        session_id=str(session_id),
        plan_id=plan.id,
        plan_price_id=price.id,
        currency=price.currency,  # type: ignore[arg-type]
        billing_interval=price.billing_interval,  # type: ignore[arg-type]
    )


def create_customer_portal_session(
    db: Session,
    settings: Settings,
    *,
    workspace_id: UUID,
    client: Any | None = None,
) -> CreatePortalSessionResponse:
    """Create a Stripe Customer Portal session for an existing workspace customer."""
    stripe_client = client if client is not None else get_stripe_client(settings)
    if client is not None:
        validate_stripe_sandbox_config(settings)

    customer_id = _find_workspace_stripe_customer_id(db, workspace_id)
    if not customer_id:
        raise ApiError(
            status_code=400,
            code="STRIPE_CUSTOMER_NOT_FOUND",
            message="No Stripe billing customer exists for this workspace yet.",
        )

    return_url = f"{_safe_frontend_base_url(settings)}/dashboard/billing"
    try:
        portal = stripe_client.billing_portal.sessions.create(
            params={
                "customer": customer_id,
                "return_url": return_url,
            }
        )
    except ApiError:
        raise
    except Exception as exc:
        raise _map_stripe_exception(exc, action="customer portal session creation") from exc

    portal_url = _attr(portal, "url")
    if not portal_url:
        raise ApiError(
            status_code=502,
            code="STRIPE_API_ERROR",
            message="Stripe did not return a Customer Portal URL.",
        )
    return CreatePortalSessionResponse(portal_url=str(portal_url))


def _extract_stripe_price_id_from_subscription(stripe_sub: Any) -> str | None:
    items = _attr(stripe_sub, "items")
    data = _attr(items, "data", []) if items is not None else []
    if data and isinstance(data, list):
        first = data[0]
        price = _attr(first, "price")
        price_id = _attr(price, "id")
        if price_id:
            return str(price_id)
    return None


def _extract_period_bounds_from_subscription(
    stripe_sub: Any,
    fallback_interval: str,
) -> tuple[datetime, datetime]:
    start = _ts_to_utc(_attr(stripe_sub, "current_period_start"))
    end = _ts_to_utc(_attr(stripe_sub, "current_period_end"))
    if start is None or end is None:
        items = _attr(stripe_sub, "items")
        data = _attr(items, "data", []) if items is not None else []
        if data and isinstance(data, list):
            start = start or _ts_to_utc(_attr(data[0], "current_period_start"))
            end = end or _ts_to_utc(_attr(data[0], "current_period_end"))

    now = utc_now()
    if start is None:
        start = now
    if end is None or end <= start:
        end = start + timedelta(days=365 if fallback_interval == "year" else 30)
    return start, end


def _resolve_plan_and_price_for_stripe_sub(
    db: Session,
    stripe_sub: Any,
) -> tuple[Plan, PlanPrice] | tuple[None, None]:
    stripe_price_id = _extract_stripe_price_id_from_subscription(stripe_sub)
    if stripe_price_id:
        price = db.execute(
            select(PlanPrice)
            .options(selectinload(PlanPrice.plan))
            .where(PlanPrice.stripe_price_id == stripe_price_id)
        ).scalar_one_or_none()
        if price is not None and price.plan is not None:
            return price.plan, price

    metadata = _attr(stripe_sub, "metadata") or {}
    raw_price_id = _attr(metadata, "kureator_plan_price_id")
    if raw_price_id:
        try:
            local_price_id = UUID(str(raw_price_id))
            price = db.execute(
                select(PlanPrice)
                .options(selectinload(PlanPrice.plan))
                .where(PlanPrice.id == local_price_id)
            ).scalar_one_or_none()
            if price is not None and price.plan is not None:
                return price.plan, price
        except ValueError:
            pass
    return None, None


def _resolve_workspace_id_for_event(
    db: Session,
    *,
    stripe_sub_id: str | None,
    stripe_customer_id: str | None,
    metadata: dict[str, Any] | None,
    client_reference_id: str | None = None,
) -> UUID | None:
    sub_ws_id: UUID | None = None
    if stripe_sub_id:
        sub_ws_id = db.execute(
            select(WorkspaceSubscription.workspace_id).where(
                WorkspaceSubscription.stripe_subscription_id == stripe_sub_id
            )
        ).scalar_one_or_none()

    customer_ws_id: UUID | None = None
    if stripe_customer_id:
        customer_ws_id = db.execute(
            select(WorkspaceSubscription.workspace_id)
            .where(WorkspaceSubscription.stripe_customer_id == stripe_customer_id)
            .order_by(WorkspaceSubscription.updated_at.desc())
            .limit(1)
        ).scalar_one_or_none()

    meta_ws_id: UUID | None = None
    for candidate in (
        _attr(metadata, "kureator_workspace_id") if metadata else None,
        client_reference_id,
    ):
        if candidate:
            try:
                ws_uuid = UUID(str(candidate))
                exists = db.execute(
                    select(Workspace.id).where(Workspace.id == ws_uuid)
                ).scalar_one_or_none()
                if exists is not None:
                    meta_ws_id = exists
                    break
            except ValueError:
                pass

    # Safety guard: reject mismatched customer/workspace or subscription/workspace associations.
    if sub_ws_id is not None and customer_ws_id is not None and sub_ws_id != customer_ws_id:
        return None
    if sub_ws_id is not None and meta_ws_id is not None and sub_ws_id != meta_ws_id:
        return None
    if customer_ws_id is not None and meta_ws_id is not None and customer_ws_id != meta_ws_id:
        return None

    return sub_ws_id or customer_ws_id or meta_ws_id


def _retrieve_authoritative_subscription(
    stripe_client: Any,
    stripe_sub_id: str,
) -> Any | None:
    """Fetch authoritative subscription state from Stripe so out-of-order events cannot regress state."""
    if stripe_client is None:
        return None
    try:
        return stripe_client.subscriptions.retrieve(stripe_sub_id)
    except Exception:
        return None


def _sync_subscription_state(
    db: Session,
    *,
    stripe_sub: Any,
    workspace_id: UUID,
    event_created_at: datetime,
    payment_failure_info: dict[str, Any] | None = None,
    clear_payment_failure: bool = False,
) -> WorkspaceSubscription | None:
    stripe_sub_id = str(_attr(stripe_sub, "id") or "").strip()
    if not stripe_sub_id:
        return None

    stripe_status = str(_attr(stripe_sub, "status") or "").strip().lower()
    local_status = _STRIPE_TO_LOCAL_STATUS.get(stripe_status)
    if local_status is None:
        # Do not activate paid entitlements for incomplete/paused states.
        return None

    stripe_customer_id = _attr(stripe_sub, "customer")
    if isinstance(stripe_customer_id, dict):
        stripe_customer_id = stripe_customer_id.get("id")
    stripe_customer_str = str(stripe_customer_id) if stripe_customer_id else None

    plan, price = _resolve_plan_and_price_for_stripe_sub(db, stripe_sub)
    existing_sub_stmt = select(WorkspaceSubscription).where(
        WorkspaceSubscription.stripe_subscription_id == stripe_sub_id
    )
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        existing_sub_stmt = existing_sub_stmt.with_for_update()
    existing_by_sub_id = db.execute(existing_sub_stmt).scalar_one_or_none()

    # Stale event guard: never allow an older event timestamp to overwrite a newer record.
    if existing_by_sub_id is not None:
        last_seen = _normalize_utc(existing_by_sub_id.last_stripe_event_created_at)
        if last_seen is not None and event_created_at < last_seen:
            return existing_by_sub_id

    if existing_by_sub_id is None and (plan is None or price is None):
        return None

    target_interval = price.billing_interval if price is not None else existing_by_sub_id.billing_interval  # type: ignore[union-attr]
    target_currency = price.currency if price is not None else existing_by_sub_id.currency  # type: ignore[union-attr]
    period_start, period_end = _extract_period_bounds_from_subscription(stripe_sub, target_interval)
    cancel_at_period_end = bool(_attr(stripe_sub, "cancel_at_period_end", False))
    canceled_at = _ts_to_utc(_attr(stripe_sub, "canceled_at"))
    now = utc_now()

    if existing_by_sub_id is not None:
        sub = existing_by_sub_id
        # If this row was previously terminal and Stripe now reports live, ensure no conflict.
        if plan is not None and price is not None:
            sub.plan_id = plan.id
            sub.plan_price_id = price.id
        sub.status = local_status
        sub.billing_interval = target_interval
        sub.currency = target_currency
        sub.current_period_start = period_start
        sub.current_period_end = period_end
        sub.cancel_at_period_end = cancel_at_period_end
        if local_status in ("canceled", "expired"):
            sub.canceled_at = canceled_at or sub.canceled_at or now
        else:
            sub.canceled_at = canceled_at
        if stripe_customer_str:
            sub.stripe_customer_id = stripe_customer_str
        sub.last_stripe_event_created_at = event_created_at
        _clear_pending_checkout(sub)
        meta = dict(sub.metadata_json or {})
        if payment_failure_info is not None:
            meta["last_payment_failure"] = payment_failure_info
        elif clear_payment_failure:
            meta.pop("last_payment_failure", None)
        sub.metadata_json = meta
        sub.updated_at = now
        db.flush()
    else:
        assert plan is not None and price is not None
        live_sub = db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == workspace_id,
                WorkspaceSubscription.status.in_(_LIVE_SUBSCRIPTION_STATUSES),
            )
        ).scalar_one_or_none()

        if live_sub is not None and live_sub.stripe_subscription_id is None and local_status in _LIVE_SUBSCRIPTION_STATUSES:
            # Transition the workspace's default Free row in place to avoid violating the single-live-row index.
            sub = live_sub
            sub.plan_id = plan.id
            sub.plan_price_id = price.id
            sub.status = local_status
            sub.billing_interval = target_interval
            sub.currency = target_currency
            sub.current_period_start = period_start
            sub.current_period_end = period_end
            sub.cancel_at_period_end = cancel_at_period_end
            sub.canceled_at = canceled_at
            sub.stripe_customer_id = stripe_customer_str or sub.stripe_customer_id
            sub.stripe_subscription_id = stripe_sub_id
            sub.last_stripe_event_created_at = event_created_at
            _clear_pending_checkout(sub)
            meta = dict(sub.metadata_json or {})
            meta["provisioned_by"] = "stripe_webhook"
            if payment_failure_info is not None:
                meta["last_payment_failure"] = payment_failure_info
            elif clear_payment_failure:
                meta.pop("last_payment_failure", None)
            sub.metadata_json = meta
            sub.updated_at = now
            db.flush()
        else:
            # Create a new subscription record (e.g. historical canceled row or no live row exists).
            if local_status in _LIVE_SUBSCRIPTION_STATUSES and live_sub is not None:
                # Expire previous live row to preserve single-live constraint.
                live_sub.status = "canceled"
                live_sub.canceled_at = live_sub.canceled_at or now
                live_sub.updated_at = now
                db.flush()

            meta: dict[str, Any] = {"provisioned_by": "stripe_webhook"}
            if payment_failure_info is not None:
                meta["last_payment_failure"] = payment_failure_info

            sub = WorkspaceSubscription(
                workspace_id=workspace_id,
                plan_id=plan.id,
                plan_price_id=price.id,
                status=local_status,
                billing_interval=target_interval,
                currency=target_currency,
                current_period_start=period_start,
                current_period_end=period_end,
                cancel_at_period_end=cancel_at_period_end,
                canceled_at=(canceled_at or now) if local_status in ("canceled", "expired") else canceled_at,
                stripe_customer_id=stripe_customer_str,
                stripe_subscription_id=stripe_sub_id,
                last_stripe_event_created_at=event_created_at,
                metadata_json=meta,
                created_at=now,
                updated_at=now,
            )
            db.add(sub)
            db.flush()

    if local_status in ("canceled", "expired"):
        provision_default_workspace_subscription(db, workspace_id=workspace_id, commit=False)

    return sub


def process_stripe_webhook_event(
    db: Session,
    settings: Settings,
    *,
    event: dict[str, Any],
    client: Any | None = None,
) -> StripeWebhookResponse:
    """Idempotently process a verified Stripe Sandbox webhook event."""
    if event.get("livemode") is True:
        raise ApiError(
            status_code=400,
            code="STRIPE_LIVE_EVENT_REJECTED",
            message="Live-mode Stripe webhook events are rejected in Sandbox mode.",
        )

    event_id = str(event.get("id") or "").strip()
    event_type = str(event.get("type") or "").strip()
    if not event_id or not event_type:
        raise ApiError(
            status_code=400,
            code="STRIPE_WEBHOOK_PAYLOAD_INVALID",
            message="Webhook event payload is missing id or type.",
        )

    existing_event = db.execute(
        select(BillingWebhookEvent).where(
            BillingWebhookEvent.provider == "stripe",
            BillingWebhookEvent.external_event_id == event_id,
        )
    ).scalar_one_or_none()
    if existing_event is not None and existing_event.processing_status in ("processed", "ignored"):
        return StripeWebhookResponse(
            received=True,
            event_id=event_id,
            event_type=event_type,
            status="duplicate",
        )

    now = utc_now()
    event_created_at = _ts_to_utc(event.get("created")) or now
    webhook_row = existing_event
    if webhook_row is None:
        webhook_row = BillingWebhookEvent(
            provider="stripe",
            external_event_id=event_id,
            event_type=event_type,
            processing_status="received",
            payload_json=event,
            received_at=now,
        )
        try:
            with db.begin_nested():
                db.add(webhook_row)
                db.flush()
        except IntegrityError:
            existing_event = db.execute(
                select(BillingWebhookEvent).where(
                    BillingWebhookEvent.provider == "stripe",
                    BillingWebhookEvent.external_event_id == event_id,
                )
            ).scalar_one()
            if existing_event.processing_status in ("processed", "ignored"):
                return StripeWebhookResponse(
                    received=True,
                    event_id=event_id,
                    event_type=event_type,
                    status="duplicate",
                )
            webhook_row = existing_event

    if event_type not in _HANDLED_WEBHOOK_EVENTS:
        webhook_row.processing_status = "ignored"
        webhook_row.processed_at = utc_now()
        db.commit()
        return StripeWebhookResponse(
            received=True,
            event_id=event_id,
            event_type=event_type,
            status="ignored",
        )

    stripe_client = client
    if stripe_client is None and settings.stripe_secret_key:
        try:
            stripe_client = get_stripe_client(settings)
        except ApiError:
            stripe_client = None

    data_object = _attr(_attr(event, "data"), "object") or {}

    try:
        if event_type == "checkout.session.expired":
            expired_session_id = str(_attr(data_object, "id") or "").strip() or None
            stripe_customer_id = _attr(data_object, "customer")
            if isinstance(stripe_customer_id, dict):
                stripe_customer_id = stripe_customer_id.get("id")
            stripe_customer_str = str(stripe_customer_id) if stripe_customer_id else None
            workspace_id = _resolve_workspace_id_for_event(
                db,
                stripe_sub_id=None,
                stripe_customer_id=stripe_customer_str,
                metadata=_attr(data_object, "metadata") or {},
                client_reference_id=_attr(data_object, "client_reference_id"),
            )
            if workspace_id is not None:
                live_sub = _lock_live_subscription(db, workspace_id)
                pending = (live_sub.metadata_json or {}).get("pending_checkout")
                pending_sid = pending.get("session_id") if isinstance(pending, dict) else None
                if pending_sid is None or expired_session_id is None or pending_sid == expired_session_id:
                    _clear_pending_checkout(live_sub)
                    live_sub.updated_at = utc_now()
                    db.flush()

        elif event_type == "checkout.session.completed":
            stripe_sub_id = _attr(data_object, "subscription")
            if isinstance(stripe_sub_id, dict):
                stripe_sub_id = stripe_sub_id.get("id")
            stripe_sub_id_str = str(stripe_sub_id) if stripe_sub_id else None
            stripe_customer_id = _attr(data_object, "customer")
            if isinstance(stripe_customer_id, dict):
                stripe_customer_id = stripe_customer_id.get("id")
            stripe_customer_str = str(stripe_customer_id) if stripe_customer_id else None

            metadata = _attr(data_object, "metadata") or {}
            workspace_id = _resolve_workspace_id_for_event(
                db,
                stripe_sub_id=stripe_sub_id_str,
                stripe_customer_id=stripe_customer_str,
                metadata=metadata,
                client_reference_id=_attr(data_object, "client_reference_id"),
            )

            if workspace_id is not None and stripe_sub_id_str:
                authoritative_sub = _retrieve_authoritative_subscription(
                    stripe_client, stripe_sub_id_str
                )
                if authoritative_sub is not None:
                    _sync_subscription_state(
                        db,
                        stripe_sub=authoritative_sub,
                        workspace_id=workspace_id,
                        event_created_at=event_created_at,
                    )
                else:
                    # Only record customer ID & clear lock if authoritative subscription couldn't be retrieved yet;
                    # do NOT activate paid entitlements without verified subscription state.
                    live_sub = _lock_live_subscription(db, workspace_id)
                    if stripe_customer_str and not live_sub.stripe_customer_id:
                        live_sub.stripe_customer_id = stripe_customer_str
                    _clear_pending_checkout(live_sub)
                    live_sub.updated_at = utc_now()
                    db.flush()

        elif event_type in (
            "customer.subscription.created",
            "customer.subscription.updated",
            "customer.subscription.deleted",
        ):
            payload_sub_id = str(_attr(data_object, "id") or "").strip()
            authoritative_sub = (
                _retrieve_authoritative_subscription(stripe_client, payload_sub_id)
                if payload_sub_id
                else None
            )
            effective_sub = authoritative_sub if authoritative_sub is not None else data_object
            stripe_customer_id = _attr(effective_sub, "customer")
            if isinstance(stripe_customer_id, dict):
                stripe_customer_id = stripe_customer_id.get("id")
            workspace_id = _resolve_workspace_id_for_event(
                db,
                stripe_sub_id=payload_sub_id or None,
                stripe_customer_id=str(stripe_customer_id) if stripe_customer_id else None,
                metadata=_attr(effective_sub, "metadata") or _attr(data_object, "metadata") or {},
            )
            if workspace_id is not None:
                _sync_subscription_state(
                    db,
                    stripe_sub=effective_sub,
                    workspace_id=workspace_id,
                    event_created_at=event_created_at,
                )

        elif event_type in ("invoice.paid", "invoice.payment_failed"):
            stripe_sub_id = _attr(data_object, "subscription")
            if isinstance(stripe_sub_id, dict):
                stripe_sub_id = stripe_sub_id.get("id")
            stripe_sub_id_str = str(stripe_sub_id) if stripe_sub_id else None
            stripe_customer_id = _attr(data_object, "customer")
            if isinstance(stripe_customer_id, dict):
                stripe_customer_id = stripe_customer_id.get("id")
            stripe_customer_str = str(stripe_customer_id) if stripe_customer_id else None

            workspace_id = _resolve_workspace_id_for_event(
                db,
                stripe_sub_id=stripe_sub_id_str,
                stripe_customer_id=stripe_customer_str,
                metadata=_attr(data_object, "metadata") or {},
            )
            if workspace_id is not None and stripe_sub_id_str:
                authoritative_sub = _retrieve_authoritative_subscription(
                    stripe_client, stripe_sub_id_str
                )
                if event_type == "invoice.paid":
                    if authoritative_sub is not None:
                        _sync_subscription_state(
                            db,
                            stripe_sub=authoritative_sub,
                            workspace_id=workspace_id,
                            event_created_at=event_created_at,
                            clear_payment_failure=True,
                        )
                else:
                    failure_info = {
                        "invoice_id": _attr(data_object, "id"),
                        "event_id": event_id,
                        "failed_at": event_created_at.isoformat(),
                    }
                    if authoritative_sub is not None:
                        _sync_subscription_state(
                            db,
                            stripe_sub=authoritative_sub,
                            workspace_id=workspace_id,
                            event_created_at=event_created_at,
                            payment_failure_info=failure_info,
                        )
                    else:
                        existing_sub = db.execute(
                            select(WorkspaceSubscription).where(
                                WorkspaceSubscription.stripe_subscription_id == stripe_sub_id_str
                            )
                        ).scalar_one_or_none()
                        if existing_sub is not None:
                            last_seen = _normalize_utc(existing_sub.last_stripe_event_created_at)
                            if last_seen is None or event_created_at >= last_seen:
                                existing_sub.status = "past_due"
                                existing_sub.last_stripe_event_created_at = event_created_at
                                meta = dict(existing_sub.metadata_json or {})
                                meta["last_payment_failure"] = failure_info
                                existing_sub.metadata_json = meta
                                existing_sub.updated_at = utc_now()
                                db.flush()

        webhook_row.processing_status = "processed"
        webhook_row.error_message = None
        webhook_row.processed_at = utc_now()
        db.commit()
        return StripeWebhookResponse(
            received=True,
            event_id=event_id,
            event_type=event_type,
            status="processed",
        )
    except ApiError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        safe_err = _sanitize_error_message(str(exc) or "Webhook processing error.")
        failed_row = db.execute(
            select(BillingWebhookEvent).where(
                BillingWebhookEvent.provider == "stripe",
                BillingWebhookEvent.external_event_id == event_id,
            )
        ).scalar_one_or_none()
        if failed_row is not None:
            failed_row.processing_status = "failed"
            failed_row.error_message = safe_err
            failed_row.processed_at = utc_now()
            db.commit()
        raise ApiError(
            status_code=500,
            code="STRIPE_WEBHOOK_PROCESSING_FAILED",
            message="Failed to process Stripe webhook event.",
        ) from exc
