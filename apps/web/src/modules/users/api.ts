import { apiRequest } from "@/lib/api-client";
import type {
  PaginatedAdminUsersResponse,
  UserProfile,
} from "@/modules/auth/types";

export function updateMyProfile(displayName: string): Promise<UserProfile> {
  return apiRequest<UserProfile>("/users/me", {
    method: "PATCH",
    body: JSON.stringify({ display_name: displayName }),
  });
}

export function fetchAdminUsers(
  page = 1,
  pageSize = 20
): Promise<PaginatedAdminUsersResponse> {
  return apiRequest<PaginatedAdminUsersResponse>(
    `/admin/users?page=${page}&page_size=${pageSize}`,
    { method: "GET" }
  );
}
