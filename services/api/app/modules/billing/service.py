from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import ceil
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ApiError
from app.modules.billing.models import (
    AdminAuditLog,
    Plan,
    PlanEntitlement,
    PlanPrice,
    UsageLedgerEvent,
    WorkspaceSubscription,
    WorkspaceUsageCounter,
    utc_now,
)
from app.modules.billing.registry import (
    FEATURE_REGISTRY,
    FeatureDefinition,
    get_feature_definition,
    validate_entitlement_values,
)
from app.modules.billing.schemas import (
    AdminPlanCreateRequest,
    AdminPlanEntitlementUpsertRequest,
    AdminPlanPriceCreateRequest,
    AdminPlanPublicationRequest,
    AdminPlanUpdateRequest,
    EntitlementLimitSummary,
    ResolvedEntitlementItem,
    UsageMetricSummary,
    WorkspaceBillingSummary,
    WorkspaceUsageSummaryResponse,
)
from app.modules.billing.seed import seed_billing_catalog

LIFETIME_PERIOD_START = datetime(1970, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
_LIVE_SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due")


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to timezone-aware UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def get_workspace_storage_used_bytes(db: Session, *, workspace_id: UUID) -> int:
    """Return total persisted media bytes for a workspace directly from media metadata."""
    from app.modules.media.models import Media

    total = db.execute(
        select(func.coalesce(func.sum(Media.file_size_bytes), 0)).where(
            Media.workspace_id == workspace_id
        )
    ).scalar_one()
    return int(total or 0)


@dataclass(frozen=True)
class QuotaCheckResult:
    feature_key: str
    allowed: bool
    is_unlimited: bool
    limit_value: int | None
    used_value: int
    requested_amount: int
    remaining_value: int | None


@dataclass(frozen=True)
class UsageConsumptionResult:
    feature_key: str
    delta: int
    used_value: int
    limit_value: int | None
    is_unlimited: bool
    idempotent_replay: bool
    ledger_event_id: UUID


def _default_period_bounds(now: datetime, billing_interval: str = "month") -> tuple[datetime, datetime]:
    days = 365 if billing_interval == "year" else 30
    return now, now + timedelta(days=days)


def _get_or_seed_default_plan(db: Session) -> Plan:
    plan = db.execute(
        select(Plan)
        .options(selectinload(Plan.entitlements))
        .where(Plan.is_default.is_(True), Plan.is_active.is_(True))
    ).scalar_one_or_none()
    if plan is not None:
        return plan

    seed_billing_catalog(db)
    plan = db.execute(
        select(Plan)
        .options(selectinload(Plan.entitlements))
        .where(Plan.is_default.is_(True), Plan.is_active.is_(True))
    ).scalar_one_or_none()
    if plan is None:
        raise ApiError(
            status_code=500,
            code="DEFAULT_PLAN_MISSING",
            message="No active default billing plan is configured.",
        )
    return plan


def provision_default_workspace_subscription(
    db: Session,
    *,
    workspace_id: UUID,
    commit: bool = False,
) -> WorkspaceSubscription:
    """Idempotently ensure a workspace has an active subscription (defaults to Free)."""
    existing = db.execute(
        select(WorkspaceSubscription).where(
            WorkspaceSubscription.workspace_id == workspace_id,
            WorkspaceSubscription.status.in_(_LIVE_SUBSCRIPTION_STATUSES),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    default_plan = _get_or_seed_default_plan(db)
    now = utc_now()
    period_start, period_end = _default_period_bounds(now, "month")

    subscription = WorkspaceSubscription(
        workspace_id=workspace_id,
        plan_id=default_plan.id,
        plan_price_id=None,
        status="active",
        billing_interval="month",
        currency="USD",
        current_period_start=period_start,
        current_period_end=period_end,
        cancel_at_period_end=False,
        metadata_json={"provisioned_by": "default_free_tier"},
        created_at=now,
        updated_at=now,
    )
    try:
        with db.begin_nested():
            db.add(subscription)
            db.flush()
    except IntegrityError:
        subscription = db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == workspace_id,
                WorkspaceSubscription.status.in_(_LIVE_SUBSCRIPTION_STATUSES),
            )
        ).scalar_one()

    if commit:
        db.commit()
        db.refresh(subscription)
    return subscription


def resolve_workspace_subscription(
    db: Session,
    *,
    workspace_id: UUID,
    now: datetime | None = None,
) -> tuple[WorkspaceSubscription, Plan]:
    """Return the workspace's effective live subscription and plan.

    - Retains paid entitlements during cancel_at_period_end until current_period_end.
    - Transitions canceled-at-period-end subscriptions to canceled + Free fallback once expired.
    - Advances Free local monthly billing periods cleanly without touching lifetime storage counters.
    """
    effective_now = _ensure_utc(now) if now is not None else utc_now()
    sub = db.execute(
        select(WorkspaceSubscription).where(
            WorkspaceSubscription.workspace_id == workspace_id,
            WorkspaceSubscription.status.in_(_LIVE_SUBSCRIPTION_STATUSES),
        )
    ).scalar_one_or_none()

    if sub is None:
        sub = provision_default_workspace_subscription(db, workspace_id=workspace_id, commit=True)
    else:
        period_end = _ensure_utc(sub.current_period_end)
        if sub.cancel_at_period_end and effective_now >= period_end:
            # Confirmed period-end expiration: never silently grant paid access past period end.
            sub.status = "canceled"
            sub.canceled_at = sub.canceled_at or effective_now
            sub.updated_at = effective_now
            db.flush()
            sub = provision_default_workspace_subscription(db, workspace_id=workspace_id, commit=True)
        elif sub.stripe_subscription_id is None and effective_now >= period_end:
            # Roll local Free monthly period forward so monthly counters reset naturally.
            new_start, new_end = _default_period_bounds(effective_now, "month")
            sub.current_period_start = new_start
            sub.current_period_end = new_end
            sub.updated_at = effective_now
            db.commit()
            db.refresh(sub)

    plan = db.execute(
        select(Plan)
        .options(selectinload(Plan.entitlements))
        .where(Plan.id == sub.plan_id)
    ).scalar_one()
    return sub, plan


def lock_workspace_subscription_for_update(
    db: Session,
    *,
    workspace_id: UUID,
) -> tuple[WorkspaceSubscription, Plan]:
    """Acquire a workspace-scoped row lock (FOR UPDATE on PostgreSQL) to serialize concurrent quota checks."""
    sub, plan = resolve_workspace_subscription(db, workspace_id=workspace_id)
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        locked = db.execute(
            select(WorkspaceSubscription)
            .where(WorkspaceSubscription.id == sub.id)
            .with_for_update()
        ).scalar_one_or_none()
        if locked is not None:
            sub = locked
    return sub, plan


def _period_bounds_for_feature(
    definition: FeatureDefinition,
    subscription: WorkspaceSubscription,
) -> tuple[datetime, datetime | None]:
    if definition.reset_period == "monthly":
        return subscription.current_period_start, subscription.current_period_end
    if definition.reset_period == "lifetime":
        return LIFETIME_PERIOD_START, None
    return LIFETIME_PERIOD_START, None


def _resolve_single_entitlement(
    definition: FeatureDefinition,
    overrides_by_key: dict[str, PlanEntitlement],
) -> tuple[str, int | None, bool, bool | None, dict[str, Any] | None]:
    override = overrides_by_key.get(definition.key)
    if override is not None:
        return (
            override.value_type,
            override.limit_value,
            override.is_unlimited,
            override.bool_value,
            override.config_json,
        )
    return (
        definition.value_type,
        definition.default_limit,
        definition.default_is_unlimited,
        definition.default_bool,
        definition.default_config,
    )


def resolve_workspace_entitlements(
    db: Session,
    *,
    workspace_id: UUID,
) -> WorkspaceBillingSummary:
    """Resolve all registered entitlements and current usage for a workspace."""
    sub, plan = resolve_workspace_subscription(db, workspace_id=workspace_id)
    overrides_by_key = {ent.feature_key: ent for ent in plan.entitlements}

    counters = db.execute(
        select(WorkspaceUsageCounter).where(
            WorkspaceUsageCounter.workspace_id == workspace_id,
        )
    ).scalars().all()
    counter_map: dict[tuple[str, datetime], int] = {
        (c.metric_key, _ensure_utc(c.period_start)): c.used_value
        for c in counters
    }
    actual_storage_bytes = get_workspace_storage_used_bytes(db, workspace_id=workspace_id)

    resolved: dict[str, ResolvedEntitlementItem] = {}
    for key, definition in FEATURE_REGISTRY.items():
        value_type, limit_value, is_unlimited, bool_value, config_json = _resolve_single_entitlement(
            definition, overrides_by_key
        )
        used_value: int | None = None
        remaining_value: int | None = None
        if value_type == "limit" and definition.reset_period in ("monthly", "lifetime"):
            if key == "storage_bytes":
                used_value = actual_storage_bytes
            else:
                period_start, _ = _period_bounds_for_feature(definition, sub)
                normalized_start = _ensure_utc(period_start)
                used_value = counter_map.get((key, normalized_start), 0)
            if not is_unlimited and limit_value is not None:
                remaining_value = max(0, limit_value - used_value)

        resolved[key] = ResolvedEntitlementItem(
            feature_key=key,
            value_type=value_type,  # type: ignore[arg-type]
            limit_value=limit_value,
            is_unlimited=is_unlimited,
            bool_value=bool_value,
            config_json=config_json,
            unit=definition.unit,
            reset_period=definition.reset_period,
            is_future_capability=definition.is_future_capability,
            used_value=used_value,
            remaining_value=remaining_value,
        )

    return WorkspaceBillingSummary(
        workspace_id=workspace_id,
        subscription_id=sub.id,
        plan_id=plan.id,
        plan_price_id=sub.plan_price_id,
        plan_code=plan.code,
        plan_name=plan.name,
        status=sub.status,  # type: ignore[arg-type]
        billing_interval=sub.billing_interval,  # type: ignore[arg-type]
        currency=sub.currency,  # type: ignore[arg-type]
        current_period_start=sub.current_period_start,
        current_period_end=sub.current_period_end,
        cancel_at_period_end=sub.cancel_at_period_end,
        canceled_at=sub.canceled_at,
        stripe_customer_id=sub.stripe_customer_id,
        stripe_subscription_id=sub.stripe_subscription_id,
        entitlements=resolved,
    )


def require_feature_enabled(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
) -> bool:
    """Ensure a boolean capability is enabled for the workspace."""
    definition = get_feature_definition(feature_key)
    if definition.value_type != "boolean":
        raise ApiError(
            status_code=422,
            code="INVALID_FEATURE_CHECK",
            message=f"Feature '{feature_key}' is not a boolean entitlement.",
        )

    if definition.is_future_capability:
        raise ApiError(
            status_code=403,
            code="FEATURE_NOT_AVAILABLE",
            message=f"Feature '{definition.name}' is reserved and not yet available.",
            details={"feature_key": feature_key},
        )

    sub, plan = resolve_workspace_subscription(db, workspace_id=workspace_id)
    _ = sub
    overrides = {ent.feature_key: ent for ent in plan.entitlements}
    _, _, _, bool_value, _ = _resolve_single_entitlement(definition, overrides)
    if not bool_value:
        raise ApiError(
            status_code=403,
            code="FEATURE_NOT_ENABLED",
            message=f"Feature '{definition.name}' is not included in the current plan ({plan.name}).",
            details={"feature_key": feature_key, "plan_code": plan.code},
        )
    return True


def check_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    amount: int = 1,
) -> QuotaCheckResult:
    """Evaluate whether a workspace has remaining quota for a metered or per-item limit."""
    if amount < 0:
        raise ApiError(
            status_code=422,
            code="INVALID_QUOTA_AMOUNT",
            message="Quota check amount must be non-negative.",
        )

    definition = get_feature_definition(feature_key)
    if definition.value_type != "limit":
        raise ApiError(
            status_code=422,
            code="INVALID_FEATURE_CHECK",
            message=f"Feature '{feature_key}' is not a numeric limit entitlement.",
        )

    sub, plan = resolve_workspace_subscription(db, workspace_id=workspace_id)
    overrides = {ent.feature_key: ent for ent in plan.entitlements}
    _, limit_value, is_unlimited, _, _ = _resolve_single_entitlement(definition, overrides)

    if definition.reset_period == "none":
        allowed = is_unlimited or (limit_value is not None and amount <= limit_value)
        remaining = None if is_unlimited or limit_value is None else max(0, limit_value - amount)
        return QuotaCheckResult(
            feature_key=feature_key,
            allowed=allowed,
            is_unlimited=is_unlimited,
            limit_value=limit_value,
            used_value=0,
            requested_amount=amount,
            remaining_value=remaining,
        )

    if feature_key == "storage_bytes":
        used_value = get_workspace_storage_used_bytes(db, workspace_id=workspace_id)
    else:
        period_start, _ = _period_bounds_for_feature(definition, sub)
        counter = db.execute(
            select(WorkspaceUsageCounter).where(
                WorkspaceUsageCounter.workspace_id == workspace_id,
                WorkspaceUsageCounter.metric_key == feature_key,
                WorkspaceUsageCounter.period_start == period_start,
            )
        ).scalar_one_or_none()
        used_value = counter.used_value if counter is not None else 0

    if is_unlimited:
        return QuotaCheckResult(
            feature_key=feature_key,
            allowed=True,
            is_unlimited=True,
            limit_value=None,
            used_value=used_value,
            requested_amount=amount,
            remaining_value=None,
        )

    assert limit_value is not None
    allowed = (used_value + amount) <= limit_value
    return QuotaCheckResult(
        feature_key=feature_key,
        allowed=allowed,
        is_unlimited=False,
        limit_value=limit_value,
        used_value=used_value,
        requested_amount=amount,
        remaining_value=max(0, limit_value - used_value),
    )


