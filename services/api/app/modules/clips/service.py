import math
from pathlib import Path
import re
from typing import Iterator
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.storage import StorageProvider, StorageValidationError, sanitize_filename
from app.modules.billing.service import (
    lock_workspace_subscription_for_update,
    reserve_workspace_quota,
    resolve_workspace_entitlements,
)
from app.modules.clips.models import Clip
from app.modules.clips.schemas import ClipCreateRequest, ClipExportRequest
from app.modules.highlights.models import HighlightCandidate
from app.modules.media.models import ProcessingJob, utc_now
from app.modules.media.service import CLIP_EXPORT_JOB_TYPE, get_workspace_media


CLIP_RENDER_JOB_TYPE = "clip.render"
CLIP_EXPORT_QUOTA_FEATURE = "clip_exports_monthly"
ACTIVE_CLIP_STATUSES = ("queued", "rendering")
_RANGE_HEADER_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_STREAM_CHUNK_BYTES = 256 * 1024  # 256 KiB


class InvalidByteRangeError(ValueError):
    """Raised when an HTTP Range header is malformed or unsatisfiable."""


def _derive_clip_title(
    raw_title: str | None,
    media_title: str,
    highlight: HighlightCandidate | None,
    start_seconds: float,
    end_seconds: float,
) -> str:
    candidate = (raw_title or "").strip()
    if candidate:
        return candidate[:200]
    if highlight is not None:
        return f"{media_title[:160]} (Highlight #{highlight.rank})"[:200]
    return f"{media_title[:160]} ({start_seconds:.1f}s-{end_seconds:.1f}s)"[:200]


def create_clip_render_job(
    db: Session,
    settings: Settings,
    workspace_id: UUID,
    payload: ClipCreateRequest,
) -> tuple[Clip, ProcessingJob]:
    """Validate media/highlight ownership and bounds, then create Clip and clip.render job."""
    media = get_workspace_media(db=db, workspace_id=workspace_id, media_id=payload.media_id)

    if media.status != "ready" or media.duration_seconds is None or media.duration_seconds <= 0:
        raise ApiError(
            status_code=422,
            code="MEDIA_NOT_READY",
            message=(
                "Media asset must be in 'ready' status with a valid duration before "
                f"rendering clips (current: '{media.status}')."
            ),
        )

    highlight: HighlightCandidate | None = None
    if payload.highlight_candidate_id is not None:
        highlight = db.scalar(
            select(HighlightCandidate).where(
                HighlightCandidate.id == payload.highlight_candidate_id,
                HighlightCandidate.workspace_id == workspace_id,
                HighlightCandidate.media_id == media.id,
            )
        )
        if highlight is None:
            raise ApiError(
                status_code=404,
                code="RESOURCE_NOT_FOUND",
                message="The requested highlight candidate was not found for this media asset in this workspace.",
            )

        existing_active = db.scalar(
            select(Clip).where(
                Clip.workspace_id == workspace_id,
                Clip.media_id == media.id,
                Clip.highlight_candidate_id == highlight.id,
                Clip.status.in_(ACTIVE_CLIP_STATUSES),
            )
        )
        if existing_active is not None:
            raise ApiError(
                status_code=409,
                code="CLIP_RENDER_ALREADY_ACTIVE",
                message="A render job is already queued or running for this highlight candidate.",
                details={
                    "clip_id": str(existing_active.id),
                    "job_id": str(existing_active.render_job_id)
                    if existing_active.render_job_id
                    else None,
                },
            )

        start_seconds = (
            payload.start_seconds
            if payload.start_seconds is not None
            else float(highlight.start_seconds)
        )
        end_seconds = (
            payload.end_seconds
            if payload.end_seconds is not None
            else float(highlight.end_seconds)
        )
        if (
            payload.end_seconds is None
            and end_seconds > media.duration_seconds
            and (end_seconds - media.duration_seconds) <= 0.1
        ):
            end_seconds = float(media.duration_seconds)
    else:
        if payload.start_seconds is None or payload.end_seconds is None:
            raise ApiError(
                status_code=422,
                code="INVALID_CLIP_RANGE",
                message="Provide either highlight_candidate_id or both start_seconds and end_seconds.",
            )
        start_seconds = float(payload.start_seconds)
        end_seconds = float(payload.end_seconds)

    if start_seconds < 0.0 or end_seconds <= start_seconds:
        raise ApiError(
            status_code=422,
            code="INVALID_CLIP_RANGE",
            message="Clip start_seconds must be >= 0 and end_seconds must be greater than start_seconds.",
        )

    if end_seconds > media.duration_seconds:
        raise ApiError(
            status_code=422,
            code="INVALID_CLIP_RANGE",
            message=(
                f"Clip end_seconds ({end_seconds:.2f}s) exceeds media duration "
                f"({media.duration_seconds:.2f}s)."
            ),
        )

    duration_seconds = round(end_seconds - start_seconds, 3)
    if duration_seconds < 0.1:
        raise ApiError(
            status_code=422,
            code="INVALID_CLIP_RANGE",
            message="Clip duration must be at least 0.1 seconds.",
        )

    caption_cfg = payload.captions
    render_config_json = {
        "aspect_ratio": "9:16",
        "width": settings.clip_output_width,
        "height": settings.clip_output_height,
        "captions": {
            "enabled": caption_cfg.enabled if caption_cfg is not None else True,
            "font_name": (caption_cfg.font_name if caption_cfg and caption_cfg.font_name else settings.clip_caption_font_name),
            "font_size": (caption_cfg.font_size if caption_cfg and caption_cfg.font_size else settings.clip_caption_font_size),
            "margin_v": (caption_cfg.margin_v if caption_cfg and caption_cfg.margin_v else settings.clip_caption_margin_v),
            "max_chars_per_line": (
                caption_cfg.max_chars_per_line
                if caption_cfg and caption_cfg.max_chars_per_line
                else settings.clip_caption_max_chars_per_line
            ),
            "max_lines": (
                caption_cfg.max_lines
                if caption_cfg and caption_cfg.max_lines
                else settings.clip_caption_max_lines
            ),
        },
    }

    now = utc_now()
    job = ProcessingJob(
        media_id=media.id,
        workspace_id=workspace_id,
        job_type=CLIP_RENDER_JOB_TYPE,
        state="queued",
        progress=0,
        created_at=now,
    )
    db.add(job)
    db.flush()

    clip = Clip(
        workspace_id=workspace_id,
        media_id=media.id,
        highlight_candidate_id=highlight.id if highlight is not None else None,
        render_job_id=job.id,
        title=_derive_clip_title(payload.title, media.title, highlight, start_seconds, end_seconds),
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        storage_key=None,
        width=settings.clip_output_width,
        height=settings.clip_output_height,
        duration_seconds=duration_seconds,
        status="queued",
        error_message=None,
        render_config_json=render_config_json,
        created_at=now,
        updated_at=now,
    )
    db.add(clip)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="CLIP_RENDER_ALREADY_ACTIVE",
            message="A render job is already queued or running for this clip.",
        ) from exc

    db.refresh(clip)
    db.refresh(job)
    return clip, job


def _even_dimension(value: float) -> int:
    rounded = int(round(value))
    return max(2, rounded - (rounded % 2))


def resolve_export_resolution_height(summary, max_supported_height: int) -> int:
    """Resolve the plan's maximum export height, capped at the currently supported height."""
    entitlement = summary.entitlements.get("export_resolution")
    raw_value = None
    if entitlement is not None and entitlement.config_json:
        raw_value = entitlement.config_json.get("value")
    parsed = 720
    if isinstance(raw_value, int):
        parsed = raw_value
    elif isinstance(raw_value, str):
        token = raw_value.strip().lower()
        if token in ("4k", "uhd"):
            parsed = 2160
        elif re.fullmatch(r"\d+k", token):
            parsed = int(token[:-1]) * 540
        else:
            digits = re.sub(r"[^0-9]", "", token)
            if digits:
                parsed = int(digits)
    return max(144, min(parsed, max_supported_height))


def compute_export_dimensions(
    source_width: int | None,
    source_height: int | None,
    max_height: int,
) -> tuple[int, int]:
    """Compute output dimensions that preserve aspect ratio and never upscale."""
    width = source_width if source_width and source_width > 0 else 1280
    height = source_height if source_height and source_height > 0 else 720
    if height <= max_height:
        return _even_dimension(width), _even_dimension(height)
    scale = max_height / height
    return _even_dimension(width * scale), _even_dimension(max_height)


def resolve_export_entitlements(summary, settings: Settings) -> tuple[int, bool]:
    """Return (max_output_height, apply_kureator_watermark) for the active plan."""
    max_height = resolve_export_resolution_height(
        summary, settings.clip_export_max_resolution_height
    )
    removal = summary.entitlements.get("custom_branding_watermark_removal")
    watermark_free = bool(removal is not None and removal.bool_value is True)
    return max_height, not watermark_free


def create_highlight_export_job(
    db: Session,
    settings: Settings,
    workspace_id: UUID,
    payload: ClipExportRequest,
) -> tuple[Clip, ProcessingJob]:
    """Validate highlight ownership and bounds, reserve an export, and queue a clip.export job."""
    highlight = db.scalar(
        select(HighlightCandidate).where(
            HighlightCandidate.id == payload.highlight_candidate_id,
            HighlightCandidate.workspace_id == workspace_id,
        )
    )
    if highlight is None:
        raise ApiError(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="The requested highlight candidate was not found in this workspace.",
        )

    media = get_workspace_media(db=db, workspace_id=workspace_id, media_id=highlight.media_id)
    if media.status != "ready" or media.duration_seconds is None or media.duration_seconds <= 0:
        raise ApiError(
            status_code=422,
            code="MEDIA_NOT_READY",
            message=(
                "Media asset must be in 'ready' status with a valid duration before "
                f"exporting clips (current: '{media.status}')."
            ),
        )

    start_seconds = float(highlight.start_seconds)
    end_seconds = float(highlight.end_seconds)
    if end_seconds > media.duration_seconds and (end_seconds - media.duration_seconds) <= 0.1:
        end_seconds = float(media.duration_seconds)

    if start_seconds < 0.0 or end_seconds <= start_seconds:
        raise ApiError(
            status_code=422,
            code="INVALID_CLIP_RANGE",
            message="Highlight start must be >= 0 and end must be greater than start.",
        )
    if end_seconds > media.duration_seconds:
        raise ApiError(
            status_code=422,
            code="INVALID_CLIP_RANGE",
            message=(
                f"Highlight end ({end_seconds:.2f}s) exceeds media duration "
                f"({media.duration_seconds:.2f}s)."
            ),
        )

    duration_seconds = round(end_seconds - start_seconds, 3)
    if duration_seconds < 0.1:
        raise ApiError(
            status_code=422,
            code="INVALID_CLIP_RANGE",
            message="Clip duration must be at least 0.1 seconds.",
        )

    existing_active = db.scalar(
        select(Clip).where(
            Clip.workspace_id == workspace_id,
            Clip.media_id == media.id,
            Clip.highlight_candidate_id == highlight.id,
            Clip.status.in_(ACTIVE_CLIP_STATUSES),
        )
    )
    if existing_active is not None:
        raise ApiError(
            status_code=409,
            code="CLIP_EXPORT_ALREADY_ACTIVE",
            message="An export is already queued or rendering for this highlight.",
            details={
                "clip_id": str(existing_active.id),
                "job_id": str(existing_active.render_job_id)
                if existing_active.render_job_id
                else None,
            },
        )

    # Serialize concurrent export quota reservations on the workspace subscription row.
    lock_workspace_subscription_for_update(db, workspace_id=workspace_id)
    summary = resolve_workspace_entitlements(db, workspace_id=workspace_id)
    max_height, apply_watermark = resolve_export_entitlements(summary, settings)
    out_width, out_height = compute_export_dimensions(media.width, media.height, max_height)

    now = utc_now()
    job_id = uuid4()
    clip_id = uuid4()
    job = ProcessingJob(
        id=job_id,
        media_id=media.id,
        workspace_id=workspace_id,
        job_type=CLIP_EXPORT_JOB_TYPE,
        state="queued",
        progress=0,
        created_at=now,
    )
    clip = Clip(
        id=clip_id,
        workspace_id=workspace_id,
        media_id=media.id,
        highlight_candidate_id=highlight.id,
        render_job_id=job_id,
        title=_derive_clip_title(
            payload.title, media.title, highlight, start_seconds, end_seconds
        ),
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        storage_key=None,
        width=out_width,
        height=out_height,
        duration_seconds=duration_seconds,
        status="queued",
        error_message=None,
        render_config_json={
            "mode": "highlight_export",
            "aspect_ratio": "source",
            "source_width": media.width,
            "source_height": media.height,
            "width": out_width,
            "height": out_height,
            "resolution": f"{max_height}p",
            "watermark": apply_watermark,
            "watermark_text": (
                settings.clip_export_watermark_text if apply_watermark else None
            ),
            "watermark_font_file": (
                settings.clip_export_watermark_font_file if apply_watermark else None
            ),
            "has_audio": media.audio_codec is not None,
            "crf": settings.clip_export_crf,
            "preset": settings.clip_export_preset,
            "audio_bitrate": settings.clip_export_audio_bitrate,
            "highlight_rank": highlight.rank,
            "highlight_score": highlight.score,
            "plan_code": summary.plan_code,
        },
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    try:
        db.flush()
        db.add(clip)
        db.flush()
        reserve_workspace_quota(
            db,
            workspace_id=workspace_id,
            feature_key=CLIP_EXPORT_QUOTA_FEATURE,
            amount=1,
            idempotency_key=f"clip_export:reserve:{job_id}",
            resource_type="clip_export",
            resource_id=str(job_id),
            metadata={
                "clip_id": str(clip_id),
                "media_id": str(media.id),
                "highlight_candidate_id": str(highlight.id),
            },
        )
    except ApiError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="CLIP_EXPORT_ALREADY_ACTIVE",
            message="An export is already queued or rendering for this highlight.",
        ) from exc

    db.refresh(clip)
    db.refresh(job)
    return clip, job


def list_workspace_clips(
    db: Session,
    workspace_id: UUID,
    page: int,
    page_size: int,
    media_id: UUID | None = None,
) -> tuple[list[Clip], int, int]:
    """Return paginated clips scoped to the given workspace (and optional media_id)."""
    filters = [Clip.workspace_id == workspace_id]
    if media_id is not None:
        filters.append(Clip.media_id == media_id)

    total_items = db.scalar(select(func.count()).select_from(Clip).where(*filters)) or 0
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    offset = (page - 1) * page_size

    stmt = (
        select(Clip)
        .where(*filters)
        .order_by(Clip.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.scalars(stmt).all())
    return items, total_items, total_pages


def get_workspace_clip(db: Session, workspace_id: UUID, clip_id: UUID) -> Clip:
    """Return a single workspace-scoped clip record or raise 404."""
    clip = db.scalar(
        select(Clip).where(Clip.id == clip_id, Clip.workspace_id == workspace_id)
    )
    if clip is None:
        raise ApiError(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="The requested clip was not found in this workspace.",
        )
    return clip


def resolve_ready_clip_file(
    db: Session,
    storage: StorageProvider,
    workspace_id: UUID,
    clip_id: UUID,
) -> tuple[Clip, Path]:
    """Validate clip readiness and resolve its stored MP4 path safely."""
    clip = get_workspace_clip(db=db, workspace_id=workspace_id, clip_id=clip_id)
    if clip.status != "ready" or not clip.storage_key:
        raise ApiError(
            status_code=409,
            code="CLIP_NOT_READY",
            message=f"Clip is not ready for playback or download (current status: '{clip.status}').",
        )

    try:
        file_path = storage.resolve_path(clip.storage_key)
    except StorageValidationError as exc:
        raise ApiError(
            status_code=404,
            code="CLIP_FILE_MISSING",
            message="Rendered clip file could not be resolved.",
        ) from exc

    if not file_path.exists() or not file_path.is_file():
        raise ApiError(
            status_code=404,
            code="CLIP_FILE_MISSING",
            message="Rendered clip file was not found in storage.",
        )
    return clip, file_path


def safe_clip_download_filename(title: str, clip_id: UUID) -> str:
    """Build a safe .mp4 filename for Content-Disposition headers."""
    cleaned = sanitize_filename(title)
    stem = Path(cleaned).stem or f"clip-{clip_id}"
    return f"{stem}.mp4"


def parse_byte_range(range_header: str, file_size: int) -> tuple[int, int]:
    """Parse a single HTTP Range header into inclusive (start, end) byte offsets."""
    if file_size <= 0:
        raise InvalidByteRangeError("Cannot serve byte range for empty file.")

    match = _RANGE_HEADER_RE.match(range_header.strip())
    if not match:
        raise InvalidByteRangeError("Malformed or multi-part Range header.")

    start_raw, end_raw = match.groups()
    if not start_raw and not end_raw:
        raise InvalidByteRangeError("Empty byte range.")

    if not start_raw:
        # Suffix range: bytes=-N
        suffix_len = int(end_raw)
        if suffix_len <= 0:
            raise InvalidByteRangeError("Suffix byte length must be positive.")
        start = max(0, file_size - suffix_len)
        end = file_size - 1
        return start, end

    start = int(start_raw)
    if start >= file_size:
        raise InvalidByteRangeError("Requested range start is beyond end of file.")

    if not end_raw:
        end = file_size - 1
    else:
        end = min(int(end_raw), file_size - 1)

    if end < start:
        raise InvalidByteRangeError("Requested range end precedes range start.")

    return start, end


def iter_file_range(
    file_path: Path,
    start: int,
    end: int,
    chunk_size: int = _STREAM_CHUNK_BYTES,
) -> Iterator[bytes]:
    """Yield bytes from file_path for the inclusive range [start, end]."""
    remaining = (end - start) + 1
    with file_path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk
