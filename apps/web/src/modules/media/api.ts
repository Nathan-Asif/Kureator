import { ApiClientError, apiRequest, getApiBaseUrl, uploadMultipart } from "@/lib/api-client";
import type {
  ClipExportAccepted,
  ClipItem,
  HighlightGenerationState,
  JobStatus,
  MediaItem,
  MediaPage,
  MediaUploadRequest,
  MediaUploadResponse,
  PaginatedClipsResponse,
  PaginatedHighlightsResponse,
  TranscriptionState,
  TranscriptItem,
} from "./types";

export function listMedia(page: number, signal: AbortSignal, pageSize = 20) {
  return apiRequest<MediaPage>(`/media?page=${page}&page_size=${pageSize}`, { signal, cache: "no-store" });
}

export function getMedia(id: string, signal: AbortSignal) {
  return apiRequest<MediaItem>(`/media/${encodeURIComponent(id)}`, { signal, cache: "no-store" });
}

export function getTranscription(mediaId: string, signal?: AbortSignal) {
  return apiRequest<TranscriptionState>(
    `/media/${encodeURIComponent(mediaId)}/transcription`,
    { signal, cache: "no-store" },
  );
}

export function startTranscription(mediaId: string, force = false) {
  return apiRequest<{ media_id: string; job: JobStatus }>(
    `/media/${encodeURIComponent(mediaId)}/transcribe`,
    { method: "POST", body: JSON.stringify({ force }) },
  );
}

export function getTranscript(mediaId: string, signal?: AbortSignal) {
  return apiRequest<TranscriptItem>(
    `/media/${encodeURIComponent(mediaId)}/transcript`,
    { signal, cache: "no-store" },
  );
}

export function getHighlightGeneration(mediaId: string, signal?: AbortSignal) {
  return apiRequest<HighlightGenerationState>(
    `/media/${encodeURIComponent(mediaId)}/highlights/generation`,
    { signal, cache: "no-store" },
  );
}

export function startHighlightGeneration(mediaId: string) {
  return apiRequest<{ media_id: string; job: JobStatus }>(
    `/media/${encodeURIComponent(mediaId)}/highlights/generate`,
    { method: "POST" },
  );
}

export function listHighlights(mediaId: string, signal?: AbortSignal) {
  return apiRequest<PaginatedHighlightsResponse>(
    `/media/${encodeURIComponent(mediaId)}/highlights?page=1&page_size=50`,
    { signal, cache: "no-store" },
  );
}

export function exportHighlightClip(highlightCandidateId: string, title?: string) {
  return apiRequest<ClipExportAccepted>("/clips/export", {
    method: "POST",
    body: JSON.stringify({
      highlight_candidate_id: highlightCandidateId,
      ...(title ? { title } : {}),
    }),
  });
}

export function listClips(
  options: { mediaId?: string; page?: number; pageSize?: number } = {},
  signal?: AbortSignal,
) {
  const page = options.page ?? 1;
  const pageSize = options.pageSize ?? 50;
  const mediaQuery = options.mediaId
    ? `&media_id=${encodeURIComponent(options.mediaId)}`
    : "";
  return apiRequest<PaginatedClipsResponse>(
    `/clips?page=${page}&page_size=${pageSize}${mediaQuery}`,
    { signal, cache: "no-store" },
  );
}

export function getClip(clipId: string, signal?: AbortSignal) {
  return apiRequest<ClipItem>(`/clips/${encodeURIComponent(clipId)}`, {
    signal,
    cache: "no-store",
  });
}

export async function downloadClipFile(clipId: string, suggestedName?: string): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}/clips/${encodeURIComponent(clipId)}/download`, {
    method: "GET",
    credentials: "include",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = (body as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiClientError(response.status, {
      code: detail?.code ?? `HTTP_${response.status}`,
      message: detail?.message ?? "Could not download this clip.",
    });
  }
  const blob = await response.blob();
  const disposition = response.headers?.get?.("Content-Disposition") ?? "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  const filename = (suggestedName || match?.[1] || `clip-${clipId}.mp4`).replace(/[^A-Za-z0-9._ -]+/g, "_");
  if (typeof document === "undefined" || typeof URL === "undefined" || !URL.createObjectURL) return;
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename.endsWith(".mp4") ? filename : `${filename}.mp4`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

export function deleteMedia(id: string): Promise<void> {
  return apiRequest<void>(`/media/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export interface BulkDeleteResult {
  succeededIds: string[];
  failed: { id: string; error: unknown }[];
}

export async function deleteMediaBatch(
  ids: string[],
  concurrency = 3,
): Promise<BulkDeleteResult> {
  const uniqueIds = Array.from(new Set(ids));
  const succeededIds: string[] = [];
  const failed: { id: string; error: unknown }[] = [];
  const workerCount = Math.max(1, Math.min(concurrency, uniqueIds.length));
  let nextIndex = 0;

  async function worker() {
    while (nextIndex < uniqueIds.length) {
      const index = nextIndex++;
      const id = uniqueIds[index];
      try {
        await deleteMedia(id);
        succeededIds.push(id);
      } catch (error) {
        failed.push({ id, error });
      }
    }
  }

  await Promise.all(Array.from({ length: workerCount }, () => worker()));
  return { succeededIds, failed };
}

export function uploadMedia(
  { file, title }: MediaUploadRequest,
  callbacks: Parameters<typeof uploadMultipart>[2],
) {
  const body = new FormData();
  body.append("file", file);
  if (title?.trim()) body.append("title", title.trim());
  return uploadMultipart<MediaUploadResponse>("/media", body, callbacks);
}
