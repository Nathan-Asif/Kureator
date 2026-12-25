from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi.testclient import TestClient

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.auth import AuthContext, DevIdentity, require_auth_context, require_dev_identity  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.core.errors import ApiError  # noqa: E402
from app.core.storage import LocalFilesystemStorage  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.clips.models import Clip  # noqa: E402
from app.modules.clips.router import get_storage_provider  # noqa: E402
from app.modules.clips.schemas import ClipCreateRequest  # noqa: E402
from app.modules.clips.service import (  # noqa: E402
    InvalidByteRangeError,
    create_clip_render_job,
    get_workspace_clip,
    parse_byte_range,
)
from app.modules.highlights.models import HighlightCandidate  # noqa: E402
from app.modules.media.models import Media  # noqa: E402


class ClipsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_id = uuid4()
        self.other_workspace_id = uuid4()
        self.user_id = uuid4()
        self.media_id = uuid4()
        self.settings = Settings(app_env="development")

    def _ready_media(self, duration_seconds: float = 60.0) -> Media:
        return Media(
            id=self.media_id,
            workspace_id=self.workspace_id,
            owner_user_id=self.user_id,
            title="Creator Livestream",
            source_type="upload",
            original_filename="stream.mp4",
            storage_key=f"media/{self.workspace_id}/{self.media_id}.mp4",
            mime_type="video/mp4",
            file_size_bytes=4096,
            duration_seconds=duration_seconds,
            width=1920,
            height=1080,
            audio_codec="aac",
            status="ready",
        )

    def _highlight(self, start: float = 10.0, end: float = 25.0) -> HighlightCandidate:
        return HighlightCandidate(
            id=uuid4(),
            media_id=self.media_id,
            workspace_id=self.workspace_id,
            start_seconds=start,
            end_seconds=end,
            score=0.91,
            rank=1,
            explanation="Strong hook",
            scoring_method="baseline_heuristic_v1",
            features_json={},
        )

    def test_clip_range_validation_rejects_invalid_bounds_and_missing_range(self) -> None:
        media = self._ready_media(duration_seconds=30.0)

        # Missing both highlight_candidate_id and explicit timestamps
        db = MagicMock()
        db.scalar.return_value = media
        with self.assertRaises(ApiError) as ctx:
            create_clip_render_job(
                db=db,
                settings=self.settings,
                workspace_id=self.workspace_id,
                payload=ClipCreateRequest(media_id=self.media_id),
            )
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.code, "INVALID_CLIP_RANGE")

        # end_seconds <= start_seconds
        db = MagicMock()
        db.scalar.return_value = media
        with self.assertRaises(ApiError) as ctx:
            create_clip_render_job(
                db=db,
                settings=self.settings,
                workspace_id=self.workspace_id,
                payload=ClipCreateRequest(
                    media_id=self.media_id,
                    start_seconds=15.0,
                    end_seconds=10.0,
                ),
            )
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.code, "INVALID_CLIP_RANGE")

        # Exceeds media duration
        db = MagicMock()
        db.scalar.return_value = media
        with self.assertRaises(ApiError) as ctx:
            create_clip_render_job(
                db=db,
                settings=self.settings,
                workspace_id=self.workspace_id,
                payload=ClipCreateRequest(
                    media_id=self.media_id,
                    start_seconds=5.0,
                    end_seconds=45.0,
                ),
            )
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.code, "INVALID_CLIP_RANGE")

    def test_highlight_ownership_and_workspace_isolation(self) -> None:
        media = self._ready_media()
        db = MagicMock()
        # First scalar returns media, second scalar (highlight in workspace+media) returns None
        db.scalar.side_effect = [media, None]

        with self.assertRaises(ApiError) as ctx:
            create_clip_render_job(
                db=db,
                settings=self.settings,
                workspace_id=self.workspace_id,
                payload=ClipCreateRequest(
                    media_id=self.media_id,
                    highlight_candidate_id=uuid4(),
                ),
            )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.code, "RESOURCE_NOT_FOUND")

        # Workspace isolation on clip lookup
        db_clip = MagicMock()
        db_clip.scalar.return_value = None
        with self.assertRaises(ApiError) as ctx2:
            get_workspace_clip(db=db_clip, workspace_id=self.other_workspace_id, clip_id=uuid4())
        self.assertEqual(ctx2.exception.status_code, 404)

    def test_duplicate_active_render_is_rejected(self) -> None:
        media = self._ready_media()
        highlight = self._highlight()
        active_clip = Clip(
            id=uuid4(),
            workspace_id=self.workspace_id,
            media_id=self.media_id,
            highlight_candidate_id=highlight.id,
            render_job_id=uuid4(),
            title="Existing",
            start_seconds=10.0,
            end_seconds=25.0,
            width=1080,
            height=1920,
            duration_seconds=15.0,
            status="rendering",
            render_config_json={},
        )
        db = MagicMock()
        db.scalar.side_effect = [media, highlight, active_clip]

        with self.assertRaises(ApiError) as ctx:
            create_clip_render_job(
                db=db,
                settings=self.settings,
                workspace_id=self.workspace_id,
                payload=ClipCreateRequest(
                    media_id=self.media_id,
                    highlight_candidate_id=highlight.id,
                ),
            )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, "CLIP_RENDER_ALREADY_ACTIVE")

    def test_create_clip_from_highlight_queues_job_and_clip(self) -> None:
        media = self._ready_media(duration_seconds=60.0)
        highlight = self._highlight(start=12.0, end=32.0)

        db = MagicMock()
        db.scalar.side_effect = [media, highlight, None]

        def _assign_ids(obj):
            if getattr(obj, "id", None) is None:
                obj.id = uuid4()

        db.add.side_effect = _assign_ids

        clip, job = create_clip_render_job(
            db=db,
            settings=self.settings,
            workspace_id=self.workspace_id,
            payload=ClipCreateRequest(
                media_id=self.media_id,
                highlight_candidate_id=highlight.id,
            ),
        )

        self.assertEqual(clip.status, "queued")
        self.assertEqual(clip.start_seconds, 12.0)
        self.assertEqual(clip.end_seconds, 32.0)
        self.assertEqual(clip.duration_seconds, 20.0)
        self.assertEqual(clip.width, 1080)
        self.assertEqual(clip.height, 1920)
        self.assertEqual(job.job_type, "clip.render")
        self.assertEqual(job.state, "queued")
        self.assertEqual(clip.render_job_id, job.id)
        db.commit.assert_called_once()

    def test_parse_byte_range_cases(self) -> None:
        self.assertEqual(parse_byte_range("bytes=0-9", 100), (0, 9))
        self.assertEqual(parse_byte_range("bytes=50-", 100), (50, 99))
        self.assertEqual(parse_byte_range("bytes=-10", 100), (90, 99))
        self.assertEqual(parse_byte_range("bytes=0-500", 100), (0, 99))

        for bad in ("bytes=100-110", "bytes=20-10", "bytes=0-1,2-3", "items=0-5", "bytes=-0"):
            with self.assertRaises(InvalidByteRangeError):
                parse_byte_range(bad, 100)

    def test_preview_byte_range_and_download_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            storage = LocalFilesystemStorage(tmp_dir)
            clip_id = uuid4()
            storage_key = f"clips/{self.workspace_id}/{clip_id}.mp4"
            clip_path = storage.resolve_path(storage_key)
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            payload_bytes = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            clip_path.write_bytes(payload_bytes)

            now = datetime.now(timezone.utc)
            ready_clip = Clip(
                id=clip_id,
                workspace_id=self.workspace_id,
                media_id=self.media_id,
                highlight_candidate_id=None,
                render_job_id=uuid4(),
                title="My Vertical Clip",
                start_seconds=0.0,
                end_seconds=10.0,
                storage_key=storage_key,
                width=1080,
                height=1920,
                duration_seconds=10.0,
                status="ready",
                render_config_json={"captions_applied": True},
                created_at=now,
                updated_at=now,
            )

            db = MagicMock()
            db.scalar.return_value = ready_clip

            app.dependency_overrides[require_dev_identity] = lambda: DevIdentity(
                workspace_id=self.workspace_id,
                user_id=self.user_id,
            )
            app.dependency_overrides[require_auth_context] = lambda: AuthContext(
                user_id=self.user_id,
                workspace_id=self.workspace_id,
                platform_role="creator",
                workspace_role="owner",
                auth_method="development",
            )
            app.dependency_overrides[get_db] = lambda: db
            app.dependency_overrides[get_storage_provider] = lambda: storage

            try:
                client = TestClient(app)

                # Preview with byte range -> 206 Partial Content
                resp_206 = client.get(
                    f"/api/v1/clips/{clip_id}/preview",
                    headers={"Range": "bytes=4-13"},
                )
                self.assertEqual(resp_206.status_code, 206)
                self.assertEqual(resp_206.content, payload_bytes[4:14])
                self.assertEqual(resp_206.headers["content-range"], f"bytes 4-13/{len(payload_bytes)}")
                self.assertEqual(resp_206.headers["accept-ranges"], "bytes")
                self.assertEqual(resp_206.headers["content-length"], "10")

                # Preview with invalid range -> 416
                resp_416 = client.get(
                    f"/api/v1/clips/{clip_id}/preview",
                    headers={"Range": "bytes=999-1000"},
                )
                self.assertEqual(resp_416.status_code, 416)
                self.assertEqual(resp_416.headers["content-range"], f"bytes */{len(payload_bytes)}")

                # Download -> 200 attachment
                resp_dl = client.get(f"/api/v1/clips/{clip_id}/download")
                self.assertEqual(resp_dl.status_code, 200)
                self.assertEqual(resp_dl.content, payload_bytes)
                self.assertIn("attachment;", resp_dl.headers["content-disposition"])
                self.assertEqual(resp_dl.headers["content-type"], "video/mp4")

                # Unauthorized workspace -> 404
                db.scalar.return_value = None
                resp_other = client.get(f"/api/v1/clips/{clip_id}/download")
                self.assertEqual(resp_other.status_code, 404)
            finally:
                app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
