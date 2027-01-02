from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.storage import LocalFilesystemStorage, StorageProvider
from app.modules.media.schemas import (
    JobStatus,
    MediaItem,
    MediaUploadResponse,
    PaginatedMediaResponse,
    PaginationMeta,
)
from app.modules.media.service import (
    delete_workspace_media,
    get_workspace_job,
    get_workspace_media,
    ingest_uploaded_video,
    list_workspace_media,
)

router = APIRouter()


def get_storage_provider(settings: Settings = Depends(get_settings)) -> StorageProvider:
    """Return the configured StorageProvider implementation."""
    return LocalFilesystemStorage(settings.storage_root)


@router.post(
    "/media",
    tags=["Media"],
    status_code=status.HTTP_201_CREATED,
    response_model=MediaUploadResponse,
    summary="Upload and inspect a video asset",
    description=(
        "Accepts a multipart video upload, persists it to local storage, creates media "
        "and job records in PostgreSQL, and runs synchronous FFprobe metadata extraction. "
        "Restricted to configured local development mode until authentication is implemented."
    ),
)
def upload_media(
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=200),
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
    settings: Settings = Depends(get_settings),
) -> MediaUploadResponse:
    """Upload a video file, persist metadata/job, and inspect it synchronously with FFprobe."""
    try:
        media, job = ingest_uploaded_video(
            db=db,
            storage=storage,
            settings=settings,
            identity=identity,
            file_stream=file.file,
            original_filename=file.filename,
            content_type=file.content_type,
            title=title,
        )
    finally:
        file.file.close()

    return MediaUploadResponse(
        media=MediaItem.model_validate(media),
        job=JobStatus.model_validate(job),
    )


@router.get(
    "/media",
    tags=["Media"],
    response_model=PaginatedMediaResponse,
    summary="List workspace media assets",
    description="Returns paginated media assets scoped to the configured development workspace.",
)
def list_media(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedMediaResponse:
    items, total_items, total_pages = list_workspace_media(
        db=db,
        workspace_id=identity.workspace_id,
        page=page,
        page_size=page_size,
    )
    return PaginatedMediaResponse(
        items=[MediaItem.model_validate(item) for item in items],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/media/{media_id}",
    tags=["Media"],
    response_model=MediaItem,
    summary="Get media asset details",
    description="Returns a single media asset scoped to the configured development workspace.",
)
def get_media(
    media_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> MediaItem:
    media = get_workspace_media(db=db, workspace_id=identity.workspace_id, media_id=media_id)
    return MediaItem.model_validate(media)


@router.delete(
    "/media/{media_id}",
    tags=["Media"],
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a media asset and release workspace storage",
    description="Permanently deletes a workspace-scoped media asset, its stored file, and releases its storage usage.",
)
def delete_media(
    media_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> None:
    delete_workspace_media(
        db=db,
        storage=storage,
        workspace_id=identity.workspace_id,
        media_id=media_id,
    )


@router.get(
    "/jobs/{job_id}",
    tags=["Jobs"],
    response_model=JobStatus,
    summary="Get processing job status",
    description="Returns persistent processing job state, progress, and error metadata.",
)
def get_job(
    job_id: UUID,
    identity: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> JobStatus:
    job = get_workspace_job(db=db, workspace_id=identity.workspace_id, job_id=job_id)
    return JobStatus.model_validate(job)
