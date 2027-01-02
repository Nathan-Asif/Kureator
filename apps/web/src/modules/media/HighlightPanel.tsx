"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Badge, Card } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import {
  downloadClipFile,
  exportHighlightClip,
  getHighlightGeneration,
  listClips,
  listHighlights,
  startHighlightGeneration,
} from "./api";
import { formatDuration, formatTimestamp, statusLabel } from "./format";
import type {
  ClipItem,
  HighlightCandidateItem,
  HighlightGenerationState,
} from "./types";

const POLL_INTERVAL_MS = 2000;

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function isAlreadyActiveError(error: unknown): boolean {
  return error instanceof ApiClientError && error.detail.code === "JOB_ALREADY_ACTIVE";
}

function isExportActiveError(error: unknown): boolean {
  return error instanceof ApiClientError && error.detail.code === "CLIP_EXPORT_ALREADY_ACTIVE";
}

function isQuotaError(error: unknown): boolean {
  return (
    error instanceof ApiClientError &&
    (error.detail.code === "QUOTA_EXCEEDED" || error.statusCode === 402)
  );
}

function scoringMethodLabel(method: string): string {
  if (method.startsWith("baseline_heuristic")) return "Baseline heuristic";
  return method;
}

function clipStatusLabel(status: string): string {
  if (status === "queued") return "Queued";
  if (status === "rendering") return "Rendering";
  if (status === "ready") return "Completed";
  if (status === "failed") return "Failed";
  return status;
}

function progressLabel(progress: number, state?: string | null): string {
  if (state === "queued") return "Queued for highlight generation";
  if (progress < 50) return "Analyzing transcript segments";
  return "Ranking highlight suggestions";
}

