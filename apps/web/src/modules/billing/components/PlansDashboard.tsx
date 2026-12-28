"use client";

import { formatCurrencyAmount, formatEntitlementSummary, getCurrentPrice } from "../format";
import type { PlanItem, PlanPublicationStatus } from "../types";

interface PlansDashboardProps {
  plans: PlanItem[];
  busyPlanId: string | null;
  onEditPlan: (plan: PlanItem) => void;
  onCreatePlan: () => void;
  onChangePublication: (plan: PlanItem, status: PlanPublicationStatus) => void;
}

const KEY_ENTITLEMENT_ORDER = [
  "processing_minutes_monthly",
  "storage_bytes",
  "max_upload_size_bytes",
  "clip_exports_monthly",
  "kuro_credits_monthly",
  "social_accounts",
  "team_seats",
  "export_resolution",
  "custom_branding_watermark_removal",
  "priority_processing",
];

const ENTITLEMENT_LABELS: Record<string, string> = {
  processing_minutes_monthly: "Processing mins/mo",
  storage_bytes: "Storage",
  max_upload_size_bytes: "Max upload",
  clip_exports_monthly: "Clip exports/mo",
  kuro_credits_monthly: "Kuro credits/mo",
  social_accounts: "Social accounts",
  team_seats: "Team seats",
  export_resolution: "Export resolution",
  custom_branding_watermark_removal: "Watermark removal",
  priority_processing: "Priority queue",
};

function publicationBadgeClasses(status: PlanPublicationStatus): string {
  if (status === "published") {
    return "border-emerald-500/30 bg-emerald-500/10 text-emerald-400";
  }
  if (status === "draft") {
    return "border-amber-500/30 bg-amber-500/10 text-amber-300";
  }
  return "border-[var(--control-border)] bg-[var(--background)] text-[var(--muted)]";
}

export function PlansDashboard({
  plans,
  busyPlanId,
  onEditPlan,
  onCreatePlan,
  onChangePublication,
}: PlansDashboardProps) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-[var(--text)]">
            Subscription Packages ({plans.length})
          </h2>
          <p className="text-xs text-[var(--muted)]">
            Manage plan metadata, USD/PKR pricing versions, perks, and publication visibility.
          </p>
        </div>
        <button
          type="button"
          onClick={onCreatePlan}
          className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white transition hover:opacity-90"
        >
          + New Plan
        </button>
      </div>

      {plans.length === 0 ? (
        <div className="rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-8 text-center text-sm text-[var(--muted)]">
          No billing plans configured yet. Create a plan to get started.
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2">
          {plans.map((plan) => {
            const usdMonth = getCurrentPrice(plan, "USD", "month");
            const usdYear = getCurrentPrice(plan, "USD", "year");
            const pkrMonth = getCurrentPrice(plan, "PKR", "month");
            const pkrYear = getCurrentPrice(plan, "PKR", "year");
            const isBusy = busyPlanId === plan.id;

            const entMap = new Map(plan.entitlements.map((e) => [e.feature_key, e]));

            return (
              <section
                key={plan.id}
                className="flex flex-col justify-between rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-5"
              >
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-lg font-bold text-[var(--text)]">{plan.name}</h3>
                        <span className="rounded-md border border-[var(--control-border)] bg-[var(--background)] px-2 py-0.5 font-mono text-xs text-[var(--muted)]">
                          {plan.code}
                        </span>
                        {plan.is_default && (
                          <span className="rounded-full border border-[var(--accent-ink)]/30 bg-[var(--accent-ink)]/10 px-2.5 py-0.5 text-xs font-medium text-[var(--accent-ink)]">
                            Default
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-[var(--muted)]">
                        {plan.description || "No description provided."}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${publicationBadgeClasses(
                        plan.publication_status
                      )}`}
                    >
                      {plan.publication_status}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 rounded-xl border border-[var(--control-border)] bg-[var(--background)]/60 p-3 text-xs">
                    <div>
                      <div className="font-medium text-[var(--muted)]">USD</div>
                      <div className="mt-0.5 font-semibold text-[var(--text)]">
                        {usdMonth ? `${formatCurrencyAmount(usdMonth.unit_amount, "USD")}/mo` : "—"}
                        {usdMonth ? (
                          <span className="ml-1.5 font-normal text-[var(--muted)]">
                            v{usdMonth.version}
                          </span>
                        ) : null}
                      </div>
                      <div className="text-[var(--muted)]">
                        {usdYear ? `${formatCurrencyAmount(usdYear.unit_amount, "USD")}/yr` : "—"}
                      </div>
                    </div>
                    <div>
                      <div className="font-medium text-[var(--muted)]">PKR</div>
                      <div className="mt-0.5 font-semibold text-[var(--text)]">
                        {pkrMonth ? `${formatCurrencyAmount(pkrMonth.unit_amount, "PKR")}/mo` : "—"}
                        {pkrMonth ? (
                          <span className="ml-1.5 font-normal text-[var(--muted)]">
                            v{pkrMonth.version}
                          </span>
                        ) : null}
                      </div>
                      <div className="text-[var(--muted)]">
                        {pkrYear ? `${formatCurrencyAmount(pkrYear.unit_amount, "PKR")}/yr` : "—"}
                      </div>
                    </div>
                  </div>

                  <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
                    {KEY_ENTITLEMENT_ORDER.map((key) => {
                      const ent = entMap.get(key);
                      if (!ent) return null;
                      return (
                        <div key={key} className="flex items-center justify-between gap-2 py-0.5">
                          <dt className="truncate text-[var(--muted)]">
                            {ENTITLEMENT_LABELS[key] ?? key}
                          </dt>
                          <dd className="shrink-0 font-medium text-[var(--text)]">
                            {formatEntitlementSummary(ent)}
                          </dd>
                        </div>
                      );
                    })}
                  </dl>
                </div>

                <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--control-border)] pt-4">
                  <div className="flex flex-wrap items-center gap-2">
                    {plan.publication_status !== "published" && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => onChangePublication(plan, "published")}
                        className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                      >
                        Publish
                      </button>
                    )}
                    {plan.publication_status === "published" && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => onChangePublication(plan, "draft")}
                        className="rounded-lg border border-[var(--control-border)] px-3 py-1.5 text-xs font-medium text-[var(--muted)] transition hover:text-[var(--text)] disabled:opacity-50"
                      >
                        Unpublish
                      </button>
                    )}
                    {plan.publication_status !== "archived" && !plan.is_default && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => onChangePublication(plan, "archived")}
                        className="rounded-lg border border-[var(--control-border)] px-3 py-1.5 text-xs font-medium text-[var(--muted)] transition hover:text-[var(--accent-ink)] disabled:opacity-50"
                      >
                        Archive
                      </button>
                    )}
                  </div>

                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => onEditPlan(plan)}
                    className="rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3.5 py-1.5 text-xs font-semibold text-[var(--text)] transition hover:border-[var(--accent)] disabled:opacity-50"
                  >
                    Edit Plan &amp; Perks
                  </button>
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
