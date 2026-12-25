from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.security import (
    TokenValidationError,
    decode_access_token,
    verify_csrf_token,
)
from app.modules.auth.models import User
from app.modules.workspaces.models import WorkspaceMembership

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class DevIdentity:
    """Temporary development-only identity derived from explicit server configuration."""

    workspace_id: UUID
    user_id: UUID


@dataclass(frozen=True)
class AuthContext:
    """Authenticated request identity and authorization context."""

    user_id: UUID
    workspace_id: UUID
    platform_role: Literal["creator", "platform_admin"]
    workspace_role: Literal["owner", "member"]
    auth_method: Literal["session", "development"]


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
                "Authentication is required; protected endpoints are restricted "
                "outside configured local development mode."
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


def _extract_presented_token(
    request: Request,
    authorization: str | None,
    settings: Settings,
) -> tuple[str | None, bool]:
    """Return (token, used_cookie). Raises ApiError on malformed Authorization header."""
    if authorization is not None:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            raise ApiError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Authorization header must use Bearer token format.",
            )
        return value.strip(), False

    cookie_token = request.cookies.get(settings.auth_access_cookie_name)
    if cookie_token:
        return cookie_token, True

    return None, False


def require_auth_context(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_workspace_id: UUID | None = Header(default=None, alias="X-Workspace-Id"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Authenticate via signed JWT (Bearer or HTTP-only cookie) or explicit dev fallback.

    An invalid or expired presented credential NEVER falls back to development identity.
    """
    token, used_cookie = _extract_presented_token(request, authorization, settings)

    if token is not None:
        if used_cookie and request.method.upper() in _STATE_CHANGING_METHODS:
            csrf_cookie = request.cookies.get(settings.auth_csrf_cookie_name)
            csrf_header = request.headers.get(settings.auth_csrf_header_name)
            if not verify_csrf_token(csrf_cookie, csrf_header):
                raise ApiError(
                    status_code=403,
                    code="CSRF_VALIDATION_FAILED",
                    message="Missing or invalid CSRF token.",
                )

        try:
            claims = decode_access_token(token, settings)
            user_id = UUID(str(claims["sub"]))
            workspace_id = UUID(str(claims["wid"]))
        except TokenValidationError as exc:
            raise ApiError(status_code=401, code=exc.code, message=exc.message) from exc
        except (ValueError, KeyError) as exc:
            raise ApiError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Access token contains invalid identity claims.",
            ) from exc

        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user is None:
            raise ApiError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Authenticated user no longer exists.",
            )
        if not user.is_active:
            raise ApiError(
                status_code=401,
                code="USER_INACTIVE",
                message="User account is disabled.",
            )

        membership = db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user.id,
            )
        ).scalar_one_or_none()
        if membership is None:
            raise ApiError(
                status_code=403,
                code="WORKSPACE_ACCESS_DENIED",
                message="User does not have access to this workspace.",
            )

        if x_workspace_id is not None and x_workspace_id != membership.workspace_id:
            raise ApiError(
                status_code=403,
                code="WORKSPACE_ACCESS_DENIED",
                message="Provided X-Workspace-Id does not match the authorized workspace.",
            )

        return AuthContext(
            user_id=user.id,
            workspace_id=membership.workspace_id,
            platform_role=user.platform_role,  # type: ignore[arg-type]
            workspace_role=membership.workspace_role,  # type: ignore[arg-type]
            auth_method="session",
        )

    dev_identity = require_dev_identity(x_workspace_id=x_workspace_id, settings=settings)
    return AuthContext(
        user_id=dev_identity.user_id,
        workspace_id=dev_identity.workspace_id,
        platform_role="creator",
        workspace_role="owner",
        auth_method="development",
    )
