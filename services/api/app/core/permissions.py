from fastapi import Depends

from app.core.auth import AuthContext, require_auth_context
from app.core.errors import ApiError


def require_platform_admin(
    auth: AuthContext = Depends(require_auth_context),
) -> AuthContext:
    """Require explicit platform_admin role; never grants automatic workspace bypass."""
    if auth.platform_role != "platform_admin":
        raise ApiError(
            status_code=403,
            code="ADMIN_REQUIRED",
            message="Platform administrator privileges are required for this endpoint.",
        )
    return auth


def require_workspace_owner(
    auth: AuthContext = Depends(require_auth_context),
) -> AuthContext:
    """Require workspace owner role for mutating workspace settings."""
    if auth.workspace_role != "owner":
        raise ApiError(
            status_code=403,
            code="WORKSPACE_OWNER_REQUIRED",
            message="Workspace owner privileges are required to modify workspace settings.",
        )
    return auth
