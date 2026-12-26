export type MediaStatus = "pending" | "processing" | "ready" | "failed";

export interface MediaItem {
  id: string;
  workspace_id: string;
  owner_user_id: string;
  title: string;
  source_type: "upload" | "vod_url" | "livestream_recording";
  original_filename: string;
  storage_key: string;
  mime_type: string;
  file_size_bytes: number;
  duration_seconds?: number | null;
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  video_codec?: string | null;
  audio_codec?: string | null;
  status: MediaStatus;
  created_at: string;
  updated_at: string;
}

export interface MediaPage {
  items: MediaItem[];
  pagination: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
  };
}

export interface MediaUploadRequest {
  file: File;
  title?: string;
}

export interface MediaUploadResponse {
  media: MediaItem;
  job: {
    id: string;
    media_id: string;
    workspace_id: string;
    job_type: string;
    state: "queued" | "running" | "succeeded" | "failed" | "cancelled";
    progress: number;
    error_message?: string | null;
    created_at: string;
    started_at?: string | null;
    completed_at?: string | null;
  };
}
