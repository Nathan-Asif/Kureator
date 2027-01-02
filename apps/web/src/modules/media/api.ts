import { apiRequest, uploadMultipart } from "@/lib/api-client";
import type {
  HighlightGenerationState,
  JobStatus,
  MediaItem,
  MediaPage,
  MediaUploadRequest,
  MediaUploadResponse,
  PaginatedHighlightsResponse,
  TranscriptionState,
  TranscriptItem,
} from "./types";

export function listMedia(page: number, signal: AbortSignal) {
  return apiRequest<MediaPage>(`/media?page=${page}&page_size=20`, { signal, cache: "no-store" });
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
