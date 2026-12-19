import logging
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.storage import StorageProvider
from app.modules.clips.models import Clip
from app.modules.highlights.models import Transcript
from app.modules.media.models import Media, ProcessingJob, utc_now
from worker.pipelines.captions import (
    CaptionStyle,
    build_caption_cues,
    render_ass_subtitles,
)
from worker.pipelines.clip_renderer import (
    ClipRenderError,
    ClipRenderRequest,
    render_vertical_clip,
)

logger = logging.getLogger(__name__)

CLIP_RENDER_JOB_TYPE = "clip.render"


def _mark_clip_job_failed(
    db: Session,
    job_id,
    clip_id,
    error_message: str,
) -> None:
    db.rollback()
    failed_at = utc_now()
    truncated = error_message[:2000]

    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id))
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


def _build_caption_style(settings: Settings, render_config: dict) -> CaptionStyle:
    caption_cfg = render_config.get("captions") or {}
    return CaptionStyle(
        enabled=bool(caption_cfg.get("enabled", True)),
        font_name=str(caption_cfg.get("font_name") or settings.clip_caption_font_name),
        font_size=int(caption_cfg.get("font_size") or settings.clip_caption_font_size),
        margin_v=int(caption_cfg.get("margin_v") or settings.clip_caption_margin_v),
        max_chars_per_line=int(
            caption_cfg.get("max_chars_per_line") or settings.clip_caption_max_chars_per_line
        ),
        max_lines=int(caption_cfg.get("max_lines") or settings.clip_caption_max_lines),
        play_res_x=settings.clip_output_width,
        play_res_y=settings.clip_output_height,
    )


def process_clip_render_job(
    db: Session,
    job: ProcessingJob,
    storage: StorageProvider,
    settings: Settings,
) -> None:
    """Execute FFmpeg vertical clip rendering and caption burn-in for a claimed job."""
    clip = db.scalar(select(Clip).where(Clip.render_job_id == job.id))
    if clip is None:
        _mark_clip_job_failed(db, job.id, None, f"Clip record for job {job.id} not found.")
        return

    media = db.scalar(select(Media).where(Media.id == clip.media_id))
    if media is None:
        _mark_clip_job_failed(
            db,
            job.id,
            clip.id,
            f"Source media record {clip.media_id} not found.",
        )
        return

    clip.status = "rendering"
    clip.error_message = None
    clip.updated_at = utc_now()
    job.progress = 15
    db.commit()

    output_key = f"clips/{clip.workspace_id}/{clip.id}.mp4"

    try:
        input_path = storage.resolve_path(media.storage_key)
        output_path = storage.resolve_path(output_key)

        render_config = dict(clip.render_config_json or {})
        style = _build_caption_style(settings, render_config)

        ass_content: str | None = None
        caption_reason = "disabled"
        cue_count = 0

        if style.enabled:
            transcript = db.scalar(
                select(Transcript)
                .options(selectinload(Transcript.segments))
                .where(
                    Transcript.media_id == media.id,
                    Transcript.workspace_id == clip.workspace_id,
                )
            )
            if transcript is None or transcript.status != "ready" or not transcript.segments:
                caption_reason = "no_transcript"
            else:
                cues = build_caption_cues(
                    segments=transcript.segments,
                    clip_start_seconds=clip.start_seconds,
                    clip_end_seconds=clip.end_seconds,
                    max_chars_per_line=style.max_chars_per_line,
                    max_lines=style.max_lines,
                )
                cue_count = len(cues)
                if not cues:
                    caption_reason = "no_segments_in_range"
                else:
                    ass_content = render_ass_subtitles(cues=cues, style=style)
                    caption_reason = "burned_in"

        job.progress = 35
        db.commit()

        has_audio = media.audio_codec is not None
        render_request = ClipRenderRequest(
            input_path=input_path,
            output_path=output_path,
            start_seconds=clip.start_seconds,
            end_seconds=clip.end_seconds,
            width=clip.width,
            height=clip.height,
            has_audio=has_audio,
            ffmpeg_bin=settings.ffmpeg_path,
            timeout_seconds=settings.ffmpeg_timeout_seconds,
            crf=settings.clip_render_crf,
            preset=settings.clip_render_preset,
            audio_bitrate=settings.clip_audio_bitrate,
        )
        result = render_vertical_clip(render_request, ass_content=ass_content)

        render_config.update(
            {
                "captions_applied": result.captions_applied,
                "caption_reason": caption_reason,
                "cue_count": cue_count,
                "has_audio": has_audio,
                "crf": settings.clip_render_crf,
                "preset": settings.clip_render_preset,
                "file_size_bytes": result.file_size_bytes,
            }
        )

        completed_at = utc_now()
        clip.storage_key = output_key
        clip.status = "ready"
        clip.error_message = None
        clip.render_config_json = render_config
        clip.updated_at = completed_at

        job.state = "succeeded"
        job.progress = 100
        job.error_message = None
        job.completed_at = completed_at
        db.commit()

        logger.info(
            "Completed clip render job %s for clip %s (captions=%s, reason=%s, size=%d bytes).",
            job.id,
            clip.id,
            result.captions_applied,
            caption_reason,
            result.file_size_bytes,
        )
    except ClipRenderError as exc:
        logger.warning("Clip render failed for job %s (clip %s): %s", job.id, clip.id, exc)
        storage.delete(output_key)
        _mark_clip_job_failed(db, job.id, clip.id, str(exc))
    except Exception as exc:
        logger.exception("Unexpected error rendering clip job %s (clip %s)", job.id, clip.id)
        storage.delete(output_key)
        _mark_clip_job_failed(
            db,
            job.id,
            clip.id,
            "Unexpected worker error during clip rendering.",
        )
