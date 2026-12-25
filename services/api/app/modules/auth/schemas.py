from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.workspaces.schemas import WorkspaceItem

_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_and_validate_email(value: str) -> str:
    """Normalize email to lowercase and validate basic structure."""
    normalized = value.strip().lower()
    if not normalized or len(normalized) > 320 or not _EMAIL_REGEX.match(normalized):
        raise ValueError("Invalid email address format.")
    return normalized


class RegisterRequest(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=120)
    workspace_name: str | None = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Display name cannot be blank.")
        return cleaned

    @field_validator("workspace_name")
    @classmethod
    def validate_workspace_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str
    platform_role: Literal["creator", "platform_admin"]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserUpdateRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=120)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Display name cannot be blank.")
        return cleaned


class AuthSessionResponse(BaseModel):
    user: UserProfile
    workspace: WorkspaceItem
    csrf_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class AuthMeResponse(BaseModel):
    user: UserProfile
    workspace: WorkspaceItem
    platform_role: Literal["creator", "platform_admin"]
    workspace_role: Literal["owner", "member"]
    auth_method: Literal["session", "development"]


class LogoutResponse(BaseModel):
    message: str


class AdminUserItem(BaseModel):
    id: UUID
    email: str
    display_name: str
    platform_role: Literal["creator", "platform_admin"]
    is_active: bool
    workspace_id: UUID | None = None
    workspace_name: str | None = None
    created_at: datetime
    updated_at: datetime
