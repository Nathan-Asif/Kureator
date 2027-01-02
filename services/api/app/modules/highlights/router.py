from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.database import get_db
from app.modules.highlights.schemas import (
    HighlightCandidateItem,
    HighlightGenerationJobAccepted,
    HighlightGenerationStateResponse,
    PaginatedHighlightsResponse,
    TranscribeJobAccepted,
    TranscribeRequest,
    TranscriptionStateResponse,
    TranscriptResponse,
)
from app.modules.highlights.service import (
    ACTIVE_JOB_STATES,
    enqueue_highlight_generation_job,
    enqueue_transcription_job,
    get_workspace_highlight_state,
    get_workspace_transcription_state,
    get_workspace_transcript,
    list_workspace_highlights,
)
from app.modules.media.schemas import JobStatus, PaginationMeta

router = APIRouter()


@router.post(
    "/media/{media_id}/transcribe",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=TranscribeJobAccepted,
    tags=["Transcription"],
    summary="Queue video transcription",
    description=(
        "Reserves processing minutes and queues an asynchronous Faster-Whisper transcription "
        "job for a ready media asset. Prevents duplicate active jobs."
    ),
)
def trigger_transcription(
    media_id: UUID,
    payload: TranscribeRequest | None = Body(default=None),
    identity: AuthContext = Depends(require_auth_context),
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
    tags=["Transcription"],
    response_model=TranscriptResponse,
    summary="Get media transcript and timestamped segments",
    description="Returns transcription status, detected language, full text, and ordered segments.",
)
def get_transcript(
    media_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranscriptResponse:
    transcript = get_workspace_transcript(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
    )
    return TranscriptResponse.model_validate(transcript)


@router.get(
    "/media/{media_id}/transcription",
    tags=["Transcription"],
    response_model=TranscriptionStateResponse,
    summary="Get transcription job status and transcript state",
    description=(
        "Returns the latest transcription job progress/error and the current transcript "
        "with ordered segments, if one exists."
    ),
)
def get_transcription_state(
    media_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranscriptionStateResponse:
    job, transcript = get_workspace_transcription_state(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
    )
    return TranscriptionStateResponse(
        media_id=media_id,
        active=job is not None and job.state in ACTIVE_JOB_STATES,
        job=JobStatus.model_validate(job) if job is not None else None,
        transcript=TranscriptResponse.model_validate(transcript) if transcript is not None else None,
    )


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
    identity: AuthContext = Depends(require_auth_context),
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


@router.post(
    "/media/{media_id}/highlights/generate",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=HighlightGenerationJobAccepted,
    tags=["Highlights"],
    summary="Queue baseline highlight generation",
    description=(
        "Reserves processing minutes and queues an asynchronous highlight generation job "
        "for a ready media asset with a completed transcript. Prevents duplicate active jobs."
    ),
)
def trigger_highlight_generation(
    media_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> HighlightGenerationJobAccepted:
    job = enqueue_highlight_generation_job(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
    )
    return HighlightGenerationJobAccepted(
        media_id=media_id,
        job=JobStatus.model_validate(job),
    )


@router.get(
    "/media/{media_id}/highlights/generation",
    tags=["Highlights"],
    response_model=HighlightGenerationStateResponse,
    summary="Get highlight generation job state",
    description=(
        "Returns the latest highlight generation job progress/error, transcript readiness, "
        "and persisted highlight candidate count."
    ),
)
def get_highlight_generation_state(
    media_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> HighlightGenerationStateResponse:
    job, transcript_ready, highlights_count = get_workspace_highlight_state(
        db=db,
        workspace_id=identity.workspace_id,
        media_id=media_id,
    )
    return HighlightGenerationStateResponse(
        media_id=media_id,
        active=job is not None and job.state in ACTIVE_JOB_STATES,
        transcript_ready=transcript_ready,
        highlights_count=highlights_count,
        job=JobStatus.model_validate(job) if job is not None else None,
    )
