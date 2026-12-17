# Kureator System Architecture

## Overview

Kureator is organized as a modular monorepo separating the Next.js web client, FastAPI control plane, Celery media-processing workers, LangGraph agent orchestration (Kuro), and offline ML training pipelines.

## Service Boundaries

- **Web Client (`apps/web`)**: Next.js App Router UI organized by product module (`auth`, `workspaces`, `media`, `highlights`, `clips`, `kuro`, `analytics`, `integrations`).
- **API Control Plane (`services/api`)**: FastAPI service exposing REST endpoints, enforcing workspace boundaries, and dispatching asynchronous jobs.
- **Media & AI Workers (`services/worker`)**: Celery workers handling FFmpeg segmentation, transcription, vision inference, and clip rendering.
- **Kuro Orchestrator (`services/api/app/modules/kuro`)**: Centralized LangGraph-based assistant coordinating six logical agent roles across the creator workflow.
- **ML Pipelines (`ml/`)**: Offline training, feature engineering, dataset manifests, and evaluation for `HighlightRanker v1` (XGBoost) and `Kureator Vision v1`.

## Data Flow

1. Creator uploads or links media in `apps/web`.
2. `services/api` records metadata and enqueues processing in `services/worker`.
3. Workers extract audio/frames, run transcription, and invoke `Kureator Vision v1` and `HighlightRanker v1`.
4. Ranked highlight candidates and generated clips are surfaced in the UI and through Kuro.
