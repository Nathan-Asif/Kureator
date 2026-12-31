from datetime import timedelta
import re
import secrets
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import (
    create_access_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.models import AuthSession, User, utc_now
from app.modules.auth.schemas import normalize_and_validate_email
from app.modules.billing.service import provision_default_workspace_subscription
from app.modules.workspaces.models import Workspace, WorkspaceMembership


def _build_workspace_slug(base_name: str) -> str:
    """Create a URL-safe unique workspace slug."""
    slug_base = re.sub(r"[^a-z0-9]+", "-", base_name.lower()).strip("-")[:48]
    if not slug_base:
        slug_base = "workspace"
    return f"{slug_base}-{secrets.token_hex(4)}"


def _resolve_user_workspace(
    db: Session,
    user_id: UUID,
) -> tuple[Workspace, WorkspaceMembership]:
    """Return the user's primary workspace and membership."""
    row = db.execute(
        select(Workspace, WorkspaceMembership)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(WorkspaceMembership.user_id == user_id)
        .order_by(WorkspaceMembership.created_at.asc())
    ).first()
    if row is None:
        raise ApiError(
            status_code=403,
            code="WORKSPACE_ACCESS_DENIED",
            message="User does not belong to an active workspace.",
        )
    return row[0], row[1]


def _issue_session_tokens(
    *,
    db: Session,
    settings: Settings,
    user: User,
    workspace: Workspace,
    membership: WorkspaceMembership,
    token_family_id: UUID | None = None,
) -> tuple[AuthSession, str, str, str]:
    """Create an AuthSession row and mint access, refresh, and CSRF tokens."""
    now = utc_now()
    refresh_token = generate_refresh_token()
    session = AuthSession(
        user_id=user.id,
        token_family_id=token_family_id or uuid4(),
        refresh_token_hash=hash_refresh_token(refresh_token),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    db.flush()

    access_token = create_access_token(
        user_id=user.id,
        workspace_id=workspace.id,
        platform_role=user.platform_role,
        workspace_role=membership.workspace_role,
        settings=settings,
    )
    csrf_token = generate_csrf_token()
    return session, access_token, refresh_token, csrf_token


def register_creator(
    *,
    db: Session,
    settings: Settings,
    email: str,
    password: str,
    display_name: str,
    workspace_name: str | None = None,
) -> tuple[User, Workspace, WorkspaceMembership, str, str, str]:
    """Atomically create a creator user, personal workspace, owner membership, and session."""
    normalized_email = email.strip().lower()
    existing = db.execute(
        select(User.id).where(User.email == normalized_email)
    ).scalar_one_or_none()
    if existing is not None:
        raise ApiError(
            status_code=409,
            code="EMAIL_ALREADY_REGISTERED",
            message="An account with this email address already exists.",
        )

    now = utc_now()
    resolved_workspace_name = (workspace_name or f"{display_name}'s Workspace")[:120]

    user = User(
        email=normalized_email,
        password_hash=hash_password(
            password,
            allow_fallback=(settings.app_env != "production"),
        ),
        display_name=display_name,
        platform_role="creator",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()

    workspace = Workspace(
        name=resolved_workspace_name,
        slug=_build_workspace_slug(resolved_workspace_name),
        owner_user_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(workspace)
    db.flush()

    membership = WorkspaceMembership(
        workspace_id=workspace.id,
        user_id=user.id,
        workspace_role="owner",
        created_at=now,
    )
    db.add(membership)
    db.flush()

    provision_default_workspace_subscription(db, workspace_id=workspace.id, commit=False)

    _, access_token, refresh_token, csrf_token = _issue_session_tokens(
        db=db,
        settings=settings,
        user=user,
        workspace=workspace,
        membership=membership,
    )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="EMAIL_ALREADY_REGISTERED",
            message="An account with this email address already exists.",
        ) from exc

    db.refresh(user)
    db.refresh(workspace)
    return user, workspace, membership, access_token, refresh_token, csrf_token


def login_user(
    *,
    db: Session,
    settings: Settings,
    email: str,
    password: str,
) -> tuple[User, Workspace, WorkspaceMembership, str, str, str]:
    """Authenticate email/password and establish a new refresh session."""
    normalized_email = email.strip().lower()
    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise ApiError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
        )

    if not user.is_active:
        raise ApiError(
            status_code=401,
            code="USER_INACTIVE",
            message="User account is disabled.",
        )

    workspace, membership = _resolve_user_workspace(db, user.id)
    _, access_token, refresh_token, csrf_token = _issue_session_tokens(
        db=db,
        settings=settings,
        user=user,
        workspace=workspace,
        membership=membership,
    )
    db.commit()
    return user, workspace, membership, access_token, refresh_token, csrf_token


def refresh_user_session(
    *,
    db: Session,
    settings: Settings,
    refresh_token: str,
) -> tuple[User, Workspace, WorkspaceMembership, str, str, str]:
    """Rotate a valid refresh token and revoke the token family on reuse."""
    token_hash = hash_refresh_token(refresh_token)
    session = db.execute(
        select(AuthSession)
        .where(AuthSession.refresh_token_hash == token_hash)
        .with_for_update()
    ).scalar_one_or_none()

    if session is None:
        raise ApiError(
            status_code=401,
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is invalid.",
        )

    now = utc_now()
    if session.revoked_at is not None or session.replaced_by_session_id is not None:
        db.execute(
            update(AuthSession)
            .where(
                AuthSession.token_family_id == session.token_family_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, updated_at=now)
        )
        db.commit()
        raise ApiError(
            status_code=401,
            code="REFRESH_TOKEN_REUSED",
            message="Refresh token reuse detected; session family revoked.",
        )

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at <= now:
        session.revoked_at = now
        session.updated_at = now
        db.commit()
        raise ApiError(
            status_code=401,
            code="REFRESH_TOKEN_EXPIRED",
            message="Refresh token has expired.",
        )

    user = db.execute(select(User).where(User.id == session.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        session.revoked_at = now
        session.updated_at = now
        db.commit()
        raise ApiError(
            status_code=401,
            code="USER_INACTIVE",
            message="User account is disabled or missing.",
        )

    workspace, membership = _resolve_user_workspace(db, user.id)
    new_session, access_token, new_refresh_token, csrf_token = _issue_session_tokens(
        db=db,
        settings=settings,
        user=user,
        workspace=workspace,
        membership=membership,
        token_family_id=session.token_family_id,
    )
    session.revoked_at = now
    session.replaced_by_session_id = new_session.id
    session.updated_at = now
    db.commit()
    return user, workspace, membership, access_token, new_refresh_token, csrf_token


def revoke_refresh_token(*, db: Session, refresh_token: str | None) -> None:
    """Revoke the active refresh session if present."""
    if not refresh_token:
        return
    token_hash = hash_refresh_token(refresh_token)
    session = db.execute(
        select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
    ).scalar_one_or_none()
    if session is not None and session.revoked_at is None:
        now = utc_now()
        session.revoked_at = now
        session.updated_at = now
        db.commit()


def get_auth_me_details(
    *,
    db: Session,
    user_id: UUID,
    workspace_id: UUID,
) -> tuple[User, Workspace, WorkspaceMembership]:
    """Load user, workspace, and membership for an authenticated session."""
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise ApiError(
            status_code=401,
            code="USER_INACTIVE",
            message="Authenticated user is missing or disabled.",
        )
    row = db.execute(
        select(Workspace, WorkspaceMembership)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(
            Workspace.id == workspace_id,
            WorkspaceMembership.user_id == user_id,
        )
    ).first()
    if row is None:
        raise ApiError(
            status_code=403,
            code="WORKSPACE_ACCESS_DENIED",
            message="User does not have access to this workspace.",
        )
    return user, row[0], row[1]


def promote_user_to_platform_admin(*, db: Session, email: str) -> User:
    """Explicitly promote an existing active user to platform_admin."""
    try:
        normalized_email = normalize_and_validate_email(email)
    except ValueError as exc:
        raise ApiError(
            status_code=422,
            code="VALIDATION_ERROR",
            message=str(exc),
        ) from exc

    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if user is None:
        raise ApiError(
            status_code=404,
            code="USER_NOT_FOUND",
            message=f"No user found with email '{normalized_email}'.",
        )
    if not user.is_active:
        raise ApiError(
            status_code=400,
            code="USER_INACTIVE",
            message="Cannot promote an inactive user to platform_admin.",
        )

    if user.platform_role != "platform_admin":
        user.platform_role = "platform_admin"
        user.updated_at = utc_now()
        db.commit()
        db.refresh(user)
    return user