def enforce_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    amount: int = 1,
) -> QuotaCheckResult:
    """Check quota and raise a structured 402 QUOTA_EXCEEDED ApiError if exceeded."""
    result = check_workspace_quota(
        db,
        workspace_id=workspace_id,
        feature_key=feature_key,
        amount=amount,
    )
    if not result.allowed:
        raise ApiError(
            status_code=402,
            code="QUOTA_EXCEEDED",
            message=f"Workspace quota exceeded for '{feature_key}'.",
            details={
                "feature_key": feature_key,
                "limit_value": result.limit_value,
                "used_value": result.used_value,
                "requested_amount": amount,
                "remaining_value": result.remaining_value,
            },
        )
    return result


def _get_or_create_usage_counter(
    db: Session,
    *,
    workspace_id: UUID,
    metric_key: str,
    period_start: datetime,
    period_end: datetime | None,
) -> WorkspaceUsageCounter:
    stmt = select(WorkspaceUsageCounter).where(
        WorkspaceUsageCounter.workspace_id == workspace_id,
        WorkspaceUsageCounter.metric_key == metric_key,
        WorkspaceUsageCounter.period_start == period_start,
    )
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()

    counter = db.execute(stmt).scalar_one_or_none()
    if counter is not None:
        return counter

    counter = WorkspaceUsageCounter(
        workspace_id=workspace_id,
        metric_key=metric_key,
        period_start=period_start,
        period_end=period_end,
        used_value=0,
        updated_at=utc_now(),
    )
    try:
        with db.begin_nested():
            db.add(counter)
            db.flush()
    except IntegrityError:
        counter = db.execute(stmt).scalar_one()
    return counter


