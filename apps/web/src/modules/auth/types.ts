export type PlatformRole = "creator" | "platform_admin";
export type WorkspaceRole = "owner" | "member";

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  platform_role: PlatformRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceItem {
  id: string;
  name: string;
  slug: string;
  owner_user_id: string;
  workspace_role: WorkspaceRole;
  created_at: string;
  updated_at: string;
}

export interface AuthSessionResponse {
  user: UserProfile;
  workspace: WorkspaceItem;
  csrf_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface AuthMeResponse {
  user: UserProfile;
  workspace: WorkspaceItem;
  platform_role: PlatformRole;
  workspace_role: WorkspaceRole;
  auth_method: "session" | "development";
}

export interface LogoutResponse {
  message: string;
}

export interface AdminUserItem {
  id: string;
  email: string;
  display_name: string;
  platform_role: PlatformRole;
  is_active: boolean;
  workspace_id: string | null;
  workspace_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface PaginatedAdminUsersResponse {
  items: AdminUserItem[];
  pagination: PaginationMeta;
}
