from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_auth_context
from app.core.database import get_db
from app.core.permissions import require_platform_admin
from app.modules.auth.schemas import AdminUserItem, UserProfile, UserUpdateRequest
from app.modules.media.schemas import PaginationMeta
from app.modules.users.service import get_user_by_id, list_admin_users, update_user_profile

router = APIRouter()


class PaginatedAdminUsersResponse(BaseModel):
    items: list[AdminUserItem]
    pagination: PaginationMeta


@router.get(
    "/users/me",
    tags=["Users"],
    response_model=UserProfile,
    summary="Get current user profile",
)
def get_my_profile(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> UserProfile:
    user = get_user_by_id(db=db, user_id=auth.user_id)
    return UserProfile.model_validate(user)


@router.patch(
    "/users/me",
    tags=["Users"],
    response_model=UserProfile,
    summary="Update current user profile",
)
def update_my_profile(
    payload: UserUpdateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> UserProfile:
    user = update_user_profile(db=db, user_id=auth.user_id, display_name=payload.display_name)
    return UserProfile.model_validate(user)


@router.get(
    "/admin/users",
    tags=["Admin"],
    response_model=PaginatedAdminUsersResponse,
    summary="List platform users (platform_admin only)",
)
def admin_list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> PaginatedAdminUsersResponse:
    items, total_items, total_pages = list_admin_users(db=db, page=page, page_size=page_size)
    return PaginatedAdminUsersResponse(
        items=items,
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )
