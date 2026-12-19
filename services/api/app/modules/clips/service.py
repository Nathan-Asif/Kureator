import math
from pathlib import Path
import re
from typing import Iterator
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.storage import StorageProvider, StorageValidationError, sanitize_filename
from app.modules.clips.models import Clip
from app.modules.clips.schemas import ClipCreateRequest
from app.modules.highlights.models import HighlightCandidate
from app.modules.media.models import ProcessingJob, utc_now
from app.modules.media.service import get_workspace_media


CLIP_RENDER_JOB_TYPE = "clip.render"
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
