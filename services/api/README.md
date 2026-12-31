# Kureator API (`services/api`)

Python FastAPI backend organized around modular domain boundaries, run natively via a Python virtual environment and Uvicorn.

## Entry Point & Structure

- `app/main.py` — `create_app()` factory and `app` ASGI entry point with CORS and structured `ApiError` handling
- `app/api/v1/router.py` — Versioned `/api/v1` router (`GET /health`, `POST /media`, `GET /media`, `GET /media/{media_id}`, `GET /jobs/{job_id}`)
- `app/core/config.py` — Environment-based `Settings` (`.env`)
- `app/core/database.py` — Lazy PostgreSQL SQLAlchemy 2.x engine/session setup (`postgresql+psycopg://`)
- `app/core/auth.py` — Temporary development-only identity guard (`ALLOW_DEV_IDENTITY`, `DEV_WORKSPACE_ID`, `DEV_USER_ID`)
- `app/core/storage.py` — `StorageProvider` boundary + `LocalFilesystemStorage` (streaming upload, UUID keys, path traversal & size/format checks)
- `app/core/jobs.py` — `JobDispatcher` boundary + `PythonBackgroundJobDispatcher`
- `app/modules/media/` — `Media` & `ProcessingJob` SQLAlchemy models, FFprobe inspection service, schemas, service, and router
- `alembic/` — Database migrations targeting `DATABASE_URL`

## Database Migrations (Manual)

```powershell
cd services/api
.\.venv\Scripts\Activate.ps1
alembic current
alembic upgrade head
```

## Temporary Development Identity

Authentication is not yet implemented. Media and job endpoints are restricted to `APP_ENV=development` with `ALLOW_DEV_IDENTITY=true` and explicit `DEV_WORKSPACE_ID` / `DEV_USER_ID` UUIDs in `.env`. `X-Workspace-Id` is never trusted as proof of authentication.

## Local Platform Admin Promotion

Registered accounts are always created with `platform_role="creator"` (even when `workspace_role="owner"` on their personal workspace). To grant an existing local-development user access to `/admin`, `/admin/billing`, and `/api/v1/admin/*` endpoints, run the explicit promotion CLI from `services/api`:

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts/promote_platform_admin.py --email your-dev-user@example.com
```

## Domain Modules (`app/modules/`)

`auth/`, `workspaces/`, `media/`, `highlights/`, `clips/`, `kuro/`, `analytics/`, `integrations/`

## Native Setup (Manual)

```powershell
cd services/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
