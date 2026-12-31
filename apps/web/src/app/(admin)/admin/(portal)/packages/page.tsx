import { requireAdminSession } from "@/lib/session";
import { AdminBillingPortal } from "@/modules/billing/components/AdminBillingPortal";

export default async function AdminPackagesPage() {
  await requireAdminSession();

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent-ink)]">
          Platform Administration
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">
          Packages &amp; Entitlements
        </h1>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Configure Free, Creator, Pro, and Studio plans, immutable USD/PKR price versions,
          feature entitlements, and audit history.
        </p>
      </div>

      <AdminBillingPortal />
    </div>
  );
}
