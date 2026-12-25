from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.auth.models import utc_now
from app.modules.workspaces.models import Workspace, WorkspaceMembership


def get_authorized_workspace(
    db: Session,
    *,
    workspace_id: UUID,
    user_id: UUID,
) -> tuple[Workspace, WorkspaceMembership]:
    """Fetch workspace only when the user holds an active membership."""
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
    return row[0], row[1]


def update_authorized_workspace(
    db: Session,
    *,
    workspace_id: UUID,
    user_id: UUID,
    name: str,
) -> tuple[Workspace, WorkspaceMembership]:
    """Update workspace name when caller is an owner."""
    workspace, membership = get_authorized_workspace(
        db=db,
        workspace_id=workspace_id,
        user_id=user_id,
    )
    if membership.workspace_role != "owner":
        raise ApiError(
            status_code=403,
            code="WORKSPACE_OWNER_REQUIRED",
            message="Workspace owner privileges are required to modify workspace settings.",
        )
    workspace.name = name
    workspace.updated_at = utc_now()
    db.commit()
    db.refresh(workspace)
    return workspace, membership
