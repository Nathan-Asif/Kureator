import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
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
from app.core.security import auth_rate_limiter, create_access_token, hash_password
from app.main import create_app
from app.modules.auth.models import User
from app.modules.billing.models import AdminAuditLog, Plan, PlanPrice
from app.modules.billing.seed import seed_billing_catalog
from app.modules.billing.stripe_service import (
    STRIPE_CURRENCY_RULES,
    get_stripe_status,
    mask_stripe_secret_key,
    sync_plans_to_stripe,
    verify_stripe_connection,
)
from app.modules.workspaces.models import Workspace, WorkspaceMembership

SANDBOX_KEY = "sk_test_" + ("x" * 24)
LIVE_KEY = "sk_live_" + ("x" * 24)
WEBHOOK_SECRET = "whsec_" + ("x" * 24)

class FakeStripeAccounts:
    def __init__(self, *, response=None, error=None) -> None:
        self.response = response or {"id": "acct_test_123", "country": "US", "default_currency": "usd", "livemode": False}
        self.error = error
        self.calls = 0

    def retrieve(self, account: str):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return SimpleNamespace(**self.response)


class FakeStripeProducts:
    def __init__(self, *, fail_codes: set[str] | None = None) -> None:
        self.fail_codes = fail_codes or set()
        self.calls: list[dict] = []
        self._counter = 0

    def create(self, *, params: dict, options: dict | None = None):
        code = params["metadata"]["kureator_plan_code"]
        self.calls.append({"params": params, "options": options})
        if code in self.fail_codes:
            raise RuntimeError(f"Simulated product failure for {code} with {SANDBOX_KEY}")
        self._counter += 1
        return SimpleNamespace(id=f"prod_test_{code}_{self._counter}")


class FakeStripePrices:
    def __init__(self, *, fail_keys: set[tuple[str, str, str]] | None = None) -> None:
        self.fail_keys = fail_keys or set()
        self.calls: list[dict] = []
        self._counter = 0

    def create(self, *, params: dict, options: dict | None = None):
        meta = params["metadata"]
        key = (meta["kureator_plan_code"], params["currency"], params["recurring"]["interval"])
        self.calls.append({"params": params, "options": options})
        if key in self.fail_keys:
            raise RuntimeError(f"Simulated price failure for {key} ({SANDBOX_KEY})")
        self._counter += 1
        return SimpleNamespace(
            id=f"price_test_{meta['kureator_plan_code']}_{params['currency']}_{params['recurring']['interval']}_{self._counter}"
        )


class FakeStripeClient:
    def __init__(self, *, accounts=None, products=None, prices=None) -> None:
        self.accounts = accounts or FakeStripeAccounts()
        self.products = products or FakeStripeProducts()
        self.prices = prices or FakeStripePrices()
        self.raw_request_calls: list[tuple[str, str, dict]] = []

    def raw_request(self, method_: str, url_: str, **params):
        self.raw_request_calls.append((method_, url_, params))
        if method_.lower() == "get" and url_ == "/v1/account":
            if self.accounts.error is not None:
                raise self.accounts.error
            return SimpleNamespace(data=dict(self.accounts.response))
        raise AssertionError(f"Unexpected raw_request: {method_} {url_}")


