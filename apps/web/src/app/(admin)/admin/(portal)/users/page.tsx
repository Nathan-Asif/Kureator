import { requireAdminSession } from "@/lib/session";
import { AdminUsersTable } from "@/modules/users/components/AdminUsersTable";

export default async function AdminUsersPage() {
  await requireAdminSession();

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent-ink)]">
          Platform Administration
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">
          Platform Users
        </h1>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Auditable platform-admin directory. Ordinary creator APIs remain strictly workspace-isolated.
        </p>
      </div>

      <AdminUsersTable />
    </div>
  );
}
