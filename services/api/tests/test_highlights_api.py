from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock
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
    get_workspace_transcript,
    list_workspace_highlights,
)
from app.modules.media.models import Media, ProcessingJob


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

    def test_duplicate_active_job_is_rejected(self) -> None:
        media = self._ready_media()
        active_job = ProcessingJob(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            job_type="media.transcribe_and_highlight",
            state="queued",
            progress=0,
        )
        db = MagicMock()
        db.scalar.side_effect = [media, active_job]

        with self.assertRaises(ApiError) as ctx:
            enqueue_transcription_job(
                db=db,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
            )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, "JOB_ALREADY_ACTIVE")

    def test_enqueue_transcription_job_succeeds_when_ready_and_no_active_job(self) -> None:
        media = self._ready_media()
        db = MagicMock()
        db.scalar.side_effect = [media, None, None]

        job = enqueue_transcription_job(
            db=db,
            workspace_id=self.workspace_id,
            media_id=self.media_id,
        )
        self.assertEqual(job.job_type, "media.transcribe_and_highlight")
        self.assertEqual(job.state, "queued")
        self.assertEqual(job.progress, 0)
        self.assertEqual(job.workspace_id, self.workspace_id)
        db.add.assert_called_once()
        db.commit.assert_called_once()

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
