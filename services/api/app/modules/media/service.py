import math
from typing import BinaryIO
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, DevIdentity
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.storage import (
    FileTooLargeError,
    StorageProvider,
    StorageValidationError,
    sanitize_filename,
)
from app.modules.media.ffprobe import (
    FFprobeUnavailableError,
    MediaInspectionError,
    probe_video,
)
from app.modules.media.models import Media, ProcessingJob, utc_now


def _derive_title(raw_title: str | None, sanitized_filename: str) -> str:
    """Derive a clean display title from explicit input or sanitized filename."""
    candidate = (raw_title or "").strip()
    if candidate:
        return candidate[:200]
    return sanitized_filename[:200]


def ingest_uploaded_video(
    db: Session,
    storage: StorageProvider,
    settings: Settings,
    identity: AuthContext | DevIdentity,
    file_stream: BinaryIO,
    original_filename: str | None,
    content_type: str | None,
    title: str | None = None,
) -> tuple[Media, ProcessingJob]:
    """Persist an uploaded video, create media/job records, and run synchronous FFprobe inspection."""
    try:
        stored = storage.save_stream(
            workspace_id=identity.workspace_id,
            stream=file_stream,
            original_filename=original_filename,
            content_type=content_type,
            max_size_bytes=settings.max_upload_size_bytes,
        )
    except FileTooLargeError as exc:
        raise ApiError(status_code=413, code="FILE_TOO_LARGE", message=str(exc)) from exc
    except StorageValidationError as exc:
        raise ApiError(status_code=400, code="INVALID_MEDIA_UPLOAD", message=str(exc)) from exc

    now = utc_now()
    media = Media(
        workspace_id=identity.workspace_id,
        owner_user_id=identity.user_id,
        title=_derive_title(title, stored.sanitized_filename),
        source_type="upload",
        original_filename=sanitize_filename(original_filename),
        storage_key=stored.storage_key,
        mime_type=stored.mime_type,
        file_size_bytes=stored.file_size_bytes,
        status="processing",
        created_at=now,
        updated_at=now,
    )
    db.add(media)
    db.flush()

    job = ProcessingJob(
        media_id=media.id,
        workspace_id=identity.workspace_id,
        job_type="media.probe",
        state="running",
        progress=0,
        created_at=now,
        started_at=now,
    )
    db.add(job)
    db.commit()
    db.refresh(media)
    db.refresh(job)

    local_path = storage.resolve_path(stored.storage_key)
    try:
        metadata = probe_video(
            file_path=local_path,
            ffprobe_bin=settings.ffprobe_path,
            timeout_seconds=settings.ffprobe_timeout_seconds,
        )
    except FFprobeUnavailableError as exc:
        failed_at = utc_now()
        media.status = "failed"
        media.updated_at = failed_at
        job.state = "failed"
        job.progress = 100
        job.error_message = str(exc)
        job.completed_at = failed_at
        db.commit()
        raise ApiError(
            status_code=503,
            code="FFPROBE_UNAVAILABLE",
            message=str(exc),
            details={"media_id": str(media.id), "job_id": str(job.id)},
        ) from exc
    except MediaInspectionError as exc:
        failed_at = utc_now()
        media.status = "failed"
        media.updated_at = failed_at
        job.state = "failed"
        job.progress = 100
        job.error_message = str(exc)
        job.completed_at = failed_at
        db.commit()
        raise ApiError(
            status_code=422,
            code="MEDIA_INSPECTION_FAILED",
            message=str(exc),
            details={"media_id": str(media.id), "job_id": str(job.id)},
        ) from exc

    completed_at = utc_now()
    media.duration_seconds = metadata.duration_seconds
    media.width = metadata.width
    media.height = metadata.height
    media.fps = metadata.fps
    media.video_codec = metadata.video_codec
    media.audio_codec = metadata.audio_codec
    media.status = "ready"
    media.updated_at = completed_at

    job.state = "succeeded"
    job.progress = 100
    job.error_message = None
    job.completed_at = completed_at

    db.commit()
    db.refresh(media)
    db.refresh(job)
    return media, job


def list_workspace_media(
    db: Session,
    workspace_id: UUID,
    page: int,
    page_size: int,
) -> tuple[list[Media], int, int]:
    """Return paginated media records scoped to the given workspace."""
    total_items = db.scalar(
        select(func.count()).select_from(Media).where(Media.workspace_id == workspace_id)
    ) or 0
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    offset = (page - 1) * page_size

    stmt = (
        select(Media)
        .where(Media.workspace_id == workspace_id)
        .order_by(Media.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.scalars(stmt).all())
    return items, total_items, total_pages


def get_workspace_media(db: Session, workspace_id: UUID, media_id: UUID) -> Media:
    """Return a single workspace-scoped media record or raise 404."""
    media = db.scalar(
        select(Media).where(Media.id == media_id, Media.workspace_id == workspace_id)
    )
    if media is None:
        raise ApiError(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="The requested media asset was not found in this workspace.",
        )
    return media


def get_workspace_job(db: Session, workspace_id: UUID, job_id: UUID) -> ProcessingJob:
    """Return a single workspace-scoped processing job or raise 404."""
    job = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.id == job_id,
            ProcessingJob.workspace_id == workspace_id,
        )
    )
    if job is None:
        raise ApiError(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="The requested processing job was not found in this workspace.",
        )
    return job
