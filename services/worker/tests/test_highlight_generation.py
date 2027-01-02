from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from worker.bootstrap import bootstrap_paths

bootstrap_paths()

from app.core.config import Settings  # noqa: E402
from app.modules.highlights.models import HighlightCandidate, Transcript, TranscriptSegment  # noqa: E402
from app.modules.media.models import Media, ProcessingJob  # noqa: E402
from worker.pipelines.highlight_ranker import (  # noqa: E402
    BaselineHeuristicRanker,
    HighlightConfig,
    RankedHighlight,
    SCORING_METHOD,
    generate_candidate_windows,
    rank_highlights,
)
from worker.pipelines.transcribe import TranscribedSegment  # noqa: E402
from worker.tasks.generate_highlights import process_generate_highlights_job  # noqa: E402


def _segments(spec: list[tuple[float, float, str]]) -> list[TranscribedSegment]:
    return [
        TranscribedSegment(i, start, end, text)
        for i, (start, end, text) in enumerate(spec)
    ]


def _overlap_ratio(a: RankedHighlight, b: RankedHighlight) -> float:
    inter = max(0.0, min(a.end_seconds, b.end_seconds) - max(a.start_seconds, b.start_seconds))
    min_dur = min(
        a.end_seconds - a.start_seconds,
        b.end_seconds - b.start_seconds,
    )
    return inter / min_dur if min_dur > 0 else 0.0


class HighlightCandidateGenerationTests(unittest.TestCase):
    def test_groups_on_sentence_boundaries_not_arbitrary_windows(self) -> None:
        segments = _segments(
            [
                (0.0, 4.0, "Here is why this matters."),
                (4.0, 9.0, "Most people miss this simple step."),
                (9.0, 14.0, "It saves hours every week."),
                (14.0, 19.0, "Let me show you the exact fix."),
                (19.0, 24.0, "Start with one clear checklist."),
            ]
        )
        cfg = HighlightConfig(
            window_seconds=15.0,
            min_duration_seconds=15.0,
            max_duration_seconds=30.0,
            pause_threshold_seconds=2.0,
        )
        ranked = rank_highlights(segments, cfg)
        self.assertGreaterEqual(len(ranked), 1)
        for item in ranked:
            self.assertGreaterEqual(item.end_seconds - item.start_seconds, 0.0)
            # Boundaries snap to segment boundaries, not arbitrary cursor positions.
            starts = {s.start_seconds for s in segments}
            ends = {s.end_seconds for s in segments}
            self.assertIn(item.start_seconds, starts)
            self.assertIn(item.end_seconds, ends)

    def test_long_pauses_split_candidate_groups(self) -> None:
        segments = _segments(
            [
                (0.0, 8.0, "First topic sentence one."),
                (8.0, 16.0, "First topic sentence two."),
                (40.0, 48.0, "Second topic after a long pause."),
                (48.0, 56.0, "Second topic closing sentence."),
            ]
        )
        cfg = HighlightConfig(
            window_seconds=15.0,
            min_duration_seconds=12.0,
            max_duration_seconds=30.0,
            pause_threshold_seconds=2.0,
        )
        ranked = rank_highlights(segments, cfg)
        self.assertGreaterEqual(len(ranked), 2)
        boundaries = [(item.start_seconds, item.end_seconds) for item in ranked]
        # No candidate may span across the 24-second silence gap.
        for start, end in boundaries:
            self.assertFalse(start < 20.0 and end > 20.0)

    def test_short_video_produces_single_candidate(self) -> None:
        segments = _segments([(0.0, 4.5, "Short clip.")])
        cfg = HighlightConfig(min_duration_seconds=15.0)
        ranked = rank_highlights(segments, cfg)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0].start_seconds, 0.0)
        self.assertEqual(ranked[0].end_seconds, 4.5)

    def test_sparse_and_empty_transcripts_do_not_fabricate_highlights(self) -> None:
        self.assertEqual(generate_candidate_windows([], min_duration_seconds=15.0), [])
        blank = _segments([(0.0, 3.0, "   "), (3.0, 3.0, "zero length")])
        self.assertEqual(rank_highlights(blank, HighlightConfig()), [])

        sparse = _segments(
            [
                (0.0, 2.0, "One short remark."),
                (30.0, 32.5, "Another isolated remark."),
            ]
        )
        ranked = rank_highlights(sparse, HighlightConfig(min_duration_seconds=15.0))
        self.assertEqual(len(ranked), 2)
        for item in ranked:
            self.assertGreater(item.end_seconds, item.start_seconds)

    def test_candidates_are_clamped_to_media_duration(self) -> None:
        segments = _segments(
            [
                (0.0, 10.0, "Opening explanation sentence."),
                (10.0, 20.0, "Middle explanation sentence."),
                (20.0, 35.0, "This segment runs past the media end."),
                (40.0, 50.0, "This segment is after the media end."),
            ]
        )
        ranked = rank_highlights(
            segments,
            HighlightConfig(min_duration_seconds=15.0, max_duration_seconds=30.0),
            media_duration_seconds=25.0,
        )
        self.assertGreaterEqual(len(ranked), 1)
        for item in ranked:
            self.assertLessEqual(item.end_seconds, 25.0)
            self.assertGreater(item.end_seconds, item.start_seconds)

    def test_overlap_filtering_and_unique_bounds(self) -> None:
        text = (
            "Here is why this secret matters! What if you tried the best solution today? "
            "Did you know this important tip avoids the worst mistake? "
        )
        segments = _segments([(float(i * 5), float((i + 1) * 5), text) for i in range(24)])
        cfg = HighlightConfig(
            window_seconds=20.0,
            min_duration_seconds=15.0,
            max_duration_seconds=35.0,
            max_overlap_ratio=0.25,
            max_candidates=6,
        )
        ranked = rank_highlights(segments, cfg)
        self.assertGreaterEqual(len(ranked), 2)
        bounds = [(item.start_seconds, item.end_seconds) for item in ranked]
        self.assertEqual(len(bounds), len(set(bounds)))
        for i in range(len(ranked)):
            self.assertGreater(ranked[i].end_seconds, ranked[i].start_seconds)
            for j in range(i + 1, len(ranked)):
                self.assertLessEqual(_overlap_ratio(ranked[i], ranked[j]), 0.25 + 1e-6)


