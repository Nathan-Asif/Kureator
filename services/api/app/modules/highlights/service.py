import math
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ApiError
from app.modules.highlights.models import HighlightCandidate, Transcript
from app.modules.media.models import ProcessingJob, utc_now
from app.modules.media.service import get_workspace_media


TRANSCRIBE_HIGHLIGHT_JOB_TYPE = "media.transcribe_and_highlight"
ACTIVE_JOB_STATES = ("queued", "running")


def enqueue_transcription_job(
    db: Session,
    workspace_id: UUID,
    media_id: UUID,
    force: bool = False,
) -> ProcessingJob:
    """Validate media eligibility, prevent duplicate active jobs, and enqueue transcription."""
    media = get_workspace_media(db=db, workspace_id=workspace_id, media_id=media_id)

    if media.status != "ready":
        raise ApiError(
            status_code=422,
            code="MEDIA_NOT_READY",
            message=f"Media asset must be in 'ready' status before transcription (current: '{media.status}').",
        )

    if media.audio_codec is None:
        raise ApiError(
            status_code=422,
            code="MEDIA_NO_AUDIO",
            message="Media asset has no audio stream to transcribe.",
        )

    existing_job = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.media_id == media.id,
            ProcessingJob.job_type == TRANSCRIBE_HIGHLIGHT_JOB_TYPE,
            ProcessingJob.state.in_(ACTIVE_JOB_STATES),
        )
    )
    if existing_job is not None:
        raise ApiError(
            status_code=409,
            code="JOB_ALREADY_ACTIVE",
            message="A transcription and highlight job is already queued or running for this media asset.",
            details={"job_id": str(existing_job.id), "state": existing_job.state},
        )

    if not force:
        existing_transcript = db.scalar(
            select(Transcript).where(
                Transcript.media_id == media.id,
                Transcript.workspace_id == workspace_id,
            )
        )
        if existing_transcript is not None and existing_transcript.status == "ready":
            raise ApiError(
                status_code=409,
                code="TRANSCRIPT_ALREADY_EXISTS",
                message="Transcript already exists for this media asset. Pass force=true to re-run.",
                details={"transcript_id": str(existing_transcript.id)},
            )

    now = utc_now()
    job = ProcessingJob(
        media_id=media.id,
        workspace_id=workspace_id,
        job_type=TRANSCRIBE_HIGHLIGHT_JOB_TYPE,
        state="queued",
        progress=0,
        created_at=now,
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="JOB_ALREADY_ACTIVE",
            message="A transcription and highlight job is already queued or running for this media asset.",
        ) from exc

    db.refresh(job)
    return job


def get_workspace_transcript(
    db: Session,
    workspace_id: UUID,
    media_id: UUID,
) -> Transcript:
    """Return workspace-scoped transcript with ordered segments, or raise 404."""
    get_workspace_media(db=db, workspace_id=workspace_id, media_id=media_id)

    transcript = db.scalar(
        select(Transcript)
        .options(selectinload(Transcript.segments))
        .where(
            Transcript.media_id == media_id,
            Transcript.workspace_id == workspace_id,
        )
    )
    if transcript is None:
        raise ApiError(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="No transcript was found for this media asset.",
        )
    return transcript


def list_workspace_highlights(
    db: Session,
    workspace_id: UUID,
    media_id: UUID,
    page: int,
    page_size: int,
) -> tuple[list[HighlightCandidate], int, int]:
    """Return paginated ranked highlight candidates scoped to the given workspace and media."""
    get_workspace_media(db=db, workspace_id=workspace_id, media_id=media_id)

    total_items = db.scalar(
        select(func.count())
        .select_from(HighlightCandidate)
        .where(
            HighlightCandidate.media_id == media_id,
            HighlightCandidate.workspace_id == workspace_id,
        )
    ) or 0
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    offset = (page - 1) * page_size

    stmt = (
        select(HighlightCandidate)
        .where(
            HighlightCandidate.media_id == media_id,
            HighlightCandidate.workspace_id == workspace_id,
        )
        .order_by(HighlightCandidate.rank.asc(), HighlightCandidate.start_seconds.asc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.scalars(stmt).all())
    return items, total_items, total_pages
