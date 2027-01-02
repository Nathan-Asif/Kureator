import { apiRequest, uploadMultipart } from "@/lib/api-client";
import type { MediaItem, MediaPage, MediaUploadRequest, MediaUploadResponse } from "./types";

export function listMedia(page: number, signal: AbortSignal) {
  return apiRequest<MediaPage>(`/media?page=${page}&page_size=20`, { signal, cache: "no-store" });
}

export function getMedia(id: string, signal: AbortSignal) {
  return apiRequest<MediaItem>(`/media/${encodeURIComponent(id)}`, { signal, cache: "no-store" });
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
