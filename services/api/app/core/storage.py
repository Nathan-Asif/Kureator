from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from typing import BinaryIO, Protocol
from uuid import UUID, uuid4

ALLOWED_VIDEO_EXTENSIONS: dict[str, str] = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}

ALLOWED_VIDEO_MIME_TYPES: set[str] = {
    "video/mp4",
    "video/quicktime",
    "video/x-matroska",
    "video/webm",
    "application/octet-stream",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")
_CHUNK_SIZE_BYTES = 1024 * 1024  # 1 MiB


class StorageValidationError(ValueError):
    """Raised when an upload or storage key fails validation."""


class FileTooLargeError(StorageValidationError):
    """Raised when a streamed upload exceeds the configured size limit."""


@dataclass(frozen=True)
class StoredObject:
    """Metadata returned after securely persisting an uploaded file."""

    storage_key: str
    sanitized_filename: str
    mime_type: str
    file_size_bytes: int


def sanitize_filename(filename: str | None) -> str:
    """Sanitize a client-supplied filename for safe display."""
    if not filename:
        return "video"
    # Strip any Windows or POSIX directory components
    base = PureWindowsPath(PurePosixPath(filename).name).name
    base = base.replace("\x00", "").strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip(" .")
    if not cleaned:
        return "video"
    return cleaned[:200]


def validate_video_extension(filename: str | None, content_type: str | None = None) -> tuple[str, str]:
    """Validate file extension and MIME type against approved video formats."""
    sanitized = sanitize_filename(filename)
    ext = Path(sanitized).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise StorageValidationError(
            f"Unsupported video format '{ext or 'none'}'. Allowed extensions: {allowed}."
        )

    normalized_mime = (content_type or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_VIDEO_MIME_TYPES:
        raise StorageValidationError(
            f"Unsupported content type '{normalized_mime}' for video upload."
        )

    resolved_mime = (
        normalized_mime
        if normalized_mime and normalized_mime != "application/octet-stream"
        else ALLOWED_VIDEO_EXTENSIONS[ext]
    )
    return ext, resolved_mime


class StorageProvider(Protocol):
    """Abstract storage boundary so local storage can be swapped for S3 or Supabase Storage later."""

    def resolve_path(self, key: str) -> Path:
        """Resolve a storage key to a concrete local path (when applicable)."""
        ...

    def save_stream(
        self,
        workspace_id: UUID,
        stream: BinaryIO,
        original_filename: str | None,
        content_type: str | None,
        max_size_bytes: int,
    ) -> StoredObject:
        """Stream an uploaded file to storage, validating format and size."""
        ...

    def delete(self, key: str) -> None:
        """Delete a stored object if it exists."""
        ...


class LocalFilesystemStorage:
    """Local filesystem storage provider for Docker-free MVP development."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def resolve_path(self, key: str) -> Path:
        """Resolve a relative storage key safely inside the configured root."""
        if not key or "\x00" in key:
            raise StorageValidationError("Invalid empty or null-byte storage key")
        clean_key = key.lstrip("/\\")
        if Path(clean_key).is_absolute():
            raise StorageValidationError("Absolute storage keys are not permitted")
        root_resolved = self.root.resolve()
        target = (root_resolved / clean_key).resolve()
        if root_resolved not in target.parents:
            raise StorageValidationError("Invalid storage key outside root directory")
        return target

    def save_stream(
        self,
        workspace_id: UUID,
        stream: BinaryIO,
        original_filename: str | None,
        content_type: str | None,
        max_size_bytes: int,
    ) -> StoredObject:
        """Stream an upload to disk using a server-generated UUID storage key."""
        sanitized_name = sanitize_filename(original_filename)
        ext, resolved_mime = validate_video_extension(sanitized_name, content_type)
        storage_key = f"media/{workspace_id}/{uuid4()}{ext}"
        target_path = self.resolve_path(storage_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        total_bytes = 0
        try:
            with target_path.open("wb") as out_file:
                while True:
                    chunk = stream.read(_CHUNK_SIZE_BYTES)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_size_bytes:
                        raise FileTooLargeError(
                            f"Upload exceeds maximum allowed size of {max_size_bytes} bytes."
                        )
                    out_file.write(chunk)

            if total_bytes == 0:
                raise StorageValidationError("Uploaded video file is empty.")
        except Exception:
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            raise

        return StoredObject(
            storage_key=storage_key,
            sanitized_filename=sanitized_name,
            mime_type=resolved_mime,
            file_size_bytes=total_bytes,
        )

    def delete(self, key: str) -> None:
        """Delete a stored file if present."""
        target = self.resolve_path(key)
        if target.exists() and target.is_file():
            target.unlink(missing_ok=True)
