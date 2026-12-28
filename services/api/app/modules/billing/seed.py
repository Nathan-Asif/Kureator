from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.billing.models import Plan, PlanEntitlement, PlanPrice

_BILLING_SEED_NAMESPACE = UUID("7b2a6c40-8f1d-4d2e-9a63-5f4c1a8b0001")
_SEED_TIMESTAMP = datetime(2026, 12, 29, 0, 0, 0, tzinfo=timezone.utc)


def _seed_uuid(key: str) -> UUID:
    """Return a deterministic UUID for idempotent seed records."""
    return uuid5(_BILLING_SEED_NAMESPACE, key)


@dataclass(frozen=True)
class SeedPriceSpec:
    currency: str
    billing_interval: str
    unit_amount: int


@dataclass(frozen=True)
class SeedEntitlementSpec:
    feature_key: str
    value_type: str
    limit_value: int | None = None
    is_unlimited: bool = False
    bool_value: bool | None = None
    config_json: dict[str, Any] | None = None
    description: str | None = None


@dataclass(frozen=True)
class SeedPlanSpec:
    code: str
    name: str
    description: str
    sort_order: int
    is_default: bool
    publication_status: str
    prices: tuple[SeedPriceSpec, ...]
    entitlements: tuple[SeedEntitlementSpec, ...]


GIB = 1024**3
MIB = 1024**2

