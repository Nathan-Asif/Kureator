from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.security import auth_rate_limiter, verify_csrf_token
from app.modules.auth.schemas import (
    AuthMeResponse,
    AuthSessionResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    UserProfile,
)
from app.modules.auth.service import (
    get_auth_me_details,
    login_user,
    refresh_user_session,
    register_creator,
    revoke_refresh_token,
)
from app.modules.workspaces.schemas import WorkspaceItem

router = APIRouter()


def _client_rate_key(request: Request, action: str, suffix: str = "") -> str:
    client_host = request.client.host if request.client else "unknown"
    return f"{action}:{client_host}:{suffix}"


def _enforce_rate_limit(request: Request, settings: Settings, action: str, suffix: str = "") -> None:
    allowed = auth_rate_limiter.check_and_record(
        _client_rate_key(request, action, suffix),
        max_attempts=settings.auth_rate_limit_max_attempts,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )
    if not allowed:
        raise ApiError(
            status_code=429,
            code="RATE_LIMIT_EXCEEDED",
            message="Too many authentication attempts. Please wait and try again.",
        )


def _set_auth_cookies(
    response: Response,
    settings: Settings,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    common = {
        "secure": settings.cookie_secure,
        "samesite": settings.auth_cookie_samesite,
        "domain": settings.auth_cookie_domain,
    }
    response.set_cookie(
        key=settings.auth_access_cookie_name,
        value=access_token,
        httponly=True,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
        **common,
    )
    response.set_cookie(
        key=settings.auth_refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path="/api/v1/auth",
        **common,
    )
    response.set_cookie(
        key=settings.auth_csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path="/",
        **common,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    common = {
        "secure": settings.cookie_secure,
        "samesite": settings.auth_cookie_samesite,
        "domain": settings.auth_cookie_domain,
    }
    response.delete_cookie(
        key=settings.auth_access_cookie_name,
        path="/",
        httponly=True,
        **common,
    )
    response.delete_cookie(
        key=settings.auth_refresh_cookie_name,
        path="/api/v1/auth",
        httponly=True,
        **common,
    )
    response.delete_cookie(
        key=settings.auth_csrf_cookie_name,
        path="/",
        httponly=False,
        **common,
    )


def _build_session_response(
    *,
    settings: Settings,
    user,
    workspace,
    membership,
    csrf_token: str,
) -> AuthSessionResponse:
    ws_item = WorkspaceItem(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        owner_user_id=workspace.owner_user_id,
        workspace_role=membership.workspace_role,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )
    return AuthSessionResponse(
        user=UserProfile.model_validate(user),
        workspace=ws_item,
        csrf_token=csrf_token,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post(
    "/auth/register",
    tags=["Auth"],
    status_code=status.HTTP_201_CREATED,
    response_model=AuthSessionResponse,
    summary="Register a new creator account and personal workspace",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    _enforce_rate_limit(request, settings, "register")
    user, workspace, membership, access_token, refresh_token, csrf_token = register_creator(
        db=db,
        settings=settings,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
        workspace_name=payload.workspace_name,
    )
    _set_auth_cookies(
        response,
        settings,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
    )
    return _build_session_response(
        settings=settings,
        user=user,
        workspace=workspace,
        membership=membership,
        csrf_token=csrf_token,
    )


@router.post(
    "/auth/login",
    tags=["Auth"],
    response_model=AuthSessionResponse,
    summary="Authenticate with email and password",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    _enforce_rate_limit(request, settings, "login", payload.email)
    user, workspace, membership, access_token, refresh_token, csrf_token = login_user(
        db=db,
        settings=settings,
        email=payload.email,
        password=payload.password,
    )
    _set_auth_cookies(
        response,
        settings,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
    )
    return _build_session_response(
        settings=settings,
        user=user,
        workspace=workspace,
        membership=membership,
        csrf_token=csrf_token,
    )


@router.post(
    "/auth/refresh",
    tags=["Auth"],
    response_model=AuthSessionResponse,
    summary="Rotate refresh token and issue a new access token",
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    _enforce_rate_limit(request, settings, "refresh")
    csrf_cookie = request.cookies.get(settings.auth_csrf_cookie_name)
    csrf_header = request.headers.get(settings.auth_csrf_header_name)
    if not verify_csrf_token(csrf_cookie, csrf_header):
        raise ApiError(
            status_code=403,
            code="CSRF_VALIDATION_FAILED",
            message="Missing or invalid CSRF token.",
        )

    refresh_token = request.cookies.get(settings.auth_refresh_cookie_name)
    if not refresh_token:
        raise ApiError(
            status_code=401,
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token cookie is missing.",
        )

    user, workspace, membership, access_token, new_refresh_token, csrf_token = (
        refresh_user_session(
            db=db,
            settings=settings,
            refresh_token=refresh_token,
        )
    )
    _set_auth_cookies(
        response,
        settings,
        access_token=access_token,
        refresh_token=new_refresh_token,
        csrf_token=csrf_token,
    )
    return _build_session_response(
        settings=settings,
        user=user,
        workspace=workspace,
        membership=membership,
        csrf_token=csrf_token,
    )


@router.post(
    "/auth/logout",
    tags=["Auth"],
    response_model=LogoutResponse,
    summary="Revoke current refresh session and clear auth cookies",
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    has_auth_cookies = bool(
        request.cookies.get(settings.auth_access_cookie_name)
        or request.cookies.get(settings.auth_refresh_cookie_name)
    )
    if has_auth_cookies and "authorization" not in request.headers:
        csrf_cookie = request.cookies.get(settings.auth_csrf_cookie_name)
        csrf_header = request.headers.get(settings.auth_csrf_header_name)
        if not verify_csrf_token(csrf_cookie, csrf_header):
            raise ApiError(
                status_code=403,
                code="CSRF_VALIDATION_FAILED",
                message="Missing or invalid CSRF token.",
            )

    refresh_token = request.cookies.get(settings.auth_refresh_cookie_name)
    revoke_refresh_token(db=db, refresh_token=refresh_token)
    _clear_auth_cookies(response, settings)
    return LogoutResponse(message="Logged out successfully.")


@router.get(
    "/auth/me",
    tags=["Auth"],
    response_model=AuthMeResponse,
    summary="Retrieve current authenticated context",
)
def auth_me(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    if auth.auth_method == "development":
        now = datetime.now(timezone.utc)
        return AuthMeResponse(
            user=UserProfile(
                id=auth.user_id,
                email="dev@kureator.local",
                display_name="Development Creator",
                platform_role=auth.platform_role,
                is_active=True,
                created_at=now,
                updated_at=now,
            ),
            workspace=WorkspaceItem(
                id=auth.workspace_id,
                name="Development Workspace",
                slug="development-workspace",
                owner_user_id=auth.user_id,
                workspace_role=auth.workspace_role,
                created_at=now,
                updated_at=now,
            ),
            platform_role=auth.platform_role,
            workspace_role=auth.workspace_role,
            auth_method=auth.auth_method,
        )

    user, workspace, membership = get_auth_me_details(
        db=db,
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
    )
    return AuthMeResponse(
        user=UserProfile.model_validate(user),
        workspace=WorkspaceItem(
            id=workspace.id,
            name=workspace.name,
            slug=workspace.slug,
            owner_user_id=workspace.owner_user_id,
            workspace_role=membership.workspace_role,  # type: ignore[arg-type]
            created_at=workspace.created_at,
            updated_at=workspace.updated_at,
        ),
        platform_role=auth.platform_role,
        workspace_role=auth.workspace_role,
        auth_method=auth.auth_method,
    )
