from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.database import get_db
from app.core.permissions import require_workspace_owner
from app.modules.workspaces.schemas import WorkspaceItem, WorkspaceUpdateRequest
from app.modules.workspaces.service import (
    get_authorized_workspace,
    update_authorized_workspace,
)

router = APIRouter()


@router.get(
    "/workspaces/current",
    tags=["Workspaces"],
    response_model=WorkspaceItem,
    summary="Get current authorized workspace",
)
def get_current_workspace(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> WorkspaceItem:
    workspace, membership = get_authorized_workspace(
        db=db,
        workspace_id=auth.workspace_id,
        user_id=auth.user_id,
    )
    return WorkspaceItem(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        owner_user_id=workspace.owner_user_id,
        workspace_role=membership.workspace_role,  # type: ignore[arg-type]
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


@router.patch(
    "/workspaces/current",
    tags=["Workspaces"],
    response_model=WorkspaceItem,
    summary="Update current workspace (owner only)",
)
def update_current_workspace(
    payload: WorkspaceUpdateRequest,
    auth: AuthContext = Depends(require_workspace_owner),
    db: Session = Depends(get_db),
) -> WorkspaceItem:
    workspace, membership = update_authorized_workspace(
        db=db,
        workspace_id=auth.workspace_id,
        user_id=auth.user_id,
        name=payload.name,
    )
    return WorkspaceItem(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        owner_user_id=workspace.owner_user_id,
        workspace_role=membership.workspace_role,  # type: ignore[arg-type]
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )
