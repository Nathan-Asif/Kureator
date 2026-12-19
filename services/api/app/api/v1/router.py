from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.clips.router import router as clips_router
from app.modules.highlights.router import router as highlights_router
from app.modules.media.router import router as media_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(media_router)
api_v1_router.include_router(highlights_router)
api_v1_router.include_router(clips_router)

# Additional module routers (auth, workspaces, kuro, analytics, integrations)
# will be mounted here as their M1+ contracts are implemented.
