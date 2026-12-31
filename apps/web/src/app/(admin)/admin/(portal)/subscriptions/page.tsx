import { Badge, Card, EmptyState } from "@/components/ui";
import { requireAdminSession } from "@/lib/session";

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
          Placeholder for workspace subscription oversight and lifecycle management.
        </p>
      </div>

      <Card title="Subscription Management" action={<Badge>Placeholder</Badge>}>
        <EmptyState icon="subscriptions" title="Coming in a future milestone">
          No subscription records or metrics are connected here yet. Use Packages to manage plan
          definitions, pricing versions, and entitlements.
        </EmptyState>
      </Card>
    </div>
  );
}
