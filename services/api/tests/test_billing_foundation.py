from pathlib import Path
import sys
import tempfile
import unittest
from uuid import UUID

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


@compiles(PG_UUID, "sqlite")
def _compile_pg_uuid_sqlite(_type, _compiler, **_kw) -> str:
    return "CHAR(36)"


@compiles(JSONB, "sqlite")
def _compile_pg_jsonb_sqlite(_type, _compiler, **_kw) -> str:
    return "JSON"


_orig_uuid_bind = PG_UUID.bind_processor
_orig_uuid_result = PG_UUID.result_processor


def _sqlite_bind_processor(self, dialect):
    if dialect.name == "sqlite":
        def process(value):
            if value is None:
                return None
            return str(value)
        return process
    return _orig_uuid_bind(self, dialect)


def _sqlite_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":
        def process(value):
            if value is None:
                return None
            return UUID(value) if not isinstance(value, UUID) else value
        return process
    return _orig_uuid_result(self, dialect, coltype)


PG_UUID.bind_processor = _sqlite_bind_processor  # type: ignore[method-assign]
PG_UUID.result_processor = _sqlite_result_processor  # type: ignore[method-assign]

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.core.errors import ApiError
from app.core.security import auth_rate_limiter, create_access_token, hash_password
from app.main import create_app
from app.modules.auth.models import User
from app.modules.billing.models import (
    AdminAuditLog,
    BillingWebhookEvent,
    Plan,
    PlanPrice,
    UsageLedgerEvent,
    WorkspaceSubscription,
)
from app.modules.billing.registry import get_feature_definition, list_feature_definitions
from app.modules.billing.seed import GIB, MIB, seed_billing_catalog
from app.modules.billing.service import (
    check_workspace_quota,
    consume_workspace_quota,
    enforce_workspace_quota,
    provision_default_workspace_subscription,
    release_workspace_quota,
    require_feature_enabled,
    resolve_workspace_entitlements,
)
from app.modules.clips import models as _clips_models  # noqa: F401
from app.modules.highlights import models as _highlights_models  # noqa: F401
from app.modules.media import models as _media_models  # noqa: F401
from app.modules.workspaces.models import Workspace, WorkspaceMembership


def _make_test_settings(**overrides) -> Settings:
    defaults = dict(
        app_env="development",
        allow_dev_identity=False,
        dev_workspace_id=None,
        dev_user_id=None,
        jwt_secret_key="test-secret-key-at-least-32-bytes-long",
        access_token_expire_minutes=15,
        refresh_token_expire_days=14,
        auth_rate_limit_max_attempts=100,
        auth_rate_limit_window_seconds=60,
    )
    defaults.update(overrides)
    return Settings(**defaults)


class BillingFoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.settings = _make_test_settings()

        with self.SessionLocal() as db:
            seed_billing_catalog(db)
            db.commit()

        self.app = create_app()

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        self.app.dependency_overrides[get_db] = override_get_db
        self.app.dependency_overrides[get_settings] = lambda: self.settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _create_user_and_workspace(
        self,
        *,
        email: str,
        platform_role: str = "creator",
        workspace_name: str = "Test Workspace",
    ) -> tuple[User, Workspace, str]:
        with self.SessionLocal() as db:
            user = User(
                email=email,
                password_hash=hash_password("TestPass123!", allow_fallback=True),
                display_name="Test User",
                platform_role=platform_role,
                is_active=True,
            )
            db.add(user)
            db.flush()

            workspace = Workspace(
                name=workspace_name,
                slug=f"{email.split('@')[0]}-ws",
                owner_user_id=user.id,
            )
            db.add(workspace)
            db.flush()

            db.add(
                WorkspaceMembership(
                    workspace_id=workspace.id,
                    user_id=user.id,
                    workspace_role="owner",
                )
            )
            db.commit()
            db.refresh(user)
            db.refresh(workspace)

            token = create_access_token(
                user_id=user.id,
                workspace_id=workspace.id,
                platform_role=user.platform_role,
                workspace_role="owner",
                settings=self.settings,
            )
            return user, workspace, token

    def test_seeded_plans_prices_and_registry(self) -> None:
        with self.SessionLocal() as db:
            # Re-running seed must be idempotent
            plans = seed_billing_catalog(db)
            db.commit()

            self.assertEqual(set(plans.keys()), {"free", "creator", "pro", "studio"})
            all_plans = db.execute(select(Plan).order_by(Plan.sort_order.asc())).scalars().all()
            self.assertEqual([p.code for p in all_plans], ["free", "creator", "pro", "studio"])
            self.assertTrue(all_plans[0].is_default)
            self.assertFalse(any(p.is_default for p in all_plans[1:]))

            # Verify 4 prices (USD/PKR x month/year) per plan
            all_prices = db.execute(select(PlanPrice)).scalars().all()
            self.assertEqual(len(all_prices), 16)

            expected_prices = {
                "free": {("USD", "month"): 0, ("USD", "year"): 0, ("PKR", "month"): 0, ("PKR", "year"): 0},
                "creator": {("USD", "month"): 900, ("USD", "year"): 9000, ("PKR", "month"): 249900, ("PKR", "year"): 2499000},
                "pro": {("USD", "month"): 2400, ("USD", "year"): 24000, ("PKR", "month"): 649900, ("PKR", "year"): 6499000},
                "studio": {("USD", "month"): 5900, ("USD", "year"): 59000, ("PKR", "month"): 1599900, ("PKR", "year"): 15999000},
            }
            for code, expected in expected_prices.items():
                actual = {
                    (p.currency, p.billing_interval): p.unit_amount
                    for p in all_prices
                    if p.plan_id == plans[code].id
                }
                self.assertEqual(actual, expected)

            # Verify full package entitlement matrix & inactive future-feature flags
            expected_matrix = {
                "free": {
                    "processing_minutes_monthly": 60,
                    "storage_bytes": 2 * GIB,
                    "max_upload_size_bytes": 500 * MIB,
                    "clip_exports_monthly": 5,
                    "kuro_credits_monthly": 20,
                    "social_accounts": 1,
                    "team_seats": 1,
                    "export_resolution": "720p",
                    "watermark_removal": False,
                    "priority_processing": False,
                },
                "creator": {
                    "processing_minutes_monthly": 600,
                    "storage_bytes": 25 * GIB,
                    "max_upload_size_bytes": 2 * GIB,
                    "clip_exports_monthly": 50,
                    "kuro_credits_monthly": 200,
                    "social_accounts": 3,
                    "team_seats": 1,
                    "export_resolution": "1080p",
                    "watermark_removal": True,
                    "priority_processing": False,
                },
                "pro": {
                    "processing_minutes_monthly": 1800,
                    "storage_bytes": 100 * GIB,
                    "max_upload_size_bytes": 5 * GIB,
                    "clip_exports_monthly": 200,
                    "kuro_credits_monthly": 750,
                    "social_accounts": 10,
                    "team_seats": 3,
                    "export_resolution": "1080p",
                    "watermark_removal": True,
                    "priority_processing": True,
                },
                "studio": {
                    "processing_minutes_monthly": 5000,
                    "storage_bytes": 500 * GIB,
                    "max_upload_size_bytes": 10 * GIB,
                    "clip_exports_monthly": 600,
                    "kuro_credits_monthly": 2500,
                    "social_accounts": 25,
                    "team_seats": 10,
                    "export_resolution": "4k",
                    "watermark_removal": True,
                    "priority_processing": True,
                },
            }
            for code, exp in expected_matrix.items():
                ents = {e.feature_key: e for e in plans[code].entitlements}
                self.assertEqual(ents["processing_minutes_monthly"].limit_value, exp["processing_minutes_monthly"])
                self.assertEqual(ents["storage_bytes"].limit_value, exp["storage_bytes"])
                self.assertEqual(ents["max_upload_size_bytes"].limit_value, exp["max_upload_size_bytes"])
                self.assertEqual(ents["clip_exports_monthly"].limit_value, exp["clip_exports_monthly"])
                self.assertEqual(ents["kuro_credits_monthly"].limit_value, exp["kuro_credits_monthly"])
                self.assertEqual(ents["social_accounts"].limit_value, exp["social_accounts"])
                self.assertEqual(ents["team_seats"].limit_value, exp["team_seats"])
                self.assertEqual(ents["export_resolution"].config_json, {"value": exp["export_resolution"]})
                self.assertEqual(ents["custom_branding_watermark_removal"].bool_value, exp["watermark_removal"])
                self.assertEqual(ents["priority_processing"].bool_value, exp["priority_processing"])
                # Future-feature flags must remain disabled
                self.assertFalse(ents["livestream_intelligence"].bool_value)
                self.assertFalse(ents["api_access"].bool_value)

        # Verify centralized feature registry includes limits, booleans, and future capabilities
        features = list_feature_definitions(include_future=True)
        keys = {f.key for f in features}
        self.assertIn("clip_exports_monthly", keys)
        self.assertIn("processing_minutes_monthly", keys)
        self.assertIn("kuro_credits_monthly", keys)
        self.assertIn("social_accounts", keys)
        self.assertIn("export_resolution", keys)
        self.assertIn("priority_processing", keys)
        self.assertIn("custom_branding_watermark_removal", keys)
        self.assertIn("livestream_intelligence", keys)
        self.assertTrue(get_feature_definition("livestream_intelligence").is_future_capability)

    def test_admin_authorization_and_price_versioning(self) -> None:
        _, ws_creator, creator_token = self._create_user_and_workspace(
            email="creator@example.com", platform_role="creator"
        )
        _, _, admin_token = self._create_user_and_workspace(
            email="admin@example.com", platform_role="platform_admin"
        )

        # Workspace owner (creator) is blocked from platform-admin billing endpoints
        res = self.client.get(
            "/api/v1/admin/billing/plans",
            headers={"Authorization": f"Bearer {creator_token}"},
        )
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "ADMIN_REQUIRED")

        # Platform admin cannot bypass workspace membership via X-Workspace-Id
        spoof_res = self.client.get(
            "/api/v1/billing/subscription",
            headers={
                "Authorization": f"Bearer {admin_token}",
                "X-Workspace-Id": str(ws_creator.id),
            },
        )
        self.assertEqual(spoof_res.status_code, 403)
        self.assertEqual(spoof_res.json()["error"]["code"], "WORKSPACE_ACCESS_DENIED")

        # Unauthenticated is blocked
        res = self.client.get("/api/v1/admin/billing/plans")
        self.assertEqual(res.status_code, 401)

        # Admin creates a draft plan, publishes it, sets entitlements, and versions prices
        create_res = self.client.post(
            "/api/v1/admin/billing/plans",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "code": "enterprise",
                "name": "Enterprise",
                "description": "Custom studio tier",
                "sort_order": 10,
                "publication_status": "draft",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        plan_id = create_res.json()["id"]

        # Draft plan must not appear in public /billing/plans
        pub_list = self.client.get("/api/v1/billing/plans")
        self.assertEqual(pub_list.status_code, 200)
        self.assertNotIn("enterprise", [p["code"] for p in pub_list.json()])

        # Publish the plan
        pub_res = self.client.patch(
            f"/api/v1/admin/billing/plans/{plan_id}/publication",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"publication_status": "published"},
        )
        self.assertEqual(pub_res.status_code, 200)
        self.assertEqual(pub_res.json()["publication_status"], "published")

        # Add v1 and v2 USD monthly prices -> v1 must remain preserved with is_current=False
        p1 = self.client.post(
            f"/api/v1/admin/billing/plans/{plan_id}/prices",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"currency": "USD", "billing_interval": "month", "unit_amount": 19900},
        )
        self.assertEqual(p1.status_code, 201)
        self.assertEqual(p1.json()["version"], 1)
        self.assertTrue(p1.json()["is_current"])

        p2 = self.client.post(
            f"/api/v1/admin/billing/plans/{plan_id}/prices",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"currency": "USD", "billing_interval": "month", "unit_amount": 24900},
        )
        self.assertEqual(p2.status_code, 201)
        self.assertEqual(p2.json()["version"], 2)
        self.assertTrue(p2.json()["is_current"])

        detail = self.client.get(
            f"/api/v1/admin/billing/plans/{plan_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(detail.status_code, 200)
        prices = detail.json()["prices"]
        self.assertEqual(len(prices), 2)
        self.assertFalse(prices[0]["is_current"])
        self.assertIsNotNone(prices[0]["retired_at"])
        self.assertEqual(prices[0]["unit_amount"], 19900)
        self.assertTrue(prices[1]["is_current"])
        self.assertEqual(prices[1]["unit_amount"], 24900)

        # Upsert entitlement and reject invalid entitlement type
        bad_ent = self.client.put(
            f"/api/v1/admin/billing/plans/{plan_id}/entitlements/clip_exports_monthly",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"value_type": "boolean", "bool_value": True},
        )
        self.assertEqual(bad_ent.status_code, 422)
        self.assertEqual(bad_ent.json()["error"]["code"], "ENTITLEMENT_TYPE_MISMATCH")

        good_ent = self.client.put(
            f"/api/v1/admin/billing/plans/{plan_id}/entitlements/clip_exports_monthly",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"value_type": "limit", "is_unlimited": True},
        )
        self.assertEqual(good_ent.status_code, 200)
        self.assertTrue(good_ent.json()["is_unlimited"])

        # Audit logs recorded all admin mutations
        audit_res = self.client.get(
            "/api/v1/admin/billing/audit-logs",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(audit_res.status_code, 200)
        self.assertGreaterEqual(audit_res.json()["pagination"]["total_items"], 5)

    def test_quota_enforcement_idempotency_and_workspace_isolation(self) -> None:
        _, ws_a, token_a = self._create_user_and_workspace(
            email="ws_a@example.com", workspace_name="Workspace A"
        )
        _, ws_b, token_b = self._create_user_and_workspace(
            email="ws_b@example.com", workspace_name="Workspace B"
        )

        # Workspace A defaults to Free plan (5 monthly clip exports, no watermark removal)
        sub_a = self.client.get(
            "/api/v1/billing/subscription",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        self.assertEqual(sub_a.status_code, 200)
        self.assertEqual(sub_a.json()["plan_code"], "free")
        self.assertEqual(sub_a.json()["entitlements"]["clip_exports_monthly"]["limit_value"], 5)
        self.assertEqual(sub_a.json()["entitlements"]["clip_exports_monthly"]["used_value"], 0)

        with self.SessionLocal() as db:
            # Provisioning again is idempotent and returns the same subscription
            s1 = provision_default_workspace_subscription(db, workspace_id=ws_a.id, commit=True)
            s2 = provision_default_workspace_subscription(db, workspace_id=ws_a.id, commit=True)
            self.assertEqual(s1.id, s2.id)

            # Direct duplicate live subscription violates uq_workspace_subscriptions_one_live
            dup_sub = WorkspaceSubscription(
                workspace_id=ws_a.id,
                plan_id=s1.plan_id,
                status="active",
                billing_interval="month",
                currency="USD",
                current_period_start=s1.current_period_start,
                current_period_end=s1.current_period_end,
            )
            db.add(dup_sub)
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            # Boolean capability check on Free plan fails for watermark removal
            with self.assertRaises(ApiError) as ctx:
                require_feature_enabled(
                    db,
                    workspace_id=ws_a.id,
                    feature_key="custom_branding_watermark_removal",
                )
            self.assertEqual(ctx.exception.code, "FEATURE_NOT_ENABLED")

            # Consume 3 exports with idempotency key -> replay must not double-count
            r1 = consume_workspace_quota(
                db,
                workspace_id=ws_a.id,
                feature_key="clip_exports_monthly",
                amount=3,
                idempotency_key="export-batch-1",
                resource_type="clip",
            )
            self.assertFalse(r1.idempotent_replay)
            self.assertEqual(r1.used_value, 3)

            r1_replay = consume_workspace_quota(
                db,
                workspace_id=ws_a.id,
                feature_key="clip_exports_monthly",
                amount=3,
                idempotency_key="export-batch-1",
                resource_type="clip",
            )
            self.assertTrue(r1_replay.idempotent_replay)
            self.assertEqual(r1_replay.used_value, 3)

            # Consuming 3 more exceeds Free limit (3 + 3 > 5)
            with self.assertRaises(ApiError) as q_ctx:
                consume_workspace_quota(
                    db,
                    workspace_id=ws_a.id,
                    feature_key="clip_exports_monthly",
                    amount=3,
                    idempotency_key="export-batch-2",
                )
            self.assertEqual(q_ctx.exception.status_code, 402)
            self.assertEqual(q_ctx.exception.code, "QUOTA_EXCEEDED")

            # Workspace B remains completely isolated (0 used, 5 remaining)
            check_b = check_workspace_quota(
                db, workspace_id=ws_b.id, feature_key="clip_exports_monthly", amount=5
            )
            self.assertTrue(check_b.allowed)
            self.assertEqual(check_b.used_value, 0)

            # Release quota for Workspace A and verify idempotent replay + clamping
            rel = release_workspace_quota(
                db,
                workspace_id=ws_a.id,
                feature_key="clip_exports_monthly",
                amount=2,
                idempotency_key="release-1",
            )
            self.assertFalse(rel.idempotent_replay)
            self.assertEqual(rel.used_value, 1)

            rel_replay = release_workspace_quota(
                db,
                workspace_id=ws_a.id,
                feature_key="clip_exports_monthly",
                amount=2,
                idempotency_key="release-1",
            )
            self.assertTrue(rel_replay.idempotent_replay)
            self.assertEqual(rel_replay.used_value, 1)

            # Enforce now allows 4 more
            ok = enforce_workspace_quota(
                db, workspace_id=ws_a.id, feature_key="clip_exports_monthly", amount=4
            )
            self.assertTrue(ok.allowed)

            # Verify ledger rows count
            ledger_rows = db.execute(
                select(UsageLedgerEvent).where(UsageLedgerEvent.workspace_id == ws_a.id)
            ).scalars().all()
            self.assertEqual(len(ledger_rows), 2)

        # Workspace B HTTP summary still shows 0 used
        sub_b = self.client.get(
            "/api/v1/billing/subscription",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        self.assertEqual(sub_b.status_code, 200)
        self.assertEqual(sub_b.json()["entitlements"]["clip_exports_monthly"]["used_value"], 0)

    def test_alembic_migration_upgrade_and_downgrade_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "alembic_test.db"
            alembic_cfg = Config(str(API_ROOT / "alembic.ini"))
            alembic_cfg.set_main_option("script_location", str(API_ROOT / "alembic"))

            import os

            old_db_url = os.environ.get("DATABASE_URL")
            os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
            get_settings.cache_clear()
            try:
                command.upgrade(alembic_cfg, "head")

                check_engine = create_engine(f"sqlite:///{db_path.as_posix()}")
                try:
                    tables = set(inspect(check_engine).get_table_names())
                    expected_tables = {
                        "plans",
                        "plan_prices",
                        "plan_entitlements",
                        "workspace_subscriptions",
                        "workspace_usage_counters",
                        "usage_ledger_events",
                        "billing_webhook_events",
                        "admin_audit_logs",
                    }
                    self.assertTrue(expected_tables.issubset(tables))

                    with Session(check_engine) as s:
                        plan_codes = {
                            row[0] for row in s.execute(select(Plan.code)).all()
                        }
                        self.assertEqual(plan_codes, {"free", "creator", "pro", "studio"})
                finally:
                    check_engine.dispose()

                command.downgrade(alembic_cfg, "0004_auth_workspaces_rbac")

                check_engine_after = create_engine(f"sqlite:///{db_path.as_posix()}")
                try:
                    tables_after = set(inspect(check_engine_after).get_table_names())
                    self.assertNotIn("plans", tables_after)
                    self.assertNotIn("workspace_subscriptions", tables_after)
                finally:
                    check_engine_after.dispose()
            finally:
                if old_db_url is None:
                    os.environ.pop("DATABASE_URL", None)
                else:
                    os.environ["DATABASE_URL"] = old_db_url
                get_settings.cache_clear()
