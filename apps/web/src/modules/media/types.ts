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

export type JobState = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export interface JobStatus {
  id: string;
  media_id: string;
  workspace_id: string;
  job_type: string;
  state: JobState;
  progress: number;
  error_message?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export type TranscriptStatus = "pending" | "processing" | "ready" | "failed";

export interface TranscriptSegmentItem {
  id: string;
  transcript_id: string;
  sequence_number: number;
  start_seconds: number;
  end_seconds: number;
  text: string;
}

export interface TranscriptItem {
  id: string;
  media_id: string;
  workspace_id: string;
  language?: string | null;
  full_text: string;
  model_size?: string | null;
  provider?: string | null;
  processing_duration_ms?: number | null;
  status: TranscriptStatus;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  segments: TranscriptSegmentItem[];
}

export interface TranscriptionState {
  media_id: string;
  active: boolean;
  job: JobStatus | null;
  transcript: TranscriptItem | null;
}

export interface HighlightCandidateItem {
  id: string;
  media_id: string;
  transcript_id?: string | null;
  workspace_id: string;
  start_seconds: number;
  end_seconds: number;
  score: number;
  rank: number;
  explanation: string;
  scoring_method: string;
  features_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface PaginatedHighlightsResponse {
  items: HighlightCandidateItem[];
  pagination: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
  };
}

export interface HighlightGenerationState {
  media_id: string;
  active: boolean;
  transcript_ready: boolean;
  highlights_count: number;
  job: JobStatus | null;
}

export type ClipStatus = "queued" | "rendering" | "ready" | "failed";

export interface ClipItem {
  id: string;
  workspace_id: string;
  media_id: string;
  highlight_candidate_id?: string | null;
  render_job_id?: string | null;
  title: string;
  start_seconds: number;
  end_seconds: number;
  storage_key?: string | null;
  width: number;
  height: number;
  duration_seconds: number;
  status: ClipStatus;
  error_message?: string | null;
  render_config_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface PaginatedClipsResponse {
  items: ClipItem[];
  pagination: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
  };
}

export interface ClipExportAccepted {
  clip: ClipItem;
  job: JobStatus;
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
