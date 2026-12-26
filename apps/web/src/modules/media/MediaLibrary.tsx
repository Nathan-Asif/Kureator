"use client";

import { useCallback, useState } from "react";
import { Icon } from "@/components/icons";
import { Badge, ButtonLink, Card, EmptyState, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { listMedia } from "./api";
import { formatDate, formatDuration, formatResolution, formatSize, statusLabel } from "./format";
import { MediaUpload } from "./MediaUpload";
import { useMediaRequest } from "./useMediaRequest";

export function MediaLibrary() {
  const [page, setPage] = useState(1);
  const load = useCallback((signal: AbortSignal) => listMedia(page, signal), [page]);
  const { result, refresh } = useMediaRequest(load);

  function refreshNewest() {
    setPage(1);
    refresh();
  }

  return (
    <div className="grid gap-4">
      <MediaUpload onMediaChanged={refreshNewest} />
      <Card title="Source media">
        {!result && <LoadingState>Loading media…</LoadingState>}
        {result?.status === "error" && (
          <div className="grid justify-items-start gap-3">
            <p role="alert">
              {result.error instanceof Error ? result.error.message : "Could not load the Library."}
            </p>
            {result.error instanceof ApiClientError && result.error.statusCode === 401 ? (
              <ButtonLink href="/login" secondary>Sign in</ButtonLink>
            ) : (
              <button className="button button-secondary" type="button" onClick={refresh}>Retry</button>
            )}
          </div>
        )}
        {result?.status === "ready" && (
          <>
            {result.data.items.length === 0 ? (
              <EmptyState icon="library" title={page === 1 ? "No source media yet" : "No media on this page"}
                action={page > 1 && (
                  <button className="button button-secondary" type="button" onClick={refreshNewest}>Back to newest</button>
                )}>
                {page === 1 ? "Upload a recording to add it to the Library." : "Return to the first page to see the newest uploads."}
              </EmptyState>
            ) : (
              <ul className="grid list-none gap-3 lg:grid-cols-2">
                {result.data.items.map((media) => (
                  <li key={media.id} className="grid min-w-0 gap-3 rounded-lg border border-[var(--border)] p-3 sm:grid-cols-[5rem_minmax(0,1fr)]">
                    <span className="grid min-h-16 place-items-center rounded-md bg-[var(--hover)] text-[var(--muted)]">
                      <Icon name="library" />
                    </span>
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
                ))}
              </ul>
            )}
            {result.data.pagination.total_pages > 1 && result.data.items.length > 0 && (
              <nav aria-label="Library pagination" className="mt-4 flex flex-wrap items-center gap-3">
                <button type="button" className="button button-secondary disabled:opacity-50"
                  disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
                <p>Page {page} of {result.data.pagination.total_pages}</p>
                <button type="button" className="button button-secondary disabled:opacity-50"
                  disabled={page >= result.data.pagination.total_pages} onClick={() => setPage(page + 1)}>Next</button>
              </nav>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
