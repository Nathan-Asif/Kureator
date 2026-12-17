# Kureator API (`services/api`)

Python FastAPI backend organized around modular domain boundaries.

## Modules (`app/modules/`)

- `auth/` — User authentication and token verification
- `workspaces/` — Multi-tenant workspace boundaries and membership
- `media/` — Media asset metadata, upload orchestration, and transcripts
- `highlights/` — Highlight candidate storage and ranking orchestration
- `clips/` — Clip generation requests and export state
- `kuro/` — Kuro AI assistant endpoints and LangGraph workflow dispatch
- `analytics/` — Aggregated creator and clip metrics
- `integrations/` — OAuth and webhook handlers for external platforms

## Shared Core (`app/core/`)

Configuration, logging, database session dependencies, and shared middleware.
