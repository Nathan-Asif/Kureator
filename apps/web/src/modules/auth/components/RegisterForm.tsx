"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { registerAccount } from "@/modules/auth/api";

export function RegisterForm() {
  const router = useRouter();
  const [displayName, setDisplayName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const trimmedName = displayName.trim();
    const trimmedEmail = email.trim();
    const trimmedWorkspace = workspaceName.trim();

    if (!trimmedName) {
      setError("Display name is required.");
      return;
    }
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      await registerAccount({
        email: trimmedEmail,
        password,
        display_name: trimmedName,
        workspace_name: trimmedWorkspace || null,
      });
      router.push("/dashboard");
      router.refresh();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Unable to create your account right now. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4" noValidate>
      {error && (
        <div
          role="alert"
          className="rounded-lg border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 px-4 py-3 text-sm text-[var(--accent-ink)]"
        >
          {error}
        </div>
      )}

      <div>
        <label
          htmlFor="register-display-name"
          className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
        >
          Display Name
        </label>
        <input
          id="register-display-name"
          type="text"
          autoComplete="name"
          required
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="Alex Rivera"
          className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--text)] placeholder-[var(--muted)] focus:border-[var(--accent-ink)] focus:outline-none"
        />
      </div>

      <div>
        <label
          htmlFor="register-workspace-name"
          className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
        >
          Workspace Name <span className="normal-case text-[var(--muted)]">(optional)</span>
        </label>
        <input
          id="register-workspace-name"
          type="text"
          value={workspaceName}
          onChange={(e) => setWorkspaceName(e.target.value)}
          placeholder="Alex's Studio"
          className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--text)] placeholder-[var(--muted)] focus:border-[var(--accent-ink)] focus:outline-none"
        />
      </div>

      <div>
        <label
          htmlFor="register-email"
          className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
        >
          Email
        </label>
        <input
          id="register-email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="creator@example.com"
          className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--text)] placeholder-[var(--muted)] focus:border-[var(--accent-ink)] focus:outline-none"
        />
      </div>

      <div>
        <label
          htmlFor="register-password"
          className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
        >
          Password
        </label>
        <input
          id="register-password"
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Minimum 8 characters"
          className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--text)] placeholder-[var(--muted)] focus:border-[var(--accent-ink)] focus:outline-none"
        />
      </div>

      <div>
        <label
          htmlFor="register-confirm-password"
          className="block text-xs font-medium uppercase tracking-wider text-[var(--muted)]"
        >
          Confirm Password
        </label>
        <input
          id="register-confirm-password"
          type="password"
          autoComplete="new-password"
          required
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          placeholder="Re-enter password"
          className="mt-1.5 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--text)] placeholder-[var(--muted)] focus:border-[var(--accent-ink)] focus:outline-none"
        />
      </div>

      <button
        type="submit"
        disabled={isSubmitting}
        className="button-primary w-full rounded-lg px-4 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {isSubmitting ? "Creating workspace..." : "Create creator account"}
      </button>
    </form>
  );
}
