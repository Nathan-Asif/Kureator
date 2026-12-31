import { Badge, Card, EmptyState } from "@/components/ui";
import { requireAdminSession } from "@/lib/session";

export default async function AdminSettingsPage() {
  await requireAdminSession();

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent-ink)]">
          Platform Administration
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">
          Settings
        </h1>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Placeholder for platform-wide administration configuration.
        </p>
      </div>

      <Card title="Platform Settings" action={<Badge>Placeholder</Badge>}>
        <EmptyState icon="settings" title="Coming in a future milestone">
          Administrative configuration controls are not implemented yet.
        </EmptyState>
      </Card>
    </div>
  );
}
