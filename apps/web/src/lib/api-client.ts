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
        setCsrfToken(null);
        return false;
      }
      const data = (await res.json()) as { csrf_token?: string };
      if (data?.csrf_token) {
        setCsrfToken(data.csrf_token);
      }
      return true;
    } catch {
      setCsrfToken(null);
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

function responseError(status: number, statusText: string, body: unknown): ApiClientError {
  const payload = body as {
    error?: ApiErrorDetail;
    detail?: { loc?: (string | number)[]; msg?: string }[];
  } | null;
  if (payload?.error?.message) return new ApiClientError(status, payload.error);

  const validation = Array.isArray(payload?.detail)
    ? payload.detail.map(({ loc, msg }) => {
        const field = loc?.slice(1).join(".");
        return msg && (field ? `${field}: ${msg}` : msg);
      }).filter(Boolean).join(" ")
    : null;

  return new ApiClientError(status, {
    code: validation ? "VALIDATION_ERROR" : `HTTP_${status}`,
    message: validation || statusText || "Request failed",
  });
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
    !normalizedPath.startsWith("/auth/refresh") &&
    !normalizedPath.startsWith("/auth/logout");

  if (canRetry) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return apiRequest<T>(path, init, { retryOnUnauthorized: false });
    }
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw responseError(response.status, response.statusText, body);
  }

  if (response.status === 204 || response.status === 205) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function uploadMultipart<T>(
  path: string,
  body: FormData,
  callbacks: {
    onProgress: (loaded: number, total: number | null) => void;
    onTransferComplete: () => void;
  },
): Promise<T> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.upload.addEventListener("progress", (event) => {
      callbacks.onProgress(event.loaded, event.lengthComputable && event.total > 0 ? event.total : null);
    });
    request.upload.addEventListener("load", callbacks.onTransferComplete);
    function handleInterruptedUpload() {
      reject(new Error("Connection lost during upload. Check the Library before trying again."));
    }
    request.addEventListener("error", handleInterruptedUpload);
    request.addEventListener("abort", handleInterruptedUpload);
    request.addEventListener("timeout", handleInterruptedUpload);
    request.addEventListener("load", async () => {
      if (request.status === 401) {
        const refreshed = await tryRefreshSession();
        reject(new ApiClientError(401, {
          code: refreshed ? "SESSION_REFRESHED" : "AUTH_REQUIRED",
          message: refreshed
            ? "Your session was refreshed. Select Upload media to try again."
            : "Your session expired. Sign in again before uploading.",
        }));
      } else if (request.status >= 200 && request.status < 300) {
        if (request.response !== null) resolve(request.response as T);
        else reject(new Error("The upload response was unreadable. Check the Library before trying again."));
      } else {
        reject(responseError(request.status, request.statusText, request.response));
      }
    });

    request.open("POST", `${getApiBaseUrl()}/${path.replace(/^\/+/, "")}`);
    request.responseType = "json";
    request.withCredentials = true;
    const csrf = getCsrfToken();
    if (csrf) request.setRequestHeader("X-CSRF-Token", csrf);
    request.send(body);
  });
}

export function checkHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { method: "GET" });
}
