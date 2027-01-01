from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import sys
import time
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
from app.modules.billing.models import (
    BillingWebhookEvent,
    Plan,
    PlanPrice,
    WorkspaceSubscription,
)
from app.modules.billing.seed import seed_billing_catalog
from app.modules.billing.stripe_checkout_service import (
    create_checkout_session,
    create_customer_portal_session,
    process_stripe_webhook_event,
    verify_and_construct_webhook_event,
)
from app.modules.workspaces.models import Workspace, WorkspaceMembership

SANDBOX_KEY = "sk_test_" + ("x" * 24)
LIVE_KEY = "sk_live_" + ("x" * 24)
WEBHOOK_SECRET = "whsec_" + ("w" * 24)


def _sign_stripe_payload(payload: bytes, secret: str = WEBHOOK_SECRET, timestamp: int | None = None) -> str:
    ts = timestamp if timestamp is not None else int(time.time())
    signed = f"{ts}.".encode("utf-8") + payload
    sig = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


class FakeCustomers:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, *, params, options=None):
        self.calls.append({"params": params, "options": options})
        return SimpleNamespace(id=f"cus_test_{len(self.calls)}", livemode=False)


class FakeCheckoutSessions:
    def __init__(self, *, livemode: bool = False) -> None:
        self.calls: list[dict] = []
        self.livemode = livemode

    def create(self, *, params, options=None):
        self.calls.append({"params": params, "options": options})
        sid = f"cs_test_{len(self.calls)}"
        return SimpleNamespace(
            id=sid,
            url=f"https://checkout.stripe.com/c/pay/{sid}",
            livemode=self.livemode,
        )


class FakeBillingPortalSessions:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, *, params):
        self.calls.append({"params": params})
        return SimpleNamespace(url="https://billing.stripe.com/p/session/test_123")


class FakeSubscriptions:
    def __init__(self, by_id: dict[str, dict] | None = None) -> None:
        self.by_id = by_id or {}
        self.calls: list[str] = []

    def retrieve(self, sub_id: str):
        self.calls.append(sub_id)
        if sub_id not in self.by_id:
            raise RuntimeError(f"Subscription {sub_id} not found")
        return self.by_id[sub_id]


class FakeStripeClient:
    def __init__(self, *, subscriptions: dict[str, dict] | None = None, checkout_livemode: bool = False) -> None:
        self.customers = FakeCustomers()
        self.checkout = SimpleNamespace(sessions=FakeCheckoutSessions(livemode=checkout_livemode))
        self.billing_portal = SimpleNamespace(sessions=FakeBillingPortalSessions())
        self.subscriptions = FakeSubscriptions(subscriptions)


class StripeCheckoutLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.SessionLocal()
        seed_billing_catalog(self.db)

        self.settings = Settings(
            app_env="development",
            jwt_secret_key="test-secret-key-for-stripe-checkout-32b",
            stripe_secret_key=SANDBOX_KEY,
            stripe_webhook_secret=WEBHOOK_SECRET,
            frontend_base_url="http://localhost:3000",
            stripe_checkout_lock_minutes=15,
        )

        # Create owner, member, admin
        self.owner = User(
            email="owner@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Owner User",
            platform_role="creator",
            is_active=True,
        )
        self.member = User(
            email="member@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Member User",
            platform_role="creator",
            is_active=True,
        )
        self.admin = User(
            email="admin@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Admin User",
            platform_role="platform_admin",
            is_active=True,
        )
        self.db.add_all([self.owner, self.member, self.admin])
        self.db.flush()

        self.workspace = Workspace(
            name="Creator Studio",
            slug="creator-studio",
            owner_user_id=self.owner.id,
        )
        self.db.add(self.workspace)
        self.db.flush()

        self.db.add_all(
            [
                WorkspaceMembership(workspace_id=self.workspace.id, user_id=self.owner.id, workspace_role="owner"),
                WorkspaceMembership(workspace_id=self.workspace.id, user_id=self.member.id, workspace_role="member"),
                WorkspaceMembership(workspace_id=self.workspace.id, user_id=self.admin.id, workspace_role="owner"),
            ]
        )

        # Mark Creator plan prices as synced to Stripe Sandbox
        self.free_plan = self.db.execute(select(Plan).where(Plan.code == "free")).scalar_one()
        self.creator_plan = self.db.execute(select(Plan).where(Plan.code == "creator")).scalar_one()
        self.creator_plan.stripe_product_id = "prod_creator_test"
        self.creator_usd_month = self.db.execute(
            select(PlanPrice).where(
                PlanPrice.plan_id == self.creator_plan.id,
                PlanPrice.currency == "USD",
                PlanPrice.billing_interval == "month",
                PlanPrice.is_current.is_(True),
            )
        ).scalar_one()
        self.creator_usd_month.stripe_price_id = "price_creator_usd_month"

        self.creator_pkr_year = self.db.execute(
            select(PlanPrice).where(
                PlanPrice.plan_id == self.creator_plan.id,
                PlanPrice.currency == "PKR",
                PlanPrice.billing_interval == "year",
                PlanPrice.is_current.is_(True),
            )
        ).scalar_one()
        self.creator_pkr_year.stripe_price_id = "price_creator_pkr_year"

        self.free_usd_month = self.db.execute(
            select(PlanPrice).where(
                PlanPrice.plan_id == self.free_plan.id,
                PlanPrice.currency == "USD",
                PlanPrice.billing_interval == "month",
                PlanPrice.is_current.is_(True),
            )
        ).scalar_one()

        self.db.commit()

        app = create_app()

        def _override_get_db():
            try:
                yield self.db
            finally:
                pass

        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_settings] = lambda: self.settings
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _auth_header(self, user: User) -> dict[str, str]:
        token = create_access_token(
            user_id=user.id,
            workspace_id=self.workspace.id,
            platform_role=user.platform_role,
            workspace_role="owner" if user.id != self.member.id else "member",
            settings=self.settings,
        )
        return {"Authorization": f"Bearer {token}"}

    def _stripe_sub_payload(
        self,
        *,
        sub_id: str = "sub_test_1",
        status: str = "active",
        customer_id: str = "cus_test_1",
        price_id: str = "price_creator_usd_month",
        period_start: int = 1_767_225_600,
        period_end: int = 1_769_904_000,
        cancel_at_period_end: bool = False,
        canceled_at: int | None = None,
    ) -> dict:
        return {
            "id": sub_id,
            "customer": customer_id,
            "status": status,
            "current_period_start": period_start,
            "current_period_end": period_end,
            "cancel_at_period_end": cancel_at_period_end,
            "canceled_at": canceled_at,
            "items": {"data": [{"price": {"id": price_id}}]},
            "metadata": {
                "kureator_workspace_id": str(self.workspace.id),
                "kureator_plan_id": str(self.creator_plan.id),
                "kureator_plan_price_id": str(self.creator_usd_month.id),
            },
        }

    def test_checkout_requires_auth_and_workspace_owner_role(self) -> None:
        payload = {"plan_id": str(self.creator_plan.id), "plan_price_id": str(self.creator_usd_month.id)}
        # Unauthenticated
        res = self.client.post("/api/v1/billing/checkout-session", json=payload)
        self.assertEqual(res.status_code, 401)
        # Workspace member rejected
        res = self.client.post(
            "/api/v1/billing/checkout-session",
            headers=self._auth_header(self.member),
            json=payload,
        )
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "WORKSPACE_OWNER_REQUIRED")

    def test_free_plan_checkout_rejected(self) -> None:
        fake = FakeStripeClient()
        with patch("app.modules.billing.stripe_checkout_service.get_stripe_client", return_value=fake):
            res = self.client.post(
                "/api/v1/billing/checkout-session",
                headers=self._auth_header(self.owner),
                json={"plan_id": str(self.free_plan.id), "plan_price_id": str(self.free_usd_month.id)},
            )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "FREE_PLAN_CHECKOUT_NOT_ALLOWED")
        self.assertEqual(len(fake.customers.calls), 0)
        self.assertEqual(len(fake.checkout.sessions.calls), 0)

    def test_checkout_creates_usd_and_pkr_sessions_and_reuses_customer(self) -> None:
        fake = FakeStripeClient()
        result_usd = create_checkout_session(
            self.db,
            self.settings,
            workspace_id=self.workspace.id,
            user_id=self.owner.id,
            plan_id=self.creator_plan.id,
            plan_price_id=self.creator_usd_month.id,
            client=fake,
        )
        self.assertEqual(result_usd.currency, "USD")
        self.assertEqual(result_usd.billing_interval, "month")
        self.assertEqual(len(fake.customers.calls), 1)
        self.assertEqual(
            fake.checkout.sessions.calls[0]["params"]["success_url"],
            "http://localhost:3000/dashboard/billing?checkout=success&session_id={CHECKOUT_SESSION_ID}",
        )
        self.assertEqual(
            fake.checkout.sessions.calls[0]["params"]["metadata"]["kureator_workspace_id"],
            str(self.workspace.id),
        )
        self.assertTrue(fake.checkout.sessions.calls[0]["options"]["idempotency_key"].startswith("kureator:checkout:"))

        # Concurrent checkout attempt while lock active -> 409
        with self.assertRaises(Exception) as ctx:
            create_checkout_session(
                self.db,
                self.settings,
                workspace_id=self.workspace.id,
                user_id=self.owner.id,
                plan_id=self.creator_plan.id,
                plan_price_id=self.creator_pkr_year.id,
                client=fake,
            )
        self.assertEqual(getattr(ctx.exception, "code", None), "CHECKOUT_IN_PROGRESS")

        # Expire lock -> PKR yearly checkout reuses existing Stripe Customer
        sub = self.db.execute(
            select(WorkspaceSubscription).where(WorkspaceSubscription.workspace_id == self.workspace.id)
        ).scalar_one()
        meta = dict(sub.metadata_json)
        meta["pending_checkout"] = {
            **meta["pending_checkout"],
            "expires_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        }
        sub.metadata_json = meta
        self.db.commit()

        result_pkr = create_checkout_session(
            self.db,
            self.settings,
            workspace_id=self.workspace.id,
            user_id=self.owner.id,
            plan_id=self.creator_plan.id,
            plan_price_id=self.creator_pkr_year.id,
            client=fake,
        )
        self.assertEqual(result_pkr.currency, "PKR")
        self.assertEqual(result_pkr.billing_interval, "year")
        self.assertEqual(len(fake.customers.calls), 1)  # Customer reused!

    def test_duplicate_active_subscription_blocks_new_checkout(self) -> None:
        fake = FakeStripeClient()
        now = datetime.now(timezone.utc)
        self.db.add(
            WorkspaceSubscription(
                workspace_id=self.workspace.id,
                plan_id=self.creator_plan.id,
                plan_price_id=self.creator_usd_month.id,
                status="active",
                billing_interval="month",
                currency="USD",
                current_period_start=now,
                current_period_end=now + timedelta(days=30),
                cancel_at_period_end=False,
                stripe_customer_id="cus_existing",
                stripe_subscription_id="sub_existing",
            )
        )
        self.db.commit()

        with self.assertRaises(Exception) as ctx:
            create_checkout_session(
                self.db,
                self.settings,
                workspace_id=self.workspace.id,
                user_id=self.owner.id,
                plan_id=self.creator_plan.id,
                plan_price_id=self.creator_usd_month.id,
                client=fake,
            )
        self.assertEqual(getattr(ctx.exception, "code", None), "SUBSCRIPTION_ALREADY_ACTIVE")

    def test_webhook_signature_verification_and_live_mode_rejection(self) -> None:
        raw_body = json.dumps({"id": "evt_test_sig", "type": "invoice.paid", "livemode": False}).encode("utf-8")

        # Missing signature
        res = self.client.post("/api/v1/billing/webhooks/stripe", content=raw_body)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "STRIPE_WEBHOOK_SIGNATURE_MISSING")

        # Invalid signature
        res = self.client.post(
            "/api/v1/billing/webhooks/stripe",
            content=raw_body,
            headers={"Stripe-Signature": "t=123,v1=deadbeef"},
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "STRIPE_WEBHOOK_SIGNATURE_INVALID")

        # Valid signature, live-mode event -> rejected
        live_body = json.dumps({"id": "evt_live_1", "type": "invoice.paid", "livemode": True}).encode("utf-8")
        sig = _sign_stripe_payload(live_body)
        res = self.client.post(
            "/api/v1/billing/webhooks/stripe",
            content=live_body,
            headers={"Stripe-Signature": sig},
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "STRIPE_LIVE_EVENT_REJECTED")

        # Direct helper with valid signature
        valid_sig = _sign_stripe_payload(raw_body)
        event = verify_and_construct_webhook_event(raw_body, valid_sig, self.settings)
        self.assertEqual(event["id"], "evt_test_sig")

    def test_webhook_lifecycle_activation_replay_out_of_order_failure_and_cancellation(self) -> None:
        # 1. Start checkout (provisions Free row + pending lock)
        fake_create = FakeStripeClient()
        create_checkout_session(
            self.db,
            self.settings,
            workspace_id=self.workspace.id,
            user_id=self.owner.id,
            plan_id=self.creator_plan.id,
            plan_price_id=self.creator_usd_month.id,
            client=fake_create,
        )

        # 2. checkout.session.completed activates Creator subscription from authoritative Stripe state
        active_sub = self._stripe_sub_payload(sub_id="sub_life_1", status="active", customer_id="cus_test_1")
        fake = FakeStripeClient(subscriptions={"sub_life_1": active_sub})
        evt_complete = {
            "id": "evt_complete_1",
            "type": "checkout.session.completed",
            "livemode": False,
            "created": 1_767_225_700,
            "data": {
                "object": {
                    "id": "cs_test_1",
                    "customer": "cus_test_1",
                    "subscription": "sub_life_1",
                    "client_reference_id": str(self.workspace.id),
                    "metadata": {"kureator_workspace_id": str(self.workspace.id)},
                }
            },
        }
        res = process_stripe_webhook_event(self.db, self.settings, event=evt_complete, client=fake)
        self.assertEqual(res.status, "processed")

        live_subs = self.db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == self.workspace.id,
                WorkspaceSubscription.status.in_(("trialing", "active", "past_due")),
            )
        ).scalars().all()
        self.assertEqual(len(live_subs), 1)
        self.assertEqual(live_subs[0].plan_id, self.creator_plan.id)
        self.assertEqual(live_subs[0].plan_price_id, self.creator_usd_month.id)
        self.assertEqual(live_subs[0].stripe_subscription_id, "sub_life_1")
        self.assertNotIn("pending_checkout", live_subs[0].metadata_json)

        # 3. Replay same event -> duplicate, no double processing
        replay = process_stripe_webhook_event(self.db, self.settings, event=evt_complete, client=fake)
        self.assertEqual(replay.status, "duplicate")

        # 4. Out-of-order older invoice.payment_failed must NOT downgrade newer active subscription
        older_fail = {
            "id": "evt_fail_old",
            "type": "invoice.payment_failed",
            "livemode": False,
            "created": 1_767_225_650,  # older than 1_767_225_700
            "data": {"object": {"id": "in_old", "subscription": "sub_life_1", "customer": "cus_test_1"}},
        }
        fake_past_due = FakeStripeClient(
            subscriptions={"sub_life_1": self._stripe_sub_payload(sub_id="sub_life_1", status="past_due")}
        )
        process_stripe_webhook_event(self.db, self.settings, event=older_fail, client=fake_past_due)
        self.db.refresh(live_subs[0])
        self.assertEqual(live_subs[0].status, "active")

        # 5. Newer invoice.payment_failed marks past_due
        newer_fail = {
            "id": "evt_fail_new",
            "type": "invoice.payment_failed",
            "livemode": False,
            "created": 1_767_225_800,
            "data": {"object": {"id": "in_new", "subscription": "sub_life_1", "customer": "cus_test_1"}},
        }
        process_stripe_webhook_event(self.db, self.settings, event=newer_fail, client=fake_past_due)
        self.db.refresh(live_subs[0])
        self.assertEqual(live_subs[0].status, "past_due")

        # 6. invoice.paid restores active and updates period end
        renewed_sub = self._stripe_sub_payload(
            sub_id="sub_life_1",
            status="active",
            period_start=1_769_904_000,
            period_end=1_772_582_400,
        )
        fake_renewed = FakeStripeClient(subscriptions={"sub_life_1": renewed_sub})
        evt_paid = {
            "id": "evt_paid_1",
            "type": "invoice.paid",
            "livemode": False,
            "created": 1_767_225_900,
            "data": {"object": {"id": "in_renew", "subscription": "sub_life_1", "customer": "cus_test_1"}},
        }
        process_stripe_webhook_event(self.db, self.settings, event=evt_paid, client=fake_renewed)
        self.db.refresh(live_subs[0])
        self.assertEqual(live_subs[0].status, "active")
        self.assertNotIn("last_payment_failure", live_subs[0].metadata_json)

        # 7. customer.subscription.deleted cancels paid sub and restores Free fallback
        canceled_sub = self._stripe_sub_payload(
            sub_id="sub_life_1",
            status="canceled",
            canceled_at=1_767_226_000,
        )
        fake_canceled = FakeStripeClient(subscriptions={"sub_life_1": canceled_sub})
        evt_deleted = {
            "id": "evt_del_1",
            "type": "customer.subscription.deleted",
            "livemode": False,
            "created": 1_767_226_000,
            "data": {"object": canceled_sub},
        }
        process_stripe_webhook_event(self.db, self.settings, event=evt_deleted, client=fake_canceled)
        self.db.refresh(live_subs[0])
        self.assertEqual(live_subs[0].status, "canceled")

        # Workspace now has an active Free fallback subscription
        new_live = self.db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == self.workspace.id,
                WorkspaceSubscription.status.in_(("trialing", "active", "past_due")),
            )
        ).scalar_one()
        self.assertEqual(new_live.plan_id, self.free_plan.id)
        self.assertIsNone(new_live.stripe_subscription_id)

        # All webhook event IDs persisted
        event_count = len(self.db.execute(select(BillingWebhookEvent)).scalars().all())
        self.assertEqual(event_count, 5)

    def test_customer_portal_and_admin_subscriptions_rbac(self) -> None:
        # Without Stripe customer -> 400
        fake = FakeStripeClient()
        with self.assertRaises(Exception) as ctx:
            create_customer_portal_session(
                self.db, self.settings, workspace_id=self.workspace.id, client=fake
            )
        self.assertEqual(getattr(ctx.exception, "code", None), "STRIPE_CUSTOMER_NOT_FOUND")

        # Create customer via checkout, verify member rejected (403) and owner allowed
        create_checkout_session(
            self.db,
            self.settings,
            workspace_id=self.workspace.id,
            user_id=self.owner.id,
            plan_id=self.creator_plan.id,
            plan_price_id=self.creator_usd_month.id,
            client=fake,
        )
        res = self.client.post(
            "/api/v1/billing/portal-session",
            headers=self._auth_header(self.member),
        )
        self.assertEqual(res.status_code, 403)

        portal = create_customer_portal_session(
            self.db, self.settings, workspace_id=self.workspace.id, client=fake
        )
        self.assertTrue(portal.portal_url.startswith("https://billing.stripe.com/"))

        # Admin subscriptions RBAC
        res_creator = self.client.get(
            "/api/v1/admin/billing/subscriptions",
            headers=self._auth_header(self.owner),
        )
        self.assertEqual(res_creator.status_code, 403)

        res_admin = self.client.get(
            "/api/v1/admin/billing/subscriptions?page=1&page_size=20",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(res_admin.status_code, 200)
        body = res_admin.json()
        self.assertEqual(body["pagination"]["total_items"], 1)
        item = body["items"][0]
        self.assertEqual(item["workspace_name"], "Creator Studio")
        self.assertEqual(item["stripe_customer_id"], "cus_test_1")


if __name__ == "__main__":
    unittest.main()