class StripeSandboxTests(unittest.TestCase):
    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)

        with self.SessionLocal() as db:
            seed_billing_catalog(db)
            self.admin = User(
                email="stripe-admin@example.com",
                password_hash=hash_password("StrongPass123!"),
                display_name="Stripe Admin",
                platform_role="platform_admin",
                is_active=True,
            )
            self.creator = User(
                email="stripe-creator@example.com",
                password_hash=hash_password("StrongPass123!"),
                display_name="Stripe Creator",
                platform_role="creator",
                is_active=True,
            )
            db.add_all([self.admin, self.creator])
            db.flush()

            self.admin_ws = Workspace(name="Admin WS", slug="admin-ws", owner_user_id=self.admin.id)
            self.creator_ws = Workspace(name="Creator WS", slug="creator-ws", owner_user_id=self.creator.id)
            db.add_all([self.admin_ws, self.creator_ws])
            db.flush()

            db.add_all([
                WorkspaceMembership(workspace_id=self.admin_ws.id, user_id=self.admin.id, workspace_role="owner"),
                WorkspaceMembership(workspace_id=self.creator_ws.id, user_id=self.creator.id, workspace_role="owner"),
            ])
            db.commit()

        self.settings = Settings(
            app_env="test",
            allow_dev_identity=False,
            jwt_secret_key="test-secret-key-with-at-least-32-bytes",
            stripe_secret_key=SANDBOX_KEY,
            stripe_webhook_secret=WEBHOOK_SECRET,
        )
        self.admin_headers = {
            "Authorization": f"Bearer {create_access_token(user_id=self.admin.id, workspace_id=self.admin_ws.id, platform_role='platform_admin', workspace_role='owner', settings=self.settings)}"
        }
        self.creator_headers = {
            "Authorization": f"Bearer {create_access_token(user_id=self.creator.id, workspace_id=self.creator_ws.id, platform_role='creator', workspace_role='owner', settings=self.settings)}"
        }

        self.app = create_app()

        def _override_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        self.app.dependency_overrides[get_db] = _override_db
        self.app.dependency_overrides[get_settings] = lambda: self.settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_key_validation_masking_and_secret_safety(self) -> None:
        missing = get_stripe_status(Settings(app_env="test", stripe_secret_key=None, stripe_webhook_secret=None))
        self.assertEqual(missing.mode, "not_configured")
        self.assertFalse(missing.configured)
        self.assertEqual(missing.api_key_status, "not_configured")
        self.assertIsNone(missing.api_key_masked)
        self.assertFalse(missing.webhook_secret_configured)
        self.assertEqual(missing.error_code, "STRIPE_NOT_CONFIGURED")

        invalid = get_stripe_status(Settings(app_env="test", stripe_secret_key="bad_key_1234567890"))
        self.assertEqual(invalid.mode, "invalid")
        self.assertFalse(invalid.configured)
        self.assertEqual(invalid.api_key_status, "invalid_format")
        self.assertEqual(invalid.error_code, "STRIPE_KEY_INVALID")
        self.assertNotIn("bad_key_1234567890", invalid.model_dump_json())

        live = get_stripe_status(Settings(app_env="test", stripe_secret_key=LIVE_KEY))
        self.assertEqual(live.mode, "invalid")
        self.assertFalse(live.configured)
        self.assertEqual(live.api_key_status, "live_key_rejected")
        self.assertEqual(live.error_code, "STRIPE_LIVE_KEY_REJECTED")
        self.assertNotIn(LIVE_KEY, live.model_dump_json())

        valid = get_stripe_status(self.settings)
        self.assertEqual(valid.mode, "sandbox")
        self.assertTrue(valid.configured)
        self.assertEqual(valid.api_key_masked, "sk_test_...xxxx")
        self.assertTrue(valid.webhook_secret_configured)
        self.assertTrue(valid.webhook_secret_valid_prefix)
        self.assertNotIn(SANDBOX_KEY, valid.model_dump_json())
        self.assertNotIn(WEBHOOK_SECRET, valid.model_dump_json())
        self.assertEqual(mask_stripe_secret_key("sk_test_short"), "sk_test_...****")

    def test_creator_denied_on_all_stripe_admin_endpoints(self) -> None:
        self.assertEqual(self.client.get("/api/v1/admin/billing/stripe/status", headers=self.creator_headers).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/admin/billing/stripe/verify", headers=self.creator_headers).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/admin/billing/stripe/sync", headers=self.creator_headers).status_code, 403)

    def test_status_endpoint_and_verify_with_mocked_stripe(self) -> None:
        res = self.client.get("/api/v1/admin/billing/stripe/status", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["api_key_masked"], "sk_test_...xxxx")
        self.assertNotIn(SANDBOX_KEY, res.text)
        self.assertNotIn(WEBHOOK_SECRET, res.text)

        fake_client = FakeStripeClient()
        with patch("app.modules.billing.stripe_service.get_stripe_client", return_value=fake_client):
            verify_res = self.client.post("/api/v1/admin/billing/stripe/verify", headers=self.admin_headers)
        self.assertEqual(verify_res.status_code, 200)
        self.assertTrue(verify_res.json()["connected"])
        self.assertEqual(verify_res.json()["account_id"], "acct_test_123")
        self.assertFalse(verify_res.json()["livemode"])

        # Live-mode response from Stripe must be rejected
        live_fake = FakeStripeClient(accounts=FakeStripeAccounts(response={"id": "acct_live", "livemode": True}))
        with patch("app.modules.billing.stripe_service.get_stripe_client", return_value=live_fake):
            bad_res = self.client.post("/api/v1/admin/billing/stripe/verify", headers=self.admin_headers)
        self.assertEqual(bad_res.status_code, 400)
        self.assertEqual(bad_res.json()["error"]["code"], "STRIPE_LIVE_KEY_REJECTED")

    def test_verify_uses_supported_sdk_signature_with_real_stripe_client(self) -> None:
        """Regression test: AccountService.retrieve() requires an `account` ID in stripe>=11.

        Exercise the real StripeClient.raw_request("get", "/v1/account") code path with
        network I/O mocked so any incompatible SDK invocation fails immediately.
        """
        import stripe

        real_client = stripe.StripeClient(SANDBOX_KEY)
        account_payload = {
            "id": "acct_test_real_sdk",
            "object": "account",
            "country": "US",
            "default_currency": "usd",
            # Note: real Stripe GET /v1/account responses do not include `livemode`.
        }
        with patch.object(
            real_client._requestor,
            "request_raw",
            return_value=(json.dumps(account_payload), 200, {}),
        ) as mock_request_raw:
            result = verify_stripe_connection(self.settings, client=real_client)

        mock_request_raw.assert_called_once()
        call_args = mock_request_raw.call_args.args
        self.assertEqual(call_args[0], "get")
        self.assertEqual(call_args[1], "/v1/account")
        self.assertTrue(result.connected)
        self.assertEqual(result.mode, "sandbox")
        self.assertEqual(result.account_id, "acct_test_real_sdk")
        self.assertEqual(result.country, "US")
        self.assertEqual(result.default_currency, "usd")
        self.assertFalse(result.livemode)

        # If a response explicitly reports livemode=True, verification must reject it.
        live_payload = {**account_payload, "livemode": True}
        with patch.object(
            real_client._requestor,
            "request_raw",
            return_value=(json.dumps(live_payload), 200, {}),
        ):
            with self.assertRaises(Exception) as ctx:
                verify_stripe_connection(self.settings, client=real_client)
        self.assertEqual(getattr(ctx.exception, "code", None), "STRIPE_LIVE_KEY_REJECTED")
        self.assertEqual(getattr(ctx.exception, "status_code", None), 400)

    def test_live_key_rejected_on_verify_and_sync_endpoints(self) -> None:
        self.settings.stripe_secret_key = LIVE_KEY
        verify_res = self.client.post("/api/v1/admin/billing/stripe/verify", headers=self.admin_headers)
        sync_res = self.client.post("/api/v1/admin/billing/stripe/sync", headers=self.admin_headers)
        self.assertEqual(verify_res.status_code, 400)
        self.assertEqual(verify_res.json()["error"]["code"], "STRIPE_LIVE_KEY_REJECTED")
        self.assertEqual(sync_res.status_code, 400)
        self.assertEqual(sync_res.json()["error"]["code"], "STRIPE_LIVE_KEY_REJECTED")
        self.assertNotIn(LIVE_KEY, verify_res.text)
        self.assertNotIn(LIVE_KEY, sync_res.text)

    def test_sync_maps_paid_plans_usd_pkr_skips_free_and_is_idempotent(self) -> None:
        self.assertEqual(STRIPE_CURRENCY_RULES["USD"]["minor_unit_multiplier"], 100)
        self.assertEqual(STRIPE_CURRENCY_RULES["PKR"]["minor_unit_multiplier"], 100)
        self.assertEqual(STRIPE_CURRENCY_RULES["PKR"]["decimal_places"], 2)

        fake = FakeStripeClient()
        with patch("app.modules.billing.stripe_service.get_stripe_client", return_value=fake):
            first_res = self.client.post("/api/v1/admin/billing/stripe/sync", headers=self.admin_headers)

        self.assertEqual(first_res.status_code, 200)
        first = first_res.json()
        self.assertEqual(first["status"], "synced")
        self.assertEqual(first["summary"]["products_created"], 3)  # Creator, Pro, Studio
        self.assertEqual(first["summary"]["prices_created"], 12)  # 3 plans * 2 currencies * 2 intervals
        self.assertEqual(first["summary"]["skipped"], 1)  # Free plan
        self.assertEqual(first["summary"]["failed"], 0)

        # Free plan must never hit Stripe
        created_plan_codes = [c["params"]["metadata"]["kureator_plan_code"] for c in fake.products.calls]
        self.assertEqual(set(created_plan_codes), {"creator", "pro", "studio"})
        self.assertNotIn("free", created_plan_codes)

        # Verify USD and PKR minor units & idempotency keys
        price_map = {
            (c["params"]["metadata"]["kureator_plan_code"], c["params"]["currency"], c["params"]["recurring"]["interval"]): c
            for c in fake.prices.calls
        }
        self.assertEqual(price_map[("creator", "usd", "month")]["params"]["unit_amount"], 900)
        self.assertEqual(price_map[("creator", "usd", "year")]["params"]["unit_amount"], 9000)
        self.assertEqual(price_map[("creator", "pkr", "month")]["params"]["unit_amount"], 249900)
        self.assertEqual(price_map[("creator", "pkr", "year")]["params"]["unit_amount"], 2499000)
        self.assertEqual(price_map[("pro", "pkr", "month")]["params"]["unit_amount"], 649900)
        self.assertEqual(price_map[("studio", "pkr", "year")]["params"]["unit_amount"], 15999000)
        for call in fake.products.calls + fake.prices.calls:
            self.assertTrue(call["options"]["idempotency_key"].startswith("kureator:"))

        # Repeat sync must NOT create duplicates
        with patch("app.modules.billing.stripe_service.get_stripe_client", return_value=fake):
            second_res = self.client.post("/api/v1/admin/billing/stripe/sync", headers=self.admin_headers)
        self.assertEqual(second_res.status_code, 200)
        second = second_res.json()
        self.assertEqual(second["summary"]["products_created"], 0)
        self.assertEqual(second["summary"]["products_existing"], 3)
        self.assertEqual(second["summary"]["prices_created"], 0)
        self.assertEqual(second["summary"]["prices_existing"], 12)
        self.assertEqual(len(fake.products.calls), 3)
        self.assertEqual(len(fake.prices.calls), 12)

        # Verify local DB state: Free untouched, paid plans persisted, audit log recorded without secrets
        with self.SessionLocal() as db:
            free_plan = db.execute(select(Plan).where(Plan.code == "free")).scalar_one()
            self.assertIsNone(free_plan.stripe_product_id)
            free_prices = db.execute(select(PlanPrice).where(PlanPrice.plan_id == free_plan.id)).scalars().all()
            self.assertTrue(all(p.stripe_price_id is None for p in free_prices))

            creator_plan = db.execute(select(Plan).where(Plan.code == "creator")).scalar_one()
            self.assertIsNotNone(creator_plan.stripe_product_id)
            creator_pkr_month = db.execute(
                select(PlanPrice).where(
                    PlanPrice.plan_id == creator_plan.id,
                    PlanPrice.currency == "PKR",
                    PlanPrice.billing_interval == "month",
                )
            ).scalar_one()
            self.assertEqual(creator_pkr_month.unit_amount, 249900)  # Local amount unchanged
            self.assertIsNotNone(creator_pkr_month.stripe_price_id)

            audits = db.execute(
                select(AdminAuditLog).where(AdminAuditLog.action == "stripe.catalog_synced")
            ).scalars().all()
            self.assertEqual(len(audits), 2)
            for audit in audits:
                self.assertNotIn(SANDBOX_KEY, str(audit.after_json))

    def test_partial_failure_recovery_and_error_redaction(self) -> None:
        failing_client = FakeStripeClient(
            prices=FakeStripePrices(fail_keys={("pro", "pkr", "year")})
        )
        with self.SessionLocal() as db:
            first = sync_plans_to_stripe(
                db,
                self.settings,
                actor_user_id=self.admin.id,
                client=failing_client,
            )
        self.assertEqual(first.status, "partial_failure")
        self.assertEqual(first.summary.products_created, 3)
        self.assertEqual(first.summary.prices_created, 11)
        self.assertEqual(first.summary.failed, 1)

        # Error message must have redacted the secret key
        pro_result = next(p for p in first.plans if p.plan_code == "pro")
        failed_price = next(pr for pr in pro_result.prices if pr.status == "failed")
        self.assertNotIn(SANDBOX_KEY, failed_price.error or "")
        self.assertIn("[REDACTED]", failed_price.error or "")

        # Retry with healthy client — only the single failed price should be created
        retry_client = FakeStripeClient()
        with self.SessionLocal() as db:
            second = sync_plans_to_stripe(
                db,
                self.settings,
                actor_user_id=self.admin.id,
                client=retry_client,
            )
        self.assertEqual(second.status, "synced")
        self.assertEqual(second.summary.products_created, 0)
        self.assertEqual(second.summary.products_existing, 3)
        self.assertEqual(second.summary.prices_created, 1)
        self.assertEqual(second.summary.prices_existing, 11)
        self.assertEqual(second.summary.failed, 0)
        self.assertEqual(len(retry_client.products.calls), 0)
        self.assertEqual(len(retry_client.prices.calls), 1)
        self.assertEqual(retry_client.prices.calls[0]["params"]["currency"], "pkr")
        self.assertEqual(retry_client.prices.calls[0]["params"]["recurring"]["interval"], "year")


if __name__ == "__main__":
    unittest.main()
