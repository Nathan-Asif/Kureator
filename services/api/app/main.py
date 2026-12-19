from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.errors import ApiError, api_error_handler


def create_app() -> FastAPI:
    """Create and configure the Kureator FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title="Kureator API",
        version=settings.app_version,
        description="Kureator control-plane API (v1).",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.add_exception_handler(ApiError, api_error_handler)
    application.include_router(api_v1_router)
    return application


app = create_app()
