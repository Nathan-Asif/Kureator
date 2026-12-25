"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import type { UserProfile, WorkspaceItem } from "@/modules/auth/types";
import { updateMyProfile } from "@/modules/users/api";
import { updateCurrentWorkspace } from "@/modules/workspaces/api";

interface SettingsFormsProps {
  initialUser: UserProfile;
  initialWorkspace: WorkspaceItem;
}

export function SettingsForms({
  initialUser,
  initialWorkspace,
}: SettingsFormsProps) {
  const router = useRouter();

  const [displayName, setDisplayName] = useState(initialUser.display_name);
  const [profileStatus, setProfileStatus] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);

  const [workspaceName, setWorkspaceName] = useState(initialWorkspace.name);
  const [workspaceStatus, setWorkspaceStatus] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [savingWorkspace, setSavingWorkspace] = useState(false);

  const isOwner = initialWorkspace.workspace_role === "owner";

  async function handleProfileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProfileStatus(null);
    const cleaned = displayName.trim();
    if (!cleaned) {
      setProfileStatus({ type: "error", message: "Display name cannot be blank." });
      return;
    }

    setSavingProfile(true);
    try {
      const updated = await updateMyProfile(cleaned);
      setDisplayName(updated.display_name);
      setProfileStatus({ type: "success", message: "Profile updated." });
      router.refresh();
    } catch (err) {
      const message =
        err instanceof ApiClientError ? err.message : "Failed to update profile.";
      setProfileStatus({ type: "error", message });
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleWorkspaceSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isOwner) return;
    setWorkspaceStatus(null);
    const cleaned = workspaceName.trim();
    if (!cleaned) {
      setWorkspaceStatus({ type: "error", message: "Workspace name cannot be blank." });
      return;
    }

    setSavingWorkspace(true);
    try {
      const updated = await updateCurrentWorkspace(cleaned);
      setWorkspaceName(updated.name);
      setWorkspaceStatus({ type: "success", message: "Workspace updated." });
      router.refresh();
    } catch (err) {
      const message =
        err instanceof ApiClientError ? err.message : "Failed to update workspace.";
      setWorkspaceStatus({ type: "error", message });
    } finally {
      setSavingWorkspace(false);
    }
  }

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <section className="rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-6">
        <h2 className="text-lg font-semibold text-[var(--text)]">Profile</h2>
        <p className="mt-1 text-xs text-[var(--muted)]">
          Manage your creator identity across Kureator.
        </p>

        <form onSubmit={handleProfileSubmit} className="mt-5 space-y-4">
          {profileStatus && (
            <div
              role="status"
              className={`rounded-lg border px-3.5 py-2.5 text-xs ${
                profileStatus.type === "success"
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 text-[var(--accent-ink)]"
              }`}
            >
              {profileStatus.message}
            </div>
          )}

          <div>
            <label
              htmlFor="settings-email"
              className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
            >
              Email
            </label>
            <input
              id="settings-email"
              type="email"
              disabled
              value={initialUser.email}
              className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)]/60 px-3.5 py-2 text-sm text-[var(--muted)]"
            />
          </div>

          <div>
            <label
              htmlFor="settings-display-name"
              className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
            >
              Display Name
            </label>
            <input
              id="settings-display-name"
              type="text"
              required
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2 text-sm text-[var(--text)] focus:border-[var(--accent-ink)] focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={savingProfile}
            className="button-primary rounded-lg px-4 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-95 disabled:opacity-60"
          >
            {savingProfile ? "Saving..." : "Save profile"}
          </button>
        </form>
      </section>

      <section className="rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-6">
        <h2 className="text-lg font-semibold text-[var(--text)]">Workspace</h2>
        <p className="mt-1 text-xs text-[var(--muted)]">
          Your isolated tenant workspace for media, transcripts, and clips.
        </p>

        <form onSubmit={handleWorkspaceSubmit} className="mt-5 space-y-4">
          {workspaceStatus && (
            <div
              role="status"
              className={`rounded-lg border px-3.5 py-2.5 text-xs ${
                workspaceStatus.type === "success"
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 text-[var(--accent-ink)]"
              }`}
            >
              {workspaceStatus.message}
            </div>
          )}

          <div>
            <label
              htmlFor="settings-workspace-slug"
              className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
            >
              Workspace Slug
            </label>
            <input
              id="settings-workspace-slug"
              type="text"
              disabled
              value={initialWorkspace.slug}
              className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)]/60 px-3.5 py-2 text-sm text-[var(--muted)]"
            />
          </div>

          <div>
            <label
              htmlFor="settings-workspace-name"
              className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
            >
              Workspace Name
            </label>
            <input
              id="settings-workspace-name"
              type="text"
              required
              disabled={!isOwner}
              value={workspaceName}
              onChange={(e) => setWorkspaceName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2 text-sm text-[var(--text)] focus:border-[var(--accent-ink)] focus:outline-none disabled:opacity-60"
            />
          </div>

          <button
            type="submit"
            disabled={!isOwner || savingWorkspace}
            className="button-primary rounded-lg px-4 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {savingWorkspace ? "Saving..." : "Save workspace"}
          </button>
        </form>
      </section>
    </div>
  );
}
