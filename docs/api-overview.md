# API Overview

The FastAPI backend (`services/api`) is partitioned into eight domain modules under `app/modules/`:

| Module | Responsibility |
| --- | --- |
| `auth` | Authentication, session/JWT verification |
| `workspaces` | Workspace creation, membership, and tenant isolation |
| `media` | Media upload, local storage, FFprobe metadata inspection, and job status (M1-01) |
| `highlights` | Highlight candidate retrieval and ranking triggers (M2-01) |
| `clips` | Clip creation, trim bounds, FFmpeg 9:16 render jobs, preview, and download (M3-01) |
| `kuro` | Conversational assistant and LangGraph agent dispatch |
| `analytics` | Creator and clip performance summaries |
| `integrations` | External platform connections and publishing hooks |

All cross-service schemas and OpenAPI specs are coordinated in `packages/contracts/` before implementation.
