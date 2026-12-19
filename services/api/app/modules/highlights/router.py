from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.auth import DevIdentity, require_dev_identity
from app.core.database import get_db
from app.modules.highlights.schemas import (
    HighlightCandidateItem,
    PaginatedHighlightsResponse,
    TranscribeJobAccepted,
    TranscribeRequest,
    TranscriptResponse,
)
from app.modules.highlights.service import (
    enqueue_transcription_job,
    get_workspace_transcript,
    list_workspace_highlights,
)
from app.modules.media.schemas import JobStatus, PaginationMeta

router = APIRouter()


@router.post(
    "/media/{media_id}/transcribe",
    tags=["Highlights"],
    status_code=status.HTTP_202_ACCEPTED,
    response_model=TranscribeJobAccepted,
    summary="Queue transcription and baseline highlight analysis",
    description=(
        "Queues an asynchronous Faster-Whisper transcription and baseline highlight ranking "
        "job for an uploaded ready media asset. Prevents duplicate active jobs."
    ),
)
def trigger_transcription(
    media_id: UUID,
    payload: TranscribeRequest | None = Body(default=None),
    identity: DevIdentity = Depends(require_dev_identity),
    db: Session = Depends(get_db),
) -> TranscribeJobAccepted:
    force = payload.force if payload is not None else False
    job = enqueue_transcription_job(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
        force=force,
    )
    return TranscribeJobAccepted(
        media_id=media_id,
        job=JobStatus.model_validate(job),
    )


@router.get(
    "/media/{media_id}/transcript",
    tags=["Highlights"],
    response_model=TranscriptResponse,
    summary="Get media transcript and timestamped segments",
    description="Returns transcription status, detected language, full text, and ordered segments.",
)
def get_transcript(
    media_id: UUID,
    identity: DevIdentity = Depends(require_dev_identity),
    db: Session = Depends(get_db),
) -> TranscriptResponse:
    transcript = get_workspace_transcript(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
    )
    return TranscriptResponse.model_validate(transcript)


@router.get(
    "/media/{media_id}/highlights",
    tags=["Highlights"],
    response_model=PaginatedHighlightsResponse,
    summary="List ranked highlight candidates for a media asset",
    description="Returns paginated highlight candidates ranked by the baseline heuristic scorer.",
)
def list_highlights(
    media_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    identity: DevIdentity = Depends(require_dev_identity),
    db: Session = Depends(get_db),
) -> PaginatedHighlightsResponse:
    items, total_items, total_pages = list_workspace_highlights(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
        page=page,
        page_size=page_size,
    )
    return PaginatedHighlightsResponse(
        items=[HighlightCandidateItem.model_validate(item) for item in items],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )
