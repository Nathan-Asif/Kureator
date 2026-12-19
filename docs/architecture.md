# Kureator System Architecture

## Overview

Kureator is organized as a modular monorepo designed for **native local development without Docker**, separating the Next.js web client, FastAPI control plane, Python background media-processing workers, LangGraph agent orchestration (Kuro), and offline ML training pipelines.

## Service Boundaries

- **Web Client (`apps/web`)**: Next.js App Router UI (Node.js) organized by product module (`auth`, `workspaces`, `media`, `highlights`, `clips`, `kuro`, `analytics`, `integrations`).
- **API Control Plane (`services/api`)**: FastAPI service (Python `venv` + Uvicorn) exposing REST endpoints, enforcing workspace boundaries, and dispatching asynchronous jobs.
- **Media & AI Workers (`services/worker`)**: Native Python background worker handling host FFmpeg segmentation, transcription, vision inference, and clip rendering. Designed behind a clean worker/queue interface so Redis/Celery can be plugged in later without rewriting pipeline logic.
- **Storage Abstraction (`services/api` / `services/worker`)**: Local filesystem storage for the 7-day MVP, wrapped behind a clean storage provider interface so S3-compatible object storage can replace it later.
- **Database**: PostgreSQL (local installation or hosted).
- **Kuro Orchestrator (`services/api/app/modules/kuro`)**: Centralized LangGraph-based assistant coordinating six logical agent roles (`Supervisor / Orchestrator`, `Content Planner`, `Clip Analyst`, `Publishing Assistant`, `Livestream Assistant`, `Analytics Assistant`).
- **ML Pipelines (`ml/`)**: Offline training, feature engineering, dataset manifests, and evaluation for `HighlightRanker v1` (local XGBoost) and `Kureator Vision v1` (local or Google Colab).

## Data Flow

1. Creator uploads or links media in `apps/web`.
2. `services/api` stores media via the local storage provider, records metadata in PostgreSQL, and enqueues a job in `services/worker`.
3. Python background workers invoke host FFmpeg to extract audio/frames, run transcription, and run `Kureator Vision v1` and `HighlightRanker v1`.
4. Ranked highlight candidates and generated clips are surfaced in the UI and through Kuro.
