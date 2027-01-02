import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.storage import StorageProvider
from app.modules.billing.service import (
    finalize_workspace_quota,
    refund_workspace_quota,
)
from app.modules.clips.models import Clip
from app.modules.media.models import Media, ProcessingJob, utc_now
from worker.pipelines.clip_exporter import ClipExportRequest, render_export_clip
from worker.pipelines.clip_renderer import ClipRenderError

logger = logging.getLogger(__name__)

CLIP_EXPORT_JOB_TYPE = "clip.export"
EXPORT_QUOTA_FEATURE = "clip_exports_monthly"


def _safe_delete_output(storage: StorageProvider, output_key: str) -> None:
    try:
        storage.delete(output_key)
    except Exception:
        pass


def _refund_export_quota(db: Session, job: ProcessingJob) -> None:
    """Idempotently refund one reserved clip export after failure or cancellation."""
    try:
        refund_workspace_quota(
            db,
            workspace_id=job.workspace_id,
            feature_key=EXPORT_QUOTA_FEATURE,
            amount=1,
            idempotency_key=f"clip_export:refund:{job.id}",
            resource_type="clip_export",
            resource_id=str(job.id),
            metadata={"reason": "export_failed"},
        )
    except Exception:
        logger.exception("Could not refund clip export quota for job %s", job.id)


def _mark_export_failed(
    db: Session,
    job_id,
    clip_id,
    error_message: str,
) -> None:
    db.rollback()
    failed_at = utc_now()
    truncated = error_message[:2000]

    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id))
    if job is not None and job.state == "cancelled":
        # Media deletion already cancelled and refunded this job.
        return

    if job is not None:
        job.state = "failed"
        job.progress = 100
        job.error_message = truncated
        job.completed_at = failed_at

    if clip_id is not None:
        clip = db.scalar(select(Clip).where(Clip.id == clip_id))
        if clip is not None:
            clip.status = "failed"
            clip.storage_key = None
            clip.error_message = truncated
            clip.updated_at = failed_at

    db.commit()
    if job is not None:
        _refund_export_quota(db, job)


def process_clip_export_job(
    db: Session,
    job: ProcessingJob,
    storage: StorageProvider,
    settings: Settings,
) -> None:
    """Execute an aspect-preserving highlight MP4 export for a claimed job."""
    job_id = job.id
    workspace_id = job.workspace_id

    clip = db.scalar(
        select(Clip).where(
            Clip.render_job_id == job_id,
            Clip.workspace_id == workspace_id,
        )
    )
    if clip is None:
        _mark_export_failed(db, job_id, None, f"Clip record for job {job_id} not found.")
        return

    clip_id = clip.id
    media = db.scalar(
        select(Media).where(
            Media.id == clip.media_id,
            Media.workspace_id == workspace_id,
        )
    )
    if media is None:
        _mark_export_failed(
            db,
            job_id,
            clip_id,
            f"Source media record {clip.media_id} was not found.",
        )
        return

    if media.status != "ready" or media.duration_seconds is None or media.duration_seconds <= 0:
        _mark_export_failed(
            db,
            job_id,
            clip_id,
            f"Source media must be ready before export (current: '{media.status}').",
        )
        return

    if clip.end_seconds > media.duration_seconds:
        _mark_export_failed(
            db,
            job_id,
            clip_id,
            "Highlight timestamps exceed the source media duration.",
        )
        return

    # Copy all plain data needed for FFmpeg, then release the transaction before rendering.
    media_storage_key = media.storage_key
    start_seconds = clip.start_seconds
    end_seconds = clip.end_seconds
    width = clip.width
    height = clip.height
    render_config = dict(clip.render_config_json or {})
    has_audio = media.audio_codec is not None
    watermark = bool(render_config.get("watermark", True))
    watermark_text = str(
        render_config.get("watermark_text") or settings.clip_export_watermark_text
    )
    font_file = render_config.get("watermark_font_file") or settings.clip_export_watermark_font_file

    clip.status = "rendering"
    clip.error_message = None
    clip.updated_at = utc_now()
    job.progress = 15
    db.commit()

    output_key = f"clips/{workspace_id}/{clip_id}.mp4"

    try:
        input_path = storage.resolve_path(media_storage_key)
        output_path = storage.resolve_path(output_key)
        request = ClipExportRequest(
            input_path=input_path,
            output_path=output_path,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            width=width,
            height=height,
            has_audio=has_audio,
            watermark=watermark,
            watermark_text=watermark_text,
            watermark_font_file=Path(font_file) if font_file else None,
            ffmpeg_bin=settings.ffmpeg_path,
            timeout_seconds=settings.ffmpeg_timeout_seconds,
            crf=int(render_config.get("crf") or settings.clip_export_crf),
            preset=str(render_config.get("preset") or settings.clip_export_preset),
            audio_bitrate=str(
                render_config.get("audio_bitrate") or settings.clip_export_audio_bitrate
            ),
        )
        result = render_export_clip(request)

        # No transaction was held open during FFmpeg. Reload fresh state so a media
        # deletion that ran concurrently wins instead of publishing a deleted clip.
        fresh_job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id))
        fresh_clip = db.scalar(select(Clip).where(Clip.id == clip_id))
        if fresh_job is None or fresh_clip is None or fresh_job.state == "cancelled":
            db.rollback()
            _safe_delete_output(storage, output_key)
            return

        render_config.update(
            {
                "export_applied": True,
                "watermark_applied": result.watermark_applied,
                "output_width": result.width,
                "output_height": result.height,
                "file_size_bytes": result.file_size_bytes,
                "rendered_duration_seconds": result.duration_seconds,
                "has_audio": has_audio,
            }
        )

        completed_at = utc_now()
        fresh_clip.storage_key = output_key
        fresh_clip.status = "ready"
        fresh_clip.error_message = None
        fresh_clip.render_config_json = render_config
        fresh_clip.updated_at = completed_at

        fresh_job.state = "succeeded"
        fresh_job.progress = 100
        fresh_job.error_message = None
        fresh_job.completed_at = completed_at
        db.commit()

        # Finalize the already-reserved export exactly once on success.
        try:
            finalize_workspace_quota(
                db,
                workspace_id=workspace_id,
                feature_key=EXPORT_QUOTA_FEATURE,
                idempotency_key=f"clip_export:finalize:{job_id}",
                resource_type="clip_export",
                resource_id=str(job_id),
                metadata={"clip_id": str(clip_id)},
            )
        except Exception:
            logger.exception("Could not finalize clip export quota for job %s", job_id)

        logger.info(
            "Completed clip export job %s for clip %s (%dx%d, watermark=%s, size=%d bytes).",
            job_id,
            clip_id,
            result.width,
            result.height,
            result.watermark_applied,
            result.file_size_bytes,
        )
    except ClipRenderError as exc:
        logger.warning("Clip export failed for job %s (clip %s): %s", job_id, clip_id, exc)
        _safe_delete_output(storage, output_key)
        _mark_export_failed(db, job_id, clip_id, str(exc))
    except Exception:
        logger.exception("Unexpected error exporting clip job %s (clip %s)", job_id, clip_id)
        _safe_delete_output(storage, output_key)
        _mark_export_failed(
            db,
            job_id,
            clip_id,
            "Unexpected worker error during clip export.",
        )
