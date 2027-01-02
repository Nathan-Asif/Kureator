"use client";

import { useRouter } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { useToast } from "@/components/toast";
import { Badge, ButtonLink, Card, EmptyState, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { deleteMedia, getMedia } from "./api";
import { DeleteMediaDialog } from "./DeleteMediaDialog";
import { HighlightPanel } from "./HighlightPanel";
import { TranscriptPanel } from "./TranscriptPanel";
import { formatDate, formatDuration, formatResolution, formatSize, statusLabel } from "./format";
import { useMediaRequest } from "./useMediaRequest";

export function MediaDetails({ mediaId }: { mediaId: string }) {
  const router = useRouter();
  const { notify } = useToast();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const deletingRef = useRef(false);

  const load = useCallback((signal: AbortSignal) => getMedia(mediaId, signal), [mediaId]);
  const { result, refresh } = useMediaRequest(load);

  async function handleConfirmDelete() {
    if (deletingRef.current) return;
    deletingRef.current = true;
    setDeleting(true);
    setDeleteError(null);

    try {
      await deleteMedia(mediaId);
      setConfirmOpen(false);
      notify({
        variant: "success",
        title: "Media deleted",
        message: "The recording was permanently deleted and workspace storage was released.",
      });
      router.push("/dashboard/library");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not delete this media item.";
      setDeleteError(message);
      setConfirmOpen(false);
      notify({
        variant: "error",
        title: "Deletion failed",
        message,
      });
    } finally {
      deletingRef.current = false;
      setDeleting(false);
    }
  }

  if (!result) return <LoadingState>Loading media details…</LoadingState>;

  if (result.status === "error") {
    const status = result.error instanceof ApiClientError ? result.error.statusCode : null;
    if (status === 404 || status === 422) {
      return (
        <Card title="Media details">
          <EmptyState icon="library" title="Media not found">
            This recording is unavailable in the current workspace.
          </EmptyState>
        </Card>
      );
    }
    return (
      <Card title="Media details">
        <p role="alert" className="mb-3">
          {result.error instanceof Error ? result.error.message : "Could not load media details."}
        </p>
        {status === 401 ? <ButtonLink href="/login" secondary>Sign in</ButtonLink> :
          <button className="button button-secondary" type="button" onClick={refresh}>Retry</button>}
      </Card>
    );
  }

  const media = result.data;
  const metadata = [
    ["Original filename", media.original_filename],
    ["MIME type", media.mime_type],
    ["Source type", statusLabel(media.source_type.replaceAll("_", " "))],
    ["Duration", formatDuration(media.duration_seconds)],
    ["Resolution", formatResolution(media.width, media.height)],
    ["Frame rate", media.fps != null ? `${media.fps} fps` : "Unavailable"],
    ["Video codec", media.video_codec ?? "Unavailable"],
    ["Audio codec", media.audio_codec ?? "Unavailable"],
    ["File size", formatSize(media.file_size_bytes)],
    ["Created", <time key="created" dateTime={media.created_at}>{formatDate(media.created_at)}</time>],
    ["Updated", <time key="updated" dateTime={media.updated_at}>{formatDate(media.updated_at)}</time>],
  ] as const;

  return (
    <>
      <div className="page-heading">
        <h1 className="min-w-0 break-words">{media.title}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Badge>{statusLabel(media.status)}</Badge>
          <button
            type="button"
            className="button button-primary disabled:opacity-50"
            disabled={deleting}
            onClick={() => {
              setDeleteError(null);
              setConfirmOpen(true);
            }}
          >
            {deleting ? "Deleting…" : "Delete Media"}
          </button>
        </div>
      </div>
      {deleteError && (
        <div
          role="alert"
          className="rounded-lg border border-[var(--primary)] bg-[var(--accent-surface)] px-3 py-2 text-sm text-[var(--text)]"
        >
          {deleteError}
        </div>
      )}
      <Card title="Media metadata">
        <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {metadata.map(([label, value]) => (
            <div key={label} className="min-w-0 border-t border-[var(--border)] pt-2">
              <dt className="text-sm text-[var(--muted)]">{label}</dt>
              <dd className="break-words">{value}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <TranscriptPanel mediaId={mediaId} mediaStatus={media.status} />
      <HighlightPanel mediaId={mediaId} mediaStatus={media.status} />
      <DeleteMediaDialog
        open={confirmOpen}
        count={1}
        itemTitle={media.title}
        busy={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deletingRef.current) setConfirmOpen(false);
        }}
      />
    </>
  );
}
