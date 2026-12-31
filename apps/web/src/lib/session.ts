import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { getApiBaseUrl } from "@/lib/api-client";
import type { AuthMeResponse } from "@/modules/auth/types";

const ACCESS_COOKIE_NAME = "kureator_access_token";

export async function getServerSession(): Promise<AuthMeResponse | null> {
  const cookieStore = await cookies();
  const allCookies = cookieStore.getAll();
  const hasAccessCookie = allCookies.some(
    (c) => c.name === ACCESS_COOKIE_NAME && Boolean(c.value)
  );
  if (!hasAccessCookie) {
    return null;
  }

  const cookieHeader = allCookies
    .map((c) => `${encodeURIComponent(c.name)}=${encodeURIComponent(c.value)}`)
    .join("; ");

  try {
    const response = await fetch(`${getApiBaseUrl()}/auth/me`, {
      method: "GET",
      headers: {
        Cookie: cookieHeader,
      },
      cache: "no-store",
    });

    if (!response.ok) {
      return null;
    }

    const session = (await response.json()) as AuthMeResponse;
    if (session.auth_method === "development") {
      return null;
    }
    return session;
  } catch {
    return null;
  }
}

export async function requireServerSession(): Promise<AuthMeResponse> {
  const session = await getServerSession();
  if (!session) {
    redirect("/login");
  }
  return session;
}

export async function requireAdminSession(): Promise<AuthMeResponse> {
  const session = await getServerSession();

  if (!session) {
    redirect("/admin/login");
  }

  if (session.platform_role !== "platform_admin") {
    redirect("/admin/forbidden");
  }

  return session;
}