SEED_PLANS: tuple[SeedPlanSpec, ...] = (
    SeedPlanSpec(
        code="free",
        name="Free",
        description="Starter tier for trying Kureator upload, transcription, and vertical clips.",
        sort_order=0,
        is_default=True,
        publication_status="published",
        prices=(
            SeedPriceSpec("USD", "month", 0),
            SeedPriceSpec("USD", "year", 0),
            SeedPriceSpec("PKR", "month", 0),
            SeedPriceSpec("PKR", "year", 0),
        ),
        entitlements=(
            SeedEntitlementSpec("processing_minutes_monthly", "limit", limit_value=60, description="60 processing mins / month"),
            SeedEntitlementSpec("storage_bytes", "limit", limit_value=2 * GIB, description="2 GB storage"),
            SeedEntitlementSpec("max_upload_size_bytes", "limit", limit_value=500 * MIB, description="500 MiB max upload size"),
            SeedEntitlementSpec("clip_exports_monthly", "limit", limit_value=5, description="5 clip exports / month"),
            SeedEntitlementSpec("kuro_credits_monthly", "limit", limit_value=20, description="20 Kuro credits / month"),
            SeedEntitlementSpec("social_accounts", "limit", limit_value=1, description="1 connected social account"),
            SeedEntitlementSpec("team_seats", "limit", limit_value=1, description="1 workspace seat"),
            SeedEntitlementSpec("export_resolution", "string", config_json={"value": "720p"}, description="720p clip export"),
            SeedEntitlementSpec("custom_branding_watermark_removal", "boolean", bool_value=False, description="Watermark removal"),
            SeedEntitlementSpec("priority_processing", "boolean", bool_value=False, description="Priority processing"),
            SeedEntitlementSpec("kuro_ai_assistant", "boolean", bool_value=True, description="Kuro AI assistant"),
            SeedEntitlementSpec("auto_captions", "boolean", bool_value=True, description="Burned-in auto captions"),
            SeedEntitlementSpec("livestream_intelligence", "boolean", bool_value=False, description="Livestream intelligence (future)"),
            SeedEntitlementSpec("api_access", "boolean", bool_value=False, description="Programmatic API access (future)"),
        ),
    ),
    SeedPlanSpec(
        code="creator",
        name="Creator",
        description="For solo creators publishing weekly short-form clips and highlights.",
        sort_order=1,
        is_default=False,
        publication_status="published",
        prices=(
            SeedPriceSpec("USD", "month", 900),
            SeedPriceSpec("USD", "year", 9000),
            SeedPriceSpec("PKR", "month", 249900),
            SeedPriceSpec("PKR", "year", 2499000),
        ),
        entitlements=(
            SeedEntitlementSpec("processing_minutes_monthly", "limit", limit_value=600, description="600 processing mins / month"),
            SeedEntitlementSpec("storage_bytes", "limit", limit_value=25 * GIB, description="25 GB storage"),
            SeedEntitlementSpec("max_upload_size_bytes", "limit", limit_value=2 * GIB, description="2 GiB max upload size"),
            SeedEntitlementSpec("clip_exports_monthly", "limit", limit_value=50, description="50 clip exports / month"),
            SeedEntitlementSpec("kuro_credits_monthly", "limit", limit_value=200, description="200 Kuro credits / month"),
            SeedEntitlementSpec("social_accounts", "limit", limit_value=3, description="3 connected social accounts"),
            SeedEntitlementSpec("team_seats", "limit", limit_value=1, description="1 workspace seat"),
            SeedEntitlementSpec("export_resolution", "string", config_json={"value": "1080p"}, description="1080p clip export"),
            SeedEntitlementSpec("custom_branding_watermark_removal", "boolean", bool_value=True, description="Watermark removal & custom branding"),
            SeedEntitlementSpec("priority_processing", "boolean", bool_value=False, description="Priority processing"),
            SeedEntitlementSpec("kuro_ai_assistant", "boolean", bool_value=True, description="Kuro AI assistant"),
            SeedEntitlementSpec("auto_captions", "boolean", bool_value=True, description="Burned-in auto captions"),
            SeedEntitlementSpec("livestream_intelligence", "boolean", bool_value=False, description="Livestream intelligence (future)"),
            SeedEntitlementSpec("api_access", "boolean", bool_value=False, description="Programmatic API access (future)"),
        ),
    ),
    SeedPlanSpec(
        code="pro",
        name="Pro",
        description="For growing channels and small teams needing higher quotas and priority processing.",
        sort_order=2,
        is_default=False,
        publication_status="published",
        prices=(
            SeedPriceSpec("USD", "month", 2400),
            SeedPriceSpec("USD", "year", 24000),
            SeedPriceSpec("PKR", "month", 649900),
            SeedPriceSpec("PKR", "year", 6499000),
        ),
        entitlements=(
            SeedEntitlementSpec("processing_minutes_monthly", "limit", limit_value=1800, description="1,800 processing mins / month"),
            SeedEntitlementSpec("storage_bytes", "limit", limit_value=100 * GIB, description="100 GB storage"),
            SeedEntitlementSpec("max_upload_size_bytes", "limit", limit_value=5 * GIB, description="5 GiB max upload size"),
            SeedEntitlementSpec("clip_exports_monthly", "limit", limit_value=200, description="200 clip exports / month"),
            SeedEntitlementSpec("kuro_credits_monthly", "limit", limit_value=750, description="750 Kuro credits / month"),
            SeedEntitlementSpec("social_accounts", "limit", limit_value=10, description="10 connected social accounts"),
            SeedEntitlementSpec("team_seats", "limit", limit_value=3, description="3 workspace seats"),
            SeedEntitlementSpec("export_resolution", "string", config_json={"value": "1080p"}, description="1080p clip export"),
            SeedEntitlementSpec("custom_branding_watermark_removal", "boolean", bool_value=True, description="Watermark removal & custom branding"),
            SeedEntitlementSpec("priority_processing", "boolean", bool_value=True, description="Priority processing"),
            SeedEntitlementSpec("kuro_ai_assistant", "boolean", bool_value=True, description="Kuro AI assistant"),
            SeedEntitlementSpec("auto_captions", "boolean", bool_value=True, description="Burned-in auto captions"),
            SeedEntitlementSpec("livestream_intelligence", "boolean", bool_value=False, description="Livestream intelligence (future)"),
            SeedEntitlementSpec("api_access", "boolean", bool_value=False, description="Programmatic API access (future)"),
        ),
    ),
    SeedPlanSpec(
        code="studio",
        name="Studio",
        description="For high-volume studios, agencies, and creator networks.",
        sort_order=3,
        is_default=False,
        publication_status="published",
        prices=(
            SeedPriceSpec("USD", "month", 5900),
            SeedPriceSpec("USD", "year", 59000),
            SeedPriceSpec("PKR", "month", 1599900),
            SeedPriceSpec("PKR", "year", 15999000),
        ),
        entitlements=(
            SeedEntitlementSpec("processing_minutes_monthly", "limit", limit_value=5000, description="5,000 processing mins / month"),
            SeedEntitlementSpec("storage_bytes", "limit", limit_value=500 * GIB, description="500 GB storage"),
            SeedEntitlementSpec("max_upload_size_bytes", "limit", limit_value=10 * GIB, description="10 GiB max upload size"),
            SeedEntitlementSpec("clip_exports_monthly", "limit", limit_value=600, description="600 clip exports / month"),
            SeedEntitlementSpec("kuro_credits_monthly", "limit", limit_value=2500, description="2,500 Kuro credits / month"),
            SeedEntitlementSpec("social_accounts", "limit", limit_value=25, description="25 connected social accounts"),
            SeedEntitlementSpec("team_seats", "limit", limit_value=10, description="10 workspace seats"),
            SeedEntitlementSpec("export_resolution", "string", config_json={"value": "4k"}, description="4K clip export"),
            SeedEntitlementSpec("custom_branding_watermark_removal", "boolean", bool_value=True, description="Watermark removal & custom branding"),
            SeedEntitlementSpec("priority_processing", "boolean", bool_value=True, description="Priority processing"),
            SeedEntitlementSpec("kuro_ai_assistant", "boolean", bool_value=True, description="Kuro AI assistant"),
            SeedEntitlementSpec("auto_captions", "boolean", bool_value=True, description="Burned-in auto captions"),
            SeedEntitlementSpec("livestream_intelligence", "boolean", bool_value=False, description="Livestream intelligence (future)"),
            SeedEntitlementSpec("api_access", "boolean", bool_value=False, description="Programmatic API access (future)"),
        ),
    ),
)


def seed_billing_catalog(db: Session) -> dict[str, Plan]:
    """Idempotently ensure the 4 canonical plans, prices, and entitlements exist."""
    plans_by_code: dict[str, Plan] = {}

    for spec in SEED_PLANS:
        plan = db.execute(select(Plan).where(Plan.code == spec.code)).scalar_one_or_none()
        if plan is None:
            plan = Plan(
                id=_seed_uuid(f"plan:{spec.code}"),
                code=spec.code,
                name=spec.name,
                description=spec.description,
                sort_order=spec.sort_order,
                is_default=spec.is_default,
                is_active=True,
                publication_status=spec.publication_status,
                metadata_json={"seeded": True},
                created_at=_SEED_TIMESTAMP,
                updated_at=_SEED_TIMESTAMP,
            )
            db.add(plan)
            db.flush()
        plans_by_code[spec.code] = plan

        for price_spec in spec.prices:
            existing_price = db.execute(
                select(PlanPrice).where(
                    PlanPrice.plan_id == plan.id,
                    PlanPrice.currency == price_spec.currency,
                    PlanPrice.billing_interval == price_spec.billing_interval,
                    PlanPrice.version == 1,
                )
            ).scalar_one_or_none()
            if existing_price is None:
                db.add(
                    PlanPrice(
                        id=_seed_uuid(
                            f"price:{spec.code}:{price_spec.currency}:{price_spec.billing_interval}:v1"
                        ),
                        plan_id=plan.id,
                        currency=price_spec.currency,
                        billing_interval=price_spec.billing_interval,
                        unit_amount=price_spec.unit_amount,
                        version=1,
                        is_current=True,
                        is_active=True,
                        effective_from=_SEED_TIMESTAMP,
                        created_at=_SEED_TIMESTAMP,
                    )
                )

        for ent_spec in spec.entitlements:
            existing_ent = db.execute(
                select(PlanEntitlement).where(
                    PlanEntitlement.plan_id == plan.id,
                    PlanEntitlement.feature_key == ent_spec.feature_key,
                )
            ).scalar_one_or_none()
            if existing_ent is None:
                db.add(
                    PlanEntitlement(
                        id=_seed_uuid(f"entitlement:{spec.code}:{ent_spec.feature_key}"),
                        plan_id=plan.id,
                        feature_key=ent_spec.feature_key,
                        value_type=ent_spec.value_type,
                        limit_value=ent_spec.limit_value,
                        is_unlimited=ent_spec.is_unlimited,
                        bool_value=ent_spec.bool_value,
                        config_json=ent_spec.config_json,
                        description=ent_spec.description,
                        created_at=_SEED_TIMESTAMP,
                        updated_at=_SEED_TIMESTAMP,
                    )
                )

    db.flush()
    return plans_by_code
