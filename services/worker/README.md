# Kureator Worker (`services/worker`)

Native Python background worker and media-processing pipelines (using host FFmpeg).

> **Architecture Note:** For the 7-day academic MVP, jobs run via a lightweight native Python background worker without Docker, Redis, or Celery. Keep task dispatch and execution behind a clean queue interface so Redis/Celery can be adopted later without changing pipeline code.

## Structure

- `tasks/` — Background job handlers (transcription, vision inference, highlight ranking, clip rendering)
- `pipelines/` — Host FFmpeg media extraction, frame sampling, and audio processing stages
