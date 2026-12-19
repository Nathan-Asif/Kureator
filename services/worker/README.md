# Kureator Worker (`services/worker`)

Native Python background worker and media-processing pipelines (using host FFmpeg and Faster-Whisper).

> **Architecture Note:** For the 7-day academic MVP, jobs run via a lightweight native Python background worker without Docker, Redis, or Celery. Jobs are claimed from PostgreSQL `processing_jobs` using `FOR UPDATE SKIP LOCKED`.

## Structure

- `worker/runner.py` — Native worker polling loop (`--once` or continuous)
- `worker/bootstrap.py` — Resolves `services/api` imports and `.env` configuration
- `worker/tasks/transcribe_and_highlight.py` — PostgreSQL job claiming and execution handler (`media.transcribe_and_highlight`)
- `worker/tasks/render_clip.py` — FFmpeg vertical clip render task (`clip.render`)
- `worker/pipelines/transcribe.py` — Faster-Whisper transcription with process-level model caching
- `worker/pipelines/highlight_ranker.py` — Deterministic baseline highlight ranking (`baseline_heuristic_v1`)
- `worker/pipelines/captions.py` — Clip-relative ASS subtitle cue builder and escaping
- `worker/pipelines/clip_renderer.py` — Safe FFmpeg subprocess 9:16 H.264/AAC MP4 renderer (`+faststart`)

## Requirements & Model Installation

1. **FFmpeg / FFprobe (Required)**: Install FFmpeg on the host and ensure `ffmpeg` and `ffprobe` are on `PATH` (or configure `FFMPEG_PATH` and `FFPROBE_PATH` in `services/api/.env`). FFmpeg must include `libx264`, `aac`, and `libass` (`ass` filter) support for vertical rendering and burned-in captions.
2. **Python Dependencies**: Install `services/worker/requirements.txt` in your virtual environment (e.g., `services/api/.venv` or a dedicated `services/worker/.venv`):
   ```powershell
   pip install -r services/worker/requirements.txt
   ```
3. **Whisper Model Weights**: Models are **not** downloaded during startup or migrations. On the first transcription job, Faster-Whisper downloads the configured `WHISPER_MODEL_SIZE` (default `base`, ~150 MB) from Hugging Face Hub into the local cache. To pre-download manually offline:
   ```powershell
   python -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8')"
   ```

## Execution Commands

From `services/worker/` (using `services/api/.venv` or worker venv):

```powershell
# Continuous polling worker
..\api\.venv\Scripts\python.exe -m worker.runner

# Process at most one queued job and exit
..\api\.venv\Scripts\python.exe -m worker.runner --once
```

## Render Configuration (`services/api/.env`)

- `FFMPEG_PATH=ffmpeg`, `FFMPEG_TIMEOUT_SECONDS=300`
- `CLIP_RENDER_CRF=23`, `CLIP_RENDER_PRESET=medium`, `CLIP_AUDIO_BITRATE=128k`
- `CLIP_OUTPUT_WIDTH=1080`, `CLIP_OUTPUT_HEIGHT=1920`
- `CLIP_CAPTION_FONT_NAME=Arial`, `CLIP_CAPTION_FONT_SIZE=56`, `CLIP_CAPTION_MARGIN_V=160`
- `CLIP_CAPTION_MAX_CHARS_PER_LINE=28`, `CLIP_CAPTION_MAX_LINES=2`

## Manual End-to-End Validation (M3-01)

1. Run `alembic upgrade head` in `services/api/`.
2. Start FastAPI (`uvicorn app.main:app --reload`) and the worker (`python -m worker.runner`).
3. Upload & transcribe a video (`POST /api/v1/media`, `POST /api/v1/media/{media_id}/transcribe`), then list highlights (`GET /api/v1/media/{media_id}/highlights`).
4. Queue a vertical clip render: `POST /api/v1/clips` with `{"media_id": "...", "highlight_candidate_id": "..."}` (`202 Accepted`).
5. Poll `GET /api/v1/jobs/{job_id}` and `GET /api/v1/clips/{clip_id}` until `ready`.
6. Verify `GET /api/v1/clips/{clip_id}/preview` (with `Range: bytes=0-1023` -> `206 Partial Content`) and `GET /api/v1/clips/{clip_id}/download` (`200 OK` MP4).
