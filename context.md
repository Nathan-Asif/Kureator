# Kureator — Project Context (`context.md`)

## 1. Project Identity & Academic Scope
- **Name:** Kureator — Agentic AI-Powered Creator Automation and Livestream Intelligence SaaS
- **Scope:** 7-day academic AI semester-project MVP (not a production SaaS deployment).
- **Workflow:** `research → create → upload → transcribe → analyze → clip → publish`

## 2. Core Stack & Repository Boundaries
- `apps/web/` — Next.js / TypeScript frontend, organized by product module under `src/modules/`
- `services/api/` — Python FastAPI backend, organized by domain module under `app/modules/`
- `services/worker/` — Celery workers and FFmpeg media-processing pipelines
- `ml/highlight_ranker/` — XGBoost `HighlightRanker v1` (features, training, evaluation)
- `ml/kureator_vision/` — Fine-tuned specialist `Kureator Vision v1` (training, evaluation)
- `ml/datasets/manifests/` — Dataset provenance and split manifests
- `packages/contracts/` — Shared OpenAPI / API contracts
- `infra/docker/` — Local development infrastructure
- `docs/` — Architecture, API, and ML documentation (note: `docs/` is currently listed in `.gitignore`)
- `tests/` — Shared test fixtures
- `.github/workflows/` — Future CI configuration

## 3. Critical Architecture Decisions
- **Centralized AI Assistant (Kuro):** Single LangGraph orchestrator coordinating 6 logical agent roles (Research & Trend, Script & Creation, Ingestion & Transcription, Highlight & Vision Analysis, Clipping & Packaging, Publishing & Analytics).
- **Hybrid Intelligence:** LLM agent orchestration paired with two custom ML models (`HighlightRanker v1` and `Kureator Vision v1`).
- **Contract-First Integration:** Cross-module API changes must be defined in `packages/contracts/` before implementation.
- **No Android/Java:** Explicitly out of scope for this repository.

## 4. Module Ownership Boundaries
- Frontend work → `apps/web/`
- API endpoints & domain logic → `services/api/app/modules/<domain>/`
- Async media & inference jobs → `services/worker/`
- ML experiments & evaluation → `ml/highlight_ranker/` or `ml/kureator_vision/`
- Do not modify another team's module without explicit coordination.

## 5. AI/ML Training Requirements
- All dataset sources and train/val/test splits must be recorded in `ml/datasets/manifests/`.
- Never fabricate metrics, datasets, or model weights; run reproducible offline evaluation under each model's `eval/` directory.

## 6. Current Implementation Status
- **Completed:** `M0-01` — Modular monorepo directory structure, `README.md`, `docs/`, and `context.md`.
- **Pending:** Official Kureator logo asset (missing from repo; expected at `apps/web/public/assets/kureator-logo.png`), Docker infrastructure, dependencies, OpenAPI contracts, FastAPI/Next.js code, Celery workers, and ML pipelines.

## 7. Antigravity Operating Restrictions
- Do not install dependencies, download model weights, start/stop servers, or run live browser tests unless explicitly instructed by the task.
- Do not run `git add`, `git commit`, or `git push`.
- Do not invent or replace the official Kureator logo.
- Preserve existing working code and `.gitignore` conventions unless explicitly tasked to change them.

## 8. Next Recommended Task
- **M0-02 / M1-01:** Add the official Kureator logo to `apps/web/public/assets/`, decide whether `docs/` should be untracked or removed from `.gitignore`, and scaffold `infra/docker/` + `packages/contracts/` OpenAPI baseline.
