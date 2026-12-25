export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  request_id?: string | null;
  details?: Record<string, unknown> | null;
}

export class ApiClientError extends Error {
  constructor(
    public readonly statusCode: number,
    public readonly detail: ApiErrorDetail
  ) {
    super(detail.message);
    this.name = "ApiClientError";
  }
}

const DEFAULT_API_BASE_URL = "http://localhost:8000/api/v1";
const CSRF_COOKIE_NAME = "kureator_csrf_token";
const STATE_CHANGING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let inMemoryCsrfToken: string | null = null;
let refreshPromise: Promise<boolean> | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const prefix = `${encodeURIComponent(name)}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export function getCsrfToken(): string | null {
  return readCookie(CSRF_COOKIE_NAME) ?? inMemoryCsrfToken;
}

export function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_API_BASE_URL).replace(
    /\/+$/,
    ""
  );
}

async function tryRefreshSession(): Promise<boolean> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      const csrf = getCsrfToken();
      if (csrf) {
        headers["X-CSRF-Token"] = csrf;
      }
      const res = await fetch(`${getApiBaseUrl()}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers,
      });
      if (!res.ok) {
        return false;
      }
      const data = (await res.json()) as { csrf_token?: string };
      if (data?.csrf_token) {
        setCsrfToken(data.csrf_token);
      }
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiRequest<T>(
  path: string,
  init?: RequestInit,
  options?: { retryOnUnauthorized?: boolean }
): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const method = (init?.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };

  if (STATE_CHANGING_METHODS.has(method)) {
    const csrf = getCsrfToken();
    if (csrf && !headers["X-CSRF-Token"]) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const response = await fetch(`${getApiBaseUrl()}${normalizedPath}`, {
    ...init,
    method,
    credentials: init?.credentials ?? "include",
    headers,
  });

  const canRetry =
    (options?.retryOnUnauthorized ?? true) &&
    response.status === 401 &&
    !normalizedPath.startsWith("/auth/login") &&
    !normalizedPath.startsWith("/auth/register") &&
    !normalizedPath.startsWith("/auth/refresh");

  if (canRetry) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return apiRequest<T>(path, init, { retryOnUnauthorized: false });
    }
  }

  if (!response.ok) {
    let errorDetail: ApiErrorDetail = {
      code: `HTTP_${response.status}`,
      message: response.statusText || "Request failed",
    };

    try {
      const body = (await response.json()) as { error?: ApiErrorDetail };
      if (body?.error) {
        errorDetail = body.error;
      }
    } catch {
      // Fall back to HTTP status message if response body is not JSON.
    }

    throw new ApiClientError(response.status, errorDetail);
  }

  return (await response.json()) as T;
}

export function checkHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { method: "GET" });
}
