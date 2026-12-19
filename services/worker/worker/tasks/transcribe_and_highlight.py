import logging
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.storage import StorageProvider
from app.modules.highlights.models import HighlightCandidate, Transcript, TranscriptSegment
from app.modules.media.models import Media, ProcessingJob, utc_now
from worker.pipelines.highlight_ranker import HighlightConfig, SCORING_METHOD, rank_highlights
from worker.pipelines.transcribe import (
    TranscriptionError,
    WhisperModelManager,
    transcribe_media_file,
)

logger = logging.getLogger(__name__)

TRANSCRIBE_HIGHLIGHT_JOB_TYPE = "media.transcribe_and_highlight"
SUPPORTED_JOB_TYPES = (TRANSCRIBE_HIGHLIGHT_JOB_TYPE,)


def claim_next_job(
    db: Session,
    job_types: tuple[str, ...] = SUPPORTED_JOB_TYPES,
) -> ProcessingJob | None:
    """Atomically claim the oldest queued job using PostgreSQL SKIP LOCKED."""
    stmt = (
        select(ProcessingJob)
        .where(
            ProcessingJob.state == "queued",
            ProcessingJob.job_type.in_(job_types),
        )
        .order_by(ProcessingJob.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    job = db.scalar(stmt)
    if job is None:
        return None

    now = utc_now()
    job.state = "running"
    job.started_at = now
    job.progress = 5
    job.error_message = None
    db.commit()
    db.refresh(job)
    return job


def _build_highlight_config(settings: Settings) -> HighlightConfig:
    return HighlightConfig(
        window_seconds=settings.highlight_window_seconds,
        stride_seconds=settings.highlight_stride_seconds,
        min_duration_seconds=settings.highlight_min_duration_seconds,
        max_overlap_ratio=settings.highlight_max_overlap_ratio,
        max_candidates=settings.highlight_max_candidates,
        weight_speech_density=settings.highlight_weight_speech_density,
        weight_keyword_signals=settings.highlight_weight_keyword_signals,
        weight_question_hook=settings.highlight_weight_question_hook,
        weight_sentence_completeness=settings.highlight_weight_sentence_completeness,
    )


def _mark_job_failed(db: Session, job_id, media_id, error_message: str) -> None:
    db.rollback()
    failed_at = utc_now()
    truncated = error_message[:2000]

    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id))
    if job is not None:
        job.state = "failed"
        job.progress = 100
        job.error_message = truncated
        job.completed_at = failed_at

    transcript = db.scalar(select(Transcript).where(Transcript.media_id == media_id))
    if transcript is not None:
        transcript.status = "failed"
        transcript.error_message = truncated
        transcript.updated_at = failed_at

    db.commit()


def process_transcribe_and_highlight_job(
    db: Session,
    job: ProcessingJob,
    storage: StorageProvider,
    settings: Settings,
    model_manager: WhisperModelManager,
) -> None:
    """Execute Faster-Whisper transcription and baseline highlight ranking for a claimed job."""
    media = db.scalar(select(Media).where(Media.id == job.media_id))
    if media is None:
        _mark_job_failed(db, job.id, job.media_id, f"Media record {job.media_id} not found.")
        return

    now = utc_now()
    transcript = db.scalar(select(Transcript).where(Transcript.media_id == media.id))
    if transcript is None:
        transcript = Transcript(
            media_id=media.id,
            workspace_id=media.workspace_id,
            status="processing",
            model_size=settings.whisper_model_size,
            full_text="",
            created_at=now,
            updated_at=now,
        )
        db.add(transcript)
    else:
        transcript.status = "processing"
        transcript.model_size = settings.whisper_model_size
        transcript.error_message = None
        transcript.updated_at = now

    job.progress = 20
    db.commit()
    db.refresh(transcript)

    try:
        local_path = storage.resolve_path(media.storage_key)
        has_audio = None if media.audio_codec is not None else False
        result = transcribe_media_file(
            file_path=local_path,
            model_manager=model_manager,
            model_size=settings.whisper_model_size,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
            language=settings.whisper_language,
            beam_size=settings.whisper_beam_size,
            vad_filter=settings.whisper_vad_filter,
            has_audio_stream=has_audio,
        )

        job.progress = 70
        db.commit()

        # Persist transcript & segments
        transcript.language = result.language
        transcript.full_text = result.full_text
        transcript.status = "ready"
        transcript.error_message = None
        transcript.updated_at = utc_now()

        db.execute(
            delete(TranscriptSegment).where(TranscriptSegment.transcript_id == transcript.id)
        )
        for seg in result.segments:
            db.add(
                TranscriptSegment(
                    transcript_id=transcript.id,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    text=seg.text,
                    sequence_number=seg.sequence_number,
                )
            )

        # Rank baseline highlights
        ranked = rank_highlights(
            segments=result.segments,
            config=_build_highlight_config(settings),
        )
        job.progress = 90

        db.execute(
            delete(HighlightCandidate).where(
                HighlightCandidate.media_id == media.id,
                HighlightCandidate.scoring_method == SCORING_METHOD,
            )
        )
        cand_now = utc_now()
        for item in ranked:
            db.add(
                HighlightCandidate(
                    media_id=media.id,
                    workspace_id=media.workspace_id,
                    start_seconds=item.start_seconds,
                    end_seconds=item.end_seconds,
                    score=item.score,
                    rank=item.rank,
                    explanation=item.explanation,
                    scoring_method=item.scoring_method,
                    features_json=item.features,
                    created_at=cand_now,
                    updated_at=cand_now,
                )
            )

        job.state = "succeeded"
        job.progress = 100
        job.error_message = None
        job.completed_at = utc_now()
        db.commit()
        logger.info(
            "Completed job %s for media %s: %d segments, %d highlight candidates.",
            job.id,
            media.id,
            len(result.segments),
            len(ranked),
        )
    except TranscriptionError as exc:
        logger.warning("Transcription failed for job %s (media %s): %s", job.id, media.id, exc)
        _mark_job_failed(db, job.id, media.id, str(exc))
    except Exception as exc:
        logger.exception("Unexpected error processing job %s (media %s)", job.id, media.id)
        _mark_job_failed(db, job.id, media.id, f"Unexpected worker error: {exc}")
