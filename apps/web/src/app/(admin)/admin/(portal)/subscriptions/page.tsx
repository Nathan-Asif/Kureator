import { requireAdminSession } from "@/lib/session";
import { AdminSubscriptionsTable } from "@/modules/billing/components/AdminSubscriptionsTable";

export default async function AdminSubscriptionsPage() {
  await requireAdminSession();

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent-ink)]">
          Platform Administration
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">
          Subscriptions
        </h1>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Inspect workspace subscriptions, billing periods, statuses, and linked Stripe
          Sandbox identifiers.
        </p>
      </div>

      <AdminSubscriptionsTable />
    </div>
  );
}
