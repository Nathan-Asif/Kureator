from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from worker.bootstrap import bootstrap_paths

bootstrap_paths()

from uuid import uuid4  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.modules.highlights.models import Transcript, TranscriptSegment  # noqa: E402
from app.modules.media.models import Media, ProcessingJob  # noqa: E402
from worker.pipelines.transcribe import (  # noqa: E402
    MissingAudioError,
    TranscriptionFailedError,
    TranscriptionResult,
    TranscribedSegment,
    extract_audio_track,
)
from worker.tasks.transcribe_media import process_transcribe_job  # noqa: E402


class _FakeProvider:
    name = "local-test-provider"

    def __init__(self, result=None, error: Exception | None = None) -> None:
        self._result = result
        self._error = error
        self.calls = []

    def transcribe(self, file_path, **kwargs):
        self.calls.append((file_path, kwargs))
        if self._error is not None:
            raise self._error
        return self._result


def _media(audio_codec: str | None = "aac") -> Media:
    return Media(
        id=uuid4(),
        workspace_id=uuid4(),
        owner_user_id=uuid4(),
        title="Lecture",
        source_type="upload",
        original_filename="lecture.mp4",
        storage_key="media/ws/lecture.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        duration_seconds=95.0,
        audio_codec=audio_codec,
        status="ready",
    )


def _job(media: Media) -> ProcessingJob:
    return ProcessingJob(
        id=uuid4(),
        media_id=media.id,
        workspace_id=media.workspace_id,
        job_type="media.transcribe",
        state="running",
        progress=5,
    )