class HighlightRankingTests(unittest.TestCase):
    def _sample_segments(self) -> list[TranscribedSegment]:
        return _segments(
            [
                (0.0, 6.0, "Welcome back to the channel today."),
                (
                    6.0,
                    15.0,
                    "Here is why nobody tells you this secret! What if you never make this mistake again?",
                ),
                (15.0, 22.0, "Let us check the next part slowly."),
                (22.0, 30.0, "Um, like, you know, basically, um, like, you know."),
                (
                    30.0,
                    42.0,
                    "Did you know the best solution is actually simple? Never skip this important step!",
                ),
            ]
        )

    def test_ranking_is_deterministic_and_explainable(self) -> None:
        segments = self._sample_segments()
        cfg = HighlightConfig(
            window_seconds=20.0,
            min_duration_seconds=10.0,
            max_duration_seconds=40.0,
            max_overlap_ratio=0.25,
            max_candidates=5,
        )
        run1 = rank_highlights(segments, cfg)
        run2 = rank_highlights(segments, cfg)
        self.assertEqual(run1, run2)
        self.assertGreaterEqual(len(run1), 2)
        self.assertEqual(run1[0].rank, 1)
        self.assertEqual(run1[0].scoring_method, SCORING_METHOD)
        self.assertTrue(all(a.score >= b.score for a, b in zip(run1, run1[1:])))
        self.assertGreaterEqual(run1[0].score, 0.0)
        self.assertLessEqual(run1[0].score, 1.0)
        self.assertIn("Baseline heuristic score", run1[0].explanation)
        for feature in (
            "speech_density",
            "opening_hook",
            "qa_pattern",
            "informational_completeness",
            "duration_fit",
            "repetition_filler_penalty",
            "algorithm",
            "weights",
        ):
            self.assertIn(feature, run1[0].features)

    def test_opening_hook_qa_and_filler_penalties_affect_features(self) -> None:
        strong = _segments(
            [
                (0.0, 15.0, "Here is why this secret matters. What if you fix it today? It works."),
            ]
        )
        filler = _segments(
            [
                (0.0, 15.0, "Um, you know, like, basically, um, like, you know, um, like, basically."),
            ]
        )
        cfg = HighlightConfig(min_duration_seconds=15.0, max_duration_seconds=30.0)
        strong_item = rank_highlights(strong, cfg)[0]
        filler_item = rank_highlights(filler, cfg)[0]
        self.assertGreater(strong_item.features["opening_hook"], filler_item.features["opening_hook"])
        self.assertGreaterEqual(strong_item.features["qa_pattern"], filler_item.features["qa_pattern"])
        self.assertGreater(
            filler_item.features["repetition_filler_penalty"],
            strong_item.features["repetition_filler_penalty"],
        )
        self.assertGreater(strong_item.score, filler_item.score)

    def test_ranker_interface_supports_custom_models(self) -> None:
        class _FakeRanker:
            scoring_method = "custom_multimodal_v0"

            def rank(self, segments, config=None, *, media_duration_seconds=None):
                return [
                    RankedHighlight(
                        rank=1,
                        start_seconds=0.0,
                        end_seconds=12.0,
                        score=0.9,
                        scoring_method=self.scoring_method,
                        explanation="Custom model placeholder.",
                        features={"custom": True},
                    )
                ]

        ranked = rank_highlights(
            self._sample_segments(),
            ranker=_FakeRanker(),
        )
        self.assertEqual(ranked[0].scoring_method, "custom_multimodal_v0")
        self.assertIsInstance(BaselineHeuristicRanker().rank(self._sample_segments()), list)


