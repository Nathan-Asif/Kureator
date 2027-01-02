from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from worker.bootstrap import bootstrap_paths  # noqa: E402

bootstrap_paths()

from app.core.config import Settings  # noqa: E402
from app.core.storage import LocalFilesystemStorage  # noqa: E402
from app.modules.clips.models import Clip  # noqa: E402
from app.modules.media.models import Media, ProcessingJob  # noqa: E402
from app.modules.media.ffprobe import probe_video  # noqa: E402
from worker.pipelines.clip_exporter import (  # noqa: E402
    ClipExportRequest,
    ClipExportResult,
    build_export_ffmpeg_command,
    build_export_video_filter,
    render_export_clip,
    sanitize_watermark_text,
)
from worker.pipelines.clip_renderer import ClipRenderError  # noqa: E402
from worker.tasks.export_clip import process_clip_export_job  # noqa: E402


class ClipExportPipelineTests(unittest.TestCase):
    def test_ffmpeg_command_with_audio_and_watermark(self) -> None:
        request = ClipExportRequest(
            input_path=Path("input.mp4"),
            output_path=Path("out.mp4"),
            start_seconds=5.0,
            end_seconds=12.5,
            width=1280,
            height=720,
            has_audio=True,
            watermark=True,
            watermark_text="Kureator",
            crf=20,
            preset="fast",
        )
        cmd = build_export_ffmpeg_command(request, target_output_path=Path("out.part.mp4"))
        self.assertIsInstance(cmd, list)
        self.assertEqual(cmd[0], "ffmpeg")
        self.assertIn("-ss", cmd)
        self.assertIn("5.000", cmd)
        self.assertIn("-t", cmd)
        self.assertIn("7.500", cmd)
        self.assertIn("-map", cmd)
        self.assertIn("0:a:0?", cmd)
        vf = cmd[cmd.index("-vf") + 1]
        self.assertIn("scale=1280:720:flags=lanczos", vf)
        self.assertIn("setsar=1", vf)
        self.assertIn("drawtext=", vf)
        self.assertIn("text='Kureator'", vf)
        self.assertIn("libx264", cmd)
        self.assertIn("aac", cmd)
        self.assertIn("+faststart", cmd)

    def test_ffmpeg_command_without_audio_and_without_watermark(self) -> None:
        request = ClipExportRequest(
            input_path=Path("input.mp4"),
            output_path=Path("out.mp4"),
            start_seconds=0.0,
            end_seconds=4.0,
            width=1920,
            height=1080,
            has_audio=False,
            watermark=False,
        )
        cmd = build_export_ffmpeg_command(request, target_output_path=Path("out.part.mp4"))
        self.assertIn("-an", cmd)
        self.assertNotIn("-c:a", cmd)
        self.assertNotIn("0:a:0?", cmd)
        vf = cmd[cmd.index("-vf") + 1]
        self.assertNotIn("drawtext", vf)

    def test_watermark_sanitization_blocks_filter_injection(self) -> None:
        self.assertEqual(sanitize_watermark_text("Kureator: evil='x',drawtext"), "Kureator evilxdrawtext")
        self.assertEqual(sanitize_watermark_text("   "), "Kureator")
        vf = build_export_video_filter(640, 360, watermark=True, watermark_text="Bad:text,drawbox")
        self.assertNotIn(",drawbox", vf)

    def test_render_cleans_partial_output_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "source.mp4"
            source.write_bytes(b"fake")
            output = root / "clips" / "out.mp4"

            def _failing(cmd, **_kwargs):
                part = Path(cmd[-1])
                part.parent.mkdir(parents=True, exist_ok=True)
                part.write_bytes(b"partial")
                return subprocess.CompletedProcess(
                    args=cmd,
                    returncode=1,
                    stderr=f"Error opening {root}\\secret.mp4: bad data",
                )

            with patch("worker.pipelines.clip_exporter.subprocess.run", side_effect=_failing):
                with self.assertRaises(ClipRenderError) as ctx:
                    render_export_clip(
                        ClipExportRequest(
                            input_path=source,
                            output_path=output,
                            start_seconds=0.0,
                            end_seconds=3.0,
                            width=320,
                            height=180,
                        )
                    )
            self.assertNotIn(str(root), str(ctx.exception))
            self.assertFalse(output.exists())
            self.assertFalse(output.with_name("out.part.mp4").exists())

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"),
        "Host FFmpeg/FFprobe not available",
    )
    def test_real_ffmpeg_render_with_and_without_audio(self) -> None:
        ffmpeg = shutil.which("ffmpeg")
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)

            # Source with audio (2 seconds, 640x360).
            audio_source = root / "with_audio.mp4"
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=blue:s=640x360:r=25:d=2",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=2",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(audio_source),
                ],
                capture_output=True,
                check=True,
            )
            out_audio = root / "out_audio.mp4"
            result = render_export_clip(
                ClipExportRequest(
                    input_path=audio_source,
                    output_path=out_audio,
                    start_seconds=0.25,
                    end_seconds=1.25,
                    width=320,
                    height=180,
                    has_audio=True,
                    watermark=True,
                    ffmpeg_bin=ffmpeg,
                )
            )
            self.assertTrue(out_audio.exists())
            self.assertGreater(result.file_size_bytes, 0)
            self.assertTrue(result.watermark_applied)
            meta_audio = probe_video(out_audio, ffprobe_bin=shutil.which("ffprobe"))
            self.assertAlmostEqual(meta_audio.duration_seconds or 0.0, 1.0, delta=0.25)
            self.assertEqual((meta_audio.width, meta_audio.height), (320, 180))
            self.assertEqual(meta_audio.video_codec, "h264")
            self.assertEqual(meta_audio.audio_codec, "aac")

            # Silent source.
            silent_source = root / "silent.mp4"
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=green:s=640x360:r=25:d=2",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(silent_source),
                ],
                capture_output=True,
                check=True,
            )
            out_silent = root / "out_silent.mp4"
            render_export_clip(
                ClipExportRequest(
                    input_path=silent_source,
                    output_path=out_silent,
                    start_seconds=0.0,
                    end_seconds=1.0,
                    width=320,
                    height=180,
                    has_audio=False,
                    watermark=False,
                    ffmpeg_bin=ffmpeg,
                )
            )
            meta_silent = probe_video(out_silent, ffprobe_bin=shutil.which("ffprobe"))
            self.assertEqual(meta_silent.video_codec, "h264")
            self.assertIsNone(meta_silent.audio_codec)
            self.assertAlmostEqual(meta_silent.duration_seconds or 0.0, 1.0, delta=0.25)


