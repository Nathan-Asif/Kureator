"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { downloadClipFile, listClips, listMedia } from "@/modules/media/api";
import { formatDate, formatDuration } from "@/modules/media/format";
import type { ClipItem } from "@/modules/media/types";

const POLL_INTERVAL_MS = 2000;

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function clipStatusLabel(status: string): string {
  if (status === "queued") return "Queued";
  if (status === "rendering") return "Rendering";
  if (status === "ready") return "Completed";
  if (status === "failed") return "Failed";
  return status;
}

export function ClipsStudio() {
  const [clips, setClips] = useState<ClipItem[]>([]);
  const [mediaTitles, setMediaTitles] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const [nextClips, mediaPage] = await Promise.all([
        listClips({ pageSize: 50 }, signal),
        listMedia(1, signal as AbortSignal, 100).catch(() => null),
      ]);
      if (!signal?.aborted) {
        setClips(nextClips.items);
        if (mediaPage) {
          const map: Record<string, string> = {};
          for (const item of mediaPage.items) map[item.id] = item.title;
          setMediaTitles(map);
        }
        setLoadError(null);
      }
    } catch (error) {
      if (!signal?.aborted) {
        setLoadError(errorMessage(error, "Could not load exported clips."));
      }
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    void load(controller.signal);
    return () => controller.abort();
  }, [load, attempt]);

  const anyActive = clips.some(
    (clip) => clip.status === "queued" || clip.status === "rendering",
  );

  useEffect(() => {
    if (!anyActive) return;
    const timer = setInterval(() => {
      void load();
    }, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [anyActive, load]);

  async function handleDownload(clip: ClipItem) {
    if (downloadingId) return;
    setDownloadingId(clip.id);
    setActionError(null);
    try {
      await downloadClipFile(clip.id, clip.title);
    } catch (error) {
      setActionError(errorMessage(error, "Could not download this clip."));
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <Card
      title="Exported Clips"
      action={<Badge>{clips.length} clip{clips.length === 1 ? "" : "s"}</Badge>}
    >
      {actionError && (
        <p
          role="alert"
          className="mb-3 rounded-lg border border-[var(--primary)] bg-[var(--accent-surface)] px-3 py-2 text-sm"
        >
          {actionError}
        </p>
      )}
      {loadError && clips.length === 0 ? (
        <div role="alert" className="space-y-3">
          <p>{loadError}</p>
          <button
            className="button button-secondary"
            type="button"
            onClick={() => setAttempt((n) => n + 1)}
          >
            Retry
          </button>
        </div>
      ) : loading && clips.length === 0 ? (
        <LoadingState>Loading exported clips…</LoadingState>
      ) : clips.length === 0 ? (
        <EmptyState icon="clips" title="No exported clips yet">
          Open a media item, go to Highlights, and choose Export Clip to render a downloadable MP4.
        </EmptyState>
      ) : (
        <ul className="space-y-3" aria-label="Exported clips">
          {clips.map((clip) => {
            const sourceTitle = mediaTitles[clip.media_id] ?? "Source video unavailable";
            const watermark = clip.render_config_json?.watermark;
            return (
              <li
                key={clip.id}
                className="space-y-2 border-t border-[var(--border)] pt-3 first:border-t-0 first:pt-0"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium break-words">{clip.title}</span>
                  <Badge>{clipStatusLabel(clip.status)}</Badge>
                  <span className="font-mono text-sm text-[var(--muted)]">
                    {formatDuration(clip.duration_seconds)}
                  </span>
                  <span className="text-sm text-[var(--muted)]">
                    {clip.width} × {clip.height}
                  </span>
                  {watermark === true && (
                    <span className="text-xs text-[var(--muted)]">Kureator watermark</span>
                  )}
                </div>
                <p className="text-sm text-[var(--muted)]">
                  Source video: {sourceTitle}
                </p>
                <p className="text-xs text-[var(--muted)]">
                  <time dateTime={clip.created_at}>{formatDate(clip.created_at)}</time>
                </p>
                {clip.status === "ready" && (
                  <button
                    className="button button-primary disabled:opacity-50"
                    type="button"
                    disabled={downloadingId !== null}
                    onClick={() => handleDownload(clip)}
                  >
                    {downloadingId === clip.id ? "Downloading…" : "Download MP4"}
                  </button>
                )}
                {(clip.status === "queued" || clip.status === "rendering") && (
                  <p role="status" className="text-sm text-[var(--muted)]">
                    {clip.status === "queued"
                      ? "Export queued for background rendering."
                      : "Rendering MP4 export…"}
                  </p>
                )}
                {clip.status === "failed" && (
                  <p role="alert" className="text-sm text-[var(--muted)]">
                    {clip.error_message || "Export failed. Try exporting the highlight again."}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