class GenerateHighlightsTaskTests(unittest.TestCase):
    def _media(self, status: str = "ready") -> Media:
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
            audio_codec="aac",
            status=status,
        )

    def _transcript(self, media: Media, status: str = "ready", count: int = 5) -> Transcript:
        transcript_id = uuid4()
        now = MagicMock()
        transcript = Transcript(
            id=transcript_id,
            media_id=media.id,
            workspace_id=media.workspace_id,
            status=status,
            full_text="Transcript text.",
            created_at=now,
            updated_at=now,
        )
        transcript.segments = [
            TranscriptSegment(
                id=uuid4(),
                transcript_id=transcript_id,
                start_seconds=float(i * 10),
                end_seconds=float((i + 1) * 10),
                text=(
                    "Here is why this secret matters! What if you tried the best solution?"
                    if i % 2 == 0
                    else "This explanation covers the important steps clearly."
                ),
                sequence_number=i,
            )
            for i in range(count)
        ]
        return transcript

    def _job(self, media: Media) -> ProcessingJob:
        return ProcessingJob(
            id=uuid4(),
            media_id=media.id,
            workspace_id=media.workspace_id,
            job_type="media.generate_highlights",
            state="running",
            progress=5,
        )

    def test_success_persists_ranked_candidates_with_transcript_association(self) -> None:
        media = self._media()
        transcript = self._transcript(media)
        job = self._job(media)
        db = MagicMock()
        db.scalar.side_effect = [media, transcript]

        process_generate_highlights_job(db=db, job=job, settings=Settings())

        self.assertEqual(job.state, "succeeded")
        self.assertEqual(job.progress, 100)
        self.assertIsNotNone(job.completed_at)
        self.assertIsNone(job.error_message)
        added = [call.args[0] for call in db.add.call_args_list]
        candidates = [obj for obj in added if isinstance(obj, HighlightCandidate)]
        self.assertGreaterEqual(len(candidates), 1)
        self.assertEqual([c.rank for c in candidates], list(range(1, len(candidates) + 1)))
        for candidate in candidates:
            self.assertEqual(candidate.transcript_id, transcript.id)
            self.assertEqual(candidate.scoring_method, SCORING_METHOD)
            self.assertEqual(candidate.workspace_id, media.workspace_id)
            self.assertTrue(0.0 <= candidate.score <= 1.0)
            self.assertGreater(candidate.end_seconds, candidate.start_seconds)
        # Previous candidates for the same scoring method are replaced.
        self.assertTrue(db.execute.called)

    def test_empty_transcript_succeeds_with_zero_candidates(self) -> None:
        media = self._media()
        transcript = self._transcript(media, count=0)
        job = self._job(media)
        db = MagicMock()
        db.scalar.side_effect = [media, transcript]

        process_generate_highlights_job(db=db, job=job, settings=Settings())

        self.assertEqual(job.state, "succeeded")
        added = [call.args[0] for call in db.add.call_args_list]
        self.assertFalse(any(isinstance(obj, HighlightCandidate) for obj in added))

    def test_missing_transcript_fails_and_refunds_quota(self) -> None:
        media = self._media()
        job = self._job(media)
        db = MagicMock()
        # process: media, transcript=None; failure: job, media
        db.scalar.side_effect = [media, None, job, media]

        with patch("worker.tasks.generate_highlights.refund_workspace_quota") as refund:
            process_generate_highlights_job(db=db, job=job, settings=Settings())

        self.assertEqual(job.state, "failed")
        self.assertEqual(job.progress, 100)
        self.assertIn("transcript", job.error_message.lower())
        refund.assert_called_once()
        kwargs = refund.call_args.kwargs
        self.assertEqual(kwargs["feature_key"], "processing_minutes_monthly")
        self.assertEqual(kwargs["amount"], 2)
        self.assertEqual(kwargs["idempotency_key"], f"highlights:refund:{job.id}")

    def test_unready_transcript_fails_and_refunds_quota(self) -> None:
        media = self._media()
        transcript = self._transcript(media, status="processing")
        job = self._job(media)
        db = MagicMock()
        db.scalar.side_effect = [media, transcript, job, media]

        with patch("worker.tasks.generate_highlights.refund_workspace_quota") as refund:
            process_generate_highlights_job(db=db, job=job, settings=Settings())

        self.assertEqual(job.state, "failed")
        refund.assert_called_once()

    def test_unready_media_fails_and_refunds_on_retry_job(self) -> None:
        media = self._media(status="processing")
        job = self._job(media)
        db = MagicMock()
        db.scalar.side_effect = [media, job, media]

        with patch("worker.tasks.generate_highlights.refund_workspace_quota") as refund:
            process_generate_highlights_job(db=db, job=job, settings=Settings())

        self.assertEqual(job.state, "failed")
        refund.assert_called_once()
        self.assertEqual(refund.call_args.kwargs["idempotency_key"], f"highlights:refund:{job.id}")

    def test_unexpected_ranker_error_fails_and_refunds(self) -> None:
        media = self._media()
        transcript = self._transcript(media)
        job = self._job(media)
        db = MagicMock()
        db.scalar.side_effect = [media, transcript, job, media]
        broken = MagicMock()
        broken.scoring_method = "broken"
        broken.rank.side_effect = RuntimeError("ranker exploded")

        with patch("worker.tasks.generate_highlights.refund_workspace_quota") as refund:
            process_generate_highlights_job(
                db=db, job=job, settings=Settings(), ranker=broken
            )

        self.assertEqual(job.state, "failed")
        self.assertIn("ranker exploded", job.error_message)
        refund.assert_called_once()

    def test_cancelled_job_does_not_persist_candidates(self) -> None:
        media = self._media()
        transcript = self._transcript(media)
        job = self._job(media)

        class _CancellingRanker:
            scoring_method = "cancel_test"

            def rank(self, segments, config=None, *, media_duration_seconds=None):
                job.state = "cancelled"
                return []

        db = MagicMock()
        db.scalar.side_effect = [media, transcript]

        with patch("worker.tasks.generate_highlights.refund_workspace_quota") as refund:
            process_generate_highlights_job(
                db=db, job=job, settings=Settings(), ranker=_CancellingRanker()
            )

        self.assertEqual(job.state, "cancelled")
        refund.assert_not_called()
        added = [call.args[0] for call in db.add.call_args_list]
        self.assertFalse(any(isinstance(obj, HighlightCandidate) for obj in added))


if __name__ == "__main__":
    unittest.main()
