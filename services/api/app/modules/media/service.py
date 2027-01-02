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
from app.modules.billing.service import (
    get_workspace_storage_used_bytes,
    lock_workspace_subscription_for_update,
    record_media_storage_delta,
    refund_workspace_quota,
    resolve_workspace_entitlements,
)
from app.modules.media.ffprobe import (
    FFprobeUnavailableError,
    MediaInspectionError,
    probe_video,
)
from app.modules.clips.models import Clip
from app.modules.media.models import Media, ProcessingJob, utc_now

TRANSCRIBE_JOB_TYPE = "media.transcribe"
HIGHLIGHT_GENERATION_JOB_TYPE = "media.generate_highlights"
CLIP_RENDER_JOB_TYPE = "clip.render"
CLIP_EXPORT_JOB_TYPE = "clip.export"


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
    """Persist an uploaded video, enforce plan upload/storage quotas, and run synchronous FFprobe inspection."""
    billing_summary = resolve_workspace_entitlements(db, workspace_id=identity.workspace_id)
    upload_ent = billing_summary.entitlements.get("max_upload_size_bytes")
    if upload_ent is not None and not upload_ent.is_unlimited and upload_ent.limit_value is not None:
        max_upload_bytes = int(upload_ent.limit_value)
    else:
        max_upload_bytes = settings.max_upload_size_bytes

    try:
        stored = storage.save_stream(
            workspace_id=identity.workspace_id,
            stream=file_stream,
            original_filename=original_filename,
            content_type=content_type,
            max_size_bytes=max_upload_bytes,
        )
    except FileTooLargeError as exc:
        raise ApiError(
            status_code=413,
            code="UPLOAD_TOO_LARGE",
            message=str(exc),
            details={
                "feature_key": "max_upload_size_bytes",
                "limit_value": max_upload_bytes,
                "plan_code": billing_summary.plan_code,
            },
        ) from exc
    except StorageValidationError as exc:
        raise ApiError(status_code=400, code="INVALID_MEDIA_UPLOAD", message=str(exc)) from exc

    # Lock the workspace subscription row to serialize concurrent uploads against storage quota.
    locked_sub, locked_plan = lock_workspace_subscription_for_update(
        db, workspace_id=identity.workspace_id
    )
    storage_ent_override = next(
        (e for e in locked_plan.entitlements if e.feature_key == "storage_bytes"),
        None,
    )
    storage_is_unlimited = (
        storage_ent_override.is_unlimited if storage_ent_override is not None else False
    )
    storage_limit_bytes = (
        storage_ent_override.limit_value
        if storage_ent_override is not None
        else (
            billing_summary.entitlements["storage_bytes"].limit_value
            if "storage_bytes" in billing_summary.entitlements
            else None
        )
    )
    used_bytes = get_workspace_storage_used_bytes(db, workspace_id=identity.workspace_id)
    if (
        not storage_is_unlimited
        and storage_limit_bytes is not None
        and (used_bytes + stored.file_size_bytes) > storage_limit_bytes
    ):
        storage.delete(stored.storage_key)
        db.rollback()
        raise ApiError(
            status_code=402,
            code="QUOTA_EXCEEDED",
            message=(
                f"Upload exceeds workspace storage limit for plan '{locked_plan.name}'."
            ),
            details={
                "feature_key": "storage_bytes",
                "limit_value": int(storage_limit_bytes),
                "used_value": used_bytes,
                "requested_amount": stored.file_size_bytes,
                "remaining_value": max(0, int(storage_limit_bytes) - used_bytes),
                "plan_code": locked_plan.code,
            },
        )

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
    record_media_storage_delta(
        db,
        workspace_id=identity.workspace_id,
        subscription_id=locked_sub.id,
        delta_bytes=stored.file_size_bytes,
        idempotency_key=f"media:upload:{media.id}",
        media_id=media.id,
        commit=False,
    )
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


def estimate_processing_minutes(duration_seconds: float | None) -> int:
    """Return whole processing minutes to reserve for a media asset (minimum 1)."""
    if duration_seconds is None or duration_seconds <= 0:
        return 1
    return max(1, math.ceil(float(duration_seconds) / 60.0))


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


def delete_workspace_media(
    db: Session,
    storage: StorageProvider,
    workspace_id: UUID,
    media_id: UUID,
) -> None:
    """Permanently delete a workspace media asset, remove its stored file, and release storage usage."""
    locked_sub, _ = lock_workspace_subscription_for_update(db, workspace_id=workspace_id)
    media = db.scalar(
        select(Media).where(Media.id == media_id, Media.workspace_id == workspace_id)
    )
    if media is None:
        raise ApiError(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="The requested media asset was not found in this workspace.",
        )

    # Capture related clip output keys so their files can be removed after the DB commit.
    related_clips = [
        item
        for item in db.scalars(
            select(Clip).where(
                Clip.media_id == media.id,
                Clip.workspace_id == workspace_id,
            )
        ).all()
        if isinstance(item, Clip)
    ]
    clip_storage_keys = [clip.storage_key for clip in related_clips if clip.storage_key]

    # Release reservations held by active processing, highlight, or clip export jobs.
    active_jobs = list(
        db.scalars(
            select(ProcessingJob).where(
                ProcessingJob.media_id == media.id,
                ProcessingJob.job_type.in_(
                    (
                        TRANSCRIBE_JOB_TYPE,
                        HIGHLIGHT_GENERATION_JOB_TYPE,
                        CLIP_RENDER_JOB_TYPE,
                        CLIP_EXPORT_JOB_TYPE,
                    )
                ),
                ProcessingJob.state.in_(("queued", "running")),
            )
        ).all()
    )
    for active_job in active_jobs:
        if active_job.job_type == TRANSCRIBE_JOB_TYPE:
            refund_workspace_quota(
                db,
                workspace_id=workspace_id,
                feature_key="processing_minutes_monthly",
                amount=estimate_processing_minutes(media.duration_seconds),
                idempotency_key=f"transcription:refund:{active_job.id}",
                resource_type="processing_job",
                resource_id=str(active_job.id),
                metadata={"reason": "media_deleted"},
            )
        elif active_job.job_type == HIGHLIGHT_GENERATION_JOB_TYPE:
            refund_workspace_quota(
                db,
                workspace_id=workspace_id,
                feature_key="processing_minutes_monthly",
                amount=estimate_processing_minutes(media.duration_seconds),
                idempotency_key=f"highlights:refund:{active_job.id}",
                resource_type="processing_job",
                resource_id=str(active_job.id),
                metadata={"reason": "media_deleted"},
            )
        elif active_job.job_type == CLIP_EXPORT_JOB_TYPE:
            # Only active (unfinalized) exports are refunded. Completed exports stay charged.
            refund_workspace_quota(
                db,
                workspace_id=workspace_id,
                feature_key="clip_exports_monthly",
                amount=1,
                idempotency_key=f"clip_export:refund:{active_job.id}",
                resource_type="clip_export",
                resource_id=str(active_job.id),
                metadata={"reason": "media_deleted"},
            )
        active_job.state = "cancelled"
        active_job.error_message = "Media asset was deleted."
        active_job.completed_at = utc_now()

    storage_key = media.storage_key
    file_size_bytes = int(media.file_size_bytes or 0)
    media_uuid = media.id

    db.delete(media)
    db.flush()
    record_media_storage_delta(
        db,
        workspace_id=workspace_id,
        subscription_id=locked_sub.id,
        delta_bytes=-file_size_bytes,
        idempotency_key=f"media:delete:{media_uuid}",
        media_id=media_uuid,
        commit=False,
    )
    db.commit()

    # Best-effort file cleanup after DB commit so storage usage never drifts if DB fails.
    try:
        storage.delete(storage_key)
    except Exception:
        pass
    for clip_key in clip_storage_keys:
        try:
            storage.delete(clip_key)
        except Exception:
            pass
