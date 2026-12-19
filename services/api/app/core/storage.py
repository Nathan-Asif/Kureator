from pathlib import Path
from typing import Protocol


class StorageProvider(Protocol):
    """Abstract storage boundary so local storage can be swapped for S3 later."""

    def resolve_path(self, key: str) -> Path:
        """Resolve a storage key to a concrete path."""
        ...


class LocalFilesystemStorage:
    """Local filesystem storage provider for Docker-free MVP development."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def resolve_path(self, key: str) -> Path:
        """Resolve a relative storage key safely inside the configured root."""
        clean_key = key.lstrip("/\\")
        target = (self.root / clean_key).resolve()
        root_resolved = self.root.resolve()
        if root_resolved not in target.parents and target != root_resolved:
            raise ValueError("Invalid storage key outside root directory")
        return target