export function HighlightPanel({
  mediaId,
  mediaStatus,
}: {
  mediaId: string;
  mediaStatus: string;
}) {
  const [state, setState] = useState<HighlightGenerationState | null>(null);
  const [candidates, setCandidates] = useState<HighlightCandidateItem[]>([]);
  const [clips, setClips] = useState<ClipItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [exportingId, setExportingId] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const startingRef = useRef(false);
  const exportingRef = useRef(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const clipsRequest =
          typeof listClips === "function"
            ? listClips({ mediaId }, signal)
            : Promise.resolve({
                items: [] as ClipItem[],
                pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 },
              });
        const [nextState, nextHighlights, nextClips] = await Promise.all([
          getHighlightGeneration(mediaId, signal),
          listHighlights(mediaId, signal),
          clipsRequest,
        ]);
        if (!signal?.aborted) {
          setState(nextState);
          setCandidates(nextHighlights.items);
          setClips(nextClips.items);
          setLoadError(null);
        }
      } catch (error) {
        if (!signal?.aborted) {
          setLoadError(errorMessage(error, "Could not load highlight suggestions."));
        }
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [mediaId],
  );

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    void load(controller.signal);
    return () => controller.abort();
  }, [load, attempt]);

  const active =
    Boolean(state?.active) ||
    state?.job?.state === "queued" ||
    state?.job?.state === "running";
  const anyClipActive = clips.some(
    (clip) => clip.status === "queued" || clip.status === "rendering",
  );

  useEffect(() => {
    if (!active && !anyClipActive) return;
    const timer = setInterval(() => {
      void load();
    }, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [active, anyClipActive, load]);

  async function handleGenerate() {
    if (startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    setActionError(null);
    try {
      await startHighlightGeneration(mediaId);
      setAttempt((previous) => previous + 1);
    } catch (error) {
      if (isAlreadyActiveError(error)) {
        setAttempt((previous) => previous + 1);
      } else {
        setActionError(errorMessage(error, "Could not start highlight generation."));
      }
    } finally {
      startingRef.current = false;
      setStarting(false);
    }
  }

  async function handleExport(highlightId: string) {
    if (exportingRef.current) return;
    exportingRef.current = true;
    setExportingId(highlightId);
    setActionError(null);
    try {
      await exportHighlightClip(highlightId);
      setAttempt((previous) => previous + 1);
    } catch (error) {
      if (isExportActiveError(error)) {
        setAttempt((previous) => previous + 1);
      } else if (isQuotaError(error)) {
        setActionError(
          `Export quota reached: ${errorMessage(error, "Monthly clip export limit exceeded.")} ` +
            "Upgrade your plan or wait for the next billing period.",
        );
      } else {
        setActionError(errorMessage(error, "Could not start clip export."));
      }
    } finally {
      exportingRef.current = false;
      setExportingId(null);
    }
  }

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

  const job = state?.job ?? null;
  const transcriptReady = Boolean(state?.transcript_ready);
  const failed = job?.state === "failed";
  const completed = job?.state === "succeeded";
  const mediaReady = mediaStatus === "ready";
  const canGenerate = mediaReady && transcriptReady && !starting;
  const statusText = active
    ? job?.state === "queued"
      ? "Queued"
      : "Generating"
    : failed
      ? "Failed"
      : candidates.length > 0
        ? "Ready"
        : completed
          ? "No highlights"
          : transcriptReady
            ? "Not generated"
            : "Needs transcript";

  return (
    <Card title="Highlights" action={<Badge>{statusText}</Badge>}>
      {actionError && (
        <p role="alert" className="mb-3 rounded-lg border border-[var(--primary)] bg-[var(--accent-surface)] px-3 py-2 text-sm">
          {actionError}
        </p>
      )}

      {loadError && !state ? (
        <div role="alert" className="space-y-3">
          <p>{loadError}</p>
          <button className="button button-secondary" type="button" onClick={() => setAttempt((n) => n + 1)}>
            Retry
          </button>
        </div>
      ) : loading && !state ? (
        <p role="status">Loading highlight suggestions…</p>
      ) : active ? (
        <div className="space-y-3" aria-live="polite">
          <p role="status">
            {progressLabel(job?.progress ?? 0, job?.state)}… {job?.progress ?? 0}%
          </p>
          <div
            role="progressbar"
            aria-label="Highlight generation progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={job?.progress ?? 0}
            className="h-2 w-full overflow-hidden rounded bg-[var(--border)]"
          >
            <div className="h-full bg-[var(--primary)]" style={{ width: `${job?.progress ?? 0}%` }} />
          </div>
          <p className="text-sm text-[var(--muted)]">
            Ranked suggestions appear automatically when the background worker finishes.
          </p>
        </div>
      ) : failed ? (
        <div role="alert" className="space-y-3">
          <p>{job?.error_message || "Highlight generation failed."}</p>
          <p className="text-sm text-[var(--muted)]">
            The reserved processing minutes were refunded. You can try again.
          </p>
          <button
            className="button button-primary disabled:opacity-50"
            type="button"
            disabled={!canGenerate}
            onClick={handleGenerate}
          >
            {starting ? "Starting…" : "Retry highlight generation"}
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {!transcriptReady ? (
            <p className="text-sm text-[var(--muted)]">
              Generate a transcript first. Highlight suggestions use the timestamped transcript
              segments.
            </p>
          ) : candidates.length === 0 ? (
            <p className="text-sm text-[var(--muted)]">
              {completed
                ? "No usable highlights were found in this transcript. Try a video with clearer or longer speech."
                : "Generate ranked highlight suggestions from the timestamped transcript."}
            </p>
          ) : (
            <>
              <p className="text-sm text-[var(--muted)]">
                Scores are deterministic heuristic signals from the transcript, not trained ML
                predictions.
              </p>
              <ol className="space-y-3" aria-label="Ranked highlight suggestions">
                {candidates.map((item) => {
                  const clip =
                    clips.find((entry) => entry.highlight_candidate_id === item.id) ?? null;
                  const clipActive =
                    clip?.status === "queued" || clip?.status === "rendering";
                  const isExporting = exportingId === item.id;
                  const exportDisabled =
                    !mediaReady ||
                    Boolean(clipActive) ||
                    isExporting ||
                    exportingId !== null;
                  return (
                    <li
                      key={item.id}
                      className="space-y-2 border-t border-[var(--border)] pt-3"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge>#{item.rank}</Badge>
                        <span className="font-mono text-sm text-[var(--muted)]">
                          {formatTimestamp(item.start_seconds)} – {formatTimestamp(item.end_seconds)}
                        </span>
                        <span className="text-sm text-[var(--muted)]">
                          {formatDuration(item.end_seconds - item.start_seconds)}
                        </span>
                        <span className="text-sm font-medium">
                          Score {item.score.toFixed(2)}
                        </span>
                        <span className="text-xs text-[var(--muted)]">
                          {scoringMethodLabel(item.scoring_method)}
                        </span>
                      </div>
                      <p className="break-words text-sm">{item.explanation}</p>
                      {clip && (
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge>{clipStatusLabel(clip.status)}</Badge>
                          {clip.status === "ready" && (
                            <button
                              className="button button-secondary disabled:opacity-50"
                              type="button"
                              disabled={downloadingId !== null}
                              onClick={() => handleDownload(clip)}
                            >
                              {downloadingId === clip.id ? "Downloading…" : "Download MP4"}
                            </button>
                          )}
                          {clip.status !== "ready" && (
                            <button
                              className="button button-secondary disabled:opacity-50"
                              type="button"
                              disabled={exportDisabled}
                              onClick={() => handleExport(item.id)}
                            >
                              {clipActive
                                ? `${clipStatusLabel(clip.status)}…`
                                : isExporting
                                  ? "Starting…"
                                  : clip.status === "failed"
                                    ? "Retry Export"
                                    : "Export Clip"}
                            </button>
                          )}
                          {clipActive && (
                            <span role="status" className="text-sm text-[var(--muted)]">
                              {clip.status === "queued"
                                ? "Export queued for background rendering."
                                : "Rendering MP4 export…"}
                            </span>
                          )}
                          {clip.status === "failed" && clip.error_message && (
                            <p role="alert" className="w-full text-sm text-[var(--muted)]">
                              {clip.error_message}
                            </p>
                          )}
                        </div>
                      )}
                      {!clip && (
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            className="button button-secondary disabled:opacity-50"
                            type="button"
                            disabled={exportDisabled}
                            onClick={() => handleExport(item.id)}
                          >
                            {isExporting ? "Starting…" : "Export Clip"}
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ol>
            </>
          )}
          <button
            className="button button-primary disabled:opacity-50"
            type="button"
            disabled={!canGenerate}
            onClick={handleGenerate}
          >
            {starting
              ? "Starting…"
              : candidates.length > 0
                ? "Regenerate Highlights"
                : "Generate Highlights"}
          </button>
          {!mediaReady && (
            <p className="text-sm text-[var(--muted)]">
              Highlight generation is available when the video is {statusLabel("ready")} (current:{" "}
              {statusLabel(mediaStatus)}).
            </p>
          )}
        </div>
      )}
    </Card>
  );
}
