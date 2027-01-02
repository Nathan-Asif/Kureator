import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.modules.billing.service import refund_workspace_quota
from app.modules.highlights.models import HighlightCandidate, Transcript
from app.modules.media.models import Media, ProcessingJob, utc_now
from app.modules.media.service import (
    HIGHLIGHT_GENERATION_JOB_TYPE,
    estimate_processing_minutes,
)
from worker.pipelines.highlight_ranker import (
    BaselineHeuristicRanker,
    HighlightConfig,
    HighlightRanker,
)
from worker.pipelines.transcribe import TranscribedSegment

logger = logging.getLogger(__name__)

HIGHLIGHT_JOB_TYPE = HIGHLIGHT_GENERATION_JOB_TYPE
PROCESSING_MINUTES_FEATURE = "processing_minutes_monthly"


def build_highlight_config(settings: Settings) -> HighlightConfig:
    """Map application settings to the deterministic baseline ranker config."""
    return HighlightConfig(
        window_seconds=settings.highlight_window_seconds,
        stride_seconds=settings.highlight_stride_seconds,
        min_duration_seconds=settings.highlight_min_duration_seconds,
        max_duration_seconds=settings.highlight_max_duration_seconds,
        pause_threshold_seconds=settings.highlight_pause_threshold_seconds,
        max_overlap_ratio=settings.highlight_max_overlap_ratio,
        max_candidates=settings.highlight_max_candidates,
        weight_speech_density=settings.highlight_weight_speech_density,
        weight_keyword_signals=settings.highlight_weight_keyword_signals,
        weight_question_hook=settings.highlight_weight_question_hook,
        weight_sentence_completeness=settings.highlight_weight_sentence_completeness,
        weight_opening_hook=settings.highlight_weight_opening_hook,
        weight_qa_pattern=settings.highlight_weight_qa_pattern,
        weight_duration_fit=settings.highlight_weight_duration_fit,
        weight_repetition_filler=settings.highlight_weight_repetition_filler,
    )


def _refund_reserved_minutes(db: Session, job: ProcessingJob, media: Media | None) -> None:
    """Idempotently refund processing minutes reserved for a failed or cancelled job."""
    amount = estimate_processing_minutes(media.duration_seconds if media is not None else None)
    try:
        refund_workspace_quota(
            db,
            workspace_id=job.workspace_id,
            feature_key=PROCESSING_MINUTES_FEATURE,
            amount=amount,
            idempotency_key=f"highlights:refund:{job.id}",
            resource_type="processing_job",
            resource_id=str(job.id),
            metadata={"reason": "job_failed"},
        )
    except Exception:
        logger.exception("Could not refund processing minutes for highlight job %s", job.id)


def _mark_job_failed(
    db: Session,
    job_id,
    media_id,
    workspace_id,
    error_message: str,
) -> None:
    db.rollback()
    failed_at = utc_now()
    truncated = error_message[:2000]

    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id))
    media = db.scalar(select(Media).where(Media.id == media_id)) if media_id else None
    if job is not None:
        job.state = "failed"
        job.progress = 100
        job.error_message = truncated
        job.completed_at = failed_at
        db.commit()
        _refund_reserved_minutes(db, job, media)
    else:
        db.commit()


def process_generate_highlights_job(
    db: Session,
    job: ProcessingJob,
    settings: Settings,
    ranker: HighlightRanker | None = None,
) -> None:
    """Run boundary-aware highlight generation and persist ranked candidates."""
    media = db.scalar(
        select(Media).where(
            Media.id == job.media_id,
            Media.workspace_id == job.workspace_id,
        )
    )
    if media is None:
        _mark_job_failed(
            db,
            job.id,
            job.media_id,
            job.workspace_id,
            f"Media record {job.media_id} not found.",
        )
        return

    if media.status != "ready":
        _mark_job_failed(
            db,
            job.id,
            media.id,
            job.workspace_id,
            f"Media asset must be ready for highlight generation (current: '{media.status}').",
        )
        return

    transcript = db.scalar(
        select(Transcript)
        .options(selectinload(Transcript.segments))
        .where(
            Transcript.media_id == media.id,
            Transcript.workspace_id == job.workspace_id,
        )
    )
    if transcript is None or transcript.status != "ready":
        _mark_job_failed(
            db,
            job.id,
            media.id,
            job.workspace_id,
            "A completed transcript is required before generating highlights.",
        )
        return

    # Copy plain data, then release the DB transaction before running ranking.
    transcript_id = transcript.id
    media_duration = media.duration_seconds
    segments = [
        TranscribedSegment(
            sequence_number=seg.sequence_number,
            start_seconds=seg.start_seconds,
            end_seconds=seg.end_seconds,
            text=seg.text,
        )
        for seg in transcript.segments
    ]
    job.progress = 20
    db.commit()

    try:
        active_ranker = ranker or BaselineHeuristicRanker()
        ranked = active_ranker.rank(
            segments,
            config=build_highlight_config(settings),
            media_duration_seconds=media_duration,
        )

        if job.state == "cancelled":
            # Media deletion cancels the job and refunds its reservation.
            db.rollback()
            return

        job.progress = 80
        db.execute(
            delete(HighlightCandidate).where(
                HighlightCandidate.media_id == job.media_id,
                HighlightCandidate.scoring_method == active_ranker.scoring_method,
            )
        )
        now = utc_now()
        for item in ranked:
            db.add(
                HighlightCandidate(
                    media_id=job.media_id,
                    transcript_id=transcript_id,
                    workspace_id=job.workspace_id,
                    start_seconds=item.start_seconds,
                    end_seconds=item.end_seconds,
                    score=item.score,
                    rank=item.rank,
                    explanation=item.explanation,
                    scoring_method=item.scoring_method,
                    features_json=item.features,
                    created_at=now,
                    updated_at=now,
                )
            )

        job.state = "succeeded"
        job.progress = 100
        job.error_message = None
        job.completed_at = now
        db.commit()
        logger.info(
            "Highlight generation job %s succeeded for media %s: %d candidate(s).",
            job.id,
            job.media_id,
            len(ranked),
        )
    except Exception as exc:
        logger.exception(
            "Unexpected error in highlight generation job %s (media %s)",
            job.id,
            job.media_id,
        )
        _mark_job_failed(
            db,
            job.id,
            job.media_id,
            job.workspace_id,
            f"Unexpected worker error: {exc}",
        )
