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
from app.modules.highlights.models import HighlightCandidate, Transcript, TranscriptSegment
from app.modules.highlights.schemas import (
    HighlightCandidateItem,
    PaginatedHighlightsResponse,
    TranscriptResponse,
)
from app.modules.highlights.service import (
    enqueue_transcription_job,
    get_workspace_transcription_state,
    get_workspace_transcript,
    list_workspace_highlights,
)
from app.modules.media.models import Media, ProcessingJob
from app.modules.media.service import estimate_processing_minutes


class HighlightsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_id = uuid4()
        self.other_workspace_id = uuid4()
        self.user_id = uuid4()
        self.media_id = uuid4()

    def _ready_media(self) -> Media:
        return Media(
            id=self.media_id,
            workspace_id=self.workspace_id,
            owner_user_id=self.user_id,
            title="Demo",
            source_type="upload",
            original_filename="demo.mp4",
            storage_key=f"media/{self.workspace_id}/{self.media_id}.mp4",
            mime_type="video/mp4",
            file_size_bytes=1024,
            audio_codec="aac",
            status="ready",
        )

    def test_duplicate_active_job_is_rejected_without_charging_quota(self) -> None:
        media = self._ready_media()
        active_job = ProcessingJob(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            job_type="media.transcribe",
            state="queued",
            progress=0,
        )
        db = MagicMock()
        db.scalar.side_effect = [media, active_job]

        with patch("app.modules.highlights.service.reserve_workspace_quota") as reserve:
            with self.assertRaises(ApiError) as ctx:
                enqueue_transcription_job(
                    db=db,
                    workspace_id=self.workspace_id,
                    media_id=self.media_id,
                )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, "JOB_ALREADY_ACTIVE")
        reserve.assert_not_called()

    def test_enqueue_reserves_processing_minutes_and_creates_transcribe_job(self) -> None:
        media = self._ready_media()
        media.duration_seconds = 125.0
        db = MagicMock()
        db.scalar.side_effect = [media, None, None]

        with patch("app.modules.highlights.service.reserve_workspace_quota") as reserve:
            job = enqueue_transcription_job(
                db=db,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
            )
        self.assertEqual(job.job_type, "media.transcribe")
        self.assertEqual(job.state, "queued")
        self.assertEqual(job.progress, 0)
        self.assertEqual(job.workspace_id, self.workspace_id)
        db.add.assert_called_once()
        self.assertEqual(db.commit.call_count, 1)
        reserve.assert_called_once()
        kwargs = reserve.call_args.kwargs
        self.assertEqual(kwargs["feature_key"], "processing_minutes_monthly")
        self.assertEqual(kwargs["amount"], 3)
        self.assertEqual(kwargs["idempotency_key"], f"transcription:reserve:{job.id}")

    def test_quota_exceeded_rolls_back_job_creation(self) -> None:
        media = self._ready_media()
        media.duration_seconds = 30.0
        db = MagicMock()
        db.scalar.side_effect = [media, None, None]
        error = ApiError(status_code=402, code="QUOTA_EXCEEDED", message="quota exceeded")

        with patch("app.modules.highlights.service.reserve_workspace_quota", side_effect=error):
            with self.assertRaises(ApiError) as ctx:
                enqueue_transcription_job(
                    db=db,
                    workspace_id=self.workspace_id,
                    media_id=self.media_id,
                )
        self.assertEqual(ctx.exception.status_code, 402)
        db.rollback.assert_called_once()
        db.commit.assert_not_called()

    def test_processing_minute_estimate_rounds_up_with_minimum_one(self) -> None:
        self.assertEqual(estimate_processing_minutes(None), 1)
        self.assertEqual(estimate_processing_minutes(0), 1)
        self.assertEqual(estimate_processing_minutes(0.5), 1)
        self.assertEqual(estimate_processing_minutes(60.0), 1)
        self.assertEqual(estimate_processing_minutes(60.1), 2)

    def test_deleted_or_unready_media_is_rejected_safely(self) -> None:
        db = MagicMock()
        db.scalar.return_value = None
        with self.assertRaises(ApiError) as ctx:
            enqueue_transcription_job(
                db=db,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
            )
        self.assertEqual(ctx.exception.status_code, 404)

        unready = self._ready_media()
        unready.status = "processing"
        db = MagicMock()
        db.scalar.return_value = unready
        with self.assertRaises(ApiError) as ctx2:
            enqueue_transcription_job(
                db=db,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
            )
        self.assertEqual(ctx2.exception.status_code, 422)
        self.assertEqual(ctx2.exception.code, "MEDIA_NOT_READY")

    def test_transcription_state_returns_latest_job_and_transcript(self) -> None:
        media = self._ready_media()
        now = datetime.now(timezone.utc)
        job = ProcessingJob(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            job_type="media.transcribe",
            state="running",
            progress=30,
            created_at=now,
        )
        transcript = Transcript(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            status="processing",
            full_text="",
            provider="faster-whisper",
            created_at=now,
            updated_at=now,
        )
        db = MagicMock()
        db.scalar.side_effect = [media, job, transcript]

        got_job, got_transcript = get_workspace_transcription_state(
            db=db,
            workspace_id=self.workspace_id,
            media_id=self.media_id,
        )
        self.assertIs(got_job, job)
        self.assertIs(got_transcript, transcript)

    def test_workspace_isolation_blocks_other_workspace_access(self) -> None:
        db = MagicMock()
        db.scalar.return_value = None

        with self.assertRaises(ApiError) as ctx1:
            enqueue_transcription_job(
                db=db,
                workspace_id=self.other_workspace_id,
                media_id=self.media_id,
            )
        self.assertEqual(ctx1.exception.status_code, 404)

        with self.assertRaises(ApiError) as ctx2:
            get_workspace_transcript(
                db=db,
                workspace_id=self.other_workspace_id,
                media_id=self.media_id,
            )
        self.assertEqual(ctx2.exception.status_code, 404)

        with self.assertRaises(ApiError) as ctx3:
            list_workspace_highlights(
                db=db,
                workspace_id=self.other_workspace_id,
                media_id=self.media_id,
                page=1,
                page_size=20,
            )
        self.assertEqual(ctx3.exception.status_code, 404)

    def test_transcript_and_highlights_schemas_serialize_cleanly(self) -> None:
        now = datetime.now(timezone.utc)
        transcript_id = uuid4()
        transcript = Transcript(
            id=transcript_id,
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            language="en",
            full_text="Hello world!",
            model_size="base",
            status="ready",
            error_message=None,
            created_at=now,
            updated_at=now,
            segments=[
                TranscriptSegment(
                    id=uuid4(),
                    transcript_id=transcript_id,
                    start_seconds=0.0,
                    end_seconds=2.5,
                    text="Hello world!",
                    sequence_number=0,
                )
            ],
        )
        t_resp = TranscriptResponse.model_validate(transcript)
        self.assertEqual(t_resp.status, "ready")
        self.assertEqual(len(t_resp.segments), 1)

        candidate = HighlightCandidate(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            start_seconds=0.0,
            end_seconds=12.0,
            score=0.8125,
            rank=1,
            explanation="Baseline heuristic score 0.81",
            scoring_method="baseline_heuristic_v1",
            features_json={"speech_density": 0.85},
            created_at=now,
            updated_at=now,
        )
        h_resp = PaginatedHighlightsResponse(
            items=[HighlightCandidateItem.model_validate(candidate)],
            pagination={"page": 1, "page_size": 20, "total_items": 1, "total_pages": 1},
        )
        dumped = h_resp.model_dump(mode="json")
        self.assertEqual(dumped["items"][0]["rank"], 1)
        self.assertEqual(dumped["items"][0]["scoring_method"], "baseline_heuristic_v1")


if __name__ == "__main__":
    unittest.main()
