import io
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import uuid4

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.storage import (
    FileTooLargeError,
    LocalFilesystemStorage,
    StorageValidationError,
    sanitize_filename,
)


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.storage = LocalFilesystemStorage(self.tmpdir.name)
        self.workspace_id = uuid4()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_sanitize_filename_strips_paths_and_unsafe_chars(self) -> None:
        self.assertEqual(sanitize_filename("../../evil\\path/my video?.mp4"), "my video_.mp4")
        self.assertEqual(sanitize_filename("   "), "video")

    def test_rejects_disallowed_extension(self) -> None:
        stream = io.BytesIO(b"not a video")
        with self.assertRaises(StorageValidationError):
            self.storage.save_stream(
                workspace_id=self.workspace_id,
                stream=stream,
                original_filename="script.exe",
                content_type="application/octet-stream",
                max_size_bytes=1024,
            )

    def test_rejects_disallowed_mime_type(self) -> None:
        stream = io.BytesIO(b"fake data")
        with self.assertRaises(StorageValidationError):
            self.storage.save_stream(
                workspace_id=self.workspace_id,
                stream=stream,
                original_filename="clip.mp4",
                content_type="text/html",
                max_size_bytes=1024,
            )

    def test_rejects_oversized_upload_and_deletes_partial_file(self) -> None:
        stream = io.BytesIO(b"0123456789" * 10)
        with self.assertRaises(FileTooLargeError):
            self.storage.save_stream(
                workspace_id=self.workspace_id,
                stream=stream,
                original_filename="big.mp4",
                content_type="video/mp4",
                max_size_bytes=32,
            )
        media_dir = Path(self.tmpdir.name) / "media" / str(self.workspace_id)
        remaining = list(media_dir.glob("*")) if media_dir.exists() else []
        self.assertEqual(remaining, [])

    def test_prevents_path_traversal(self) -> None:
        with self.assertRaises(StorageValidationError):
            self.storage.resolve_path("../outside.mp4")
        with self.assertRaises(StorageValidationError):
            self.storage.resolve_path("media/../../outside.mp4")
        with self.assertRaises(StorageValidationError):
            self.storage.resolve_path("bad\x00key.mp4")

    def test_saves_valid_video_with_uuid_key(self) -> None:
        payload = b"ftypmp42" + b"\x00" * 64
        stored = self.storage.save_stream(
            workspace_id=self.workspace_id,
            stream=io.BytesIO(payload),
            original_filename="../folder/demo.mp4",
            content_type="video/mp4",
            max_size_bytes=1024,
        )
        self.assertTrue(stored.storage_key.startswith(f"media/{self.workspace_id}/"))
        self.assertTrue(stored.storage_key.endswith(".mp4"))
        self.assertEqual(stored.sanitized_filename, "demo.mp4")
        self.assertEqual(stored.file_size_bytes, len(payload))
        self.assertTrue(self.storage.resolve_path(stored.storage_key).exists())


if __name__ == "__main__":
    unittest.main()
