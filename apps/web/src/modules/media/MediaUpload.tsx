"use client";

import { useId, useRef, useState } from "react";
import type { DragEvent, FormEvent } from "react";
import { Icon } from "@/components/icons";
import { useToast } from "@/components/toast";
import { Card, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { uploadMedia } from "./api";
import { formatSize } from "./format";

const formats = [".mp4", ".mov", ".mkv", ".webm"];
const limit = 500 * 1024 * 1024;

type UploadState =
  | { phase: "idle" | "inspecting" }
  | { phase: "uploading"; percent: number | null }
  | { phase: "error"; message: string };

export function MediaUpload({ onMediaChanged }: { onMediaChanged: () => void }) {
  const { notify, dismiss } = useToast();
  const validationToastKey = useId();
  const picker = useRef<HTMLInputElement>(null);
  const chooseButton = useRef<HTMLButtonElement>(null);
  const submitting = useRef(false);
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [state, setState] = useState<UploadState>({ phase: "idle" });
  const busy = state.phase === "uploading" || state.phase === "inspecting";
  const format = file?.name.split(".").at(-1)?.toUpperCase();

  function selectFile(files: FileList) {
    if (submitting.current) return;
    const choice = files[0];
    let message: string | undefined;
    if (!choice) message = "No file was dropped. Drop one video file or use Choose video.";
    else if (files.length > 1) message = "Choose one video at a time.";
    else if (!formats.some((format) => choice.name.toLowerCase().endsWith(format))) {
      message = `“${choice.name}” is an unsupported format. Choose an MP4, MOV, MKV, or WEBM video.`;
    } else if (choice.size === 0) message = "This file is empty. Choose another video.";
    else if (choice.size > limit) message = "This file exceeds the 500 MiB upload limit.";

    setFile(message ? null : choice);
    setFileError(message ?? null);
    if (message) {
      notify({
        variant: "warning", title: "Video selection rejected", message,
        announce: false, dismissKey: validationToastKey,
      });
    } else {
      dismiss(validationToastKey);
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    selectFile(event.dataTransfer.files);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || submitting.current) return;
    submitting.current = true;
    setState({ phase: "uploading", percent: null });

    try {
      const { media } = await uploadMedia({ file, title }, {
        onProgress(loaded, total) {
          setState({ phase: "uploading", percent: total ? Math.min(100, Math.floor(loaded / total * 100)) : null });
        },
        onTransferComplete() {
          setState({ phase: "inspecting" });
        },
      });
      setFile(null);
      setTitle("");
      setState({ phase: "idle" });
      notify({
        variant: "success",
        title: "Upload complete",
        message: `${media.title} is ready in the Library.`,
        action: { label: "View media", href: `/dashboard/library/${encodeURIComponent(media.id)}` },
      });
      onMediaChanged();
    } catch (error) {
      const message = error instanceof Error ? error.message : "Upload failed.";
      const detail = error instanceof ApiClientError ? error.detail : undefined;
      setState({ phase: "error", message });
      if (detail?.code === "SESSION_REFRESHED") {
        notify({ variant: "info", title: "Session refreshed", message, announce: false });
      } else if (detail?.code === "AUTH_REQUIRED") {
        notify({
          variant: "warning", title: "Session expired", message, announce: false,
          action: { label: "Sign in", href: "/login" },
        });
      } else {
        notify({ variant: "error", title: "Upload failed", message, announce: false });
      }

      if (typeof detail?.details?.media_id === "string") {
        setFile(null);
        onMediaChanged();
      }
    } finally {
      submitting.current = false;
    }
  }

  return (
    <div id="upload" tabIndex={-1} className="scroll-mt-4">
      <Card title="Upload media">
        <form onSubmit={handleSubmit}>
          <fieldset disabled={busy} className="grid min-w-0 gap-4">
            <div className="grid justify-items-start gap-2 rounded-lg border border-dashed border-[var(--control-border)] bg-[var(--background)] p-4"
              onDragOver={(event) => event.preventDefault()} onDrop={handleDrop}>
              <input ref={picker} type="file" hidden onChange={(event) => {
                const files = event.currentTarget.files;
                if (files?.length) selectFile(files);
                event.currentTarget.value = "";
              }} />
              <button ref={chooseButton} type="button" className="button button-secondary"
                aria-describedby={fileError ? "upload-formats upload-file-error" : "upload-formats"}
                onClick={() => picker.current?.click()}>
                <Icon name="upload" /> {file ? "Change video" : "Choose video"}
              </button>
              <p id="upload-formats" className="text-sm">
                Or drop one MP4, MOV, MKV, or WEBM here. Up to 500 MiB.
              </p>
              <p id="upload-file-error" className="max-w-full break-words text-[var(--accent-ink)] empty:absolute" role="alert">
                {fileError}
              </p>
              <span className="sr-only" role="status">
                {file && !busy ? `${file.name}. Ready to upload.` : null}
              </span>
              {file && (
                <div className="flex w-full min-w-0 flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--success-border)] bg-[var(--success-surface)] p-3">
                  <div className="flex min-w-0 items-start gap-2">
                    <span className="text-[var(--success-ink)]"><Icon name="success" /></span>
                    <div className="min-w-0">
                      <p className="font-semibold text-[var(--success-ink)]">{busy ? "Selected video" : "Ready to upload"}</p>
                      <p className="break-words font-medium text-[var(--text)]">{file.name}</p>
                      <p className="text-sm">{format} · {formatSize(file.size)}</p>
                    </div>
                  </div>
                  <button type="button" className="button button-secondary" onClick={() => {
                    setFile(null);
                    chooseButton.current?.focus();
                  }}>Remove video</button>
                </div>
              )}
            </div>
            <label className="grid max-w-md gap-1 text-sm">
              <span>Title <small>(optional)</small></span>
              <input className="rounded-md border border-[var(--control-border)] bg-[var(--background)] px-3 py-2"
                value={title} onChange={(event) => setTitle(event.target.value)} maxLength={200} />
            </label>
            <button type="submit" disabled={!file || busy} className="button button-primary justify-self-start disabled:cursor-not-allowed disabled:opacity-60">
              Upload media
            </button>
          </fieldset>
          {state.phase === "uploading" && (
            <div className="mt-4 grid gap-1">
              <label htmlFor="media-upload-progress">
                Uploading video{state.percent !== null && ` · ${state.percent}%`}
              </label>
              <progress id="media-upload-progress" max={100} value={state.percent ?? undefined}
                className="w-full accent-[var(--accent)]" />
            </div>
          )}
          {state.phase === "inspecting" && <div className="mt-4"><LoadingState>Inspecting media…</LoadingState></div>}
          <div role="alert">
            {state.phase === "error" && (
              <p className="mt-4 break-words text-[var(--accent-ink)]">{state.message}</p>
            )}
          </div>
        </form>
      </Card>
    </div>
  );
}
