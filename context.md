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
- **Studio Vermilion 2.0:** Primary #C24D35, light accent #C02672, dark accent #DE5B91, light background #F8F7F3, and dark background #151715. Default to dark and persist the user's theme preference. Use the official white logo on dark surfaces and the black logo on light surfaces. The AI companion is named Kuro.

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
  - `M0-02B`: OpenAPI 3.1 contract (`packages/contracts/openapi/kureator-api-v1.yaml`), FastAPI skeleton (`services/api/app/main.py`, `GET /api/v1/health`, PostgreSQL config, `StorageProvider` / `JobDispatcher` boundaries, `requirements.txt`, `.env.example`), and Next.js App Router shell (`apps/web/src/app/page.tsx`, `src/lib/api-client.ts`, `package.json`, `.env.example`).
  - `F1` (web foundation): Restyled landing at `/` and responsive workspace at `/dashboard` with desktop and mobile navigation, persistent theme switching, official logos, reusable UI states, and a Home dashboard with workflow and media empty states. The upload entry point, Kuro, and planned destinations explain availability. The workspace uses M4 session protection and account settings. The media upload and Library entry points are connected in F2.
  - `F2` (internal frontend milestone): Media Upload & Library is implemented and manually accepted on `feat/media-workspace`. Documentation and Git integration are in progress. Roadmap alignment is P1, Phase 2, Track C, Module 04 (Frontend Dashboard) and Module 05 (Media Pipeline & Clip Workspace).
    - Media workspace: Authenticated upload, list and detail API integration with M4 cookies and CSRF. The picker and drag-and-drop accept MP4, MOV, MKV and WEBM. The frontend validates against the server's configurable 500 MiB default and shows a ready state with filename, format, size, and change and remove controls. Upload shows real transfer progress followed by synchronous inspection.
    - Library: Dashboard and sidebar link to a paginated Library with loading, empty and error states and a detail view for available metadata. Successful ingestion and persisted probe failures refresh the first page. The UI handles structured API errors and FastAPI validation arrays, retains actionable inline feedback, and supports explicit retry after network interruption or session refresh. Multipart uploads are never automatically replayed.
    - Shared web UI: The root layout mounts one reusable fixed top-center toast provider. Success, error, warning and info toasts support both Studio Vermilion 2.0 themes, dismissal, optional actions, reduced motion and accessible announcements. The stack holds three toasts and replaces the oldest when full. Resolving a file selection dismisses that form's validation toasts. Frontend regressions use a Node test harness with mocked components and transport.
  - `M1-01`: Media ingestion, PostgreSQL persistence, and synchronous FFprobe inspection (`services/api/app/modules/media/`, `services/api/app/core/storage.py`, `services/api/app/core/auth.py`, `services/api/app/core/errors.py`, Alembic setup + `0001_initial_media_and_jobs.py`, aligned `packages/contracts/openapi/kureator-api-v1.yaml`, and unit tests in `services/api/tests/`). M4 provides session authentication and retains the explicitly configured development identity fallback.
  - `M2-01` (code complete, pending manual runtime verification): Faster-Whisper transcription & deterministic baseline highlight ranking (`services/worker/worker/`, `services/api/app/modules/highlights/`, Alembic `0002_transcripts_and_highlights.py`, extended `packages/contracts/openapi/kureator-api-v1.yaml`, and unit tests in `services/api/tests/test_highlights_api.py` and `services/worker/tests/test_transcription_and_highlights.py`).
  - `M3-01` (code complete, pending manual runtime verification): FFmpeg 9:16 vertical clip rendering with burned-in ASS captions (`services/api/app/modules/clips/`, Alembic `0003_clips.py`, `services/worker/worker/pipelines/captions.py`, `services/worker/worker/pipelines/clip_renderer.py`, `services/worker/worker/tasks/render_clip.py`, extended `packages/contracts/openapi/kureator-api-v1.yaml`, and unit tests in `services/api/tests/test_clips_api.py` and `services/worker/tests/test_clip_rendering.py`).
  - `M4` (code complete, pending manual migration & live runtime verification): Authentication, personal workspaces, and RBAC (`services/api/app/core/security.py`, `auth.py` `require_auth_context`, `permissions.py`, `services/api/app/modules/auth/`, `users/`, `workspaces/`, Alembic `0004_auth_workspaces_rbac.py`, migrated `media`/`highlights`/`clips` routers, OpenAPI contract updates, Next.js `/login`, `/register`, `/dashboard`, `/settings`, `/admin` pages + `apps/web/src/lib/session.ts` & `api-client.ts`, and unit tests in `services/api/tests/test_auth_workspaces_rbac.py`). Note: `pwdlib[argon2]` and `pyjwt` are added to `services/api/requirements.txt` and must be installed before production use (stdlib HS256/scrypt fallback is used in dev/test when absent).
  - `M3-01 (SaaS Billing Foundation)` (committed on `feat/billing-foundation`, pending PostgreSQL migration): Database models and Alembic `0005_billing_foundation.py` (`plans`, `plan_prices`, `plan_entitlements`, `workspace_subscriptions`, `workspace_usage_counters`, `usage_ledger_events`, `billing_webhook_events`, `admin_audit_logs`), idempotent seed catalog for Free ($0/PKR 0), Creator ($9/$90 USD; PKR 2,499/24,990), Pro ($24/$240 USD; PKR 6,499/64,990), and Studio ($59/$590 USD; PKR 15,999/159,990) with aligned package entitlements (processing minutes 60/600/1800/5000, storage 2/25/100/500 GB, upload size 500 MiB/2/5/10 GiB, clip exports 5/50/200/600, Kuro credits 20/200/750/2500, social accounts 1/3/10/25, seats 1/1/3/10, export resolution 720p/1080p/1080p/4k, watermark removal, priority processing, and disabled future flags), centralized `FEATURE_REGISTRY`, workspace-scoped entitlement resolution & concurrency-safe/idempotent quota accounting, nullable Stripe reference columns (no live Stripe Checkout/webhooks yet), platform-admin `/api/v1/admin/billing/*` APIs with price versioning and audit logs, `/api/v1/billing/plans` & `/api/v1/billing/subscription`, and unit/migration tests in `services/api/tests/test_billing_foundation.py`.
  - `M3-02 (Admin Billing Portal)` (code complete on `feat/billing-admin-portal`, pending live browser verification): Next.js `/admin/billing` route (`apps/web/src/app/(admin)/admin/billing/page.tsx`) guarded by `requireAdminSession()`, shared admin navigation between `/admin` and `/admin/billing`, `apps/web/src/modules/billing/` (`types.ts`, `format.ts`, `api.ts`, `PlansDashboard.tsx`, `PlanEditor.tsx`, `AuditLogsTable.tsx`, `AdminBillingPortal.tsx`) supporting plan creation/editing/publication, immutable USD/PKR monthly & yearly price versioning with explicit confirmation, registry-backed feature/quota/config management with locked future capabilities, and paginated audit logs. OpenAPI contract (`packages/contracts/openapi/kureator-api-v1.yaml`) updated with billing/admin endpoints; frontend tests added in `apps/web/tests/billing-admin.test.cjs`.
  - `M3-02C (Admin Portal Restructure)` (code complete, pending live browser verification): `/admin` redirects authorized admins to `/admin/dashboard` (otherwise `/admin/login` or `/admin/forbidden`). Added shared authenticated shell (`apps/web/src/app/(admin)/admin/(portal)/layout.tsx`) and `apps/web/src/components/admin-navigation.tsx` with responsive sidebar, header, active links (Dashboard, Users, Packages, Subscriptions, Settings), account identity, and logout → `/admin/login`. Moved Users to `/admin/users`, moved billing/packages UI from `/admin/billing` to `/admin/packages` (backend `/admin/billing/*` API paths unchanged), added clearly labeled placeholders for `/admin/subscriptions` and `/admin/settings`, and kept `/admin/login` and `/admin/forbidden` outside the authenticated shell. Updated `apps/web/tests/admin-session.test.cjs` and `apps/web/tests/billing-admin.test.cjs`.
  - `M3-03A (Stripe Sandbox Foundation)` (code complete on `feat/stripe-sandbox-foundation`, pending real Sandbox credentials & live verification): Added `stripe>=11.0.0,<15.0.0` to `services/api/requirements.txt`, env-only `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` in `app/core/config.py` and `services/api/.env.example`, and `services/api/app/modules/billing/stripe_service.py` enforcing test-mode keys (`sk_test_...`; rejects `sk_live_...`/`rk_live_...`), secret masking/redaction, 2-decimal USD/PKR minor-unit mapping (no migration required; reuses `plans.stripe_product_id`, `plan_prices.stripe_price_id`, and `plans.metadata_json.stripe_sync`), idempotent Product/Price sync with stable idempotency keys and per-item commit for partial-failure recovery (skips Free plan), and `AdminAuditLog` entry (`stripe.catalog_synced`). Added platform-admin endpoints `GET /api/v1/admin/billing/stripe/status`, `POST /api/v1/admin/billing/stripe/verify`, and `POST /api/v1/admin/billing/stripe/sync` in `billing/router.py` + `packages/contracts/openapi/kureator-api-v1.yaml`. Replaced `/admin/settings` placeholder with `StripeSettingsSection` (`apps/web/src/modules/billing/components/StripeSettingsSection.tsx`). Added mocked backend (`services/api/tests/test_stripe_sandbox.py`) and frontend (`apps/web/tests/stripe-admin.test.cjs`) tests.
  - `HighlightRanker` Track A: Research v0 is frozen and production v1 is on hold. Dataset manifests, trained artifacts, inference adapter, and evaluations are tracked under `ml/`. The worker still defaults to the deterministic baseline.
- **F2 verification:**
  - Manual browser acceptance covered upload, Library and details, navigation, notifications, validation recovery, responsive layouts, both themes, and all five final selected-file checks. The user reported screen-reader announcements without duplication.
  - All 10 mocked frontend regressions passed, along with TypeScript, `git diff --check`, and static contrast checks. During F2.6, all 15 relevant backend unit tests passed. Separate isolated handler checks used temporary SQLite and file storage with mocked FFprobe behavior. Backend code has not changed since.
  - Full automated HTTP integration remains unverified because the test-client dependency was unavailable. Transcription, highlight generation and clip rendering were outside F2 verification.
- **F2 limitations and follow-up:**
  - FR-008 checksum persistence remains outstanding. Workspace-scoped duplicate detection is a proposed Module 05 enhancement that requires backend-owner coordination. Concurrent duplicate uploads currently create separate media records, probe jobs and stored files.
  - The media API does not support source playback, thumbnails or deletion. Some OpenAPI authentication descriptions still refer to development-only access despite M4 support.
- **Pending:** Install updated API dependencies and run migrations and native runtime verification for M1-01 through M4 and F1. Kureator Vision training and evaluation remain pending.

## 8. AI Agent Operating Restrictions
- Do not install dependencies, download model weights, start/stop servers, or run live browser tests unless explicitly instructed by the task.
- Do not run `git add`, `git commit`, or `git push`.
- Do not modify or replace the official Kureator logos.

## 9. Next Recommended Task
- Backend: **Native verification for M1-01 through M4:** Install the updated API dependencies, verify host FFmpeg and FFprobe, run `alembic upgrade head`, and start FastAPI and the native worker. Verify upload, transcription, highlights, render job status, HTTP 206 preview, and MP4 download.
- Frontend: **F3 — Transcript & Highlight Workspace.** F2 implementation and manual verification are complete. Finish documentation and Git integration on `feat/media-workspace`.
