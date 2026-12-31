import Link from "next/link";

import { Badge } from "@/components/ui";
import { requireAdminSession } from "@/lib/session";

export default async function AdminDashboardPage() {
  const session = await requireAdminSession();

  return (
    <div className="space-y-6">
      <div className="page-heading">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent-ink)]">
            Platform Administration
          </p>
          <h1>Administration Dashboard</h1>
          <p>Signed in as {session.user.email}</p>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Link href="/admin/users" className="card hover:bg-[var(--hover)]">
          <div className="card-heading">
            <h2>Users</h2>
          </div>
          <p className="text-sm text-[var(--muted)]">
            View the auditable platform-admin directory of accounts.
          </p>
        </Link>

        <Link href="/admin/packages" className="card hover:bg-[var(--hover)]">
          <div className="card-heading">
            <h2>Packages</h2>
          </div>
          <p className="text-sm text-[var(--muted)]">
            Configure plans, immutable USD/PKR price versions, feature entitlements, and audit logs.
          </p>
        </Link>

        <Link href="/admin/subscriptions" className="card hover:bg-[var(--hover)]">
          <div className="card-heading">
            <h2>Subscriptions</h2>
            <Badge>Planned</Badge>
          </div>
          <p className="text-sm text-[var(--muted)]">
            Workspace subscription management is not yet implemented.
          </p>
        </Link>

        <Link href="/admin/settings" className="card hover:bg-[var(--hover)]">
          <div className="card-heading">
            <h2>Settings</h2>
            <Badge>Planned</Badge>
          </div>
          <p className="text-sm text-[var(--muted)]">
            Platform administration settings are not yet implemented.
          </p>
        </Link>
      </div>
    </div>
  );
}
