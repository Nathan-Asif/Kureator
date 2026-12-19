from dataclasses import dataclass
from pathlib import Path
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
from app.modules.highlights.models import Transcript, TranscriptSegment  # noqa: E402
from app.modules.media.models import Media, ProcessingJob  # noqa: E402
from worker.pipelines.captions import (  # noqa: E402
    CaptionCue,
    CaptionStyle,
    build_caption_cues,
    escape_ass_text,
    escape_ffmpeg_filter_path,
    format_ass_timestamp,
    render_ass_subtitles,
)
from worker.pipelines.clip_renderer import (  # noqa: E402
    ClipRenderError,
    ClipRenderRequest,
    build_ffmpeg_command,
    render_vertical_clip,
)
from worker.tasks.render_clip import process_clip_render_job  # noqa: E402


@dataclass
class _Seg:
    start_seconds: float
    end_seconds: float
    text: str


class ClipRenderingTests(unittest.TestCase):
    def test_caption_timestamp_conversion_and_bounds_clipping(self) -> None:
        segments = [
            _Seg(2.0, 8.0, "Before clip"),
            _Seg(8.0, 12.5, "Starts before clip boundary"),
            _Seg(13.0, 17.0, "Inside clip"),
            _Seg(18.0, 25.0, "Crosses end boundary"),
            _Seg(25.0, 30.0, "After clip"),
        ]

        cues = build_caption_cues(
            segments=segments,
            clip_start_seconds=10.0,
            clip_end_seconds=20.0,
            max_chars_per_line=40,
            max_lines=2,
        )

        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0].start_seconds, 0.0)
        self.assertEqual(cues[0].end_seconds, 2.5)
        self.assertEqual(cues[1].start_seconds, 3.0)
        self.assertEqual(cues[1].end_seconds, 7.0)
        self.assertEqual(cues[2].start_seconds, 8.0)
        self.assertEqual(cues[2].end_seconds, 10.0)

    def test_ass_escaping_and_formatting(self) -> None:
        self.assertEqual(format_ass_timestamp(0.0), "0:00:00.00")
        self.assertEqual(format_ass_timestamp(65.432), "0:01:05.43")
        self.assertEqual(escape_ass_text(r"Hello {world}\test\nnext"), r"Hello \{world\}\\test\\nnext")

        ass_doc = render_ass_subtitles(
            cues=[CaptionCue(start_seconds=0.5, end_seconds=2.5, text="Line one\nLine two {ok}")],
            style=CaptionStyle(),
        )
        self.assertIn("PlayResX: 1080", ass_doc)
        self.assertIn("PlayResY: 1920", ass_doc)
        self.assertIn(r"Dialogue: 0,0:00:00.50,0:00:02.50,Default,,0,0,0,,Line one\NLine two \{ok\}", ass_doc)

        escaped_win = escape_ffmpeg_filter_path(Path("C:/tmp/test:sub's.ass"))
        self.assertIn("\\:", escaped_win)
        self.assertIn("\\'", escaped_win)

    def test_ffmpeg_command_generation_with_and_without_audio(self) -> None:
        req_audio = ClipRenderRequest(
            input_path=Path("input.mp4"),
            output_path=Path("out.mp4"),
            start_seconds=10.0,
            end_seconds=25.0,
            has_audio=True,
            ass_subtitle_path=Path("captions.ass"),
            crf=21,
            preset="fast",
        )
        cmd_audio = build_ffmpeg_command(req_audio, target_output_path=Path("out.part.mp4"))

        self.assertEqual(cmd_audio[0], "ffmpeg")
        self.assertIn("-ss", cmd_audio)
        self.assertIn("10.000", cmd_audio)
        self.assertIn("-t", cmd_audio)
        self.assertIn("15.000", cmd_audio)
        vf_index = cmd_audio.index("-vf") + 1
        self.assertIn("scale=1080:1920:force_original_aspect_ratio=increase", cmd_audio[vf_index])
        self.assertIn("crop=1080:1920", cmd_audio[vf_index])
        self.assertIn("ass='", cmd_audio[vf_index])
        self.assertIn("-c:a", cmd_audio)
        self.assertIn("aac", cmd_audio)
        self.assertIn("+faststart", cmd_audio)

        req_silent = ClipRenderRequest(
            input_path=Path("input.mp4"),
            output_path=Path("out.mp4"),
            start_seconds=0.0,
            end_seconds=5.0,
            has_audio=False,
        )
        cmd_silent = build_ffmpeg_command(req_silent, target_output_path=Path("out.part.mp4"))
        self.assertIn("-an", cmd_silent)
        self.assertNotIn("-c:a", cmd_silent)

    def test_render_vertical_clip_cleans_partial_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            input_mp4 = root / "source.mp4"
            input_mp4.write_bytes(b"fake-video")
            output_mp4 = root / "clips" / "out.mp4"

            def _failing_ffmpeg(cmd, **_kwargs):
                part_path = Path(cmd[-1])
                part_path.parent.mkdir(parents=True, exist_ok=True)
                part_path.write_bytes(b"partial")
                return subprocess.CompletedProcess(
                    args=cmd,
                    returncode=1,
                    stderr=f"Error opening {root}\\secret.mp4: Invalid data",
                )

            with patch("worker.pipelines.clip_renderer.subprocess.run", side_effect=_failing_ffmpeg):
                with self.assertRaises(ClipRenderError) as ctx:
                    render_vertical_clip(
                        ClipRenderRequest(
                            input_path=input_mp4,
                            output_path=output_mp4,
                            start_seconds=0.0,
                            end_seconds=5.0,
                        ),
                        ass_content="[Script Info]\n",
                    )

            self.assertNotIn(str(root), str(ctx.exception))
            self.assertFalse(output_mp4.exists())
            self.assertFalse(output_mp4.with_name("out.part.mp4").exists())

    def test_worker_clip_render_success_without_transcript_and_failure_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            storage = LocalFilesystemStorage(tmp_dir)
            workspace_id = uuid4()
            media_id = uuid4()
            clip_id = uuid4()
            job_id = uuid4()

            src_key = f"media/{workspace_id}/{media_id}.mp4"
            src_path = storage.resolve_path(src_key)
            src_path.parent.mkdir(parents=True, exist_ok=True)
            src_path.write_bytes(b"source-mp4-bytes")

            media = Media(
                id=media_id,
                workspace_id=workspace_id,
                owner_user_id=uuid4(),
                title="Test",
                source_type="upload",
                original_filename="test.mp4",
                storage_key=src_key,
                mime_type="video/mp4",
                file_size_bytes=16,
                duration_seconds=30.0,
                audio_codec=None,  # test no-audio input
                status="ready",
            )
            job = ProcessingJob(
                id=job_id,
                media_id=media_id,
                workspace_id=workspace_id,
                job_type="clip.render",
                state="running",
                progress=5,
            )
            clip = Clip(
                id=clip_id,
                workspace_id=workspace_id,
                media_id=media_id,
                render_job_id=job_id,
                title="Silent Clip",
                start_seconds=2.0,
                end_seconds=10.0,
                width=1080,
                height=1920,
                duration_seconds=8.0,
                status="queued",
                render_config_json={"captions": {"enabled": True}},
            )

            db = MagicMock()
            # Queries: clip, media, transcript (None -> render without captions)
            db.scalar.side_effect = [clip, media, None]
            settings = Settings(storage_root=tmp_dir)

            def _success_ffmpeg(cmd, **_kwargs):
                part_path = Path(cmd[-1])
                part_path.parent.mkdir(parents=True, exist_ok=True)
                part_path.write_bytes(b"rendered-mp4-data")
                return subprocess.CompletedProcess(args=cmd, returncode=0, stderr="")

            with patch("worker.pipelines.clip_renderer.subprocess.run", side_effect=_success_ffmpeg):
                process_clip_render_job(db=db, job=job, storage=storage, settings=settings)

            self.assertEqual(clip.status, "ready")
            self.assertEqual(job.state, "succeeded")
            self.assertEqual(job.progress, 100)
            self.assertFalse(clip.render_config_json["captions_applied"])
            self.assertEqual(clip.render_config_json["caption_reason"], "no_transcript")
            self.assertFalse(clip.render_config_json["has_audio"])
            self.assertTrue(storage.resolve_path(clip.storage_key).exists())

            # Now verify failure transition when FFmpeg fails
            clip2 = Clip(
                id=uuid4(),
                workspace_id=workspace_id,
                media_id=media_id,
                render_job_id=job_id,
                title="Failing Clip",
                start_seconds=2.0,
                end_seconds=10.0,
                width=1080,
                height=1920,
                duration_seconds=8.0,
                status="queued",
                render_config_json={"captions": {"enabled": True}},
            )
            transcript = Transcript(
                id=uuid4(),
                media_id=media_id,
                workspace_id=workspace_id,
                status="ready",
                full_text="Hello world",
                segments=[
                    TranscriptSegment(
                        transcript_id=uuid4(),
                        start_seconds=3.0,
                        end_seconds=5.0,
                        text="Hello world",
                        sequence_number=0,
                    )
                ],
            )
            db_fail = MagicMock()
            db_fail.scalar.side_effect = [clip2, media, transcript, job, clip2]

            with patch(
                "worker.pipelines.clip_renderer.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="ffmpeg", timeout=300),
            ):
                process_clip_render_job(db=db_fail, job=job, storage=storage, settings=settings)

            self.assertEqual(clip2.status, "failed")
            self.assertIsNone(clip2.storage_key)
            self.assertEqual(job.state, "failed")
            self.assertIn("timed out", job.error_message)


if __name__ == "__main__":
    unittest.main()
