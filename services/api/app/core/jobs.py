from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID, uuid4


@dataclass(frozen=True)
class EnqueuedJob:
    """Lightweight descriptor for an enqueued background job."""

    job_id: UUID
    job_type: str
    payload: dict[str, Any]


class JobDispatcher(Protocol):
    """Abstract job queue boundary so Redis/Celery can replace local workers later."""

    def enqueue(self, job_type: str, payload: dict[str, Any]) -> EnqueuedJob:
        """Enqueue a background task and return its descriptor."""
        ...


class PythonBackgroundJobDispatcher:
    """Placeholder native Python job dispatcher (no Redis/Celery required)."""

    def enqueue(self, job_type: str, payload: dict[str, Any]) -> EnqueuedJob:
        return EnqueuedJob(job_id=uuid4(), job_type=job_type, payload=payload)
