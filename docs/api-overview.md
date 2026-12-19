# API Overview

The FastAPI backend (`services/api`) is partitioned into eight domain modules under `app/modules/`:

| Module | Responsibility |
| --- | --- |
| `auth` | Authentication, session/JWT verification |
| `workspaces` | Workspace creation, membership, and tenant isolation |
| `media` | Media upload, local storage, FFprobe metadata inspection, and job status (M1-01) |
| `highlights` | Highlight candidate retrieval and ranking triggers |
| `clips` | Clip creation, trim bounds, and render status |
| `kuro` | Conversational assistant and LangGraph agent dispatch |
| `analytics` | Creator and clip performance summaries |
| `integrations` | External platform connections and publishing hooks |

All cross-service schemas and OpenAPI specs are coordinated in `packages/contracts/` before implementation.