class TranscribeMediaTaskTests(unittest.TestCase):
    def _settings(self, root: Path, **overrides) -> Settings:
        return Settings(storage_root=str(root), transcription_extract_audio=False, **overrides)

    def test_success_persists_transcript_metadata_and_segments(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "media" / "lecture.mp4"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"video")

            media = _media()
            job = _job(media)
            provider = _FakeProvider(
                result=TranscriptionResult(
                    language="en",
                    language_probability=0.97,
                    full_text="ignored",
                    segments=[
                        TranscribedSegment(0, 0.0, 2.5, "Hello   world"),
                        TranscribedSegment(1, 2.5, 4.25, "Second line"),
                    ],
                )
            )
            storage = MagicMock()
            storage.resolve_path.return_value = source
            db = MagicMock()
            db.scalar.side_effect = [media, None]

            process_transcribe_job(
                db=db,
                job=job,
                storage=storage,
                settings=self._settings(root),
                model_manager=MagicMock(),
                provider=provider,
            )

            self.assertEqual(job.state, "succeeded")
            self.assertEqual(job.progress, 100)
            self.assertIsNotNone(job.completed_at)
            self.assertIsNone(job.error_message)

            added = [call.args[0] for call in db.add.call_args_list]
            transcripts = [obj for obj in added if isinstance(obj, Transcript)]
            segments = [obj for obj in added if isinstance(obj, TranscriptSegment)]
            self.assertEqual(len(transcripts), 1)
            transcript = transcripts[0]
            self.assertEqual(transcript.status, "ready")
            self.assertEqual(transcript.language, "en")
            self.assertEqual(transcript.provider, "local-test-provider")
            self.assertEqual(transcript.model_size, "base")
            self.assertEqual(transcript.full_text, "Hello world Second line")
            self.assertIsInstance(transcript.processing_duration_ms, int)
            self.assertGreaterEqual(transcript.processing_duration_ms, 0)
            self.assertIsNotNone(transcript.completed_at)
            self.assertEqual([s.sequence_number for s in segments], [0, 1])
            self.assertEqual(segments[0].text, "Hello world")
            self.assertEqual(segments[1].end_seconds, 4.25)

    def test_provider_failure_marks_failed_and_refunds_quota(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "lecture.mp4"
            source.write_bytes(b"video")
            media = _media()
            job = _job(media)
            transcript = Transcript(
                id=uuid4(),
                media_id=media.id,
                workspace_id=media.workspace_id,
                status="processing",
                full_text="",
            )
            provider = _FakeProvider(error=TranscriptionFailedError("model crashed"))
            storage = MagicMock()
            storage.resolve_path.return_value = source
            db = MagicMock()
            # process: media, transcript; failure: job, media, transcript
            db.scalar.side_effect = [media, transcript, job, media, transcript]

            with patch("worker.tasks.transcribe_media.refund_workspace_quota") as refund:
                process_transcribe_job(
                    db=db,
                    job=job,
                    storage=storage,
                    settings=self._settings(root),
                    model_manager=MagicMock(),
                    provider=provider,
                )

            self.assertEqual(job.state, "failed")
            self.assertEqual(job.progress, 100)
            self.assertIn("model crashed", job.error_message)
            self.assertEqual(transcript.status, "failed")
            self.assertIn("model crashed", transcript.error_message)
            refund.assert_called_once()
            kwargs = refund.call_args.kwargs
            self.assertEqual(kwargs["feature_key"], "processing_minutes_monthly")
            self.assertEqual(kwargs["amount"], 2)
            self.assertEqual(kwargs["idempotency_key"], f"transcription:refund:{job.id}")

    def test_missing_deleted_media_fails_safely_and_refunds(self) -> None:
        media = _media()
        job = _job(media)
        db = MagicMock()
        # process: media missing; failure: job, media, transcript
        db.scalar.side_effect = [None, job, None, None]

        with patch("worker.tasks.transcribe_media.refund_workspace_quota") as refund:
            process_transcribe_job(
                db=db,
                job=job,
                storage=MagicMock(),
                settings=self._settings(Path(tempfile.gettempdir())),
                model_manager=MagicMock(),
                provider=_FakeProvider(),
            )

        self.assertEqual(job.state, "failed")
        self.assertIn("not found", job.error_message.lower())
        refund.assert_called_once()
        self.assertEqual(refund.call_args.kwargs["amount"], 1)

    def test_invalid_provider_timestamps_fail_without_persisting_segments(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "lecture.mp4"
            source.write_bytes(b"video")
            media = _media()
            job = _job(media)
            transcript = Transcript(
                id=uuid4(),
                media_id=media.id,
                workspace_id=media.workspace_id,
                status="processing",
                full_text="",
            )
            provider = _FakeProvider(
                result=TranscriptionResult(
                    language="en",
                    language_probability=0.9,
                    full_text="bad",
                    segments=[TranscribedSegment(0, 5.0, 2.0, "Backwards")],
                )
            )
            storage = MagicMock()
            storage.resolve_path.return_value = source
            db = MagicMock()
            db.scalar.side_effect = [media, transcript, job, media, transcript]

            with patch("worker.tasks.transcribe_media.refund_workspace_quota") as refund:
                process_transcribe_job(
                    db=db,
                    job=job,
                    storage=storage,
                    settings=self._settings(root),
                    model_manager=MagicMock(),
                    provider=provider,
                )

            self.assertEqual(job.state, "failed")
            self.assertEqual(transcript.status, "failed")
            refund.assert_called_once()
            added = [call.args[0] for call in db.add.call_args_list]
            self.assertFalse(any(isinstance(obj, TranscriptSegment) for obj in added))

    def test_ffmpeg_extraction_failure_falls_back_to_source_decode(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "lecture.mp4"
            source.write_bytes(b"video")
            media = _media()
            job = _job(media)
            provider = _FakeProvider(
                result=TranscriptionResult(
                    language="en",
                    language_probability=0.9,
                    full_text="Hello",
                    segments=[TranscribedSegment(0, 0.0, 1.0, "Hello")],
                )
            )
            storage = MagicMock()
            storage.resolve_path.return_value = source
            db = MagicMock()
            db.scalar.side_effect = [media, None]

            with patch("worker.tasks.transcribe_media.extract_audio_track", side_effect=MissingAudioError("ffmpeg missing")):
                process_transcribe_job(
                    db=db,
                    job=job,
                    storage=storage,
                    settings=Settings(storage_root=str(root), transcription_extract_audio=True),
                    model_manager=MagicMock(),
                    provider=provider,
                )

            self.assertEqual(job.state, "succeeded")
            self.assertEqual(provider.calls[0][0], source)


class ExtractAudioTrackTests(unittest.TestCase):
    def test_uses_ffmpeg_mono_16khz_wav_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "input.mp4"
            output = root / "audio.wav"
            source.write_bytes(b"video")

            def fake_run(command, **kwargs):
                output.write_bytes(b"RIFF")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch("worker.pipelines.transcribe.subprocess.run", side_effect=fake_run) as run:
                result = extract_audio_track(source, output, ffmpeg_bin="ffmpeg-custom")

            self.assertEqual(result, output)
            command = run.call_args.args[0]
            self.assertEqual(command[0], "ffmpeg-custom")
            self.assertIn("-vn", command)
            self.assertIn("16000", command)
            self.assertIn(str(output), command)

    def test_failure_and_missing_file_raise_missing_audio(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "input.mp4"
            output = root / "audio.wav"
            with self.assertRaises(MissingAudioError):
                extract_audio_track(source, output)

            source.write_bytes(b"video")
            with patch(
                "worker.pipelines.transcribe.subprocess.run",
                return_value=subprocess.CompletedProcess([], 1, "", "decode error"),
            ):
                with self.assertRaises(MissingAudioError):
                    extract_audio_track(source, output)

            with patch("worker.pipelines.transcribe.subprocess.run", side_effect=OSError("no ffmpeg")):
                with self.assertRaises(MissingAudioError):
                    extract_audio_track(source, output)


if __name__ == "__main__":
    unittest.main()
