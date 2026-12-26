import { apiRequest, uploadMultipart } from "@/lib/api-client";
import type { MediaItem, MediaPage, MediaUploadRequest, MediaUploadResponse } from "./types";

export function listMedia(page: number, signal: AbortSignal) {
  return apiRequest<MediaPage>(`/media?page=${page}&page_size=20`, { signal, cache: "no-store" });
}

export function getMedia(id: string, signal: AbortSignal) {
  return apiRequest<MediaItem>(`/media/${encodeURIComponent(id)}`, { signal, cache: "no-store" });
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
