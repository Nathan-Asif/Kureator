import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { getApiBaseUrl } from "@/lib/api-client";
import type { AuthMeResponse } from "@/modules/auth/types";

export async function getServerSession(): Promise<AuthMeResponse | null> {
  const cookieStore = await cookies();
  const cookieHeader = cookieStore
    .getAll()
    .map((c) => `${encodeURIComponent(c.name)}=${encodeURIComponent(c.value)}`)
    .join("; ");

  if (!cookieHeader) {
    return null;
  }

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

    return (await response.json()) as AuthMeResponse;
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
  const session = await requireServerSession();
  if (session.platform_role !== "platform_admin") {
    redirect("/dashboard");
  }
  return session;
}
