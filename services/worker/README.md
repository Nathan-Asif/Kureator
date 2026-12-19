# Kureator Worker (`services/worker`)

Native Python background worker and media-processing pipelines (using host FFmpeg and Faster-Whisper).

> **Architecture Note:** For the 7-day academic MVP, jobs run via a lightweight native Python background worker without Docker, Redis, or Celery. Jobs are claimed from PostgreSQL `processing_jobs` using `FOR UPDATE SKIP LOCKED`.

## Structure

- `worker/runner.py` — Native worker polling loop (`--once` or continuous)
- `worker/bootstrap.py` — Resolves `services/api` imports and `.env` configuration
- `worker/tasks/transcribe_and_highlight.py` — PostgreSQL job claiming and execution handler
- `worker/pipelines/transcribe.py` — Faster-Whisper transcription with process-level model caching
- `worker/pipelines/highlight_ranker.py` — Deterministic baseline highlight ranking (`baseline_heuristic_v1`)

## Requirements & Model Installation

1. **FFmpeg / FFprobe**: Install FFmpeg on the host and ensure `ffmpeg` and `ffprobe` are on `PATH` (required by M1-01 inspection and PyAV/Faster-Whisper audio decoding).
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
