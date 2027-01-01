import { requireAdminSession } from "@/lib/session";
import { StripeSettingsSection } from "@/modules/billing/components/StripeSettingsSection";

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
          Configure and verify platform integrations including Stripe Sandbox billing sync.
        </p>
      </div>

      <StripeSettingsSection />
    </div>
  );
}