def consume_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    amount: int,
    idempotency_key: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> UsageConsumptionResult:
    """Atomically validate quota and record usage with idempotency protection."""
    if amount <= 0:
        raise ApiError(
            status_code=422,
            code="INVALID_QUOTA_AMOUNT",
            message="Quota consumption amount must be greater than zero.",
        )

    definition = get_feature_definition(feature_key)
    if definition.value_type != "limit" or definition.reset_period == "none":
        raise ApiError(
            status_code=422,
            code="INVALID_METERED_FEATURE",
            message=f"Feature '{feature_key}' is not a metered quota.",
        )

    sub, plan = resolve_workspace_subscription(db, workspace_id=workspace_id)
    overrides = {ent.feature_key: ent for ent in plan.entitlements}
    _, limit_value, is_unlimited, _, _ = _resolve_single_entitlement(definition, overrides)
    period_start, period_end = _period_bounds_for_feature(definition, sub)

    existing_event = db.execute(
        select(UsageLedgerEvent).where(
            UsageLedgerEvent.workspace_id == workspace_id,
            UsageLedgerEvent.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing_event is not None:
        counter = _get_or_create_usage_counter(
            db,
            workspace_id=workspace_id,
            metric_key=feature_key,
            period_start=period_start,
            period_end=period_end,
        )
        return UsageConsumptionResult(
            feature_key=feature_key,
            delta=existing_event.delta,
            used_value=counter.used_value,
            limit_value=limit_value,
            is_unlimited=is_unlimited,
            idempotent_replay=True,
            ledger_event_id=existing_event.id,
        )

    counter = _get_or_create_usage_counter(
        db,
        workspace_id=workspace_id,
        metric_key=feature_key,
        period_start=period_start,
        period_end=period_end,
    )

    if not is_unlimited and limit_value is not None and (counter.used_value + amount) > limit_value:
        raise ApiError(
            status_code=402,
            code="QUOTA_EXCEEDED",
            message=f"Workspace quota exceeded for '{feature_key}'.",
            details={
                "feature_key": feature_key,
                "limit_value": limit_value,
                "used_value": counter.used_value,
                "requested_amount": amount,
                "remaining_value": max(0, limit_value - counter.used_value),
            },
        )

    ledger_event = UsageLedgerEvent(
        workspace_id=workspace_id,
        subscription_id=sub.id,
        metric_key=feature_key,
        delta=amount,
        idempotency_key=idempotency_key,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=metadata or {},
        created_at=utc_now(),
    )
    try:
        with db.begin_nested():
            db.add(ledger_event)
            db.flush()
    except IntegrityError:
        existing_event = db.execute(
            select(UsageLedgerEvent).where(
                UsageLedgerEvent.workspace_id == workspace_id,
                UsageLedgerEvent.idempotency_key == idempotency_key,
            )
        ).scalar_one()
        return UsageConsumptionResult(
            feature_key=feature_key,
            delta=existing_event.delta,
            used_value=counter.used_value,
            limit_value=limit_value,
            is_unlimited=is_unlimited,
            idempotent_replay=True,
            ledger_event_id=existing_event.id,
        )

    counter.used_value = counter.used_value + amount
    counter.updated_at = utc_now()
    db.commit()
    db.refresh(counter)
    db.refresh(ledger_event)

    return UsageConsumptionResult(
        feature_key=feature_key,
        delta=amount,
        used_value=counter.used_value,
        limit_value=limit_value,
        is_unlimited=is_unlimited,
        idempotent_replay=False,
        ledger_event_id=ledger_event.id,
    )


def release_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    amount: int,
    idempotency_key: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> UsageConsumptionResult:
    """Idempotently release previously consumed quota (clamped at 0)."""
    if amount <= 0:
        raise ApiError(
            status_code=422,
            code="INVALID_QUOTA_AMOUNT",
            message="Quota release amount must be greater than zero.",
        )

    definition = get_feature_definition(feature_key)
    sub, plan = resolve_workspace_subscription(db, workspace_id=workspace_id)
    overrides = {ent.feature_key: ent for ent in plan.entitlements}
    _, limit_value, is_unlimited, _, _ = _resolve_single_entitlement(definition, overrides)
    period_start, period_end = _period_bounds_for_feature(definition, sub)

    existing_event = db.execute(
        select(UsageLedgerEvent).where(
            UsageLedgerEvent.workspace_id == workspace_id,
            UsageLedgerEvent.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    counter = _get_or_create_usage_counter(
        db,
        workspace_id=workspace_id,
        metric_key=feature_key,
        period_start=period_start,
        period_end=period_end,
    )
    if existing_event is not None:
        return UsageConsumptionResult(
            feature_key=feature_key,
            delta=existing_event.delta,
            used_value=counter.used_value,
            limit_value=limit_value,
            is_unlimited=is_unlimited,
            idempotent_replay=True,
            ledger_event_id=existing_event.id,
        )

    ledger_event = UsageLedgerEvent(
        workspace_id=workspace_id,
        subscription_id=sub.id,
        metric_key=feature_key,
        delta=-amount,
        idempotency_key=idempotency_key,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=metadata or {},
        created_at=utc_now(),
    )
    try:
        with db.begin_nested():
            db.add(ledger_event)
            db.flush()
    except IntegrityError:
        existing_event = db.execute(
            select(UsageLedgerEvent).where(
                UsageLedgerEvent.workspace_id == workspace_id,
                UsageLedgerEvent.idempotency_key == idempotency_key,
            )
        ).scalar_one()
        return UsageConsumptionResult(
            feature_key=feature_key,
            delta=existing_event.delta,
            used_value=counter.used_value,
            limit_value=limit_value,
            is_unlimited=is_unlimited,
            idempotent_replay=True,
            ledger_event_id=existing_event.id,
        )

    counter.used_value = max(0, counter.used_value - amount)
    counter.updated_at = utc_now()
    db.commit()
    db.refresh(counter)
    db.refresh(ledger_event)

    return UsageConsumptionResult(
        feature_key=feature_key,
        delta=-amount,
        used_value=counter.used_value,
        limit_value=limit_value,
        is_unlimited=is_unlimited,
        idempotent_replay=False,
        ledger_event_id=ledger_event.id,
    )


def reserve_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    amount: int,
    idempotency_key: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> UsageConsumptionResult:
    """Atomically reserve quota for an asynchronous worker operation."""
    enriched_meta = dict(metadata or {})
    enriched_meta.setdefault("kind", "reservation")
    return consume_workspace_quota(
        db,
        workspace_id=workspace_id,
        feature_key=feature_key,
        amount=amount,
        idempotency_key=idempotency_key,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata=enriched_meta,
    )


def refund_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    amount: int,
    idempotency_key: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> UsageConsumptionResult:
    """Idempotently refund reserved quota when a worker operation fails."""
    enriched_meta = dict(metadata or {})
    enriched_meta.setdefault("kind", "refund")
    return release_workspace_quota(
        db,
        workspace_id=workspace_id,
        feature_key=feature_key,
        amount=amount,
        idempotency_key=idempotency_key,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata=enriched_meta,
    )


def finalize_workspace_quota(
    db: Session,
    *,
    workspace_id: UUID,
    feature_key: str,
    idempotency_key: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Mark a reserved quota item as successfully finalized exactly once.

    The reservation already incremented the monthly counter. Finalization records a
    zero-delta ledger marker with its own idempotency key so retries never double-charge.
    Returns True only for the first finalization.
    """
    definition = get_feature_definition(feature_key)
    existing = db.execute(
        select(UsageLedgerEvent).where(
            UsageLedgerEvent.workspace_id == workspace_id,
            UsageLedgerEvent.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return False

    sub, _ = resolve_workspace_subscription(db, workspace_id=workspace_id)
    enriched_meta = dict(metadata or {})
    enriched_meta.setdefault("kind", "finalize")
    ledger_event = UsageLedgerEvent(
        workspace_id=workspace_id,
        subscription_id=sub.id,
        metric_key=definition.key,
        delta=0,
        idempotency_key=idempotency_key,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=enriched_meta,
        created_at=utc_now(),
    )
    try:
        with db.begin_nested():
            db.add(ledger_event)
            db.flush()
    except IntegrityError:
        return False
    db.commit()
    return True


def record_media_storage_delta(
    db: Session,
    *,
    workspace_id: UUID,
    subscription_id: UUID,
    delta_bytes: int,
    idempotency_key: str,
    media_id: UUID,
    commit: bool = False,
) -> None:
    """Idempotently sync the lifetime storage counter and ledger after media persistence or deletion."""
    if delta_bytes == 0:
        return
    existing = db.execute(
        select(UsageLedgerEvent.id).where(
            UsageLedgerEvent.workspace_id == workspace_id,
            UsageLedgerEvent.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return

    counter = _get_or_create_usage_counter(
        db,
        workspace_id=workspace_id,
        metric_key="storage_bytes",
        period_start=LIFETIME_PERIOD_START,
        period_end=None,
    )
    ledger_event = UsageLedgerEvent(
        workspace_id=workspace_id,
        subscription_id=subscription_id,
        metric_key="storage_bytes",
        delta=delta_bytes,
        idempotency_key=idempotency_key,
        resource_type="media",
        resource_id=str(media_id),
        metadata_json={"source": "media_lifecycle"},
        created_at=utc_now(),
    )
    try:
        with db.begin_nested():
            db.add(ledger_event)
            db.flush()
    except IntegrityError:
        return

    counter.used_value = max(0, get_workspace_storage_used_bytes(db, workspace_id=workspace_id))
    counter.updated_at = utc_now()
    if commit:
        db.commit()


def _calc_percent_used(used: int, limit: int | None, is_unlimited: bool) -> float:
    if is_unlimited or limit is None or limit <= 0:
        return 0.0
    return round(min(100.0, (used / limit) * 100.0), 1)


def get_workspace_usage_summary(
    db: Session,
    *,
    workspace_id: UUID,
) -> WorkspaceUsageSummaryResponse:
    """Return a creator-facing usage and limits summary for the workspace."""
    billing = resolve_workspace_entitlements(db, workspace_id=workspace_id)
    ents = billing.entitlements

    def _metric(
        key: str,
        label: str,
        *,
        is_operational: bool,
        status_note: str | None = None,
    ) -> UsageMetricSummary:
        ent = ents[key]
        used = ent.used_value or 0
        limit = ent.limit_value
        return UsageMetricSummary(
            feature_key=key,
            label=label,
            unit=ent.unit,
            reset_period=ent.reset_period,
            used_value=used,
            limit_value=limit,
            remaining_value=ent.remaining_value,
            is_unlimited=ent.is_unlimited,
            percent_used=_calc_percent_used(used, limit, ent.is_unlimited),
            is_operational=is_operational,
            status_note=status_note,
        )

    storage = _metric("storage_bytes", "Workspace storage", is_operational=True)
    processing = _metric(
        "processing_minutes_monthly",
        "Processing minutes",
        is_operational=False,
        status_note="Quota enforced by worker metering hook once async processing billing is enabled.",
    )
    exports = _metric(
        "clip_exports_monthly",
        "Clip exports",
        is_operational=False,
        status_note="Quota tracking reserved; automated export metering is not yet active.",
    )
    kuro_credits = _metric(
        "kuro_credits_monthly",
        "Kuro AI credits",
        is_operational=False,
        status_note="Reserved allowance; Kuro AI generation is not yet active.",
    )

    limit_specs = [
        ("max_upload_size_bytes", "Max single upload size", True, None),
        ("export_resolution", "Max export resolution", billing.plan_code != "studio", "4K export is a reserved future entitlement." if billing.plan_code == "studio" else None),
        ("custom_branding_watermark_removal", "Watermark removal", False, "Reserved entitlement for clip renderer."),
        ("priority_processing", "Priority processing", False, "Reserved entitlement for worker queue priority."),
        ("social_accounts", "Connected social accounts", False, "Social integrations are not yet operational."),
        ("team_seats", "Workspace team seats", False, "Multi-seat invitations are not yet operational."),
    ]
    limits: list[EntitlementLimitSummary] = []
    for key, label, operational, note in limit_specs:
        if key not in ents:
            continue
        ent = ents[key]
        limits.append(
            EntitlementLimitSummary(
                feature_key=key,
                label=label,
                value_type=ent.value_type,
                limit_value=ent.limit_value,
                is_unlimited=ent.is_unlimited,
                bool_value=ent.bool_value,
                config_json=ent.config_json,
                unit=ent.unit,
                is_operational=operational,
                status_note=note,
            )
        )

    return WorkspaceUsageSummaryResponse(
        workspace_id=billing.workspace_id,
        subscription_id=billing.subscription_id,
        plan_id=billing.plan_id,
        plan_code=billing.plan_code,
        plan_name=billing.plan_name,
        status=billing.status,
        billing_interval=billing.billing_interval,
        currency=billing.currency,
        period_start=billing.current_period_start,
        period_end=billing.current_period_end,
        reset_at=billing.current_period_end,
        cancel_at_period_end=billing.cancel_at_period_end,
        canceled_at=billing.canceled_at,
        storage=storage,
        processing_minutes=processing,
        exports=exports,
        kuro_credits=kuro_credits,
        limits=limits,
    )


def _record_admin_audit(
    db: Session,
    *,
    actor_user_id: UUID,
    action: str,
    target_type: str,
    target_id: str,
    before_json: dict[str, Any] | None = None,
    after_json: dict[str, Any] | None = None,
    metadata_json: dict[str, Any] | None = None,
) -> None:
    db.add(
        AdminAuditLog(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            before_json=before_json,
            after_json=after_json,
            metadata_json=metadata_json or {},
            created_at=utc_now(),
        )
    )


def _plan_snapshot(plan: Plan) -> dict[str, Any]:
    return {
        "id": str(plan.id),
        "code": plan.code,
        "name": plan.name,
        "description": plan.description,
        "sort_order": plan.sort_order,
        "is_default": plan.is_default,
        "is_active": plan.is_active,
        "publication_status": plan.publication_status,
        "stripe_product_id": plan.stripe_product_id,
        "metadata_json": plan.metadata_json,
    }


def list_published_plans(db: Session) -> list[Plan]:
    """List active, published plans with only their current active prices."""
    plans = db.execute(
        select(Plan)
        .options(selectinload(Plan.prices), selectinload(Plan.entitlements))
        .where(
            Plan.publication_status == "published",
            Plan.is_active.is_(True),
        )
        .order_by(Plan.sort_order.asc(), Plan.created_at.asc())
    ).scalars().all()
    for plan in plans:
        plan.prices = [p for p in plan.prices if p.is_current and p.is_active]
    return list(plans)


def list_admin_plans(db: Session) -> list[Plan]:
    """List all plans (including draft/archived and historical price versions)."""
    return list(
        db.execute(
            select(Plan)
            .options(selectinload(Plan.prices), selectinload(Plan.entitlements))
            .order_by(Plan.sort_order.asc(), Plan.created_at.asc())
        ).scalars().all()
    )


def get_admin_plan(db: Session, *, plan_id: UUID) -> Plan:
    plan = db.execute(
        select(Plan)
        .options(selectinload(Plan.prices), selectinload(Plan.entitlements))
        .where(Plan.id == plan_id)
    ).scalar_one_or_none()
    if plan is None:
        raise ApiError(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message="Billing plan not found.",
        )
    return plan


def create_admin_plan(
    db: Session,
    *,
    actor_user_id: UUID,
    payload: AdminPlanCreateRequest,
) -> Plan:
    existing = db.execute(select(Plan.id).where(Plan.code == payload.code)).scalar_one_or_none()
    if existing is not None:
        raise ApiError(
            status_code=409,
            code="PLAN_CODE_EXISTS",
            message=f"A plan with code '{payload.code}' already exists.",
        )

    now = utc_now()
    if payload.is_default:
        current_default = db.execute(
            select(Plan).where(Plan.is_default.is_(True))
        ).scalar_one_or_none()
        if current_default is not None:
            current_default.is_default = False
            current_default.updated_at = now
            db.flush()

    plan = Plan(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        sort_order=payload.sort_order,
        is_default=payload.is_default,
        is_active=payload.is_active,
        publication_status=payload.publication_status,
        stripe_product_id=payload.stripe_product_id,
        metadata_json=payload.metadata_json,
        created_at=now,
        updated_at=now,
    )
    db.add(plan)
    db.flush()
    _record_admin_audit(
        db,
        actor_user_id=actor_user_id,
        action="plan.created",
        target_type="plan",
        target_id=str(plan.id),
        before_json=None,
        after_json=_plan_snapshot(plan),
    )
    db.commit()
    return get_admin_plan(db, plan_id=plan.id)


def update_admin_plan(
    db: Session,
    *,
    actor_user_id: UUID,
    plan_id: UUID,
    payload: AdminPlanUpdateRequest,
) -> Plan:
    plan = get_admin_plan(db, plan_id=plan_id)
    before = _plan_snapshot(plan)
    now = utc_now()

    if payload.is_default is True and not plan.is_default:
        current_default = db.execute(
            select(Plan).where(Plan.is_default.is_(True), Plan.id != plan.id)
        ).scalar_one_or_none()
        if current_default is not None:
            current_default.is_default = False
            current_default.updated_at = now
            db.flush()
        plan.is_default = True
    elif payload.is_default is False:
        plan.is_default = False

    if payload.name is not None:
        plan.name = payload.name
    if payload.description is not None:
        plan.description = payload.description
    if payload.sort_order is not None:
        plan.sort_order = payload.sort_order
    if payload.is_active is not None:
        plan.is_active = payload.is_active
    if payload.stripe_product_id is not None:
        plan.stripe_product_id = payload.stripe_product_id
    if payload.metadata_json is not None:
        plan.metadata_json = payload.metadata_json
    plan.updated_at = now

    _record_admin_audit(
        db,
        actor_user_id=actor_user_id,
        action="plan.updated",
        target_type="plan",
        target_id=str(plan.id),
        before_json=before,
        after_json=_plan_snapshot(plan),
    )
    db.commit()
    return get_admin_plan(db, plan_id=plan.id)


def update_plan_publication(
    db: Session,
    *,
    actor_user_id: UUID,
    plan_id: UUID,
    payload: AdminPlanPublicationRequest,
) -> Plan:
    plan = get_admin_plan(db, plan_id=plan_id)
    before = {"publication_status": plan.publication_status}
    plan.publication_status = payload.publication_status
    plan.updated_at = utc_now()

    _record_admin_audit(
        db,
        actor_user_id=actor_user_id,
        action="plan.publication_changed",
        target_type="plan",
        target_id=str(plan.id),
        before_json=before,
        after_json={"publication_status": plan.publication_status},
    )
    db.commit()
    return get_admin_plan(db, plan_id=plan.id)


def create_plan_price_version(
    db: Session,
    *,
    actor_user_id: UUID,
    plan_id: UUID,
    payload: AdminPlanPriceCreateRequest,
) -> PlanPrice:
    """Create a new versioned price while preserving all historical price rows."""
    plan = get_admin_plan(db, plan_id=plan_id)
    now = utc_now()

    existing_prices = db.execute(
        select(PlanPrice)
        .where(
            PlanPrice.plan_id == plan.id,
            PlanPrice.currency == payload.currency,
            PlanPrice.billing_interval == payload.billing_interval,
        )
        .order_by(PlanPrice.version.desc())
    ).scalars().all()

    next_version = (existing_prices[0].version + 1) if existing_prices else 1
    retired_ids: list[str] = []
    for price in existing_prices:
        if price.is_current:
            price.is_current = False
            price.retired_at = now
            retired_ids.append(str(price.id))
    db.flush()

    new_price = PlanPrice(
        plan_id=plan.id,
        currency=payload.currency,
        billing_interval=payload.billing_interval,
        unit_amount=payload.unit_amount,
        version=next_version,
        is_current=True,
        is_active=payload.is_active,
        stripe_price_id=payload.stripe_price_id,
        effective_from=now,
        retired_at=None,
        created_at=now,
    )
    db.add(new_price)
    db.flush()

    _record_admin_audit(
        db,
        actor_user_id=actor_user_id,
        action="plan_price.version_created",
        target_type="plan_price",
        target_id=str(new_price.id),
        before_json={"retired_price_ids": retired_ids} if retired_ids else None,
        after_json={
            "plan_id": str(plan.id),
            "currency": new_price.currency,
            "billing_interval": new_price.billing_interval,
            "unit_amount": new_price.unit_amount,
            "version": new_price.version,
            "stripe_price_id": new_price.stripe_price_id,
        },
    )
    db.commit()
    db.refresh(new_price)
    return new_price


def upsert_plan_entitlement(
    db: Session,
    *,
    actor_user_id: UUID,
    plan_id: UUID,
    feature_key: str,
    payload: AdminPlanEntitlementUpsertRequest,
) -> PlanEntitlement:
    plan = get_admin_plan(db, plan_id=plan_id)
    validate_entitlement_values(
        feature_key=feature_key,
        value_type=payload.value_type,
        limit_value=payload.limit_value,
        is_unlimited=payload.is_unlimited,
        bool_value=payload.bool_value,
        config_json=payload.config_json,
    )

    now = utc_now()
    ent = db.execute(
        select(PlanEntitlement).where(
            PlanEntitlement.plan_id == plan.id,
            PlanEntitlement.feature_key == feature_key,
        )
    ).scalar_one_or_none()

    before = None
    if ent is None:
        ent = PlanEntitlement(
            plan_id=plan.id,
            feature_key=feature_key,
            value_type=payload.value_type,
            limit_value=payload.limit_value,
            is_unlimited=payload.is_unlimited,
            bool_value=payload.bool_value,
            config_json=payload.config_json,
            description=payload.description,
            created_at=now,
            updated_at=now,
        )
        db.add(ent)
        db.flush()
    else:
        before = {
            "value_type": ent.value_type,
            "limit_value": ent.limit_value,
            "is_unlimited": ent.is_unlimited,
            "bool_value": ent.bool_value,
            "config_json": ent.config_json,
            "description": ent.description,
        }
        ent.value_type = payload.value_type
        ent.limit_value = payload.limit_value
        ent.is_unlimited = payload.is_unlimited
        ent.bool_value = payload.bool_value
        ent.config_json = payload.config_json
        ent.description = payload.description
        ent.updated_at = now

    _record_admin_audit(
        db,
        actor_user_id=actor_user_id,
        action="plan_entitlement.upserted",
        target_type="plan_entitlement",
        target_id=str(ent.id),
        before_json=before,
        after_json={
            "plan_id": str(plan.id),
            "feature_key": ent.feature_key,
            "value_type": ent.value_type,
            "limit_value": ent.limit_value,
            "is_unlimited": ent.is_unlimited,
            "bool_value": ent.bool_value,
            "config_json": ent.config_json,
            "description": ent.description,
        },
    )
    db.commit()
    db.refresh(ent)
    return ent


def delete_plan_entitlement(
    db: Session,
    *,
    actor_user_id: UUID,
    plan_id: UUID,
    feature_key: str,
) -> None:
    plan = get_admin_plan(db, plan_id=plan_id)
    ent = db.execute(
        select(PlanEntitlement).where(
            PlanEntitlement.plan_id == plan.id,
            PlanEntitlement.feature_key == feature_key,
        )
    ).scalar_one_or_none()
    if ent is None:
        raise ApiError(
            status_code=404,
            code="ENTITLEMENT_NOT_FOUND",
            message=f"Entitlement '{feature_key}' is not configured on this plan.",
        )

    before = {
        "plan_id": str(plan.id),
        "feature_key": ent.feature_key,
        "value_type": ent.value_type,
        "limit_value": ent.limit_value,
        "is_unlimited": ent.is_unlimited,
        "bool_value": ent.bool_value,
    }
    ent_id = str(ent.id)
    db.delete(ent)
    _record_admin_audit(
        db,
        actor_user_id=actor_user_id,
        action="plan_entitlement.deleted",
        target_type="plan_entitlement",
        target_id=ent_id,
        before_json=before,
        after_json=None,
    )
    db.commit()


def list_admin_audit_logs(
    db: Session,
    *,
    page: int,
    page_size: int,
) -> tuple[list[AdminAuditLog], int, int]:
    total_items = db.execute(select(func.count()).select_from(AdminAuditLog)).scalar_one()
    total_pages = max(1, ceil(total_items / page_size)) if total_items > 0 else 1
    rows = db.execute(
        select(AdminAuditLog)
        .order_by(AdminAuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return list(rows), total_items, total_pages


def list_admin_subscriptions(
    db: Session,
    *,
    page: int,
    page_size: int,
    status_filter: str | None = None,
    search: str | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """Return paginated workspace subscriptions joined with workspace, plan, and price metadata."""
    from sqlalchemy import or_
    from app.modules.workspaces.models import Workspace

    base_stmt = (
        select(WorkspaceSubscription, Workspace, Plan, PlanPrice)
        .join(Workspace, Workspace.id == WorkspaceSubscription.workspace_id)
        .join(Plan, Plan.id == WorkspaceSubscription.plan_id)
        .outerjoin(PlanPrice, PlanPrice.id == WorkspaceSubscription.plan_price_id)
    )

    conditions = []
    if status_filter:
        conditions.append(WorkspaceSubscription.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Workspace.name.ilike(pattern),
                Workspace.slug.ilike(pattern),
                Plan.name.ilike(pattern),
                Plan.code.ilike(pattern),
                WorkspaceSubscription.stripe_customer_id.ilike(pattern),
                WorkspaceSubscription.stripe_subscription_id.ilike(pattern),
            )
        )
    if conditions:
        base_stmt = base_stmt.where(*conditions)

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total_items = int(db.execute(count_stmt).scalar_one())
    total_pages = max(1, ceil(total_items / page_size)) if total_items > 0 else 1

    rows = db.execute(
        base_stmt.order_by(WorkspaceSubscription.updated_at.desc(), WorkspaceSubscription.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items: list[dict[str, Any]] = []
    for sub, workspace, plan, plan_price in rows:
        items.append(
            {
                "id": sub.id,
                "workspace_id": sub.workspace_id,
                "workspace_name": workspace.name,
                "workspace_slug": workspace.slug,
                "plan_id": sub.plan_id,
                "plan_code": plan.code,
                "plan_name": plan.name,
                "plan_price_id": sub.plan_price_id,
                "price_version": plan_price.version if plan_price is not None else None,
                "unit_amount": plan_price.unit_amount if plan_price is not None else None,
                "status": sub.status,
                "billing_interval": sub.billing_interval,
                "currency": sub.currency,
                "current_period_start": sub.current_period_start,
                "current_period_end": sub.current_period_end,
                "cancel_at_period_end": sub.cancel_at_period_end,
                "canceled_at": sub.canceled_at,
                "stripe_customer_id": sub.stripe_customer_id,
                "stripe_subscription_id": sub.stripe_subscription_id,
                "created_at": sub.created_at,
                "updated_at": sub.updated_at,
            }
        )
    return items, total_items, total_pages
