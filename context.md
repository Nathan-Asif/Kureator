# Kureator — Project Context (`context.md`)

## 1. Project Identity & Academic Scope
- **Name:** Kureator — Agentic AI-Powered Creator Automation and Livestream Intelligence SaaS
- **Scope:** 7-day academic AI semester-project MVP (not a production SaaS deployment).
- **Workflow:** `research → create → upload → transcribe → analyze → clip → publish`

## 2. Core Stack & Repository Boundaries (Docker-Free Native Dev)
- `apps/web/` — Next.js + TypeScript frontend via Node.js (`src/modules/*`)
- `services/api/` — Python FastAPI backend via Python `venv` + Uvicorn (`app/modules/*`)
- `services/worker/` — Native Python background worker + host FFmpeg pipelines (Redis/Celery deferred behind a clean queue interface)
- `ml/highlight_ranker/` — XGBoost `HighlightRanker v1` trained locally (features, training, evaluation)
- `ml/kureator_vision/` — Fine-tuned specialist `Kureator Vision v1` trained locally or on Google Colab
- `ml/datasets/manifests/` — Dataset provenance and split manifests
- `packages/contracts/` — Shared OpenAPI / API contracts
- `docs/` — PRD, work plan, architecture, API, and ML documentation (tracked in Git)
- `tests/` — Shared test fixtures
- `.github/workflows/` — Future CI configuration

## 3. Critical Architecture Decisions
- **Docker-Free Native Development:** No Docker is required for development or MVP deployment. Use Node.js, Python `venv` + Uvicorn, local or hosted PostgreSQL, host FFmpeg, local filesystem storage, and a native Python background worker.
- **Swappable Interfaces:** Keep local filesystem storage and the Python background worker behind clean provider/queue interfaces so S3-compatible storage and Redis/Celery can be plugged in later.
- **Centralized AI Assistant (Kuro):** Single LangGraph orchestrator coordinating **6 logical agent roles** (1 supervisor + 5 specialists):
  1. `Supervisor / Orchestrator`
  2. `Content Planner`
  3. `Clip Analyst`
  4. `Publishing Assistant`
  5. `Livestream Assistant`
  6. `Analytics Assistant`
- **Hybrid Intelligence:** LLM agent orchestration paired with `HighlightRanker v1` (XGBoost) and `Kureator Vision v1`.
- **Contract-First Integration:** Cross-module API changes must be defined in `packages/contracts/` before implementation.
- **No Android/Java:** Explicitly out of scope for this repository.

## 4. Brand, Theme & Logo Assets
- **Official Logos:** Preserved in `apps/web/public/assets/imgs/` (`primary-logo-black.png`, `primary-logo-white.png`, `secondary-logo-black.png`, `secondary-logo-white.png`). Do not redraw, modify, or replace them.
- **Color & Theme System (PRD Appendix):** Dark-first creator workspace (`#101014` canvas, `#1B1B21` raised surfaces) with coherent light mode (`#FAFAFB` / `#FFFFFF`), accented by a warm **coral-to-rose** gradient (`brand.coral` `#FF704F` → `brand.rose` `#F94B6C` → `brand.pink` `#E91E73`; `linear-gradient(120deg, #FF704F 0%, #F94B6C 52%, #E91E73 100%)`). Avoid generic neon violet/purple AI-slop styling.

## 5. Module Ownership Boundaries
- Frontend work → `apps/web/`
- API endpoints & domain logic → `services/api/app/modules/<domain>/`
- Async media & inference jobs → `services/worker/`
- ML experiments & evaluation → `ml/highlight_ranker/` or `ml/kureator_vision/`
- Do not modify another team's module without explicit coordination.

## 6. AI/ML Training Requirements
- Record all dataset sources and train/val/test splits in `ml/datasets/manifests/`.
- Never fabricate metrics, datasets, or model weights; run reproducible offline evaluation under each model's `eval/` directory.

## 7. Current Implementation Status
- **Completed:**
  - `M0-01` & `M0-02A`: Modular monorepo structure, Docker-free native architecture, official logo assets, `docs/`, `.gitignore`, `README.md`, and `context.md`.
  - `M0-02B`: OpenAPI 3.1 contract (`packages/contracts/openapi/kureator-api-v1.yaml`), FastAPI skeleton (`services/api/app/main.py`, `GET /api/v1/health`, PostgreSQL config, `StorageProvider` / `JobDispatcher` boundaries, `requirements.txt`, `.env.example`), and Next.js App Router shell (`apps/web/src/app/page.tsx`, coral-to-rose theme tokens, `src/lib/api-client.ts`, `package.json`, `.env.example`).
  - `M1-01`: Media ingestion, PostgreSQL persistence, and synchronous FFprobe inspection (`services/api/app/modules/media/`, `services/api/app/core/storage.py`, `services/api/app/core/auth.py`, `services/api/app/core/errors.py`, Alembic setup + `0001_initial_media_and_jobs.py`, aligned `packages/contracts/openapi/kureator-api-v1.yaml`, and unit tests in `services/api/tests/`). Protected endpoints require `APP_ENV=development` + `ALLOW_DEV_IDENTITY=true` + `DEV_WORKSPACE_ID` + `DEV_USER_ID` until auth is implemented.
  - `M2-01` (code complete, pending manual runtime verification): Faster-Whisper transcription & deterministic baseline highlight ranking (`services/worker/worker/`, `services/api/app/modules/highlights/`, Alembic `0002_transcripts_and_highlights.py`, extended `packages/contracts/openapi/kureator-api-v1.yaml`, and unit tests in `services/api/tests/test_highlights_api.py` and `services/worker/tests/test_transcription_and_highlights.py`).
  - `M3-01` (code complete, pending manual runtime verification): FFmpeg 9:16 vertical clip rendering with burned-in ASS captions (`services/api/app/modules/clips/`, Alembic `0003_clips.py`, `services/worker/worker/pipelines/captions.py`, `services/worker/worker/pipelines/clip_renderer.py`, `services/worker/worker/tasks/render_clip.py`, extended `packages/contracts/openapi/kureator-api-v1.yaml`, and unit tests in `services/api/tests/test_clips_api.py` and `services/worker/tests/test_clip_rendering.py`).
  - `M4` (code complete, pending manual migration & live runtime verification): Authentication, personal workspaces, and RBAC (`services/api/app/core/security.py`, `auth.py` `require_auth_context`, `permissions.py`, `services/api/app/modules/auth/`, `users/`, `workspaces/`, Alembic `0004_auth_workspaces_rbac.py`, migrated `media`/`highlights`/`clips` routers, OpenAPI contract updates, Next.js `/login`, `/register`, `/dashboard`, `/settings`, `/admin` pages + `apps/web/src/lib/session.ts` & `api-client.ts`, and unit tests in `services/api/tests/test_auth_workspaces_rbac.py`). Note: `pwdlib[argon2]` and `pyjwt` are added to `services/api/requirements.txt` and must be installed before production use (stdlib HS256/scrypt fallback is used in dev/test when absent).
- **Pending:** Manual dependency installation (`pip install -r services/api/requirements.txt`), migration execution (`alembic upgrade head`), and runtime verification for M1-01 through M4 (API + native worker + Next.js auth flows), and ML training (XGBoost `HighlightRanker v1` / `Kureator Vision v1`).

## 8. Antigravity Operating Restrictions
- Do not install dependencies, download model weights, start/stop servers, or run live browser tests unless explicitly instructed by the task.
- Do not run `git add`, `git commit`, or `git push`.
- Do not modify or replace the official Kureator logos.

## 9. Next Recommended Task
- **Manual Verification for M2-01, M3-01 & M4:** Install updated API deps (`pip install -r services/api/requirements.txt`), run `alembic upgrade head`, start FastAPI + native worker + Next.js (`npm run dev`), and verify `/register` → `/dashboard` → `/settings` → `/admin` and media/transcribe/clip workflows.
