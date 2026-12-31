import { apiRequest, setCsrfToken } from "@/lib/api-client";
import type {
  AuthMeResponse,
  AuthSessionResponse,
  LogoutResponse,
} from "@/modules/auth/types";

export async function getCurrentUser(): Promise<AuthMeResponse> {
  return apiRequest<AuthMeResponse>("/auth/me", {
    method: "GET",
  });
}

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  workspace_name?: string | null;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export async function registerAccount(
  payload: RegisterPayload
): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setCsrfToken(res.csrf_token);
  return res;
}

export async function loginAccount(
  payload: LoginPayload
): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setCsrfToken(res.csrf_token);
  return res;
}

export async function logoutAccount(): Promise<LogoutResponse> {
  try {
    return await apiRequest<LogoutResponse>("/auth/logout", {
      method: "POST",
    });
  } finally {
    setCsrfToken(null);
  }
}

export function fetchAuthMe(): Promise<AuthMeResponse> {
  return apiRequest<AuthMeResponse>("/auth/me", { method: "GET" });
}
