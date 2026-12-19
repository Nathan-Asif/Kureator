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

export function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_API_BASE_URL).replace(
    /\/+$/,
    ""
  );
}

export async function apiRequest<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const response = await fetch(`${getApiBaseUrl()}${normalizedPath}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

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
