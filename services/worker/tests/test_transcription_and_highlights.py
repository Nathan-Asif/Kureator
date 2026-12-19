from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from worker.bootstrap import bootstrap_paths

bootstrap_paths()

from app.core.config import Settings  # noqa: E402
from app.modules.highlights.models import HighlightCandidate, Transcript  # noqa: E402
from app.modules.media.models import Media, ProcessingJob  # noqa: E402
from worker.pipelines.highlight_ranker import (  # noqa: E402
    HighlightConfig,
    SCORING_METHOD,
    generate_candidate_windows,
    rank_highlights,
)
from worker.pipelines.transcribe import (  # noqa: E402
    MissingAudioError,
    TranscribedSegment,
    TranscriptValidationError,
    TranscriptionFailedError,
    TranscriptionUnavailableError,
    WhisperModelManager,
    transcribe_media_file,
    validate_segments,
)
from worker.tasks.transcribe_and_highlight import (  # noqa: E402
    claim_next_job,
    process_transcribe_and_highlight_job,
)


class _FakeSegment:
    def __init__(self, start: float, end: float, text: str) -> None:
        self.start = start
        self.end = end
        self.text = text


class _FakeInfo:
    def __init__(self, language: str = "en", language_probability: float = 0.98) -> None:
        self.language = language
        self.language_probability = language_probability


