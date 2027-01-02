from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.errors import ApiError
from app.modules.highlights.models import HighlightCandidate, Transcript
from app.modules.highlights.schemas import (
    HighlightCandidateItem,
    HighlightGenerationStateResponse,
)
from app.modules.highlights.service import (
    enqueue_highlight_generation_job,
    get_workspace_highlight_state,
)
from app.modules.media.models import Media, ProcessingJob
from app.modules.media.service import delete_workspace_media


class HighlightGenerationApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_id = uuid4()
        self.other_workspace_id = uuid4()
        self.user_id = uuid4()
        self.media_id = uuid4()

    def _media(self, status: str = "ready") -> Media:
        media = Media(
            id=self.media_id,
            workspace_id=self.workspace_id,
            owner_user_id=self.user_id,
            title="Demo",
            source_type="upload",
            original_filename="demo.mp4",
            storage_key=f"media/{self.workspace_id}/{self.media_id}.mp4",
            mime_type="video/mp4",
            file_size_bytes=1024,
            duration_seconds=125.0,
            audio_codec="aac",
            status=status,
        )
        return media

    def _transcript(self, status: str = "ready") -> Transcript:
        now = datetime.now(timezone.utc)
        return Transcript(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            status=status,
            full_text="Hello world.",
            created_at=now,
            updated_at=now,
        )

    def test_enqueue_reserves_quota_and_creates_highlight_job(self) -> None:
        db = MagicMock()
        db.scalar.side_effect = [self._media(), self._transcript("ready"), None]

        with patch("app.modules.highlights.service.reserve_workspace_quota") as reserve:
            job = enqueue_highlight_generation_job(
                db=db,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
            )

        self.assertEqual(job.job_type, "media.generate_highlights")
        self.assertEqual(job.state, "queued")
        self.assertEqual(job.progress, 0)
        self.assertEqual(job.workspace_id, self.workspace_id)
        reserve.assert_called_once()
        kwargs = reserve.call_args.kwargs
        self.assertEqual(kwargs["feature_key"], "processing_minutes_monthly")
        self.assertEqual(kwargs["amount"], 3)
        self.assertEqual(kwargs["idempotency_key"], f"highlights:reserve:{job.id}")
        db.commit.assert_called_once()

    def test_duplicate_active_job_is_rejected_without_charging_quota(self) -> None:
        active_job = ProcessingJob(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            job_type="media.generate_highlights",
            state="running",
            progress=40,
        )
        db = MagicMock()
        db.scalar.side_effect = [self._media(), self._transcript("ready"), active_job]

        with patch("app.modules.highlights.service.reserve_workspace_quota") as reserve:
            with self.assertRaises(ApiError) as ctx:
                enqueue_highlight_generation_job(
                    db=db,
                    workspace_id=self.workspace_id,
                    media_id=self.media_id,
                )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, "JOB_ALREADY_ACTIVE")
        reserve.assert_not_called()
        db.commit.assert_not_called()

    def test_requires_ready_media_and_completed_transcript(self) -> None:
        db = MagicMock()
        db.scalar.return_value = self._media(status="processing")
        with self.assertRaises(ApiError) as ctx:
            enqueue_highlight_generation_job(
                db=db, workspace_id=self.workspace_id, media_id=self.media_id
            )
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.code, "MEDIA_NOT_READY")

        db = MagicMock()
        db.scalar.side_effect = [self._media(), self._transcript("processing")]
        with self.assertRaises(ApiError) as ctx2:
            enqueue_highlight_generation_job(
                db=db, workspace_id=self.workspace_id, media_id=self.media_id
            )
        self.assertEqual(ctx2.exception.status_code, 422)
        self.assertEqual(ctx2.exception.code, "TRANSCRIPT_NOT_READY")

        db = MagicMock()
        db.scalar.side_effect = [self._media(), None]
        with self.assertRaises(ApiError) as ctx3:
            enqueue_highlight_generation_job(
                db=db, workspace_id=self.workspace_id, media_id=self.media_id
            )
        self.assertEqual(ctx3.exception.code, "TRANSCRIPT_NOT_READY")

    def test_quota_exceeded_rolls_back_job_creation(self) -> None:
        db = MagicMock()
        db.scalar.side_effect = [self._media(), self._transcript("ready"), None]
        error = ApiError(status_code=402, code="QUOTA_EXCEEDED", message="quota exceeded")

        with patch("app.modules.highlights.service.reserve_workspace_quota", side_effect=error):
            with self.assertRaises(ApiError) as ctx:
                enqueue_highlight_generation_job(
                    db=db, workspace_id=self.workspace_id, media_id=self.media_id
                )
        self.assertEqual(ctx.exception.status_code, 402)
        db.rollback.assert_called_once()
        db.commit.assert_not_called()

    def test_retry_creates_new_job_with_unique_reservation_key(self) -> None:
        keys: list[str] = []

        def fake_reserve(db, **kwargs):
            keys.append(kwargs["idempotency_key"])
            return None

        jobs = []
        for _ in range(2):
            db = MagicMock()
            db.scalar.side_effect = [self._media(), self._transcript("ready"), None]
            with patch(
                "app.modules.highlights.service.reserve_workspace_quota",
                side_effect=fake_reserve,
            ):
                jobs.append(
                    enqueue_highlight_generation_job(
                        db=db, workspace_id=self.workspace_id, media_id=self.media_id
                    )
                )
        self.assertNotEqual(jobs[0].id, jobs[1].id)
        self.assertEqual(len(set(keys)), 2)
        self.assertEqual(keys, [f"highlights:reserve:{job.id}" for job in jobs])

    def test_workspace_isolation_blocks_other_workspace(self) -> None:
        db = MagicMock()
        db.scalar.return_value = None

        with self.assertRaises(ApiError) as ctx1:
            enqueue_highlight_generation_job(
                db=db, workspace_id=self.other_workspace_id, media_id=self.media_id
            )
        self.assertEqual(ctx1.exception.status_code, 404)

        with self.assertRaises(ApiError) as ctx2:
            get_workspace_highlight_state(
                db=db, workspace_id=self.other_workspace_id, media_id=self.media_id
            )
        self.assertEqual(ctx2.exception.status_code, 404)

    def test_highlight_state_returns_job_transcript_ready_and_count(self) -> None:
        now = datetime.now(timezone.utc)
        job = ProcessingJob(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            job_type="media.generate_highlights",
            state="succeeded",
            progress=100,
            created_at=now,
        )
        db = MagicMock()
        db.scalar.side_effect = [self._media(), job, self._transcript("ready"), 3]

        got_job, transcript_ready, count = get_workspace_highlight_state(
            db=db, workspace_id=self.workspace_id, media_id=self.media_id
        )
        self.assertIs(got_job, job)
        self.assertTrue(transcript_ready)
        self.assertEqual(count, 3)

        response = HighlightGenerationStateResponse(
            media_id=self.media_id,
            active=False,
            transcript_ready=True,
            highlights_count=count,
            job=None,
        )
        self.assertEqual(response.highlights_count, 3)

    def test_candidate_schema_includes_transcript_association(self) -> None:
        now = datetime.now(timezone.utc)
        transcript_id = uuid4()
        candidate = HighlightCandidate(
            id=uuid4(),
            media_id=self.media_id,
            transcript_id=transcript_id,
            workspace_id=self.workspace_id,
            start_seconds=0.0,
            end_seconds=28.0,
            score=0.75,
            rank=1,
            explanation="Baseline heuristic score 0.75 (baseline_heuristic_v1): strong opening hook.",
            scoring_method="baseline_heuristic_v1",
            features_json={"opening_hook": 0.9},
            created_at=now,
            updated_at=now,
        )
        item = HighlightCandidateItem.model_validate(candidate)
        self.assertEqual(item.transcript_id, transcript_id)

    def test_deleting_media_cancels_active_highlight_job_and_refunds(self) -> None:
        media = self._media()
        job = ProcessingJob(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            job_type="media.generate_highlights",
            state="queued",
            progress=0,
        )
        db = MagicMock()
        db.scalar.return_value = media
        db.scalars.return_value.all.return_value = [job]
        storage = MagicMock()

        with (
            patch(
                "app.modules.media.service.lock_workspace_subscription_for_update",
                return_value=(MagicMock(id=uuid4()), MagicMock(entitlements=[])),
            ),
            patch("app.modules.media.service.record_media_storage_delta"),
            patch("app.modules.media.service.refund_workspace_quota") as refund,
        ):
            delete_workspace_media(
                db=db,
                storage=storage,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
            )

        refund.assert_called_once()
        kwargs = refund.call_args.kwargs
        self.assertEqual(kwargs["feature_key"], "processing_minutes_monthly")
        self.assertEqual(kwargs["amount"], 3)
        self.assertEqual(kwargs["idempotency_key"], f"highlights:refund:{job.id}")
        self.assertEqual(job.state, "cancelled")


if __name__ == "__main__":
    unittest.main()
