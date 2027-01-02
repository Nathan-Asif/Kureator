from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.storage import StorageProvider
from app.modules.clips.schemas import (
    ClipCreateRequest,
    ClipExportRequest,
    ClipItem,
    ClipJobAccepted,
    PaginatedClipsResponse,
)
from app.modules.clips.service import (
    InvalidByteRangeError,
    create_clip_render_job,
    create_highlight_export_job,
    get_workspace_clip,
    iter_file_range,
    list_workspace_clips,
    parse_byte_range,
    resolve_ready_clip_file,
    safe_clip_download_filename,
)
from app.modules.media.router import get_storage_provider
from app.modules.media.schemas import JobStatus, PaginationMeta

router = APIRouter()


@router.post(
    "/clips",
    tags=["Clips"],
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ClipJobAccepted,
    summary="Queue vertical clip rendering",
    description=(
        "Creates a clip record from a highlight candidate or explicit timestamps and queues "
        "an asynchronous FFmpeg 9:16 vertical render job with optional burned-in captions."
    ),
)
def create_clip(
    payload: ClipCreateRequest,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipJobAccepted:
    clip, job = create_clip_render_job(
        db=db,
        settings=settings,
        workspace_id=identity.workspace_id,
        payload=payload,
    )
    return ClipJobAccepted(
        clip=ClipItem.model_validate(clip),
        job=JobStatus.model_validate(job),
    )


@router.post(
    "/clips/export",
    tags=["Clips"],
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ClipJobAccepted,
    summary="Export a ranked highlight as an MP4 clip",
    description=(
        "Reserves a monthly clip export, validates highlight bounds and plan entitlements, "
        "and queues an aspect-preserving FFmpeg MP4 export job with optional watermark."
    ),
)
def export_highlight_clip(
    payload: ClipExportRequest,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipJobAccepted:
    clip, job = create_highlight_export_job(
        db=db,
        settings=settings,
        workspace_id=identity.workspace_id,
        payload=payload,
    )
    return ClipJobAccepted(
        clip=ClipItem.model_validate(clip),
        job=JobStatus.model_validate(job),
    )


@router.get(
    "/clips",
    tags=["Clips"],
    response_model=PaginatedClipsResponse,
    summary="List workspace clips",
    description="Returns paginated clips scoped to the configured workspace.",
)
def list_clips(
    media_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedClipsResponse:
    items, total_items, total_pages = list_workspace_clips(
        db=db,
        workspace_id=identity.workspace_id,
        page=page,
        page_size=page_size,
        media_id=media_id,
    )
    return PaginatedClipsResponse(
        items=[ClipItem.model_validate(item) for item in items],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/clips/{clip_id}",
    tags=["Clips"],
    response_model=ClipItem,
    summary="Get clip details",
    description="Returns clip metadata, render status, and rendering configuration.",
)
def get_clip(
    clip_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ClipItem:
    clip = get_workspace_clip(db=db, workspace_id=identity.workspace_id, clip_id=clip_id)
    return ClipItem.model_validate(clip)


@router.get(
    "/clips/{clip_id}/download",
    tags=["Clips"],
    summary="Download rendered vertical MP4 clip",
    description="Streams the completed MP4 clip as an attachment.",
)
def download_clip(
    clip_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> StreamingResponse:
    clip, file_path = resolve_ready_clip_file(
        db=db,
        storage=storage,
        workspace_id=identity.workspace_id,
        clip_id=clip_id,
    )
    file_size = file_path.stat().st_size
    filename = safe_clip_download_filename(clip.title, clip.id)

    return StreamingResponse(
        iter_file_range(file_path, 0, file_size - 1),
        media_type="video/mp4",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(file_size),
            "Accept-Ranges": "bytes",
        },
    )


@router.get(
    "/clips/{clip_id}/preview",
    tags=["Clips"],
    summary="Stream rendered clip for browser preview",
    description="Supports HTTP byte-range requests (206 Partial Content) for seeking.",
)
def preview_clip(
    clip_id: UUID,
    range_header: str | None = Header(default=None, alias="Range"),
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> Response:
    clip, file_path = resolve_ready_clip_file(
        db=db,
        storage=storage,
        workspace_id=identity.workspace_id,
        clip_id=clip_id,
    )
    file_size = file_path.stat().st_size
    filename = safe_clip_download_filename(clip.title, clip.id)

    if range_header is None:
        return StreamingResponse(
            iter_file_range(file_path, 0, file_size - 1),
            status_code=status.HTTP_200_OK,
            media_type="video/mp4",
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
                "Content-Disposition": f'inline; filename="{filename}"',
            },
        )

    try:
        start, end = parse_byte_range(range_header, file_size)
    except InvalidByteRangeError:
        return Response(
            status_code=416,
            headers={
                "Content-Range": f"bytes */{file_size}",
                "Accept-Ranges": "bytes",
            },
        )

    content_length = (end - start) + 1
    return StreamingResponse(
        iter_file_range(file_path, start, end),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type="video/mp4",
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(content_length),
            "Content-Disposition": f'inline; filename="{filename}"',
        },
    )
