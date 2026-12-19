# Kureator API (`services/api`)

Python FastAPI backend organized around modular domain boundaries, run natively via a Python virtual environment and Uvicorn.

## Entry Point & Structure

- `app/main.py` — `create_app()` factory and `app` ASGI entry point with CORS for local Next.js (`http://localhost:3000`)
- `app/api/v1/router.py` — Versioned `/api/v1` router (currently implements `GET /api/v1/health`)
- `app/core/config.py` — Environment-based `Settings` (`.env`)
- `app/core/database.py` — Lazy PostgreSQL SQLAlchemy engine/session setup (no migrations yet)
- `app/core/storage.py` — `StorageProvider` boundary + `LocalFilesystemStorage`
- `app/core/jobs.py` — `JobDispatcher` boundary + `PythonBackgroundJobDispatcher`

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
