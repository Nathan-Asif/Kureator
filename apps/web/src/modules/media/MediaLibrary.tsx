"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "@/components/icons";
import { useToast } from "@/components/toast";
import { Badge, ButtonLink, Card, EmptyState, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { fetchWorkspaceUsageSummary } from "@/modules/billing/api";
import type { UsageMetricSummary } from "@/modules/billing/types";
import { deleteMediaBatch, listMedia } from "./api";
import { DeleteMediaDialog } from "./DeleteMediaDialog";
import { formatDate, formatDuration, formatResolution, formatSize, statusLabel } from "./format";
import { MediaUpload } from "./MediaUpload";
import { useMediaRequest } from "./useMediaRequest";

export function MediaLibrary() {
  const { notify } = useToast();
  const [page, setPage] = useState(1);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [removedIds, setRemovedIds] = useState<string[]>([]);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteFeedback, setDeleteFeedback] = useState<{
    variant: "success" | "warning" | "error";
    message: string;
  } | null>(null);
  const [storageUsage, setStorageUsage] = useState<UsageMetricSummary | null>(null);
  const deletingRef = useRef(false);

  const load = useCallback((signal: AbortSignal) => listMedia(page, signal), [page]);
  const { result, refresh } = useMediaRequest(load);

  const refreshStorageUsage = useCallback(() => {
    fetchWorkspaceUsageSummary()
      .then((summary) => {
        setStorageUsage(summary.storage ?? null);
      })
      .catch(() => {
        // Storage summary is informational in the Library; keep existing value on transient errors.
      });
  }, []);

  useEffect(() => {
    refreshStorageUsage();
  }, [refreshStorageUsage]);

  function clearSelectionAndRefresh(targetPage?: number) {
    setSelectedIds([]);
    setRemovedIds([]);
    setDeleteFeedback(null);
    setConfirmOpen(false);
    if (targetPage !== undefined) {
      setPage(targetPage);
    }
    refresh();
    refreshStorageUsage();
  }

  function changePage(targetPage: number) {
    setSelectedIds([]);
    setRemovedIds([]);
    setDeleteFeedback(null);
    setConfirmOpen(false);
    setPage(targetPage);
  }

  function refreshNewest() {
    clearSelectionAndRefresh(1);
  }

  const displayedItems =
    result?.status === "ready"
      ? result.data.items.filter((item) => !removedIds.includes(item.id))
      : [];
  const displayedIds = displayedItems.map((item) => item.id);
  const selectedOnPage = displayedIds.filter((id) => selectedIds.includes(id));
  const selectedCount = selectedOnPage.length;
  const allDisplayedSelected = displayedIds.length > 0 && selectedCount === displayedIds.length;

  function toggleItem(mediaId: string) {
    if (deletingRef.current) return;
    setSelectedIds((prev) =>
      prev.includes(mediaId) ? prev.filter((id) => id !== mediaId) : [...prev, mediaId]
    );
  }

  function toggleSelectAll() {
    if (deletingRef.current || displayedIds.length === 0) return;
    if (allDisplayedSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(displayedIds);
    }
  }

  async function handleConfirmDelete() {
    if (deletingRef.current || selectedCount === 0) return;
    deletingRef.current = true;
    setDeleting(true);
    setDeleteFeedback(null);

    try {
      const targetIds = [...selectedOnPage];
      const { succeededIds, failed } = await deleteMediaBatch(targetIds, 3);

      if (succeededIds.length > 0) {
        setRemovedIds((prev) => Array.from(new Set([...prev, ...succeededIds])));
      }

      const failedIds = failed.map((item) => item.id);

      if (failed.length === 0) {
        const message = `Deleted ${succeededIds.length} media ${succeededIds.length === 1 ? "item" : "items"}.`;
        setSelectedIds([]);
        setConfirmOpen(false);
        setDeleteFeedback({ variant: "success", message });
        notify({ variant: "success", title: "Media deleted", message });
      } else if (succeededIds.length > 0) {
        const message = `Deleted ${succeededIds.length} ${succeededIds.length === 1 ? "item" : "items"}, but ${failed.length} failed. Failed items remain selected so you can retry.`;
        setSelectedIds(failedIds);
        setConfirmOpen(false);
        setDeleteFeedback({ variant: "warning", message });
        notify({ variant: "warning", title: "Partial deletion", message });
      } else {
        const firstErr = failed[0]?.error;
        const reason = firstErr instanceof Error ? firstErr.message : "Could not delete selected media.";
        const message = `Could not delete ${failed.length} ${failed.length === 1 ? "item" : "items"}. ${reason}`;
        setSelectedIds(failedIds);
        setConfirmOpen(false);
        setDeleteFeedback({ variant: "error", message });
        notify({ variant: "error", title: "Deletion failed", message });
      }

      refresh();
      refreshStorageUsage();
    } finally {
      deletingRef.current = false;
      setDeleting(false);
    }
  }

  const storageAction = storageUsage ? (
    <span className="text-sm text-[var(--muted)]">
      Storage: {formatSize(storageUsage.used_value)}
      {!storageUsage.is_unlimited && storageUsage.limit_value != null
        ? ` / ${formatSize(storageUsage.limit_value)}`
        : " used"}
    </span>
  ) : undefined;

  return (
    <div className="grid gap-4">
      <MediaUpload onMediaChanged={refreshNewest} />
      <Card title="Source media" action={storageAction}>
        {!result && <LoadingState>Loading media…</LoadingState>}
        {result?.status === "error" && (
          <div className="grid justify-items-start gap-3">
            <p role="alert">
              {result.error instanceof Error ? result.error.message : "Could not load the Library."}
            </p>
            {result.error instanceof ApiClientError && result.error.statusCode === 401 ? (
              <ButtonLink href="/login" secondary>Sign in</ButtonLink>
            ) : (
              <button className="button button-secondary" type="button" onClick={() => clearSelectionAndRefresh()}>
                Retry
              </button>
            )}
          </div>
        )}
        {result?.status === "ready" && (
          <>
            {deleteFeedback && (
              <div
                role={deleteFeedback.variant === "success" ? "status" : "alert"}
                className={`mb-4 rounded-lg border px-3 py-2 text-sm ${
                  deleteFeedback.variant === "success"
                    ? "border-[var(--success-border)] bg-[var(--success-surface)] text-[var(--success-ink)]"
                    : "border-[var(--primary)] bg-[var(--accent-surface)] text-[var(--text)]"
                }`}
              >
                {deleteFeedback.message}
              </div>
            )}
            {displayedItems.length === 0 ? (
              <EmptyState icon="library" title={page === 1 ? "No source media yet" : "No media on this page"}
                action={page > 1 && (
                  <button className="button button-secondary" type="button" onClick={refreshNewest}>Back to newest</button>
                )}>
                {page === 1 ? "Upload a recording to add it to the Library." : "Return to the first page to see the newest uploads."}
              </EmptyState>
            ) : (
              <>
                <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      className="button button-secondary disabled:opacity-50"
                      disabled={deleting}
                      onClick={toggleSelectAll}
                    >
                      {allDisplayedSelected ? "Deselect All" : "Select All"}
                    </button>
                    {selectedCount > 0 && (
                      <span className="text-sm text-[var(--muted)]" aria-live="polite">
                        {selectedCount} selected
                      </span>
                    )}
                  </div>
                  {selectedCount > 0 && (
                    <button
                      type="button"
                      className="button button-primary disabled:opacity-50"
                      disabled={deleting}
                      onClick={() => setConfirmOpen(true)}
                    >
                      {deleting ? "Deleting…" : `Delete Selected (${selectedCount})`}
                    </button>
                  )}
                </div>
                <ul className="grid list-none gap-3 lg:grid-cols-2">
                  {displayedItems.map((media) => {
                    const isSelected = selectedIds.includes(media.id);
                    return (
                      <li
                        key={media.id}
                        className={`grid min-w-0 gap-3 rounded-lg border p-3 sm:grid-cols-[5rem_minmax(0,1fr)] ${
                          isSelected ? "border-[var(--accent)] bg-[var(--accent-surface)]/25" : "border-[var(--border)]"
                        }`}
                      >
                        <div className="relative grid min-h-16 place-items-center rounded-md bg-[var(--hover)] text-[var(--muted)]">
                          <label
                            className="absolute left-2 top-2 inline-flex cursor-pointer items-center justify-center rounded bg-[var(--surface)] p-1 border border-[var(--border)]"
                            onClick={(event) => event.stopPropagation()}
                          >
                            <input
                              type="checkbox"
                              className="h-4 w-4 accent-[var(--primary)]"
                              aria-label={`Select ${media.title}`}
                              checked={isSelected}
                              disabled={deleting}
                              onChange={() => toggleItem(media.id)}
                              onClick={(event) => event.stopPropagation()}
                            />
                          </label>
                          <Icon name="library" />
                        </div>
                        <div className="grid min-w-0 gap-2">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <h3 className="break-words">{media.title}</h3>
                            <Badge>{statusLabel(media.status)}</Badge>
                          </div>
                          <p className="break-words text-sm">{media.original_filename}</p>
                          <p className="text-sm">
                            {[
                              media.duration_seconds != null && formatDuration(media.duration_seconds),
                              media.width && media.height && formatResolution(media.width, media.height),
                              formatSize(media.file_size_bytes),
                            ].filter(Boolean).join(" · ")}
                          </p>
                          <p className="text-sm">Uploaded <time dateTime={media.created_at}>{formatDate(media.created_at)}</time></p>
                          <div><ButtonLink href={`/dashboard/library/${media.id}`} secondary>View details <Icon name="arrow" /></ButtonLink></div>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
            {result.data.pagination.total_pages > 1 && result.data.items.length > 0 && (
              <nav aria-label="Library pagination" className="mt-4 flex flex-wrap items-center gap-3">
                <button type="button" className="button button-secondary disabled:opacity-50"
                  disabled={page <= 1 || deleting} onClick={() => changePage(page - 1)}>Previous</button>
                <p>Page {page} of {result.data.pagination.total_pages}</p>
                <button type="button" className="button button-secondary disabled:opacity-50"
                  disabled={page >= result.data.pagination.total_pages || deleting} onClick={() => changePage(page + 1)}>Next</button>
              </nav>
            )}
          </>
        )}
      </Card>
      <DeleteMediaDialog
        open={confirmOpen}
        count={selectedCount}
        busy={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deletingRef.current) setConfirmOpen(false);
        }}
      />
    </div>
  );
}
