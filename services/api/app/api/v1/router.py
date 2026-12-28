from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.router import router as billing_router
from app.modules.clips.router import router as clips_router
from app.modules.highlights.router import router as highlights_router
from app.modules.media.router import router as media_router
from app.modules.users.router import router as users_router
from app.modules.workspaces.router import router as workspaces_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(billing_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(workspaces_router)
api_v1_router.include_router(media_router)
api_v1_router.include_router(highlights_router)
api_v1_router.include_router(clips_router)
