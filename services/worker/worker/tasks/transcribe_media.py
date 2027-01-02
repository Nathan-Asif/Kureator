import logging
import tempfile
import time
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.storage import StorageProvider
from app.modules.billing.service import refund_workspace_quota
from app.modules.highlights.models import Transcript, TranscriptSegment
from app.modules.media.models import Media, ProcessingJob, utc_now
from app.modules.media.service import TRANSCRIBE_JOB_TYPE, estimate_processing_minutes
from worker.pipelines.transcribe import (
    FasterWhisperProvider,
    MissingAudioError,
    TranscriptionError,
    TranscriptionProvider,
    WhisperModelManager,
    extract_audio_track,
    validate_segments,
)

logger = logging.getLogger(__name__)

TRANSCRIBE_ONLY_JOB_TYPE = TRANSCRIBE_JOB_TYPE
PROCESSING_MINUTES_FEATURE = "processing_minutes_monthly"


def _refund_reserved_minutes(db: Session, job: ProcessingJob, media: Media | None) -> None:
    """Idempotently refund processing minutes reserved for a failed or cancelled job."""
    amount = estimate_processing_minutes(media.duration_seconds if media is not None else None)
    try:
        refund_workspace_quota(
            db,
            workspace_id=job.workspace_id,
            feature_key=PROCESSING_MINUTES_FEATURE,
            amount=amount,
            idempotency_key=f"transcription:refund:{job.id}",
            resource_type="processing_job",
            resource_id=str(job.id),
            metadata={"reason": "job_failed"},
        )
    except Exception:
        logger.exception("Could not refund processing minutes for job %s", job.id)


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

        transcript = db.scalar(select(Transcript).where(Transcript.media_id == media_id))
        if transcript is not None:
            transcript.status = "failed"
            transcript.error_message = truncated
            transcript.updated_at = failed_at

        db.commit()
        _refund_reserved_minutes(db, job, media)
    else:
        db.commit()


def process_transcribe_job(
    db: Session,
    job: ProcessingJob,
    storage: StorageProvider,
    settings: Settings,
    model_manager: WhisperModelManager,
    provider: TranscriptionProvider | None = None,
) -> None:
    """Execute a transcription-only job: extract audio, transcribe, persist segments."""
    media = db.scalar(select(Media).where(Media.id == job.media_id))
    if media is None:
        _mark_job_failed(
            db,
            job.id,
            job.media_id,
            job.workspace_id,
            f"Media record {job.media_id} not found.",
        )
        return

    if media.audio_codec is None:
        _mark_job_failed(
            db,
            job.id,
            media.id,
            job.workspace_id,
            "Media asset has no audio stream to transcribe.",
        )
        return

    active_provider = provider or FasterWhisperProvider(model_manager)
    now = utc_now()
    transcript = db.scalar(select(Transcript).where(Transcript.media_id == media.id))
    if transcript is None:
        transcript = Transcript(
            media_id=media.id,
            workspace_id=media.workspace_id,
            status="processing",
            provider=active_provider.name,
            model_size=settings.whisper_model_size,
            full_text="",
            created_at=now,
            updated_at=now,
        )
        db.add(transcript)
    else:
        transcript.status = "processing"
        transcript.provider = active_provider.name
        transcript.model_size = settings.whisper_model_size
        transcript.error_message = None
        transcript.updated_at = now

    job.progress = 15
    db.commit()
    db.refresh(transcript)

    started = time.perf_counter()
    try:
        local_path = storage.resolve_path(media.storage_key)
        with tempfile.TemporaryDirectory(prefix="kureator-transcribe-") as tmpdir:
            transcription_path: Path = local_path
            if settings.transcription_extract_audio:
                try:
                    extracted = extract_audio_track(
                        file_path=local_path,
                        output_path=Path(tmpdir) / "audio.wav",
                        ffmpeg_bin=settings.ffmpeg_path,
                        timeout_seconds=min(settings.ffmpeg_timeout_seconds, 600),
                    )
                    transcription_path = extracted
                    job.progress = 30
                    db.commit()
                except MissingAudioError as exc:
                    # Missing source file is fatal; FFmpeg decode issues fall back to direct decode.
                    if not local_path.exists():
                        raise
                    logger.warning(
                        "FFmpeg audio extraction skipped for job %s; decoding source directly: %s",
                        job.id,
                        exc,
                    )

            result = active_provider.transcribe(
                transcription_path,
                model_size=settings.whisper_model_size,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
                language=settings.whisper_language,
                beam_size=settings.whisper_beam_size,
                vad_filter=settings.whisper_vad_filter,
                has_audio_stream=True,
            )

        # Re-validate any provider output so timestamps and ordering are always safe.
        validated_segments = validate_segments(
            [(seg.start_seconds, seg.end_seconds, seg.text) for seg in result.segments]
        )
        duration_ms = max(0, int(round((time.perf_counter() - started) * 1000)))
        job.progress = 80
        db.commit()

        completed_at = utc_now()
        transcript.language = result.language
        transcript.full_text = " ".join(seg.text for seg in validated_segments).strip()
        transcript.model_size = settings.whisper_model_size
        transcript.provider = active_provider.name
        transcript.processing_duration_ms = duration_ms
        transcript.completed_at = completed_at
        transcript.status = "ready"
        transcript.error_message = None
        transcript.updated_at = completed_at

        db.execute(
            delete(TranscriptSegment).where(TranscriptSegment.transcript_id == transcript.id)
        )
        for seg in validated_segments:
            db.add(
                TranscriptSegment(
                    transcript_id=transcript.id,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    text=seg.text,
                    sequence_number=seg.sequence_number,
                )
            )

        job.state = "succeeded"
        job.progress = 100
        job.error_message = None
        job.completed_at = completed_at
        db.commit()
        logger.info(
            "Transcription job %s succeeded for media %s: %d segments in %d ms.",
            job.id,
            media.id,
            len(validated_segments),
            duration_ms,
        )
    except TranscriptionError as exc:
        logger.warning("Transcription job %s failed (media %s): %s", job.id, media.id, exc)
        _mark_job_failed(db, job.id, media.id, job.workspace_id, str(exc))
    except Exception as exc:
        logger.exception("Unexpected error in transcription job %s (media %s)", job.id, media.id)
        _mark_job_failed(
            db,
            job.id,
            media.id,
            job.workspace_id,
            f"Unexpected worker error: {exc}",
        )