class TranscriptionAndHighlightTests(unittest.TestCase):
    def test_validate_segments_rejects_invalid_timestamps_and_skips_blank(self) -> None:
        with self.assertRaises(TranscriptValidationError):
            validate_segments([(-0.5, 2.0, "Negative start")])

        with self.assertRaises(TranscriptValidationError):
            validate_segments([(5.0, 4.0, "Inverted end")])

        segments = validate_segments(
            [
                (0.0, 2.5, "  Hello   world! "),
                (2.5, 3.0, "   "),
                (3.0, 6.2, "How are you?"),
            ]
        )
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0].sequence_number, 0)
        self.assertEqual(segments[0].text, "Hello world!")
        self.assertEqual(segments[1].sequence_number, 1)
        self.assertEqual(segments[1].text, "How are you?")

    def test_whisper_model_loaded_once_per_worker_process(self) -> None:
        factory = MagicMock(return_value=MagicMock())
        manager = WhisperModelManager(model_factory=factory)

        m1 = manager.get_model("base", "cpu", "int8")
        m2 = manager.get_model("base", "cpu", "int8")
        self.assertIs(m1, m2)
        factory.assert_called_once_with("base", device="cpu", compute_type="int8")

    def test_whisper_model_load_error_raises_unavailable(self) -> None:
        factory = MagicMock(side_effect=RuntimeError("model download disabled"))
        manager = WhisperModelManager(model_factory=factory)

        with self.assertRaises(TranscriptionUnavailableError):
            manager.get_model("base", "cpu", "int8")

    def test_transcribe_missing_audio_and_runtime_errors(self) -> None:
        manager = WhisperModelManager(model_factory=MagicMock())

        with self.assertRaises(MissingAudioError):
            transcribe_media_file(
                file_path=Path("nonexistent.mp4"),
                model_manager=manager,
                has_audio_stream=False,
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "sample.mp4"
            video_path.write_bytes(b"fake video bytes")

            failing_model = MagicMock()
            failing_model.transcribe.side_effect = RuntimeError("CUDA/CPU decode failure")
            failing_manager = WhisperModelManager(model_factory=MagicMock(return_value=failing_model))
            with self.assertRaises(TranscriptionFailedError):
                transcribe_media_file(file_path=video_path, model_manager=failing_manager)

            ok_model = MagicMock()
            ok_model.transcribe.return_value = (
                [_FakeSegment(0.0, 4.0, "Here is why this matters!")],
                _FakeInfo(language="en", language_probability=0.99),
            )
            ok_manager = WhisperModelManager(model_factory=MagicMock(return_value=ok_model))
            result = transcribe_media_file(file_path=video_path, model_manager=ok_manager)
            self.assertEqual(result.language, "en")
            self.assertEqual(len(result.segments), 1)
            self.assertEqual(result.full_text, "Here is why this matters!")

    def test_highlight_window_generation_and_short_transcript(self) -> None:
        short_segs = [TranscribedSegment(0, 0.0, 4.5, "Short clip.")]
        short_windows = generate_candidate_windows(
            short_segs, window_seconds=30.0, stride_seconds=10.0, min_duration_seconds=8.0
        )
        self.assertEqual(len(short_windows), 1)
        self.assertEqual(short_windows[0][0], 0.0)
        self.assertEqual(short_windows[0][1], 4.5)

        long_segs = [
            TranscribedSegment(i, float(i * 5), float((i + 1) * 5), f"Segment {i} text.")
            for i in range(12)  # 0..60s
        ]
        windows = generate_candidate_windows(
            long_segs, window_seconds=20.0, stride_seconds=10.0, min_duration_seconds=8.0
        )
        self.assertGreaterEqual(len(windows), 4)
        self.assertEqual(windows[0][0], 0.0)
        self.assertEqual(windows[0][1], 20.0)

    def test_highlight_scoring_determinism_and_overlap_filtering(self) -> None:
        segments = [
            TranscribedSegment(0, 0.0, 10.0, "Welcome back to the channel today."),
            TranscribedSegment(
                1,
                10.0,
                20.0,
                "Here is why nobody tells you this secret! What if you never make this mistake again?",
            ),
            TranscribedSegment(2, 20.0, 30.0, "Let us check the next part slowly."),
            TranscribedSegment(3, 30.0, 40.0, "Just some filler words and quiet pacing."),
            TranscribedSegment(
                4,
                40.0,
                55.0,
                "Did you know the best solution is actually super simple? Never skip this important step!",
            ),
        ]
        cfg = HighlightConfig(
            window_seconds=20.0,
            stride_seconds=10.0,
            min_duration_seconds=8.0,
            max_overlap_ratio=0.25,
            max_candidates=5,
        )

        run1 = rank_highlights(segments, config=cfg)
        run2 = rank_highlights(segments, config=cfg)
        self.assertEqual(run1, run2)
        self.assertGreaterEqual(len(run1), 2)
        self.assertEqual(run1[0].rank, 1)
        self.assertEqual(run1[0].scoring_method, SCORING_METHOD)
        self.assertTrue(0.0 <= run1[0].score <= 1.0)
        self.assertIn("speech_density", run1[0].features)

        # Verify no pair of selected highlights exceeds max_overlap_ratio
        for i in range(len(run1)):
            for j in range(i + 1, len(run1)):
                a, b = run1[i], run1[j]
                inter = max(0.0, min(a.end_seconds, b.end_seconds) - max(a.start_seconds, b.start_seconds))
                min_dur = min(a.end_seconds - a.start_seconds, b.end_seconds - b.start_seconds)
                self.assertLessEqual(inter / min_dur, cfg.max_overlap_ratio + 1e-6)

    def test_worker_job_claim_and_state_transitions(self) -> None:
        job_id = uuid4()
        media_id = uuid4()
        workspace_id = uuid4()
        queued_job = ProcessingJob(
            id=job_id,
            media_id=media_id,
            workspace_id=workspace_id,
            job_type="media.transcribe_and_highlight",
            state="queued",
            progress=0,
        )
        db = MagicMock()
        db.scalar.return_value = queued_job

        claimed = claim_next_job(db)
        self.assertIs(claimed, queued_job)
        self.assertEqual(claimed.state, "running")
        self.assertEqual(claimed.progress, 5)
        self.assertIsNotNone(claimed.started_at)
        db.commit.assert_called_once()

    def test_worker_process_job_success_and_failure_transitions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_root = Path(tmpdir)
            media_file = storage_root / "media" / "test.mp4"
            media_file.parent.mkdir(parents=True, exist_ok=True)
            media_file.write_bytes(b"video")

            storage = MagicMock()
            storage.resolve_path.return_value = media_file

            media = Media(
                id=uuid4(),
                workspace_id=uuid4(),
                owner_user_id=uuid4(),
                title="Video",
                source_type="upload",
                original_filename="test.mp4",
                storage_key="media/test.mp4",
                mime_type="video/mp4",
                file_size_bytes=5,
                audio_codec="aac",
                status="ready",
            )
            job = ProcessingJob(
                id=uuid4(),
                media_id=media.id,
                workspace_id=media.workspace_id,
                job_type="media.transcribe_and_highlight",
                state="running",
                progress=5,
            )

            db = MagicMock()
            db.scalar.side_effect = [media, None]

            fake_model = MagicMock()
            fake_model.transcribe.return_value = (
                [
                    _FakeSegment(0.0, 10.0, "Why is this important? Here is the secret!"),
                    _FakeSegment(10.0, 20.0, "Never ignore this tip."),
                ],
                _FakeInfo(language="en", language_probability=0.95),
            )
            manager = WhisperModelManager(model_factory=MagicMock(return_value=fake_model))
            settings = Settings(storage_root=str(storage_root))

            process_transcribe_and_highlight_job(
                db=db,
                job=job,
                storage=storage,
                settings=settings,
                model_manager=manager,
            )

            self.assertEqual(job.state, "succeeded")
            self.assertEqual(job.progress, 100)
            self.assertIsNotNone(job.completed_at)
            self.assertIsNone(job.error_message)

            added_objects = [call.args[0] for call in db.add.call_args_list]
            transcripts = [obj for obj in added_objects if isinstance(obj, Transcript)]
            candidates = [obj for obj in added_objects if isinstance(obj, HighlightCandidate)]
            self.assertEqual(len(transcripts), 1)
            self.assertEqual(transcripts[0].status, "ready")
            self.assertEqual(transcripts[0].language, "en")
            self.assertGreaterEqual(len(candidates), 1)

    def test_worker_marks_job_and_transcript_failed_on_missing_audio(self) -> None:
        media = Media(
            id=uuid4(),
            workspace_id=uuid4(),
            owner_user_id=uuid4(),
            title="Silent Video",
            source_type="upload",
            original_filename="silent.mp4",
            storage_key="media/silent.mp4",
            mime_type="video/mp4",
            file_size_bytes=5,
            audio_codec=None,
            status="ready",
        )
        job = ProcessingJob(
            id=uuid4(),
            media_id=media.id,
            workspace_id=media.workspace_id,
            job_type="media.transcribe_and_highlight",
            state="running",
            progress=5,
        )
        transcript = Transcript(
            id=uuid4(),
            media_id=media.id,
            workspace_id=media.workspace_id,
            status="processing",
            full_text="",
        )

        db = MagicMock()
        db.scalar.side_effect = [media, transcript, job, transcript]
        storage = MagicMock()
        storage.resolve_path.return_value = Path("silent.mp4")
        manager = WhisperModelManager(model_factory=MagicMock())
        settings = Settings()

        process_transcribe_and_highlight_job(
            db=db,
            job=job,
            storage=storage,
            settings=settings,
            model_manager=manager,
        )

        self.assertEqual(job.state, "failed")
        self.assertEqual(job.progress, 100)
        self.assertIn("no audio stream", job.error_message.lower())
        self.assertEqual(transcript.status, "failed")
        self.assertIsNotNone(transcript.error_message)


if __name__ == "__main__":
    unittest.main()
