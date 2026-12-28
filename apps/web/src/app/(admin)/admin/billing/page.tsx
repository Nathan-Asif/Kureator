import Link from "next/link";

import { Brand } from "@/components/ui";
import { requireAdminSession } from "@/lib/session";
import { LogoutButton } from "@/modules/auth/components/LogoutButton";
import { AdminBillingPortal } from "@/modules/billing/components/AdminBillingPortal";

export default async function AdminBillingPage() {
  const session = await requireAdminSession();

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--text)]">
      <header className="border-b border-[var(--control-border)] bg-[var(--surface)]/80">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-6">
            <Brand />
            <nav className="flex items-center gap-4 text-sm text-[var(--muted)]" aria-label="Admin navigation">
              <Link href="/dashboard" className="hover:text-[var(--text)]">
                Dashboard
              </Link>
              <Link href="/admin" className="hover:text-[var(--text)]">
                Users
              </Link>
              <Link href="/admin/billing" className="font-medium text-[var(--accent-ink)]">
                Billing
              </Link>
            </nav>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-xs text-[var(--muted)]">{session.user.email}</span>
            <LogoutButton />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-10">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent-ink)]">
            Platform Administration
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">
            SaaS Billing &amp; Entitlements
          </h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Configure Free, Creator, Pro, and Studio plans, immutable USD/PKR price versions,
            feature entitlements, and audit history.
          </p>
        </div>

        <AdminBillingPortal />
      </main>
    </div>
  );
}