class ClipExportTaskTests(unittest.TestCase):
    def _setup(self, tmp_dir: str):
        storage = LocalFilesystemStorage(tmp_dir)
        workspace_id = uuid4()
        media_id = uuid4()
        clip_id = uuid4()
        job_id = uuid4()
        src_key = f"media/{workspace_id}/{media_id}.mp4"
        src_path = storage.resolve_path(src_key)
        src_path.parent.mkdir(parents=True, exist_ok=True)
        src_path.write_bytes(b"source")

        media = Media(
            id=media_id,
            workspace_id=workspace_id,
            owner_user_id=uuid4(),
            title="Test",
            source_type="upload",
            original_filename="test.mp4",
            storage_key=src_key,
            mime_type="video/mp4",
            file_size_bytes=6,
            duration_seconds=30.0,
            width=1920,
            height=1080,
            audio_codec="aac",
            status="ready",
        )
        job = ProcessingJob(
            id=job_id,
            media_id=media_id,
            workspace_id=workspace_id,
            job_type="clip.export",
            state="running",
            progress=5,
        )
        clip = Clip(
            id=clip_id,
            workspace_id=workspace_id,
            media_id=media_id,
            render_job_id=job_id,
            title="Export Clip",
            start_seconds=2.0,
            end_seconds=10.0,
            width=1280,
            height=720,
            duration_seconds=8.0,
            status="queued",
            render_config_json={
                "mode": "highlight_export",
                "watermark": True,
                "watermark_text": "Kureator",
            },
        )
        return storage, media, job, clip, Settings(storage_root=tmp_dir)

    def test_success_marks_clip_ready_and_finalizes_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            storage, media, job, clip, settings = self._setup(tmp_dir)
            db = MagicMock()
            db.scalar.side_effect = [clip, media, job, clip]
            result = ClipExportResult(
                output_path=Path(tmp_dir) / "out.mp4",
                duration_seconds=8.0,
                width=1280,
                height=720,
                file_size_bytes=1234,
                watermark_applied=True,
            )
            output_key = f"clips/{job.workspace_id}/{clip.id}.mp4"
            out_path = storage.resolve_path(output_key)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"rendered")

            with (
                patch("worker.tasks.export_clip.render_export_clip", return_value=result),
                patch("worker.tasks.export_clip.finalize_workspace_quota") as finalize,
                patch("worker.tasks.export_clip.refund_workspace_quota") as refund,
            ):
                process_clip_export_job(db=db, job=job, storage=storage, settings=settings)

            self.assertEqual(clip.status, "ready")
            self.assertEqual(clip.storage_key, output_key)
            self.assertEqual(job.state, "succeeded")
            self.assertEqual(job.progress, 100)
            self.assertTrue(clip.render_config_json["watermark_applied"])
            finalize.assert_called_once()
            kwargs = finalize.call_args.kwargs
            self.assertEqual(kwargs["feature_key"], "clip_exports_monthly")
            self.assertEqual(kwargs["idempotency_key"], f"clip_export:finalize:{job.id}")
            refund.assert_not_called()

    def test_failure_cleans_output_and_refunds_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            storage, media, job, clip, settings = self._setup(tmp_dir)
            db = MagicMock()
            # Initial lookups + failure refetch of job/clip.
            db.scalar.side_effect = [clip, media, job, clip]

            with (
                patch(
                    "worker.tasks.export_clip.render_export_clip",
                    side_effect=ClipRenderError("FFmpeg render failed"),
                ),
                patch("worker.tasks.export_clip.finalize_workspace_quota") as finalize,
                patch("worker.tasks.export_clip.refund_workspace_quota") as refund,
            ):
                process_clip_export_job(db=db, job=job, storage=storage, settings=settings)

            self.assertEqual(clip.status, "failed")
            self.assertIsNone(clip.storage_key)
            self.assertEqual(job.state, "failed")
            self.assertIn("FFmpeg render failed", job.error_message)
            finalize.assert_not_called()
            refund.assert_called_once()
            kwargs = refund.call_args.kwargs
            self.assertEqual(kwargs["feature_key"], "clip_exports_monthly")
            self.assertEqual(kwargs["amount"], 1)
            self.assertEqual(kwargs["idempotency_key"], f"clip_export:refund:{job.id}")

    def test_cancelled_race_discards_output_without_publishing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            storage, media, job, clip, settings = self._setup(tmp_dir)
            cancelled_job = ProcessingJob(
                id=job.id,
                media_id=job.media_id,
                workspace_id=job.workspace_id,
                job_type="clip.export",
                state="cancelled",
                progress=5,
            )
            db = MagicMock()
            db.scalar.side_effect = [clip, media, cancelled_job, clip]
            output_key = f"clips/{job.workspace_id}/{clip.id}.mp4"
            out_path = storage.resolve_path(output_key)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"rendered")
            result = ClipExportResult(
                output_path=out_path,
                duration_seconds=8.0,
                width=1280,
                height=720,
                file_size_bytes=8,
                watermark_applied=True,
            )

            with (
                patch("worker.tasks.export_clip.render_export_clip", return_value=result),
                patch("worker.tasks.export_clip.finalize_workspace_quota") as finalize,
                patch("worker.tasks.export_clip.refund_workspace_quota") as refund,
            ):
                process_clip_export_job(db=db, job=job, storage=storage, settings=settings)

            self.assertNotEqual(clip.status, "ready")
            self.assertIsNone(clip.storage_key)
            self.assertFalse(out_path.exists())
            finalize.assert_not_called()
            refund.assert_not_called()

    def test_missing_media_fails_and_refunds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            storage, _media, job, clip, settings = self._setup(tmp_dir)
            db = MagicMock()
            # clip lookup, media lookup None, then failure refetch job/clip
            db.scalar.side_effect = [clip, None, job, clip]
            with patch("worker.tasks.export_clip.refund_workspace_quota") as refund:
                process_clip_export_job(db=db, job=job, storage=storage, settings=settings)
            self.assertEqual(job.state, "failed")
            self.assertIn("media", job.error_message.lower())
            refund.assert_called_once()
            self.assertEqual(
                refund.call_args.kwargs["idempotency_key"], f"clip_export:refund:{job.id}"
            )


if __name__ == "__main__":
    unittest.main()
