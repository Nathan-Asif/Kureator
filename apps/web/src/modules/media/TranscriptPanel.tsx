"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Badge, Card } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { getTranscription, startTranscription } from "./api";
import { formatDate, formatTimestamp, statusLabel } from "./format";
import type { TranscriptionState } from "./types";

const POLL_INTERVAL_MS = 2000;

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function isAlreadyActiveError(error: unknown): boolean {
  return error instanceof ApiClientError && error.detail.code === "JOB_ALREADY_ACTIVE";
}

function progressLabel(progress: number, state?: string | null): string {
  if (state === "queued") return "Queued for transcription";
  if (progress < 30) return "Preparing audio";
  if (progress < 80) return "Transcribing audio";
  return "Saving transcript";
}

export function TranscriptPanel({
  mediaId,
  mediaStatus,
}: {
  mediaId: string;
  mediaStatus: string;
}) {
  const [state, setState] = useState<TranscriptionState | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const startingRef = useRef(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const next = await getTranscription(mediaId, signal);
        if (!signal?.aborted) {
          setState(next);
          setLoadError(null);
        }
      } catch (error) {
        if (!signal?.aborted) {
          setLoadError(errorMessage(error, "Could not load transcription status."));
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
    state?.transcript?.status === "processing" ||
    state?.transcript?.status === "pending";

  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => {
      void load();
    }, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [active, load]);

  async function handleStart(force: boolean) {
    if (startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    setActionError(null);
    try {
      await startTranscription(mediaId, force);
      setAttempt((previous) => previous + 1);
    } catch (error) {
      if (isAlreadyActiveError(error)) {
        setAttempt((previous) => previous + 1);
      } else {
        setActionError(errorMessage(error, "Could not start transcription."));
      }
    } finally {
      startingRef.current = false;
      setStarting(false);
    }
  }

  const job = state?.job ?? null;
  const transcript = state?.transcript ?? null;
  const jobFailed = job?.state === "failed" && transcript?.status !== "ready";
  const failed = transcript?.status === "failed" || jobFailed;
  const failureMessage =
    transcript?.error_message || job?.error_message || "Transcription failed.";
  const canStart = mediaStatus === "ready" && !starting;
  const statusText = active ? "Transcribing" : transcript?.status === "ready" ? "Ready" : failed ? "Failed" : "Not started";

  return (
    <Card title="Transcript" action={<Badge>{statusText}</Badge>}>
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
        <p role="status">Loading transcription status…</p>
      ) : active ? (
        <div className="space-y-3" aria-live="polite">
          <p role="status">{progressLabel(job?.progress ?? 0, job?.state)}… {job?.progress ?? 0}%</p>
          <div
            role="progressbar"
            aria-label="Transcription progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={job?.progress ?? 0}
            className="h-2 w-full overflow-hidden rounded bg-[var(--border)]"
          >
            <div className="h-full bg-[var(--primary)]" style={{ width: `${job?.progress ?? 0}%` }} />
          </div>
          <p className="text-sm text-[var(--muted)]">
            The transcript updates automatically when the background worker finishes.
          </p>
        </div>
      ) : failed ? (
        <div role="alert" className="space-y-3">
          <p>{failureMessage}</p>
          <p className="text-sm text-[var(--muted)]">
            The reserved processing minutes were refunded. You can try again.
          </p>
          <button
            className="button button-primary disabled:opacity-50"
            type="button"
            disabled={!canStart}
            onClick={() => handleStart(Boolean(transcript))}
          >
            {starting ? "Starting…" : "Retry transcription"}
          </button>
        </div>
      ) : transcript?.status === "ready" ? (
        <div className="space-y-4">
          <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-[var(--muted)]">Language</dt>
              <dd>{transcript.language ?? "Unknown"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted)]">Provider</dt>
              <dd>{transcript.provider ?? "Unknown"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted)]">Model</dt>
              <dd>{transcript.model_size ?? "Unknown"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted)]">Processing time</dt>
              <dd>
                {transcript.processing_duration_ms != null
                  ? `${(transcript.processing_duration_ms / 1000).toFixed(1)} s`
                  : "Unavailable"}
              </dd>
            </div>
          </dl>
          {transcript.completed_at && (
            <p className="text-sm text-[var(--muted)]">
              Completed <time dateTime={transcript.completed_at}>{formatDate(transcript.completed_at)}</time>
            </p>
          )}
          {transcript.segments.length === 0 ? (
            <p className="text-sm text-[var(--muted)]">No speech was detected in this video.</p>
          ) : (
            <ol className="space-y-2" aria-label="Transcript segments">
              {transcript.segments.map((segment) => (
                <li key={segment.id} className="grid grid-cols-[auto_1fr] gap-3 border-t border-[var(--border)] pt-2">
                  <span className="font-mono text-sm text-[var(--muted)]">
                    {formatTimestamp(segment.start_seconds)} – {formatTimestamp(segment.end_seconds)}
                  </span>
                  <span className="break-words">{segment.text}</span>
                </li>
              ))}
            </ol>
          )}
          <button
            className="button button-secondary disabled:opacity-50"
            type="button"
            disabled={!canStart}
            onClick={() => handleStart(true)}
          >
            {starting ? "Starting…" : "Regenerate transcript"}
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-[var(--muted)]">
            {mediaStatus === "ready"
              ? "Generate a timestamped transcript for this video. Local speech-to-text uses your workspace processing minutes."
              : `Transcription is available when the video is ready (current: ${statusLabel(mediaStatus)}).`}
          </p>
          <button
            className="button button-primary disabled:opacity-50"
            type="button"
            disabled={!canStart}
            onClick={() => handleStart(false)}
          >
            {starting ? "Starting…" : "Generate Transcript"}
          </button>
        </div>
      )}
    </Card>
  );
}
