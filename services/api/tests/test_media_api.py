from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.auth import require_dev_identity
from app.core.config import Settings
from app.core.errors import ApiError
from app.modules.media.models import Media, ProcessingJob
from app.modules.media.schemas import JobStatus, MediaItem, MediaUploadResponse
from app.modules.media.service import get_workspace_job, get_workspace_media, list_workspace_media


class MediaApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_id = uuid4()
        self.user_id = uuid4()

    def test_dev_identity_rejected_outside_development_or_when_disabled(self) -> None:
        prod_settings = Settings(
            app_env="production",
            allow_dev_identity=True,
            dev_workspace_id=self.workspace_id,
            dev_user_id=self.user_id,
        )
        with self.assertRaises(ApiError) as ctx:
            require_dev_identity(x_workspace_id=None, settings=prod_settings)
        self.assertEqual(ctx.exception.status_code, 401)

        disabled_settings = Settings(
            app_env="development",
            allow_dev_identity=False,
            dev_workspace_id=self.workspace_id,
            dev_user_id=self.user_id,
        )
        with self.assertRaises(ApiError) as ctx_disabled:
            require_dev_identity(x_workspace_id=None, settings=disabled_settings)
        self.assertEqual(ctx_disabled.exception.status_code, 401)

    def test_dev_identity_rejects_mismatched_workspace_header(self) -> None:
        dev_settings = Settings(
            app_env="development",
            allow_dev_identity=True,
            dev_workspace_id=self.workspace_id,
            dev_user_id=self.user_id,
        )
        with self.assertRaises(ApiError) as ctx:
            require_dev_identity(x_workspace_id=uuid4(), settings=dev_settings)
        self.assertEqual(ctx.exception.status_code, 403)

        identity = require_dev_identity(x_workspace_id=self.workspace_id, settings=dev_settings)
        self.assertEqual(identity.workspace_id, self.workspace_id)
        self.assertEqual(identity.user_id, self.user_id)

    def test_media_and_job_schema_serialization(self) -> None:
        now = datetime.now(timezone.utc)
        media = Media(
            id=uuid4(),
            workspace_id=self.workspace_id,
            owner_user_id=self.user_id,
            title="Test Video",
            source_type="upload",
            original_filename="test.mp4",
            storage_key=f"media/{self.workspace_id}/{uuid4()}.mp4",
            mime_type="video/mp4",
            file_size_bytes=2048,
            duration_seconds=10.5,
            width=1920,
            height=1080,
            fps=30.0,
            video_codec="h264",
            audio_codec="aac",
            status="ready",
            created_at=now,
            updated_at=now,
        )
        job = ProcessingJob(
            id=uuid4(),
            media_id=media.id,
            workspace_id=self.workspace_id,
            job_type="media.probe",
            state="succeeded",
            progress=100,
            error_message=None,
            created_at=now,
            started_at=now,
            completed_at=now,
        )

        payload = MediaUploadResponse(
            media=MediaItem.model_validate(media),
            job=JobStatus.model_validate(job),
        )
        dumped = payload.model_dump(mode="json")
        self.assertEqual(dumped["media"]["status"], "ready")
        self.assertEqual(dumped["job"]["state"], "succeeded")
        self.assertEqual(dumped["job"]["progress"], 100)

    def test_workspace_scoped_queries_return_404_when_missing(self) -> None:
        db = MagicMock()
        db.scalar.return_value = None

        with self.assertRaises(ApiError) as media_ctx:
            get_workspace_media(db=db, workspace_id=self.workspace_id, media_id=uuid4())
        self.assertEqual(media_ctx.exception.status_code, 404)

        with self.assertRaises(ApiError) as job_ctx:
            get_workspace_job(db=db, workspace_id=self.workspace_id, job_id=uuid4())
        self.assertEqual(job_ctx.exception.status_code, 404)

    def test_workspace_scoped_list_pagination(self) -> None:
        db = MagicMock()
        db.scalar.return_value = 3
        db.scalars.return_value.all.return_value = []

        items, total_items, total_pages = list_workspace_media(
            db=db,
            workspace_id=self.workspace_id,
            page=1,
            page_size=2,
        )
        self.assertEqual(items, [])
        self.assertEqual(total_items, 3)
        self.assertEqual(total_pages, 2)


if __name__ == "__main__":
    unittest.main()
