"use client";

import { useEffect, useId, useRef } from "react";

export interface DeleteMediaDialogProps {
  open: boolean;
  count: number;
  itemTitle?: string;
  busy?: boolean;
  errorMessage?: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}

export function DeleteMediaDialog({
  open,
  count,
  itemTitle,
  busy = false,
  errorMessage = null,
  onConfirm,
  onCancel,
}: DeleteMediaDialogProps) {
  const titleId = useId();
  const descriptionId = useId();
  const cancelButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    cancelButtonRef.current?.focus();
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !busy) {
        event.preventDefault();
        onCancel();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, busy, onCancel]);

  if (!open) return null;

  const isBulk = count > 1 || !itemTitle;
  const heading = isBulk
    ? `Delete ${count} media ${count === 1 ? "item" : "items"}?`
    : `Delete “${itemTitle}”?`;
  const confirmLabel = busy
    ? "Deleting…"
    : isBulk
      ? `Delete ${count} ${count === 1 ? "item" : "items"}`
      : "Delete Media";

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) {
          onCancel();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        className="card grid w-full max-w-md gap-4"
      >
        <div className="grid gap-2">
          <h2 id={titleId} className="break-words">{heading}</h2>
          <p id={descriptionId} className="text-sm">
            This action is permanent and cannot be undone. The {count === 1 ? "video file and its database record" : `${count} selected video files and their database records`} will be removed, freeing workspace storage.
          </p>
        </div>
        {errorMessage && (
          <p role="alert" className="rounded-md border border-[var(--primary)] bg-[var(--accent-surface)] px-3 py-2 text-sm text-[var(--text)]">
            {errorMessage}
          </p>
        )}
        <div className="flex flex-wrap justify-end gap-2">
          <button
            ref={cancelButtonRef}
            type="button"
            className="button button-secondary disabled:opacity-50"
            disabled={busy}
            onClick={onCancel}
          >
            Cancel
          </button>
          <button
            type="button"
            className="button button-primary disabled:opacity-50"
            disabled={busy}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
