import { apiRequest } from "@/lib/api-client";
import type { WorkspaceItem } from "@/modules/auth/types";

export function updateCurrentWorkspace(name: string): Promise<WorkspaceItem> {
  return apiRequest<WorkspaceItem>("/workspaces/current", {
    method: "PATCH",
    body: JSON.stringify({ name }),
  });
}
