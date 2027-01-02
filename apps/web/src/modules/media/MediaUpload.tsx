"use client";

import { useId, useRef, useState } from "react";
import type { DragEvent, FormEvent } from "react";
import { Icon } from "@/components/icons";
import { useToast } from "@/components/toast";
import { Badge, Card, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { uploadMedia } from "./api";
import { formatSize } from "./format";

const formats = [".mp4", ".mov", ".mkv", ".webm"];
const limit = 500 * 1024 * 1024;
const MAX_CONCURRENT_UPLOADS = 2;

type QueueItemStatus = "queued" | "uploading" | "inspecting" | "completed" | "failed";

interface UploadQueueItem {
  id: string;
  file: File;
  status: QueueItemStatus;
  percent: number | null;
  error: string | null;
  errorCode: string | null;
  mediaId: string | null;
  uploadedTitle: string | null;
}

interface BatchSummary {
  total: number;
  succeeded: number;
  failed: number;
  message: string;
  variant: "success" | "warning" | "error";
}

function defaultTitleFromFilename(filename: string): string {
  const trimmed = filename.trim();
  const dotIndex = trimmed.lastIndexOf(".");
  const base = dotIndex > 0 ? trimmed.slice(0, dotIndex) : trimmed;
  return (base || trimmed).slice(0, 200);
}

function fileExtension(filename: string): string {
  const dotIndex = filename.lastIndexOf(".");
  if (dotIndex <= 0) return "VIDEO";
  return filename.slice(dotIndex + 1).toUpperCase() || "VIDEO";
}

function formatUploadError(error: unknown): {
  message: string;
  code: string | null;
  mediaId: string | null;
} {
  const detail = error instanceof ApiClientError ? error.detail : undefined;
  const code = detail?.code ?? null;
  const mediaId = typeof detail?.details?.media_id === "string" ? detail.details.media_id : null;
  const rawMessage = error instanceof Error ? error.message : "Upload failed.";

  if (code === "UPLOAD_TOO_LARGE") {
    return {
      code,
      mediaId,
      message: detail?.message || "This file exceeds the maximum upload size for your plan.",
    };
  }

  if (code === "QUOTA_EXCEEDED") {
    return {
      code,
      mediaId,
      message: detail?.message || "Upload exceeds your workspace storage limit.",
    };
  }

  return { code, mediaId, message: rawMessage };
}

function statusBadgeLabel(status: QueueItemStatus, mediaId: string | null): string {
  if (status === "queued") return "Queued";
  if (status === "uploading") return "Uploading";
  if (status === "inspecting") return "Inspecting";
  if (status === "completed") return "Completed";
  if (mediaId) return "Inspection failed";
  return "Failed";
}

export function MediaUpload({ onMediaChanged }: { onMediaChanged: () => void }) {
  const { notify, dismiss } = useToast();
  const validationToastKey = useId();
  const picker = useRef<HTMLInputElement>(null);
  const chooseButton = useRef<HTMLButtonElement>(null);
  const submitting = useRef(false);
  const nextItemId = useRef(1);
  const [items, setItems] = useState<UploadQueueItem[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [batchError, setBatchError] = useState<string | null>(null);
  const [batchSummary, setBatchSummary] = useState<BatchSummary | null>(null);

  const isSingleQueue = items.length === 1;
  const queuedCount = items.filter((item) => item.status === "queued").length;
  const retryableCount = items.filter((item) => item.status === "failed" && !item.mediaId).length;
  const completedCount = items.filter((item) => item.status === "completed").length;
  const failedCount = items.filter((item) => item.status === "failed").length;
  const pendingCount = queuedCount + retryableCount;
  const hasQueuedOrFailed = pendingCount > 0;
  const activeUploadingCount = items.filter(
    (item) => item.status === "uploading" || item.status === "inspecting",
  ).length;
  const showSingleTitle = items.length <= 1;

  function makeQueueItem(file: File): UploadQueueItem {
    return {
      id: `upload-${nextItemId.current++}`,
      file,
      status: "queued",
      percent: null,
      error: null,
      errorCode: null,
      mediaId: null,
      uploadedTitle: null,
    };
  }

  function selectFiles(fileList: FileList | File[]) {
    if (submitting.current) return;
    const incoming = Array.from(fileList);

    if (incoming.length === 0) {
      const message = "No file was dropped. Drop one or more video files or use Choose videos.";
      setFileError(message);
      notify({
        variant: "warning",
        title: "Video selection rejected",
        message,
        announce: false,
        dismissKey: validationToastKey,
      });
      return;
    }

    const accepted: File[] = [];
    const errors: string[] = [];

    for (const candidate of incoming) {
      const lowerName = candidate.name.toLowerCase();
      if (!formats.some((ext) => lowerName.endsWith(ext))) {
        errors.push(`“${candidate.name}” is an unsupported format. Choose an MP4, MOV, MKV, or WEBM video.`);
      } else if (candidate.size === 0) {
        errors.push(
          incoming.length === 1
            ? "This file is empty. Choose another video."
            : `“${candidate.name}” is empty. Choose another video.`,
        );
      } else if (candidate.size > limit) {
        errors.push(
          incoming.length === 1
            ? "This file exceeds the 500 MiB upload limit."
            : `“${candidate.name}” exceeds the 500 MiB upload limit.`,
        );
      } else {
        accepted.push(candidate);
      }
    }

    if (accepted.length > 0) {
      setItems((prev) => {
        const retained = prev.filter((item) => item.status !== "completed" && !item.mediaId);
        const existingKeys = new Set(
          retained.map((item) => `${item.file.name}:${item.file.size}:${item.file.lastModified ?? 0}`),
        );
        const additions: UploadQueueItem[] = [];
        for (const file of accepted) {
          const key = `${file.name}:${file.size}:${file.lastModified ?? 0}`;
          if (!existingKeys.has(key)) {
            existingKeys.add(key);
            additions.push(makeQueueItem(file));
          }
        }
        return [...retained, ...additions];
      });
      setBatchSummary(null);
      setBatchError(null);
    }

    if (errors.length > 0) {
      const message =
        errors.length === 1
          ? errors[0]
          : `${errors.length} files rejected: ${errors.join(" ")}`;
      setFileError(message);
      notify({
        variant: "warning",
        title: errors.length === 1 ? "Video selection rejected" : "Some videos rejected",
        message,
        announce: false,
        dismissKey: validationToastKey,
      });
    } else {
      setFileError(null);
      dismiss(validationToastKey);
    }
  }

  function removeItem(id: string) {
    if (submitting.current) return;
    setItems((prev) => prev.filter((item) => item.id !== id));
    setBatchSummary(null);
    chooseButton.current?.focus();
  }

  function clearQueue() {
    if (submitting.current) return;
    setItems([]);
    setBatchSummary(null);
    setBatchError(null);
    chooseButton.current?.focus();
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    selectFiles(event.dataTransfer.files);
  }

  async function runUploadBatch(mode: "all" | "retry") {
    if (submitting.current) return;

    const targets = items.filter((item) => {
      if (mode === "retry") return item.status === "failed" && !item.mediaId;
      return item.status === "queued" || (item.status === "failed" && !item.mediaId);
    });

    if (targets.length === 0) return;

    submitting.current = true;
    setIsUploading(true);
    setBatchError(null);
    setBatchSummary(null);

    const targetIds = new Set(targets.map((item) => item.id));
    const useCustomTitle = items.length === 1 && targets.length === 1 && title.trim().length > 0;
    const batchTitle = title.trim();

    setItems((prev) =>
      prev.map((item) =>
        targetIds.has(item.id)
          ? { ...item, status: "queued", percent: null, error: null, errorCode: null }
          : item,
      ),
    );

    let nextIndex = 0;
    let shouldRefreshLibrary = false;
    const completedList: { id: string; title: string }[] = [];
    const failureList: { message: string; code: string | null }[] = [];

    async function worker() {
      while (nextIndex < targets.length) {
        const currentIndex = nextIndex++;
        const current = targets[currentIndex];
        const uploadTitle = useCustomTitle ? batchTitle : defaultTitleFromFilename(current.file.name);

        setItems((prev) =>
          prev.map((item) =>
            item.id === current.id
              ? { ...item, status: "uploading", percent: null, error: null, errorCode: null }
              : item,
          ),
        );

        try {
          const { media } = await uploadMedia(
            { file: current.file, title: uploadTitle },
            {
              onProgress(loaded, total) {
                const percent = total ? Math.min(100, Math.floor((loaded / total) * 100)) : null;
                setItems((prev) =>
                  prev.map((item) =>
                    item.id === current.id ? { ...item, status: "uploading", percent } : item,
                  ),
                );
              },
              onTransferComplete() {
                setItems((prev) =>
                  prev.map((item) =>
                    item.id === current.id ? { ...item, status: "inspecting" } : item,
                  ),
                );
              },
            },
          );

          shouldRefreshLibrary = true;
          completedList.push({ id: media.id, title: media.title });

          setItems((prev) =>
            prev.map((item) =>
              item.id === current.id
                ? {
                    ...item,
                    status: "completed",
                    percent: 100,
                    error: null,
                    errorCode: null,
                    mediaId: media.id,
                    uploadedTitle: media.title,
                  }
                : item,
            ),
          );
        } catch (error) {
          const parsed = formatUploadError(error);
          failureList.push({ message: parsed.message, code: parsed.code });
          if (parsed.mediaId) {
            shouldRefreshLibrary = true;
          }

          setItems((prev) =>
            prev.map((item) =>
              item.id === current.id
                ? {
                    ...item,
                    status: "failed",
                    percent: null,
                    error: parsed.message,
                    errorCode: parsed.code,
                    mediaId: parsed.mediaId,
                  }
                : item,
            ),
          );
        }
      }
    }

    try {
      const workerCount = Math.min(MAX_CONCURRENT_UPLOADS, targets.length);
      await Promise.all(Array.from({ length: workerCount }, () => worker()));

      const succeededCount = completedList.length;
      const batchFailedCount = failureList.length;
      const lastSucceeded = completedList.at(-1);
      const lastFailure = failureList.at(-1);

      if (succeededCount === targets.length && targets.length === 1 && lastSucceeded) {
        setTitle("");
        setBatchSummary({
          total: 1,
          succeeded: 1,
          failed: 0,
          variant: "success",
          message: `${lastSucceeded.title} is ready in the Library.`,
        });
        notify({
          variant: "success",
          title: "Upload complete",
          message: `${lastSucceeded.title} is ready in the Library.`,
          action: { label: "View media", href: `/dashboard/library/${encodeURIComponent(lastSucceeded.id)}` },
        });
      } else if (succeededCount > 0 && batchFailedCount === 0) {
        setTitle("");
        const message = `All ${succeededCount} videos uploaded and ready in the Library.`;
        setBatchSummary({
          total: targets.length,
          succeeded: succeededCount,
          failed: 0,
          variant: "success",
          message,
        });
        notify({
          variant: "success",
          title: "Batch upload complete",
          message,
        });
      } else if (succeededCount > 0 && batchFailedCount > 0) {
        const message = `${succeededCount} of ${targets.length} uploaded, ${batchFailedCount} failed. Retry failed files without re-uploading completed ones.`;
        setBatchSummary({
          total: targets.length,
          succeeded: succeededCount,
          failed: batchFailedCount,
          variant: "warning",
          message,
        });
        notify({
          variant: "warning",
          title: "Partial upload complete",
          message,
        });
      } else if (batchFailedCount > 0 && lastFailure) {
        setBatchError(lastFailure.message);
        setBatchSummary({
          total: targets.length,
          succeeded: 0,
          failed: batchFailedCount,
          variant: "error",
          message:
            targets.length === 1
              ? lastFailure.message
              : `All ${batchFailedCount} uploads failed. Review the errors below and retry failed files.`,
        });
        if (lastFailure.code === "SESSION_REFRESHED") {
          notify({ variant: "info", title: "Session refreshed", message: lastFailure.message, announce: false });
        } else if (lastFailure.code === "AUTH_REQUIRED") {
          notify({
            variant: "warning",
            title: "Session expired",
            message: lastFailure.message,
            announce: false,
            action: { label: "Sign in", href: "/login" },
          });
        } else {
          notify({ variant: "error", title: "Upload failed", message: lastFailure.message, announce: false });
        }
      }

      if (shouldRefreshLibrary) {
        onMediaChanged();
      }
    } finally {
      submitting.current = false;
      setIsUploading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    return runUploadBatch("all");
  }

  const readinessAnnouncement =
    !isUploading && pendingCount > 0
      ? pendingCount === 1
        ? `${items.find((item) => item.status === "queued" || (item.status === "failed" && !item.mediaId))?.file.name ?? "1 video"}. Ready to upload.`
        : `${pendingCount} videos ready to upload.`
      : null;

  return (
    <div id="upload" tabIndex={-1} className="scroll-mt-4">
      <Card title="Upload media">
        <form onSubmit={handleSubmit}>
          <fieldset disabled={isUploading} className="grid min-w-0 gap-4">
            <div
              className={`grid justify-items-start gap-3 rounded-lg border border-dashed p-4 transition-colors ${
                isDragging
                  ? "border-[var(--accent)] bg-[var(--accent-surface)]/25"
                  : "border-[var(--control-border)] bg-[var(--background)]"
              }`}
              onDragOver={(event) => {
                event.preventDefault();
                if (!submitting.current) setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
            >
              <input
                ref={picker}
                type="file"
                multiple
                hidden
                onChange={(event) => {
                  const files = event.currentTarget.files;
                  if (files?.length) selectFiles(files);
                  event.currentTarget.value = "";
                }}
              />
              <div className="flex flex-wrap items-center gap-2">
                <button
                  ref={chooseButton}
                  type="button"
                  className="button button-secondary"
                  aria-describedby={fileError ? "upload-formats upload-file-error" : "upload-formats"}
                  onClick={() => picker.current?.click()}
                >
                  <Icon name="upload" /> {items.length > 0 ? "Add videos" : "Choose videos"}
                </button>
                {items.length > 1 && !isUploading && (
                  <button type="button" className="button button-secondary" onClick={clearQueue}>
                    Clear list
                  </button>
                )}
              </div>
              <p id="upload-formats" className="text-sm text-[var(--muted)]">
                Drop one or more MP4, MOV, MKV, or WEBM videos here. Up to 500 MiB per file (plan limits apply). Max {MAX_CONCURRENT_UPLOADS} uploads at a time.
              </p>
              <p
                id="upload-file-error"
                className="max-w-full break-words text-sm text-[var(--accent-ink)] empty:absolute"
                role="alert"
              >
                {fileError}
              </p>
              <span className="sr-only" role="status">
                {readinessAnnouncement}
              </span>

              {items.length > 0 && (
                <ul
                  aria-label="Upload queue"
                  className="grid w-full min-w-0 list-none gap-2"
                >
                  {items.map((item) => {
                    const ext = fileExtension(item.file.name);
                    const isCompleted = item.status === "completed";
                    const isFailed = item.status === "failed";
                    const isActive = item.status === "uploading" || item.status === "inspecting";
                    const rowStyle = isCompleted
                      ? "border-[var(--success-border)] bg-[var(--success-surface)]"
                      : isFailed
                        ? "border-[var(--primary)] bg-[var(--accent-surface)]/30"
                        : "border-[var(--border)] bg-[var(--surface)]";

                    return (
                      <li
                        key={item.id}
                        className={`grid min-w-0 gap-2 rounded-lg border p-3 ${rowStyle}`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="flex min-w-0 flex-1 items-start gap-2">
                            {isCompleted && (
                              <span className="text-[var(--success-ink)]">
                                <Icon name="success" />
                              </span>
                            )}
                            <div className="min-w-0 flex-1">
                              <p className="break-words font-medium text-[var(--text)]">
                                {item.file.name}
                              </p>
                              <p className="text-xs text-[var(--muted)]">
                                {ext} · {formatSize(item.file.size)}
                                {!showSingleTitle && item.status === "queued"
                                  ? ` · Title: ${defaultTitleFromFilename(item.file.name)}`
                                  : null}
                              </p>
                            </div>
                          </div>
                          <div className="flex shrink-0 items-center gap-2">
                            <Badge>{statusBadgeLabel(item.status, item.mediaId)}</Badge>
                            {!isUploading && !isActive && (
                              <button
                                type="button"
                                className="button button-secondary text-xs"
                                aria-label={`Remove ${item.file.name}`}
                                onClick={() => removeItem(item.id)}
                              >
                                Remove
                              </button>
                            )}
                          </div>
                        </div>

                        {item.status === "uploading" && (
                          <div className="grid gap-1">
                            <label htmlFor={`progress-${item.id}`} className="text-xs text-[var(--muted)]">
                              Uploading{item.percent !== null ? ` · ${item.percent}%` : "…"}
                            </label>
                            <progress
                              id={`progress-${item.id}`}
                              max={100}
                              value={item.percent ?? undefined}
                              className="w-full accent-[var(--accent)]"
                            />
                          </div>
                        )}

                        {item.status === "inspecting" && (
                          <div className="text-xs">
                            <LoadingState>Inspecting media…</LoadingState>
                          </div>
                        )}

                        {isFailed && item.error && (
                          <p className="break-words text-xs text-[var(--accent-ink)]" role="alert">
                            {item.error}
                          </p>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {showSingleTitle ? (
              <label className="grid max-w-md gap-1 text-sm">
                <span>
                  Title <small>(optional)</small>
                </span>
                <input
                  className="rounded-md border border-[var(--control-border)] bg-[var(--background)] px-3 py-2"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  maxLength={200}
                />
              </label>
            ) : (
              <p className="text-sm text-[var(--muted)]">
                For multiple uploads, each video title defaults to its filename without extension.
              </p>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="submit"
                disabled={!hasQueuedOrFailed || isUploading}
                className="button button-primary justify-self-start disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isUploading
                  ? `Uploading (${activeUploadingCount} active)…`
                  : queuedCount > 1 || (isSingleQueue ? false : pendingCount > 1)
                    ? `Upload ${pendingCount} videos`
                    : "Upload media"}
              </button>

              {!isUploading && retryableCount > 0 && completedCount > 0 && (
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={() => runUploadBatch("retry")}
                >
                  Retry failed ({retryableCount})
                </button>
              )}
            </div>
          </fieldset>

          {batchSummary && (
            <p
              role={batchSummary.variant === "success" ? "status" : "alert"}
              className={`mt-4 rounded-lg border px-3 py-2 text-sm break-words ${
                batchSummary.variant === "success"
                  ? "border-[var(--success-border)] bg-[var(--success-surface)] text-[var(--success-ink)]"
                  : batchSummary.variant === "warning"
                    ? "border-[var(--primary)] bg-[var(--accent-surface)]/30 text-[var(--text)]"
                    : "border-[var(--primary)] bg-[var(--accent-surface)]/30 text-[var(--accent-ink)]"
              }`}
            >
              {batchSummary.message}
            </p>
          )}

          {!batchSummary && batchError && (
            <div role="alert">
              <p className="mt-4 break-words text-[var(--accent-ink)]">{batchError}</p>
            </div>
          )}

          {!isUploading && items.length > 0 && (completedCount > 0 || failedCount > 0) && !batchSummary && (
            <p className="mt-3 text-xs text-[var(--muted)]" role="status">
              {completedCount} completed · {failedCount} failed · {queuedCount} queued
            </p>
          )}
        </form>
      </Card>
    </div>
  );
}
