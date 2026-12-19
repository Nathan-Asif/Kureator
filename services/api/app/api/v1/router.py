from fastapi import APIRouter

from app.api.v1.health import router as health_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)

# Module routers (auth, workspaces, media, highlights, clips, kuro, analytics, integrations)
# will be mounted here as their M1+ contracts are implemented.
