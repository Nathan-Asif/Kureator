# Kureator Worker (`services/worker`)

Celery workers and asynchronous media-processing pipelines.

## Structure

- `tasks/` — Celery task definitions (transcription, vision inference, clip rendering)
- `pipelines/` — FFmpeg media extraction, frame sampling, and audio processing stages
