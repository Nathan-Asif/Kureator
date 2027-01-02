import argparse
import logging
import signal
import time

from worker.bootstrap import bootstrap_paths

bootstrap_paths()

from app.core.config import get_settings  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.core.storage import LocalFilesystemStorage  # noqa: E402
from worker.pipelines.transcribe import WhisperModelManager  # noqa: E402
from worker.tasks.generate_highlights import (  # noqa: E402
    HIGHLIGHT_JOB_TYPE,
    process_generate_highlights_job,
)
from worker.tasks.export_clip import (  # noqa: E402
    process_clip_export_job,
)
from worker.tasks.render_clip import (  # noqa: E402
    CLIP_RENDER_JOB_TYPE,
    process_clip_render_job,
)
from worker.tasks.transcribe_and_highlight import (  # noqa: E402
    TRANSCRIBE_HIGHLIGHT_JOB_TYPE,
    claim_next_job,
    process_transcribe_and_highlight_job,
)
from worker.tasks.transcribe_media import (  # noqa: E402
    TRANSCRIBE_ONLY_JOB_TYPE,
    process_transcribe_job,
)

logger = logging.getLogger("kureator.worker")
CLIP_EXPORT_JOB_TYPE = "clip.export"
SUPPORTED_WORKER_JOB_TYPES = (
    TRANSCRIBE_ONLY_JOB_TYPE,
    HIGHLIGHT_JOB_TYPE,
    TRANSCRIBE_HIGHLIGHT_JOB_TYPE,
    CLIP_RENDER_JOB_TYPE,
    CLIP_EXPORT_JOB_TYPE,
)


def run_once(model_manager: WhisperModelManager | None = None) -> bool:
    """Claim and process at most one queued job. Returns True if a job was processed."""
    settings = get_settings()
    storage = LocalFilesystemStorage(settings.storage_root)
    session_factory = get_session_factory()
    manager = model_manager or WhisperModelManager()

    with session_factory() as db:
        job = claim_next_job(db, job_types=SUPPORTED_WORKER_JOB_TYPES)
        if job is None:
            return False

        logger.info("Claimed job %s (%s) for media %s", job.id, job.job_type, job.media_id)
        if job.job_type == CLIP_RENDER_JOB_TYPE:
            process_clip_render_job(
                db=db,
                job=job,
                storage=storage,
                settings=settings,
            )
        elif job.job_type == CLIP_EXPORT_JOB_TYPE:
            process_clip_export_job(
                db=db,
                job=job,
                storage=storage,
                settings=settings,
            )
        elif job.job_type == TRANSCRIBE_ONLY_JOB_TYPE:
            process_transcribe_job(
                db=db,
                job=job,
                storage=storage,
                settings=settings,
                model_manager=manager,
            )
        elif job.job_type == HIGHLIGHT_JOB_TYPE:
            process_generate_highlights_job(
                db=db,
                job=job,
                settings=settings,
            )
        else:
            process_transcribe_and_highlight_job(
                db=db,
                job=job,
                storage=storage,
                settings=settings,
                model_manager=manager,
            )
        return True


def run_worker(once: bool = False) -> None:
    """Run the native PostgreSQL-backed worker polling loop."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    model_manager = WhisperModelManager()
    running = True

    def _handle_stop(signum, _frame):
        nonlocal running
        logger.info("Received signal %s; shutting down worker after current iteration.", signum)
        running = False

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    logger.info(
        "Kureator native worker started (model=%s, device=%s, compute_type=%s, poll=%.1fs).",
        settings.whisper_model_size,
        settings.whisper_device,
        settings.whisper_compute_type,
        settings.worker_poll_interval_seconds,
    )

    while running:
        processed = False
        try:
            processed = run_once(model_manager=model_manager)
        except Exception:
            logger.exception("Worker loop error while polling/processing jobs.")

        if once:
            break

        if not processed:
            time.sleep(max(0.2, settings.worker_poll_interval_seconds))


def main() -> None:
    parser = argparse.ArgumentParser(description="Kureator native background worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Claim and process at most one queued job, then exit.",
    )
    args = parser.parse_args()
    run_worker(once=args.once)


if __name__ == "__main__":
    main()
