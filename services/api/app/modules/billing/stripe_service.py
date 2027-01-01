from __future__ import annotations

import importlib.util
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import ApiError
from app.modules.billing.models import AdminAuditLog, Plan, PlanPrice, utc_now
from app.modules.billing.schemas import (
    StripeConnectionVerifyResponse,
    StripePlanSyncResult,
    StripePriceSyncResult,
    StripeStatusResponse,
    StripeSyncResponse,
    StripeSyncSummary,
)

# Stripe currency metadata (verified against Stripe supported currency rules).
# Both USD and PKR are 2-decimal presentment currencies in Stripe's API:
# unit_amount is passed in minor units (cents for USD, paisa for PKR; multiplier = 100).
# PKR is NOT a zero-decimal currency. At charge time Stripe enforces a >= $0.50 USD equivalent.
STRIPE_CURRENCY_RULES: dict[str, dict[str, Any]] = {
    "USD": {"minor_unit_multiplier": 100, "decimal_places": 2, "min_unit_amount": 50},
    "PKR": {"minor_unit_multiplier": 100, "decimal_places": 2, "min_unit_amount": None},
}

_SECRET_PATTERN = re.compile(r"\b(?:sk|rk)_(?:test|live)_[A-Za-z0-9_]+\b|\bwhsec_[A-Za-z0-9_]+\b")
_MIN_KEY_LENGTH = 16


def _sanitize_error_message(message: str) -> str:
    """Redact anything resembling a Stripe secret key or webhook secret."""
    return _SECRET_PATTERN.sub("[REDACTED]", message).strip()


def _is_sdk_installed() -> bool:
    return importlib.util.find_spec("stripe") is not None


def mask_stripe_secret_key(secret_key: str | None) -> str | None:
    """Return a safe masked preview of a Stripe secret key (never reveals the secret)."""
    if not secret_key or not secret_key.strip():
        return None
    key = secret_key.strip()
    for prefix in ("sk_test_", "sk_live_", "rk_test_", "rk_live_"):
        if key.startswith(prefix):
            suffix = key[-4:] if len(key) >= len(prefix) + 8 else "****"
            return f"{prefix}...{suffix}"
    if len(key) <= 6:
        return "****"
    return f"{key[:3]}...{key[-3:]}"


def _classify_secret_key(
    secret_key: str | None,
) -> tuple[str, str | None, str | None]:
    """Return (api_key_status, error_code, error_message) for STRIPE_SECRET_KEY."""
    if not secret_key or not secret_key.strip():
        return (
            "not_configured",
            "STRIPE_NOT_CONFIGURED",
            "STRIPE_SECRET_KEY is not configured. Set a Stripe Sandbox secret key (sk_test_...) in the backend environment.",
        )
    key = secret_key.strip()
    if key.startswith(("sk_live_", "rk_live_")):
        return (
            "live_key_rejected",
            "STRIPE_LIVE_KEY_REJECTED",
            "Live Stripe keys are rejected in Sandbox mode. Configure a test-mode secret key starting with sk_test_.",
        )
    if not key.startswith("sk_test_") or len(key) < _MIN_KEY_LENGTH:
        return (
            "invalid_format",
            "STRIPE_KEY_INVALID",
            "Invalid STRIPE_SECRET_KEY format. Expected a Stripe Sandbox secret key starting with sk_test_.",
        )
    return ("valid_sandbox", None, None)


def get_stripe_status(settings: Settings) -> StripeStatusResponse:
    """Build a safe, secret-free view of the current Stripe Sandbox configuration."""
    raw_key = settings.stripe_secret_key
    raw_webhook = settings.stripe_webhook_secret
    api_key_status, error_code, error_message = _classify_secret_key(raw_key)
    api_key_configured = bool(raw_key and raw_key.strip())
    webhook_configured = bool(raw_webhook and raw_webhook.strip())
    webhook_valid_prefix = bool(
        raw_webhook and raw_webhook.strip().startswith("whsec_") and len(raw_webhook.strip()) >= 12
    )

    if api_key_status == "valid_sandbox":
        mode = "sandbox"
        configured = True
    elif api_key_status == "not_configured":
        mode = "not_configured"
        configured = False
    else:
        mode = "invalid"
        configured = False

    return StripeStatusResponse(
        mode=mode,  # type: ignore[arg-type]
        configured=configured,
        api_key_configured=api_key_configured,
        api_key_masked=mask_stripe_secret_key(raw_key),
        api_key_status=api_key_status,  # type: ignore[arg-type]
        webhook_secret_configured=webhook_configured,
        webhook_secret_valid_prefix=webhook_valid_prefix,
        sdk_installed=_is_sdk_installed(),
        error_code=error_code,
        error_message=error_message,
    )


def validate_stripe_sandbox_config(settings: Settings) -> str:
    """Validate that STRIPE_SECRET_KEY is present and a valid Sandbox key; return it."""
    api_key_status, error_code, error_message = _classify_secret_key(settings.stripe_secret_key)
    if api_key_status != "valid_sandbox":
        status_code = 503 if api_key_status == "not_configured" else 400
        raise ApiError(
            status_code=status_code,
            code=error_code or "STRIPE_KEY_INVALID",
            message=error_message or "Invalid Stripe configuration.",
        )
    assert settings.stripe_secret_key is not None
    return settings.stripe_secret_key.strip()


def get_stripe_client(settings: Settings) -> Any:
    """Instantiate the official Stripe Python SDK client using the validated Sandbox key."""
    api_key = validate_stripe_sandbox_config(settings)
    if not _is_sdk_installed():
        raise ApiError(
            status_code=503,
            code="STRIPE_SDK_NOT_INSTALLED",
            message="The official Stripe Python SDK is not installed. Run `pip install -r services/api/requirements.txt`.",
        )
    import stripe  # Lazy import so the API boots cleanly before SDK installation

    return stripe.StripeClient(api_key)


def _attr(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _map_stripe_exception(exc: Exception, *, action: str) -> ApiError:
    """Translate Stripe SDK (or compatible) exceptions into safe, actionable ApiErrors."""
    exc_name = exc.__class__.__name__
    raw_message = _sanitize_error_message(
        str(getattr(exc, "user_message", None) or str(exc) or "Stripe API request failed.")
    )
    if "AuthenticationError" in exc_name:
        return ApiError(
            status_code=401,
            code="STRIPE_AUTHENTICATION_FAILED",
            message=f"Stripe rejected the configured Sandbox API key during {action}. Verify STRIPE_SECRET_KEY in your backend environment.",
        )
    if "APIConnectionError" in exc_name or "Timeout" in exc_name:
        return ApiError(
            status_code=503,
            code="STRIPE_CONNECTION_FAILED",
            message=f"Unable to reach Stripe API during {action}. Check network connectivity and try again.",
        )
    if "RateLimitError" in exc_name:
        return ApiError(
            status_code=503,
            code="STRIPE_RATE_LIMITED",
            message=f"Stripe rate-limited the request during {action}. Wait briefly and retry.",
        )
    return ApiError(
        status_code=502,
        code="STRIPE_API_ERROR",
        message=f"Stripe API error during {action}: {raw_message}",
    )


def _extract_response_payload(response: Any) -> Any:
    """Extract the JSON mapping from a StripeResponse, or return the object as-is."""
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return data
    return response


def verify_stripe_connection(
    settings: Settings,
    *,
    client: Any | None = None,
) -> StripeConnectionVerifyResponse:
    """Verify live connectivity to the Stripe Sandbox API using a read-only call."""
    stripe_client = client if client is not None else get_stripe_client(settings)
    if client is not None:
        validate_stripe_sandbox_config(settings)

    try:
        response = stripe_client.raw_request("get", "/v1/account")
    except ApiError:
        raise
    except Exception as exc:
        raise _map_stripe_exception(exc, action="connection verification") from exc

    account = _extract_response_payload(response)

    # Stripe's GET /v1/account response does not include a `livemode` field.
    # Reject live mode when the API response explicitly reports `livemode=True`,
    # and do not infer account test mode from unsupported fields.
    raw_livemode = _attr(account, "livemode", None)
    if isinstance(raw_livemode, bool) and raw_livemode:
        raise ApiError(
            status_code=400,
            code="STRIPE_LIVE_KEY_REJECTED",
            message="Stripe reported a live-mode account. Only Stripe Sandbox (test mode) is allowed.",
        )

    return StripeConnectionVerifyResponse(
        connected=True,
        mode="sandbox",
        account_id=_attr(account, "id"),
        country=_attr(account, "country"),
        default_currency=_attr(account, "default_currency"),
        livemode=False,
        checked_at=utc_now(),
    )


def _is_free_plan(plan: Plan) -> bool:
    if plan.code == "free":
        return True
    current_prices = [p for p in plan.prices if p.is_current and p.is_active]
    return bool(current_prices) and all(p.unit_amount == 0 for p in current_prices)


def _product_idempotency_key(plan: Plan) -> str:
    return f"kureator:plan:{plan.code}:{plan.id}:product:v1"


def _price_idempotency_key(price: PlanPrice) -> str:
    return (
        f"kureator:price:{price.id}:v{price.version}:"
        f"{price.currency.lower()}:{price.billing_interval}:{price.unit_amount}"
    )


def _update_plan_sync_metadata(plan: Plan, patch: dict[str, Any]) -> None:
    current = dict(plan.metadata_json or {})
    sync_meta = dict(current.get("stripe_sync") or {})
    sync_meta.update(patch)
    current["stripe_sync"] = sync_meta
    plan.metadata_json = current


def _update_price_sync_metadata(plan: Plan, price_id: UUID, entry: dict[str, Any]) -> None:
    current = dict(plan.metadata_json or {})
    sync_meta = dict(current.get("stripe_sync") or {})
    prices_meta = dict(sync_meta.get("prices") or {})
    prices_meta[str(price_id)] = entry
    sync_meta["prices"] = prices_meta
    current["stripe_sync"] = sync_meta
    plan.metadata_json = current


def _record_sync_audit_log(
    db: Session,
    *,
    actor_user_id: UUID,
    status: str,
    summary: StripeSyncSummary,
    synced_at: datetime,
) -> None:
    db.add(
        AdminAuditLog(
            actor_user_id=actor_user_id,
            action="stripe.catalog_synced",
            target_type="stripe_integration",
            target_id="sandbox",
            before_json=None,
            after_json={
                "status": status,
                "synced_at": synced_at.isoformat(),
                **summary.model_dump(),
            },
            metadata_json={"mode": "sandbox"},
            created_at=synced_at,
        )
    )


def sync_plans_to_stripe(
    db: Session,
    settings: Settings,
    *,
    actor_user_id: UUID,
    client: Any | None = None,
) -> StripeSyncResponse:
    """Idempotently synchronize published paid plans and current active prices to Stripe Sandbox.

    - Free plans are skipped and never create Stripe Products or Prices.
    - Existing Stripe Product/Price IDs are preserved; published local prices are never mutated.
    - Commits each persisted Stripe ID immediately so partial failures recover cleanly on retry.
    """
    stripe_client = client if client is not None else get_stripe_client(settings)
    if client is not None:
        validate_stripe_sandbox_config(settings)

    now = utc_now()
    now_iso = now.astimezone(timezone.utc).isoformat()

    plans = list(
        db.execute(
            select(Plan)
            .options(selectinload(Plan.prices))
            .order_by(Plan.sort_order.asc(), Plan.created_at.asc())
        ).scalars().all()
    )

    products_created = 0
    products_existing = 0
    prices_created = 0
    prices_existing = 0
    skipped = 0
    failed = 0
    plan_results: list[StripePlanSyncResult] = []

    for plan in plans:
        if plan.publication_status != "published" or not plan.is_active:
            skipped += 1
            plan_results.append(
                StripePlanSyncResult(
                    plan_id=plan.id,
                    plan_code=plan.code,
                    plan_name=plan.name,
                    publication_status=plan.publication_status,  # type: ignore[arg-type]
                    stripe_product_id=plan.stripe_product_id,
                    product_status="skipped",
                    reason="Only active, published plans are synced to Stripe.",
                )
            )
            continue

        if _is_free_plan(plan):
            skipped += 1
            plan_results.append(
                StripePlanSyncResult(
                    plan_id=plan.id,
                    plan_code=plan.code,
                    plan_name=plan.name,
                    publication_status=plan.publication_status,  # type: ignore[arg-type]
                    stripe_product_id=plan.stripe_product_id,
                    product_status="skipped",
                    reason="Free plan is excluded from Stripe synchronization.",
                )
            )
            continue

        # --- Sync Product ---
        product_error: str | None = None
        if plan.stripe_product_id:
            product_status = "already_synced"
            products_existing += 1
        else:
            try:
                created_product = stripe_client.products.create(
                    params={
                        "name": plan.name,
                        "description": plan.description or f"Kureator {plan.name} plan",
                        "active": plan.is_active,
                        "metadata": {
                            "kureator_plan_id": str(plan.id),
                            "kureator_plan_code": plan.code,
                        },
                    },
                    options={"idempotency_key": _product_idempotency_key(plan)},
                )
                stripe_product_id = _attr(created_product, "id")
                if not stripe_product_id:
                    raise RuntimeError("Stripe did not return a product ID.")
                plan.stripe_product_id = str(stripe_product_id)
                _update_plan_sync_metadata(
                    plan,
                    {
                        "status": "synced",
                        "stripe_product_id": plan.stripe_product_id,
                        "synced_at": now_iso,
                        "error": None,
                    },
                )
                plan.updated_at = utc_now()
                db.commit()
                product_status = "created"
                products_created += 1
            except Exception as exc:
                db.rollback()
                product_error = _sanitize_error_message(str(exc) or "Failed to create Stripe Product.")
                _update_plan_sync_metadata(
                    plan,
                    {
                        "status": "failed",
                        "last_attempt_at": now_iso,
                        "error": product_error,
                    },
                )
                plan.updated_at = utc_now()
                db.commit()
                product_status = "failed"
                failed += 1

        # If product sync failed, cannot create child prices yet.
        if not plan.stripe_product_id:
            plan_results.append(
                StripePlanSyncResult(
                    plan_id=plan.id,
                    plan_code=plan.code,
                    plan_name=plan.name,
                    publication_status=plan.publication_status,  # type: ignore[arg-type]
                    stripe_product_id=None,
                    product_status=product_status,  # type: ignore[arg-type]
                    error=product_error,
                    prices=[],
                )
            )
            continue

        # --- Sync current active paid Prices ---
        price_results: list[StripePriceSyncResult] = []
        plan_has_price_failure = False
        for price in sorted(
            plan.prices,
            key=lambda p: (p.currency, p.billing_interval, p.version),
        ):
            if not (price.is_current and price.is_active):
                continue
            if price.unit_amount <= 0:
                skipped += 1
                price_results.append(
                    StripePriceSyncResult(
                        price_id=price.id,
                        currency=price.currency,  # type: ignore[arg-type]
                        billing_interval=price.billing_interval,  # type: ignore[arg-type]
                        unit_amount=price.unit_amount,
                        version=price.version,
                        stripe_price_id=price.stripe_price_id,
                        status="skipped",
                        reason="Zero-amount prices are not synced to Stripe.",
                    )
                )
                continue

            if price.stripe_price_id:
                prices_existing += 1
                price_results.append(
                    StripePriceSyncResult(
                        price_id=price.id,
                        currency=price.currency,  # type: ignore[arg-type]
                        billing_interval=price.billing_interval,  # type: ignore[arg-type]
                        unit_amount=price.unit_amount,
                        version=price.version,
                        stripe_price_id=price.stripe_price_id,
                        status="already_synced",
                    )
                )
                continue

            currency_rule = STRIPE_CURRENCY_RULES.get(price.currency)
            if currency_rule is None:
                failed += 1
                plan_has_price_failure = True
                err_msg = f"Unsupported currency '{price.currency}' for Stripe sync."
                _update_price_sync_metadata(
                    plan,
                    price.id,
                    {"status": "failed", "last_attempt_at": now_iso, "error": err_msg},
                )
                db.commit()
                price_results.append(
                    StripePriceSyncResult(
                        price_id=price.id,
                        currency=price.currency,  # type: ignore[arg-type]
                        billing_interval=price.billing_interval,  # type: ignore[arg-type]
                        unit_amount=price.unit_amount,
                        version=price.version,
                        stripe_price_id=None,
                        status="failed",
                        error=err_msg,
                    )
                )
                continue

            min_amount = currency_rule.get("min_unit_amount")
            if min_amount is not None and price.unit_amount < min_amount:
                failed += 1
                plan_has_price_failure = True
                err_msg = (
                    f"{price.currency} price ({price.unit_amount} minor units) is below "
                    f"Stripe's minimum ({min_amount} minor units)."
                )
                _update_price_sync_metadata(
                    plan,
                    price.id,
                    {"status": "failed", "last_attempt_at": now_iso, "error": err_msg},
                )
                db.commit()
                price_results.append(
                    StripePriceSyncResult(
                        price_id=price.id,
                        currency=price.currency,  # type: ignore[arg-type]
                        billing_interval=price.billing_interval,  # type: ignore[arg-type]
                        unit_amount=price.unit_amount,
                        version=price.version,
                        stripe_price_id=None,
                        status="failed",
                        error=err_msg,
                    )
                )
                continue

            try:
                created_price = stripe_client.prices.create(
                    params={
                        "product": plan.stripe_product_id,
                        "unit_amount": price.unit_amount,
                        "currency": price.currency.lower(),
                        "recurring": {"interval": price.billing_interval},
                        "active": price.is_active,
                        "metadata": {
                            "kureator_plan_id": str(plan.id),
                            "kureator_plan_code": plan.code,
                            "kureator_plan_price_id": str(price.id),
                            "kureator_price_version": str(price.version),
                        },
                    },
                    options={"idempotency_key": _price_idempotency_key(price)},
                )
                stripe_price_id = _attr(created_price, "id")
                if not stripe_price_id:
                    raise RuntimeError("Stripe did not return a price ID.")
                price.stripe_price_id = str(stripe_price_id)
                _update_price_sync_metadata(
                    plan,
                    price.id,
                    {
                        "status": "synced",
                        "stripe_price_id": price.stripe_price_id,
                        "currency": price.currency,
                        "billing_interval": price.billing_interval,
                        "unit_amount": price.unit_amount,
                        "version": price.version,
                        "synced_at": now_iso,
                        "error": None,
                    },
                )
                db.commit()
                prices_created += 1
                price_results.append(
                    StripePriceSyncResult(
                        price_id=price.id,
                        currency=price.currency,  # type: ignore[arg-type]
                        billing_interval=price.billing_interval,  # type: ignore[arg-type]
                        unit_amount=price.unit_amount,
                        version=price.version,
                        stripe_price_id=price.stripe_price_id,
                        status="created",
                    )
                )
            except Exception as exc:
                db.rollback()
                failed += 1
                plan_has_price_failure = True
                err_msg = _sanitize_error_message(str(exc) or "Failed to create Stripe Price.")
                _update_price_sync_metadata(
                    plan,
                    price.id,
                    {
                        "status": "failed",
                        "last_attempt_at": now_iso,
                        "error": err_msg,
                    },
                )
                db.commit()
                price_results.append(
                    StripePriceSyncResult(
                        price_id=price.id,
                        currency=price.currency,  # type: ignore[arg-type]
                        billing_interval=price.billing_interval,  # type: ignore[arg-type]
                        unit_amount=price.unit_amount,
                        version=price.version,
                        stripe_price_id=None,
                        status="failed",
                        error=err_msg,
                    )
                )

        if not plan_has_price_failure:
            _update_plan_sync_metadata(
                plan,
                {
                    "status": "synced",
                    "stripe_product_id": plan.stripe_product_id,
                    "synced_at": now_iso,
                    "error": None,
                },
            )
            db.commit()
        else:
            _update_plan_sync_metadata(
                plan,
                {
                    "status": "partial_failure",
                    "stripe_product_id": plan.stripe_product_id,
                    "last_attempt_at": now_iso,
                },
            )
            db.commit()

        plan_results.append(
            StripePlanSyncResult(
                plan_id=plan.id,
                plan_code=plan.code,
                plan_name=plan.name,
                publication_status=plan.publication_status,  # type: ignore[arg-type]
                stripe_product_id=plan.stripe_product_id,
                product_status=product_status,  # type: ignore[arg-type]
                prices=price_results,
            )
        )

    summary = StripeSyncSummary(
        products_created=products_created,
        products_existing=products_existing,
        prices_created=prices_created,
        prices_existing=prices_existing,
        skipped=skipped,
        failed=failed,
    )
    if failed == 0:
        overall_status = "synced"
    elif (products_created + products_existing + prices_created + prices_existing) > 0:
        overall_status = "partial_failure"
    else:
        overall_status = "failed"

    _record_sync_audit_log(
        db,
        actor_user_id=actor_user_id,
        status=overall_status,
        summary=summary,
        synced_at=now,
    )
    db.commit()

    return StripeSyncResponse(
        status=overall_status,  # type: ignore[arg-type]
        synced_at=now,
        summary=summary,
        plans=plan_results,
    )
