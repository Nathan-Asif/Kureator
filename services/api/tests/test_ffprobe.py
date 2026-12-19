import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.modules.media.ffprobe import (
    FFprobeTimeoutError,
    FFprobeUnavailableError,
    InvalidMediaError,
    probe_video,
)


class FFprobeTests(unittest.TestCase):
    def test_parses_valid_video_and_audio_streams(self) -> None:
        fake_output = json.dumps(
            {
                "format": {"duration": "12.3456"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 1920,
                        "height": 1080,
                        "avg_frame_rate": "30000/1001",
                    },
                    {
                        "codec_type": "audio",
                        "codec_name": "aac",
                    },
                ],
            }
        )
        completed = subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout=fake_output, stderr=""
        )
        with patch("app.modules.media.ffprobe.subprocess.run", return_value=completed) as mock_run:
            meta = probe_video(Path("sample.mp4"), ffprobe_bin="ffprobe", timeout_seconds=15)

        mock_run.assert_called_once()
        self.assertFalse(mock_run.call_args.kwargs.get("shell", False))
        self.assertEqual(meta.duration_seconds, 12.346)
        self.assertEqual(meta.width, 1920)
        self.assertEqual(meta.height, 1080)
        self.assertEqual(meta.fps, 29.97)
        self.assertEqual(meta.video_codec, "h264")
        self.assertEqual(meta.audio_codec, "aac")

    def test_handles_video_without_audio_stream(self) -> None:
        fake_output = json.dumps(
            {
                "format": {"duration": "5.0"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "vp9",
                        "width": 1280,
                        "height": 720,
                        "r_frame_rate": "60/1",
                    }
                ],
            }
        )
        completed = subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout=fake_output, stderr=""
        )
        with patch("app.modules.media.ffprobe.subprocess.run", return_value=completed):
            meta = probe_video(Path("silent.webm"))

        self.assertIsNone(meta.audio_codec)
        self.assertEqual(meta.fps, 60.0)
        self.assertEqual(meta.video_codec, "vp9")

    def test_rejects_audio_only_or_corrupt_media(self) -> None:
        audio_only = json.dumps(
            {"format": {"duration": "4.0"}, "streams": [{"codec_type": "audio", "codec_name": "mp3"}]}
        )
        completed = subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout=audio_only, stderr=""
        )
        with patch("app.modules.media.ffprobe.subprocess.run", return_value=completed):
            with self.assertRaises(InvalidMediaError):
                probe_video(Path("audio_only.mp4"))

        failed = subprocess.CompletedProcess(
            args=["ffprobe"], returncode=1, stdout="", stderr="Invalid data found"
        )
        with patch("app.modules.media.ffprobe.subprocess.run", return_value=failed):
            with self.assertRaises(InvalidMediaError):
                probe_video(Path("corrupt.mp4"))

    def test_handles_missing_ffprobe_and_timeout(self) -> None:
        with patch("app.modules.media.ffprobe.subprocess.run", side_effect=FileNotFoundError()):
            with self.assertRaises(FFprobeUnavailableError):
                probe_video(Path("video.mp4"))

        with patch(
            "app.modules.media.ffprobe.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="ffprobe", timeout=10),
        ):
            with self.assertRaises(FFprobeTimeoutError):
                probe_video(Path("video.mp4"), timeout_seconds=10)


if __name__ == "__main__":
    unittest.main()
