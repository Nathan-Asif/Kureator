from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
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

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.core.errors import ApiError  # noqa: E402
from app.core.security import auth_rate_limiter, create_access_token, hash_password  # noqa: E402
from app.core.storage import LocalFilesystemStorage  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
from app.modules.billing.models import (  # noqa: E402
    Plan,
    PlanEntitlement,
    UsageLedgerEvent,
    WorkspaceSubscription,
)
from app.modules.billing.seed import seed_billing_catalog  # noqa: E402
from app.modules.billing.service import (  # noqa: E402
    finalize_workspace_quota,
    resolve_workspace_entitlements,
    resolve_workspace_subscription,
)
from app.modules.clips.models import Clip  # noqa: E402
from app.modules.clips.schemas import ClipExportRequest  # noqa: E402
from app.modules.clips.service import (  # noqa: E402
    compute_export_dimensions,
    create_highlight_export_job,
)
from app.modules.highlights.models import HighlightCandidate  # noqa: E402
from app.modules.media.models import Media, ProcessingJob  # noqa: E402
from app.modules.media.router import get_storage_provider  # noqa: E402
from app.modules.workspaces.models import Workspace, WorkspaceMembership  # noqa: E402


class ClipExportApiTests(unittest.TestCase):
    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.storage = LocalFilesystemStorage(self.tmpdir.name)
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def _enable_fk(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.SessionLocal()
        seed_billing_catalog(self.db)

        self.settings = Settings(
            app_env="development",
            allow_dev_identity=False,
            jwt_secret_key="test-secret-key-for-m4-03-clip-export-32b",
            storage_root=self.tmpdir.name,
        )

        self.user_a = User(
            email="exporter_a@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Exporter A",
            platform_role="creator",
            is_active=True,
        )
        self.user_b = User(
            email="exporter_b@example.com",
            password_hash=hash_password("StrongPass123!"),
            display_name="Exporter B",
            platform_role="creator",
            is_active=True,
        )
        self.db.add_all([self.user_a, self.user_b])
        self.db.flush()

        self.ws_a = Workspace(name="Export A", slug="export-a", owner_user_id=self.user_a.id)
        self.ws_b = Workspace(name="Export B", slug="export-b", owner_user_id=self.user_b.id)
        self.db.add_all([self.ws_a, self.ws_b])
        self.db.flush()
        self.db.add_all(
            [
                WorkspaceMembership(
                    workspace_id=self.ws_a.id, user_id=self.user_a.id, workspace_role="owner"
                ),
                WorkspaceMembership(
                    workspace_id=self.ws_b.id, user_id=self.user_b.id, workspace_role="owner"
                ),
            ]
        )
        self.free_plan = self.db.execute(select(Plan).where(Plan.code == "free")).scalar_one()
        self.creator_plan = self.db.execute(select(Plan).where(Plan.code == "creator")).scalar_one()
        self.studio_plan = self.db.execute(select(Plan).where(Plan.code == "studio")).scalar_one()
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
            yield self.db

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

    def _make_media(
        self,
        *,
        workspace_id=None,
        width: int = 1920,
        height: int = 1080,
        duration: float = 120.0,
        status: str = "ready",
        audio_codec: str | None = "aac",
    ) -> Media:
        workspace_id = workspace_id or self.ws_a.id
        media = Media(
            id=uuid4(),
            workspace_id=workspace_id,
            owner_user_id=self.user_a.id,
            title="Creator Livestream",
            source_type="upload",
            original_filename="stream.mp4",
            storage_key=f"media/{workspace_id}/{uuid4()}.mp4",
            mime_type="video/mp4",
            file_size_bytes=4096,
            duration_seconds=duration,
            width=width,
            height=height,
            audio_codec=audio_codec,
            status=status,
        )
        self.db.add(media)
        self.db.commit()
        return media

    def _make_highlight(
        self,
        media: Media,
        *,
        start: float = 10.0,
        end: float = 25.0,
        rank: int = 1,
    ) -> HighlightCandidate:
        highlight = HighlightCandidate(
            id=uuid4(),
            media_id=media.id,
            workspace_id=media.workspace_id,
            start_seconds=start,
            end_seconds=end,
            score=0.91,
            rank=rank,
            explanation="Strong hook",
            scoring_method="baseline_heuristic_v1",
            features_json={},
        )
        self.db.add(highlight)
        self.db.commit()
        return highlight

    def _export_usage(self, workspace_id=None) -> int:
        summary = resolve_workspace_entitlements(
            self.db, workspace_id=workspace_id or self.ws_a.id
        )
        return int(summary.entitlements["clip_exports_monthly"].used_value or 0)

    def _set_plan_limit(self, plan: Plan, feature_key: str, limit_value: int) -> None:
        ent = self.db.execute(
            select(PlanEntitlement).where(
                PlanEntitlement.plan_id == plan.id,
                PlanEntitlement.feature_key == feature_key,
            )
        ).scalar_one()
        ent.limit_value = limit_value
        self.db.commit()

    def test_export_reserves_quota_and_applies_free_plan_entitlements(self) -> None:
        media = self._make_media()
        highlight = self._make_highlight(media)

        resp = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(highlight.id)},
        )
        self.assertEqual(resp.status_code, 202, resp.text)
        body = resp.json()
        clip = body["clip"]
        job = body["job"]
        self.assertEqual(clip["status"], "queued")
        self.assertEqual(clip["start_seconds"], 10.0)
        self.assertEqual(clip["end_seconds"], 25.0)
        self.assertEqual(clip["duration_seconds"], 15.0)
        # Free plan: 720p cap and Kureator watermark.
        self.assertEqual(clip["width"], 1280)
        self.assertEqual(clip["height"], 720)
        self.assertEqual(clip["render_config_json"]["resolution"], "720p")
        self.assertTrue(clip["render_config_json"]["watermark"])
        self.assertTrue(clip["render_config_json"]["has_audio"])
        self.assertEqual(job["job_type"], "clip.export")
        self.assertEqual(job["state"], "queued")
        self.assertEqual(self._export_usage(), 1)

        ledger = self.db.execute(
            select(UsageLedgerEvent).where(
                UsageLedgerEvent.idempotency_key == f"clip_export:reserve:{job['id']}"
            )
        ).scalar_one()
        self.assertEqual(ledger.delta, 1)
        self.assertEqual(ledger.metric_key, "clip_exports_monthly")

    def test_cross_workspace_denial_and_invalid_requests(self) -> None:
        media = self._make_media()
        highlight = self._make_highlight(media)

        # Workspace B cannot export workspace A's highlight.
        resp_other = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_b),
            json={"highlight_candidate_id": str(highlight.id)},
        )
        self.assertEqual(resp_other.status_code, 404)
        self.assertEqual(self._export_usage(self.ws_b.id), 0)

        # Invalid highlight timestamps beyond media duration.
        bad_highlight = self._make_highlight(media, start=100.0, end=150.0, rank=2)
        resp_bad = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(bad_highlight.id)},
        )
        self.assertEqual(resp_bad.status_code, 422)
        self.assertEqual(resp_bad.json()["error"]["code"], "INVALID_CLIP_RANGE")
        self.assertEqual(self._export_usage(), 0)

        # Media not ready.
        media_processing = self._make_media(status="processing")
        ready_highlight = self._make_highlight(media_processing)
        resp_not_ready = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(ready_highlight.id)},
        )
        self.assertEqual(resp_not_ready.status_code, 422)
        self.assertEqual(resp_not_ready.json()["error"]["code"], "MEDIA_NOT_READY")

        # Missing media record for an existing highlight -> actionable 404.
        missing_db = MagicMock()
        missing_db.scalar.side_effect = [highlight, None]
        with self.assertRaises(ApiError) as ctx:
            create_highlight_export_job(
                db=missing_db,
                settings=self.settings,
                workspace_id=self.ws_a.id,
                payload=ClipExportRequest(highlight_candidate_id=highlight.id),
            )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(self._export_usage(), 0)

    def test_duplicate_active_export_rejected_without_charging_quota(self) -> None:
        media = self._make_media()
        highlight = self._make_highlight(media)

        first = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(highlight.id)},
        )
        self.assertEqual(first.status_code, 202)
        self.assertEqual(self._export_usage(), 1)

        duplicate = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(highlight.id)},
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["error"]["code"], "CLIP_EXPORT_ALREADY_ACTIVE")
        self.assertEqual(self._export_usage(), 1)

        # Completed export no longer blocks a new export request.
        clip = self.db.execute(
            select(Clip).where(Clip.id == first.json()["clip"]["id"])
        ).scalar_one()
        clip.status = "ready"
        self.db.commit()
        second = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(highlight.id)},
        )
        self.assertEqual(second.status_code, 202)
        self.assertEqual(self._export_usage(), 2)

    def test_quota_limit_rolls_back_and_workspace_lock_serializes_reservations(self) -> None:
        self._set_plan_limit(self.free_plan, "clip_exports_monthly", 1)
        media = self._make_media()
        highlight_one = self._make_highlight(media, rank=1)
        highlight_two = self._make_highlight(media, start=30.0, end=45.0, rank=2)

        call_order: list[str] = []
        from app.modules.clips import service as clips_service

        real_lock = clips_service.lock_workspace_subscription_for_update
        real_reserve = clips_service.reserve_workspace_quota

        def tracked_lock(db, *, workspace_id):
            call_order.append("lock")
            return real_lock(db, workspace_id=workspace_id)

        def tracked_reserve(db, **kwargs):
            call_order.append("reserve")
            return real_reserve(db, **kwargs)

        with (
            patch.object(clips_service, "lock_workspace_subscription_for_update", side_effect=tracked_lock),
            patch.object(clips_service, "reserve_workspace_quota", side_effect=tracked_reserve),
        ):
            ok = self.client.post(
                "/api/v1/clips/export",
                headers=self._headers(self.token_a),
                json={"highlight_candidate_id": str(highlight_one.id)},
            )
            self.assertEqual(ok.status_code, 202)
            self.assertEqual(call_order[:2], ["lock", "reserve"])

            # Exhausted quota: structured 402 error, no orphan clip/job persisted.
            clips_before = self.db.query(Clip).count()
            jobs_before = self.db.query(ProcessingJob).count()
            exceeded = self.client.post(
                "/api/v1/clips/export",
                headers=self._headers(self.token_a),
                json={"highlight_candidate_id": str(highlight_two.id)},
            )
            self.assertEqual(exceeded.status_code, 402)
            self.assertEqual(exceeded.json()["error"]["code"], "QUOTA_EXCEEDED")
            self.assertEqual(self.db.query(Clip).count(), clips_before)
            self.assertEqual(self.db.query(ProcessingJob).count(), jobs_before)
            self.assertEqual(self._export_usage(), 1)

    def test_resolution_and_watermark_entitlements_per_plan(self) -> None:
        media = self._make_media(width=1920, height=1080)
        sub = self.db.execute(
            select(WorkspaceSubscription).where(
                WorkspaceSubscription.workspace_id == self.ws_a.id
            )
        ).scalars().first()
        if sub is None:
            sub, _ = resolve_workspace_subscription(self.db, workspace_id=self.ws_a.id)

        # Creator: 1080p, watermark removal allowed.
        sub.plan_id = self.creator_plan.id
        self.db.commit()
        h1 = self._make_highlight(media, rank=1)
        r1 = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(h1.id)},
        )
        self.assertEqual(r1.status_code, 202)
        config1 = r1.json()["clip"]["render_config_json"]
        self.assertEqual(config1["resolution"], "1080p")
        self.assertFalse(config1["watermark"])
        self.assertEqual(r1.json()["clip"]["height"], 1080)

        # Studio advertises 4k, but exports are capped to 1080p for now.
        sub.plan_id = self.studio_plan.id
        self.db.commit()
        h2 = self._make_highlight(media, start=30.0, end=40.0, rank=2)
        r2 = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(h2.id)},
        )
        self.assertEqual(r2.status_code, 202)
        config2 = r2.json()["clip"]["render_config_json"]
        self.assertEqual(config2["resolution"], "1080p")
        self.assertEqual(r2.json()["clip"]["height"], 1080)

        # Aspect ratio preservation and no upscaling.
        self.assertEqual(compute_export_dimensions(1920, 1080, 720), (1280, 720))
        w, h = compute_export_dimensions(1080, 1920, 720)
        self.assertEqual(h, 720)
        self.assertAlmostEqual(w / h, 1080 / 1920, delta=0.01)
        self.assertEqual(compute_export_dimensions(640, 360, 1080), (640, 360))

        # Source without audio is flagged so FFmpeg writes -an.
        silent_media = self._make_media(audio_codec=None, width=1280, height=720)
        h3 = self._make_highlight(silent_media, rank=1)
        r3 = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(h3.id)},
        )
        self.assertEqual(r3.status_code, 202)
        self.assertFalse(r3.json()["clip"]["render_config_json"]["has_audio"])

    def test_secure_download_scoping_missing_file_and_not_ready(self) -> None:
        media = self._make_media()
        media_path = self.storage.resolve_path(media.storage_key)
        media_path.parent.mkdir(parents=True, exist_ok=True)
        media_path.write_bytes(b"source")

        highlight = self._make_highlight(media)
        resp = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={
                "highlight_candidate_id": str(highlight.id),
                "title": "../../evil/My Clip",
            },
        )
        self.assertEqual(resp.status_code, 202)
        clip_id = resp.json()["clip"]["id"]

        # Queued clip cannot be downloaded yet.
        not_ready = self.client.get(
            f"/api/v1/clips/{clip_id}/download", headers=self._headers(self.token_a)
        )
        self.assertEqual(not_ready.status_code, 409)
        self.assertEqual(not_ready.json()["error"]["code"], "CLIP_NOT_READY")

        # Simulate completed output file.
        clip = self.db.execute(select(Clip).where(Clip.id == clip_id)).scalar_one()
        storage_key = f"clips/{self.ws_a.id}/{clip.id}.mp4"
        clip_path = self.storage.resolve_path(storage_key)
        clip_path.parent.mkdir(parents=True, exist_ok=True)
        clip_path.write_bytes(b"rendered-mp4-bytes")
        clip.storage_key = storage_key
        clip.status = "ready"
        self.db.commit()

        # Cross-workspace download is denied with 404.
        other = self.client.get(
            f"/api/v1/clips/{clip_id}/download", headers=self._headers(self.token_b)
        )
        self.assertEqual(other.status_code, 404)

        # Same-workspace download succeeds with safe attachment filename and MIME type.
        ok = self.client.get(
            f"/api/v1/clips/{clip_id}/download", headers=self._headers(self.token_a)
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.content, b"rendered-mp4-bytes")
        self.assertEqual(ok.headers["content-type"], "video/mp4")
        disposition = ok.headers["content-disposition"]
        self.assertIn("attachment;", disposition)
        self.assertIn(".mp4", disposition)
        self.assertNotIn("..", disposition)
        self.assertNotIn("/", disposition)

        # Missing output file returns a clear 404.
        clip_path.unlink()
        missing = self.client.get(
            f"/api/v1/clips/{clip_id}/download", headers=self._headers(self.token_a)
        )
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["error"]["code"], "CLIP_FILE_MISSING")

    def test_media_deletion_cleans_clip_files_and_refunds_only_active_exports(self) -> None:
        media = self._make_media()
        media_path = self.storage.resolve_path(media.storage_key)
        media_path.parent.mkdir(parents=True, exist_ok=True)
        media_path.write_bytes(b"source-bytes")

        completed_highlight = self._make_highlight(media, start=10.0, end=20.0, rank=1)
        active_highlight = self._make_highlight(media, start=30.0, end=40.0, rank=2)

        completed_resp = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(completed_highlight.id)},
        )
        self.assertEqual(completed_resp.status_code, 202)
        completed_clip_id = completed_resp.json()["clip"]["id"]
        completed_job_id = completed_resp.json()["job"]["id"]

        # Mark first export as successfully completed with an output file.
        completed_clip = self.db.execute(
            select(Clip).where(Clip.id == completed_clip_id)
        ).scalar_one()
        completed_key = f"clips/{self.ws_a.id}/{completed_clip.id}.mp4"
        completed_path = self.storage.resolve_path(completed_key)
        completed_path.parent.mkdir(parents=True, exist_ok=True)
        completed_path.write_bytes(b"done")
        completed_clip.storage_key = completed_key
        completed_clip.status = "ready"
        completed_job = self.db.execute(
            select(ProcessingJob).where(ProcessingJob.id == completed_job_id)
        ).scalar_one()
        completed_job.state = "succeeded"
        completed_job.progress = 100
        self.db.commit()

        active_resp = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(active_highlight.id)},
        )
        self.assertEqual(active_resp.status_code, 202)
        active_job_id = active_resp.json()["job"]["id"]
        self.assertEqual(self._export_usage(), 2)

        deleted = self.client.delete(
            f"/api/v1/media/{media.id}", headers=self._headers(self.token_a)
        )
        self.assertEqual(deleted.status_code, 204)

        # Clips are removed and stored clip output files are cleaned up.
        self.assertEqual(
            self.db.query(Clip).filter(Clip.media_id == media.id).count(), 0
        )
        self.assertFalse(completed_path.exists())

        # Only the active export reservation was refunded; completed export stays charged.
        self.assertEqual(self._export_usage(), 1)
        refund_events = self.db.execute(
            select(UsageLedgerEvent).where(
                UsageLedgerEvent.idempotency_key == f"clip_export:refund:{active_job_id}"
            )
        ).scalars().all()
        self.assertEqual(len(refund_events), 1)
        self.assertEqual(refund_events[0].delta, -1)
        completed_refunds = self.db.execute(
            select(UsageLedgerEvent).where(
                UsageLedgerEvent.idempotency_key == f"clip_export:refund:{completed_job_id}"
            )
        ).scalars().all()
        self.assertEqual(completed_refunds, [])

    def test_finalize_is_idempotent(self) -> None:
        media = self._make_media()
        highlight = self._make_highlight(media)
        resp = self.client.post(
            "/api/v1/clips/export",
            headers=self._headers(self.token_a),
            json={"highlight_candidate_id": str(highlight.id)},
        )
        job_id = resp.json()["job"]["id"]
        first = finalize_workspace_quota(
            self.db,
            workspace_id=self.ws_a.id,
            feature_key="clip_exports_monthly",
            idempotency_key=f"clip_export:finalize:{job_id}",
            resource_type="clip_export",
            resource_id=str(job_id),
        )
        second = finalize_workspace_quota(
            self.db,
            workspace_id=self.ws_a.id,
            feature_key="clip_exports_monthly",
            idempotency_key=f"clip_export:finalize:{job_id}",
            resource_type="clip_export",
            resource_id=str(job_id),
        )
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(self._export_usage(), 1)


if __name__ == "__main__":
    unittest.main()
