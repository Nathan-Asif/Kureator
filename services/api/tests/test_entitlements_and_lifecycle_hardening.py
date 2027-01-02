from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import sys
import tempfile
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
from app.core.errors import ApiError
from app.core.security import auth_rate_limiter, create_access_token, hash_password
from app.core.storage import LocalFilesystemStorage
from app.main import create_app
from app.modules.auth.models import User
from app.modules.billing.models import (
    Plan,
    PlanEntitlement,
    PlanPrice,
    UsageLedgerEvent,
    WorkspaceSubscription,
)
from app.modules.billing.seed import GIB, MIB, seed_billing_catalog
from app.modules.billing.service import (
    get_workspace_storage_used_bytes,
    get_workspace_usage_summary,
    refund_workspace_quota,
    require_feature_enabled,
    reserve_workspace_quota,
    resolve_workspace_entitlements,
    resolve_workspace_subscription,
)
from app.modules.billing.stripe_checkout_service import process_stripe_webhook_event
from app.modules.media.ffprobe import VideoProbeMetadata
from app.modules.media.models import Media
from app.modules.media.router import get_storage_provider
from app.modules.workspaces.models import Workspace, WorkspaceMembership

SANDBOX_KEY = "sk_test_" + ("a" * 24)
WEBHOOK_SECRET = "whsec_" + ("b" * 24)


class _FakeSubscriptions:
    def __init__(self, by_id: dict[str, dict] | None = None) -> None:
        self.by_id = by_id or {}

    def retrieve(self, sub_id: str):
        if sub_id not in self.by_id:
            raise RuntimeError(f"Missing subscription {sub_id}")
        return self.by_id[sub_id]


class _FakeStripeClient:
    def __init__(self, subscriptions: dict[str, dict] | None = None) -> None:
        self.subscriptions = _FakeSubscriptions(subscriptions)


class EntitlementsAndLifecycleHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.storage = LocalFilesystemStorage(self.tmpdir.name)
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
            allow_dev_identity=False,
            jwt_secret_key="test-secret-key-for-m3-04-05-hardening-32b",
            storage_root=self.tmpdir.name,
            stripe_secret_key=SANDBOX_KEY,
            stripe_webhook_secret=WEBHOOK_SECRET,
            frontend_base_url="http://localhost:3000",
        )

        self.user_a = User(
            email="creator_a@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Creator A",
            platform_role="creator",
            is_active=True,
        )
        self.user_b = User(
            email="creator_b@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Creator B",
            platform_role="creator",
            is_active=True,
        )
        self.db.add_all([self.user_a, self.user_b])
        self.db.flush()

        self.ws_a = Workspace(name="Studio A", slug="studio-a", owner_user_id=self.user_a.id)
        self.ws_b = Workspace(name="Studio B", slug="studio-b", owner_user_id=self.user_b.id)
        self.db.add_all([self.ws_a, self.ws_b])
        self.db.flush()

        self.db.add_all(
            [
                WorkspaceMembership(workspace_id=self.ws_a.id, user_id=self.user_a.id, workspace_role="owner"),
                WorkspaceMembership(workspace_id=self.ws_b.id, user_id=self.user_b.id, workspace_role="owner"),
            ]
        )

        self.free_plan = self.db.execute(select(Plan).where(Plan.code == "free")).scalar_one()
        self.creator_plan = self.db.execute(select(Plan).where(Plan.code == "creator")).scalar_one()
        self.pro_plan = self.db.execute(select(Plan).where(Plan.code == "pro")).scalar_one()

        self.creator_usd_month = self.db.execute(
            select(PlanPrice).where(
                PlanPrice.plan_id == self.creator_plan.id,
                PlanPrice.currency == "USD",
                PlanPrice.billing_interval == "month",
                PlanPrice.is_current.is_(True),
            )
        ).scalar_one()
        self.creator_usd_month.stripe_price_id = "price_creator_usd_m"

        self.pro_usd_year = self.db.execute(
            select(PlanPrice).where(
                PlanPrice.plan_id == self.pro_plan.id,
                PlanPrice.currency == "USD",
                PlanPrice.billing_interval == "year",
                PlanPrice.is_current.is_(True),
            )
        ).scalar_one()
        self.pro_usd_year.stripe_price_id = "price_pro_usd_y"

        self.db.commit()

        self.token_a = create_access_token(
            user_id=self.user_a.id,
            workspace_id=self.ws_a.id,
            platform_role="creator",
            workspace_role="owner",
            settings=self.settings,
        )
        self.token_b = create_access_token(
            user_id=self.user_b.id,
            workspace_id=self.ws_b.id,
            platform_role="creator",
            workspace_role="owner",
            settings=self.settings,
        )

        app = create_app()

        def _override_get_db():
            try:
                yield self.db
            finally:
                pass

        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_settings] = lambda: self.settings
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        self.tmpdir.cleanup()

    def _headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _set_plan_limit(self, plan: Plan, feature_key: str, limit_value: int) -> None:
        ent = self.db.execute(
            select(PlanEntitlement).where(
                PlanEntitlement.plan_id == plan.id,
                PlanEntitlement.feature_key == feature_key,
            )
        ).scalar_one()
        ent.limit_value = limit_value
        self.db.commit()

    def test_upload_too_large_and_storage_quota_exceeded_and_delete_release(self) -> None:
        self._set_plan_limit(self.free_plan, "max_upload_size_bytes", 1024)
        self._set_plan_limit(self.free_plan, "storage_bytes", 1500)

        fake_probe = VideoProbeMetadata(
            duration_seconds=5.0,
            width=1280,
            height=720,
            fps=30.0,
            video_codec="h264",
            audio_codec="aac",
        )

        with patch("app.modules.media.service.probe_video", return_value=fake_probe):
            # Oversized upload rejected with UPLOAD_TOO_LARGE (413)
            resp_large = self.client.post(
                "/api/v1/media",
                headers=self._headers(self.token_a),
                files={"file": ("big.mp4", io.BytesIO(b"x" * 1200), "video/mp4")},
            )
            self.assertEqual(resp_large.status_code, 413)
            self.assertEqual(resp_large.json()["error"]["code"], "UPLOAD_TOO_LARGE")

            # Valid upload succeeds (900 bytes <= 1024 max, 900 <= 1500 storage)
            resp_ok = self.client.post(
                "/api/v1/media",
                headers=self._headers(self.token_a),
                files={"file": ("clip1.mp4", io.BytesIO(b"a" * 900), "video/mp4")},
            )
            self.assertEqual(resp_ok.status_code, 201)
            media_id = resp_ok.json()["media"]["id"]
            self.assertEqual(
                get_workspace_storage_used_bytes(self.db, workspace_id=self.ws_a.id),
                900,
            )

            # Second upload (800 bytes) would exceed 1500 storage -> QUOTA_EXCEEDED (402)
            resp_quota = self.client.post(
                "/api/v1/media",
                headers=self._headers(self.token_a),
                files={"file": ("clip2.mp4", io.BytesIO(b"b" * 800), "video/mp4")},
            )
            self.assertEqual(resp_quota.status_code, 402)
            self.assertEqual(resp_quota.json()["error"]["code"], "QUOTA_EXCEEDED")
            self.assertEqual(
                get_workspace_storage_used_bytes(self.db, workspace_id=self.ws_a.id),
                900,
            )

            # Workspace B cannot delete Workspace A's media (isolation)
            resp_iso = self.client.delete(
                f"/api/v1/media/{media_id}",
                headers=self._headers(self.token_b),
            )
            self.assertEqual(resp_iso.status_code, 404)

            # Deleting media releases storage immediately
            resp_del = self.client.delete(
                f"/api/v1/media/{media_id}",
                headers=self._headers(self.token_a),
            )
            self.assertEqual(resp_del.status_code, 204)
            self.assertEqual(
                get_workspace_storage_used_bytes(self.db, workspace_id=self.ws_a.id),
                0,
            )

            # Now the 800-byte upload succeeds!
            resp_retry = self.client.post(
                "/api/v1/media",
                headers=self._headers(self.token_a),
                files={"file": ("clip2.mp4", io.BytesIO(b"b" * 800), "video/mp4")},
            )
            self.assertEqual(resp_retry.status_code, 201)

    def test_reserve_refund_idempotency_and_future_feature_error(self) -> None:
        # Reserve processing minutes with idempotency key
        r1 = reserve_workspace_quota(
            self.db,
            workspace_id=self.ws_a.id,
            feature_key="processing_minutes_monthly",
            amount=15,
            idempotency_key="job-123-reserve",
            resource_type="job",
            resource_id="123",
        )
        self.assertEqual(r1.used_value, 15)
        self.assertFalse(r1.idempotent_replay)

        # Replay does not double-charge
        r1_dup = reserve_workspace_quota(
            self.db,
            workspace_id=self.ws_a.id,
            feature_key="processing_minutes_monthly",
            amount=15,
            idempotency_key="job-123-reserve",
        )
        self.assertTrue(r1_dup.idempotent_replay)
        self.assertEqual(r1_dup.used_value, 15)

        # Refund on failed job releases quota
        rf = refund_workspace_quota(
            self.db,
            workspace_id=self.ws_a.id,
            feature_key="processing_minutes_monthly",
            amount=15,
            idempotency_key="job-123-refund",
        )
        self.assertEqual(rf.used_value, 0)

        # Reserved future capability raises FEATURE_NOT_AVAILABLE
        with self.assertRaises(ApiError) as ctx:
            require_feature_enabled(
                self.db,
                workspace_id=self.ws_a.id,
                feature_key="livestream_intelligence",
            )
        self.assertEqual(ctx.exception.code, "FEATURE_NOT_AVAILABLE")

    def test_monthly_rollover_resets_monthly_counters_not_lifetime_storage(self) -> None:
        sub, _ = resolve_workspace_subscription(self.db, workspace_id=self.ws_a.id)
        # Add persisted media (lifetime storage)
        self.db.add(
            Media(
                workspace_id=self.ws_a.id,
                owner_user_id=self.user_a.id,
                title="Stored Video",
                source_type="upload",
                original_filename="stored.mp4",
                storage_key=f"media/{self.ws_a.id}/stored.mp4",
                mime_type="video/mp4",
                file_size_bytes=5000,
                status="ready",
            )
        )
        self.db.commit()

        reserve_workspace_quota(
            self.db,
            workspace_id=self.ws_a.id,
            feature_key="kuro_credits_monthly",
            amount=10,
            idempotency_key="kuro-month-1",
        )

        old_period_start = sub.current_period_start
        # Advance time past period_end -> Free monthly rollover happens
        future_now = sub.current_period_end + timedelta(days=1)
        rolled_sub, _ = resolve_workspace_subscription(
            self.db, workspace_id=self.ws_a.id, now=future_now
        )
        self.assertGreater(rolled_sub.current_period_start, old_period_start)

        summary = resolve_workspace_entitlements(self.db, workspace_id=self.ws_a.id)
        # Monthly Kuro credits reset to 0 for the new period
        self.assertEqual(summary.entitlements["kuro_credits_monthly"].used_value, 0)
        # Lifetime storage is NEVER reset!
        self.assertEqual(summary.entitlements["storage_bytes"].used_value, 5000)

    def test_cancel_at_period_end_retains_access_then_falls_back_to_free(self) -> None:
        now = datetime.now(timezone.utc)
        period_end = now + timedelta(days=10)
        sub, _ = resolve_workspace_subscription(self.db, workspace_id=self.ws_a.id)
        sub.plan_id = self.creator_plan.id
        sub.plan_price_id = self.creator_usd_month.id
        sub.stripe_customer_id = "cus_cancel_test"
        sub.stripe_subscription_id = "sub_cancel_test"
        sub.status = "active"
        sub.cancel_at_period_end = True
        sub.current_period_start = now - timedelta(days=20)
        sub.current_period_end = period_end
        self.db.commit()

        # Before period_end: Creator entitlements remain active
        _, active_plan = resolve_workspace_subscription(
            self.db, workspace_id=self.ws_a.id, now=now + timedelta(days=2)
        )
        self.assertEqual(active_plan.code, "creator")

        # After period_end: transitions to canceled and falls back to Free with no duplicate live sub
        fallback_sub, fallback_plan = resolve_workspace_subscription(
            self.db, workspace_id=self.ws_a.id, now=period_end + timedelta(minutes=1)
        )
        self.assertEqual(fallback_plan.code, "free")
        self.assertIsNone(fallback_sub.stripe_subscription_id)

        live_rows = self.db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == self.ws_a.id,
                WorkspaceSubscription.status.in_(("trialing", "active", "past_due")),
            )
        ).scalars().all()
        self.assertEqual(len(live_rows), 1)

    def test_checkout_session_expired_clears_lock_and_mismatched_customer_ignored(self) -> None:
        sub, _ = resolve_workspace_subscription(self.db, workspace_id=self.ws_a.id)
        sub.stripe_customer_id = "cus_ws_a"
        sub.metadata_json = {
            "pending_checkout": {
                "session_id": "cs_expired_123",
                "plan_id": str(self.creator_plan.id),
                "plan_price_id": str(self.creator_usd_month.id),
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(),
            }
        }
        self.db.commit()

        # Mismatched customer (cus_ws_a) vs metadata (ws_b) must NOT clear ws_a or touch ws_b
        mismatch_event = {
            "id": "evt_mismatch_1",
            "type": "checkout.session.expired",
            "livemode": False,
            "created": int(datetime.now(timezone.utc).timestamp()),
            "data": {
                "object": {
                    "id": "cs_expired_123",
                    "customer": "cus_ws_a",
                    "metadata": {"kureator_workspace_id": str(self.ws_b.id)},
                }
            },
        }
        process_stripe_webhook_event(
            self.db, self.settings, event=mismatch_event, client=_FakeStripeClient()
        )
        self.db.refresh(sub)
        self.assertIn("pending_checkout", sub.metadata_json)

        # Valid checkout.session.expired clears the lock so user can retry immediately
        valid_event = {
            "id": "evt_expired_ok",
            "type": "checkout.session.expired",
            "livemode": False,
            "created": int(datetime.now(timezone.utc).timestamp()),
            "data": {
                "object": {
                    "id": "cs_expired_123",
                    "customer": "cus_ws_a",
                    "metadata": {"kureator_workspace_id": str(self.ws_a.id)},
                }
            },
        }
        resp = process_stripe_webhook_event(
            self.db, self.settings, event=valid_event, client=_FakeStripeClient()
        )
        self.assertEqual(resp.status, "processed")
        self.db.refresh(sub)
        self.assertNotIn("pending_checkout", sub.metadata_json)

    def test_plan_change_via_webhook_updates_in_place_without_duplicates(self) -> None:
        now = datetime.now(timezone.utc)
        sub_obj_creator = {
            "id": "sub_change_1",
            "customer": "cus_change_1",
            "status": "active",
            "cancel_at_period_end": False,
            "current_period_start": int(now.timestamp()),
            "current_period_end": int((now + timedelta(days=30)).timestamp()),
            "items": {"data": [{"price": {"id": "price_creator_usd_m"}}]},
            "metadata": {"kureator_workspace_id": str(self.ws_a.id)},
        }
        client = _FakeStripeClient({"sub_change_1": sub_obj_creator})
        process_stripe_webhook_event(
            self.db,
            self.settings,
            event={
                "id": "evt_sub_create",
                "type": "customer.subscription.created",
                "livemode": False,
                "created": int(now.timestamp()),
                "data": {"object": sub_obj_creator},
            },
            client=client,
        )

        # Upgrade to Pro yearly in Stripe Customer Portal
        later = now + timedelta(minutes=5)
        sub_obj_pro = {
            **sub_obj_creator,
            "current_period_end": int((later + timedelta(days=365)).timestamp()),
            "items": {"data": [{"price": {"id": "price_pro_usd_y"}}]},
        }
        client.subscriptions.by_id["sub_change_1"] = sub_obj_pro
        process_stripe_webhook_event(
            self.db,
            self.settings,
            event={
                "id": "evt_sub_upgrade",
                "type": "customer.subscription.updated",
                "livemode": False,
                "created": int(later.timestamp()),
                "data": {"object": sub_obj_pro},
            },
            client=client,
        )

        live_rows = self.db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == self.ws_a.id,
                WorkspaceSubscription.status.in_(("trialing", "active", "past_due")),
            )
        ).scalars().all()
        self.assertEqual(len(live_rows), 1)
        self.assertEqual(live_rows[0].plan_id, self.pro_plan.id)
        self.assertEqual(live_rows[0].billing_interval, "year")
        self.assertEqual(live_rows[0].currency, "USD")

    def test_billing_usage_endpoint_returns_expected_structure(self) -> None:
        resp = self.client.get(
            "/api/v1/billing/usage",
            headers=self._headers(self.token_a),
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["plan_code"], "free")
        self.assertTrue(data["storage"]["is_operational"])
        self.assertIsNone(data["storage"]["status_note"])
        self.assertTrue(data["processing_minutes"]["is_operational"])
        self.assertEqual(
            data["processing_minutes"]["status_note"],
            "Processing minutes used during transcription and highlight generation.",
        )
        self.assertTrue(data["exports"]["is_operational"])
        self.assertEqual(
            data["exports"]["status_note"],
            "Completed and reserved clip exports count toward your monthly allowance.",
        )
        self.assertFalse(data["kuro_credits"]["is_operational"])
        self.assertEqual(
            data["kuro_credits"]["status_note"],
            "Reserved allowance; Kuro AI generation is not yet active.",
        )
        self.assertEqual(data["storage"]["limit_value"], 2 * GIB)
        self.assertGreaterEqual(len(data["limits"]), 5)

    def test_media_delete_auth_missing_file_and_repeat_safety(self) -> None:
        fake_probe = VideoProbeMetadata(
            duration_seconds=3.0,
            width=1280,
            height=720,
            fps=30.0,
            video_codec="h264",
            audio_codec="aac",
        )

        with patch("app.modules.media.service.probe_video", return_value=fake_probe):
            resp_upload = self.client.post(
                "/api/v1/media",
                headers=self._headers(self.token_a),
                files={"file": ("cleanup.mp4", io.BytesIO(b"z" * 512), "video/mp4")},
            )
            self.assertEqual(resp_upload.status_code, 201)
            media_data = resp_upload.json()["media"]
            media_id = media_data["id"]
            storage_key = media_data["storage_key"]

            # Unauthenticated delete is rejected with 401
            resp_unauth = self.client.delete(f"/api/v1/media/{media_id}")
            self.assertEqual(resp_unauth.status_code, 401)
            self.assertEqual(
                get_workspace_storage_used_bytes(self.db, workspace_id=self.ws_a.id),
                512,
            )

            # Simulate physical file already missing before deletion
            physical_path = Path(self.tmpdir.name) / storage_key
            if physical_path.exists():
                physical_path.unlink()

            # Deleting still succeeds, removes DB record, and releases storage
            resp_del = self.client.delete(
                f"/api/v1/media/{media_id}",
                headers=self._headers(self.token_a),
            )
            self.assertEqual(resp_del.status_code, 204)
            self.assertEqual(
                get_workspace_storage_used_bytes(self.db, workspace_id=self.ws_a.id),
                0,
            )
            usage_resp = self.client.get(
                "/api/v1/billing/usage",
                headers=self._headers(self.token_a),
            )
            self.assertEqual(usage_resp.status_code, 200)
            self.assertEqual(usage_resp.json()["storage"]["used_value"], 0)

            # Repeated delete returns 404 and does not corrupt storage usage
            resp_repeat = self.client.delete(
                f"/api/v1/media/{media_id}",
                headers=self._headers(self.token_a),
            )
            self.assertEqual(resp_repeat.status_code, 404)
            self.assertEqual(
                get_workspace_storage_used_bytes(self.db, workspace_id=self.ws_a.id),
                0,
            )


if __name__ == "__main__":
    unittest.main()
