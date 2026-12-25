import math
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.auth.models import User, utc_now
from app.modules.auth.schemas import AdminUserItem
from app.modules.workspaces.models import Workspace, WorkspaceMembership


def get_user_by_id(db: Session, user_id: UUID) -> User:
    """Return an active user or raise 404/401."""
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise ApiError(
            status_code=404,
            code="USER_NOT_FOUND",
            message="User account was not found.",
        )
    return user


def update_user_profile(db: Session, user_id: UUID, display_name: str) -> User:
    """Update the authenticated user's display name."""
    user = get_user_by_id(db, user_id)
    user.display_name = display_name
    user.updated_at = utc_now()
    db.commit()
    db.refresh(user)
    return user


def list_admin_users(
    db: Session,
    *,
    page: int,
    page_size: int,
) -> tuple[list[AdminUserItem], int, int]:
    """Return paginated users with their primary workspace for platform admins."""
    total_items = db.execute(select(func.count(User.id))).scalar_one()
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    offset = (page - 1) * page_size

    users = (
        db.execute(
            select(User).order_by(User.created_at.desc()).offset(offset).limit(page_size)
        )
        .scalars()
        .all()
    )

    items: list[AdminUserItem] = []
    for user in users:
        ws_row = db.execute(
            select(Workspace.id, Workspace.name)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(WorkspaceMembership.user_id == user.id)
            .order_by(WorkspaceMembership.created_at.asc())
        ).first()
        items.append(
            AdminUserItem(
                id=user.id,
                email=user.email,
                display_name=user.display_name,
                platform_role=user.platform_role,  # type: ignore[arg-type]
                is_active=user.is_active,
                workspace_id=ws_row[0] if ws_row else None,
                workspace_name=ws_row[1] if ws_row else None,
                created_at=user.created_at,
                updated_at=user.updated_at,
            )
        )

    return items, total_items, total_pages
