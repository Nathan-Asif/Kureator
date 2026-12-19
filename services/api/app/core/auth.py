from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header

from app.core.config import Settings, get_settings
from app.core.errors import ApiError


@dataclass(frozen=True)
class DevIdentity:
    """Temporary development-only identity derived from explicit server configuration."""

    workspace_id: UUID
    user_id: UUID


def require_dev_identity(
    x_workspace_id: UUID | None = Header(default=None, alias="X-Workspace-Id"),
    settings: Settings = Depends(get_settings),
) -> DevIdentity:
    """Authorize requests only when explicit local development identity is enabled.

    X-Workspace-Id is never treated as proof of authentication. If supplied by a client,
    it must match the server-configured DEV_WORKSPACE_ID.
    """
    if settings.app_env != "development" or not settings.allow_dev_identity:
        raise ApiError(
            status_code=401,
            code="AUTH_REQUIRED",
            message=(
                "Authentication is not yet implemented; protected endpoints are "
                "restricted to configured local development mode."
            ),
        )

    if settings.dev_workspace_id is None or settings.dev_user_id is None:
        raise ApiError(
            status_code=401,
            code="DEV_IDENTITY_NOT_CONFIGURED",
            message=(
                "Temporary development identity is enabled but DEV_WORKSPACE_ID "
                "or DEV_USER_ID is missing."
            ),
        )

    if x_workspace_id is not None and x_workspace_id != settings.dev_workspace_id:
        raise ApiError(
            status_code=403,
            code="WORKSPACE_ACCESS_DENIED",
            message="Provided X-Workspace-Id does not match the configured development workspace.",
        )

    return DevIdentity(
        workspace_id=settings.dev_workspace_id,
        user_id=settings.dev_user_id,
    )
