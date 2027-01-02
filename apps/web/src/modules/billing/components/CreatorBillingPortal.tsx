"use client";

import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";

import { Badge, Card, EmptyState, LoadingState } from "@/components/ui";
import { useToast } from "@/components/toast";
import { ApiClientError } from "@/lib/api-client";
import type { WorkspaceRole } from "@/modules/auth/types";
import {
  createBillingCheckoutSession,
  createBillingPortalSession,
  fetchPublishedBillingPlans,
  fetchWorkspaceBillingSummary,
  fetchWorkspaceUsageSummary,
} from "../api";
import {
  formatBytes,
  formatCurrencyAmount,
  formatEntitlementSummary,
  getCurrentPrice,
} from "../format";
import { getMeterBadgeLabel, getMeterPresentation } from "../usage-presentation";
import type {
  BillingCurrency,
  BillingInterval,
  EntitlementLimitSummary,
  PlanItem,
  SubscriptionStatus,
  UsageMetricSummary,
  WorkspaceBillingSummary,
  WorkspaceUsageSummaryResponse,
} from "../types";

const HIGHLIGHTED_FEATURES: Record<string, string> = {
  processing_minutes_monthly: "Processing minutes / mo",
  storage_bytes: "Cloud storage",
  max_upload_size_bytes: "Max upload size",
  clip_exports_monthly: "Clip exports / mo",
  kuro_credits_monthly: "Kuro AI credits / mo",
  social_accounts: "Social accounts",
  export_resolution: "Export resolution",
  custom_branding_watermark_removal: "Watermark removal",
  priority_processing: "Priority processing",
  team_seats: "Workspace seats",
};

function formatMetricValue(metric: UsageMetricSummary, value: number): string {
  if (metric.unit === "bytes") {
    return formatBytes(value);
  }
  return value.toLocaleString("en-US");
}

function formatLimitItemValue(item: EntitlementLimitSummary): string {
  if (item.value_type === "boolean") {
    return item.bool_value ? "Included" : "Not included";
  }
  if (item.value_type === "limit") {
    if (item.is_unlimited) return "Unlimited";
    if (item.limit_value === null) return "—";
    if (item.unit === "bytes") return formatBytes(item.limit_value);
    return item.limit_value.toLocaleString("en-US");
  }
  if (item.config_json && "value" in item.config_json) {
    return String(item.config_json.value);
  }
  return "—";
}

function formatStatusLabel(status: SubscriptionStatus): string {
  switch (status) {
    case "trialing":
      return "Trialing";
    case "active":
      return "Active";
    case "past_due":
      return "Past due";
    case "canceled":
      return "Canceled";
    case "expired":
      return "Expired";
    default:
      return status;
  }
}

function getStatusClass(status: SubscriptionStatus): string {
  switch (status) {
    case "active":
    case "trialing":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400";
    case "past_due":
      return "border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400";
    case "canceled":
    case "expired":
      return "border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 text-[var(--accent-ink)]";
    default:
      return "border-[var(--control-border)] text-[var(--muted)]";
  }
}

function isFreePlan(plan: PlanItem): boolean {
  if (plan.code === "free") return true;
  const activePrices = plan.prices.filter((p) => p.is_current && p.is_active);
  return activePrices.length > 0 && activePrices.every((p) => p.unit_amount === 0);
}

export function CreatorBillingPortal({
  workspaceName,
  workspaceRole,
}: {
  workspaceName: string;
  workspaceRole: WorkspaceRole;
}) {
  const { notify } = useToast();
  const searchParams = useSearchParams();
  const checkoutParam = searchParams.get("checkout");

  const [subscription, setSubscription] = useState<WorkspaceBillingSummary | null>(null);
  const [usage, setUsage] = useState<WorkspaceUsageSummaryResponse | null>(null);
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [currency, setCurrency] = useState<BillingCurrency>("USD");
  const [interval, setInterval] = useState<BillingInterval>("month");
  const [busyPlanId, setBusyPlanId] = useState<string | null>(null);
  const [openingPortal, setOpeningPortal] = useState(false);

  const isOwner = workspaceRole === "owner";

  const loadBillingData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [subData, usageData, plansData] = await Promise.all([
        fetchWorkspaceBillingSummary(),
        fetchWorkspaceUsageSummary(),
        fetchPublishedBillingPlans(),
      ]);
      setSubscription(subData);
      setUsage(usageData);
      setPlans(plansData);
      setCurrency(subData.currency);
      setInterval(subData.billing_interval);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to load workspace billing information."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBillingData();
  }, [loadBillingData]);

  async function handleCheckout(plan: PlanItem) {
    if (!isOwner) return;
    const price = getCurrentPrice(plan, currency, interval);
    if (!price || !price.stripe_price_id || isFreePlan(plan)) return;

    setBusyPlanId(plan.id);
    try {
      const res = await createBillingCheckoutSession({
        plan_id: plan.id,
        plan_price_id: price.id,
      });
      window.location.assign(res.checkout_url);
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.message
          : "Unable to start Stripe Sandbox checkout session.";
      notify({
        variant: "error",
        title: "Checkout unavailable",
        message,
      });
    } finally {
      setBusyPlanId(null);
    }
  }

  async function handleOpenPortal() {
    if (!isOwner || !subscription?.stripe_customer_id) return;
    setOpeningPortal(true);
    try {
      const res = await createBillingPortalSession();
      window.location.assign(res.portal_url);
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.message
          : "Unable to open Stripe Customer Portal.";
      notify({
        variant: "error",
        title: "Portal unavailable",
        message,
      });
    } finally {
      setOpeningPortal(false);
    }
  }

  const hasActivePaidSub = Boolean(
    subscription?.stripe_subscription_id &&
      (subscription.status === "active" || subscription.status === "trialing")
  );

  return (
    <div className="space-y-6">
      <div className="page-heading">
        <div>
          <h1>Billing &amp; Subscription</h1>
          <p>
            Manage your plan for <strong>{workspaceName}</strong>. Payments are processed
            via Stripe Sandbox — card details are never stored on Kureator.
          </p>
        </div>
        <Badge>Stripe Sandbox</Badge>
      </div>

      {checkoutParam === "success" && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm text-emerald-700 dark:text-emerald-300"
        >
          <span>
            Checkout submitted. Your paid plan activates automatically once Stripe
            delivers a verified webhook confirmation (never solely from this redirect).
          </span>
          <button
            type="button"
            onClick={() => void loadBillingData()}
            className="rounded-lg border border-emerald-500/40 px-3 py-1.5 text-xs font-medium"
          >
            Refresh status
          </button>
        </div>
      )}

      {checkoutParam === "canceled" && (
        <div
          role="status"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-700 dark:text-amber-300"
        >
          Checkout was canceled. No changes were made to your subscription.
        </div>
      )}

      {!isOwner && (
        <div
          role="note"
          className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4 text-sm text-[var(--muted)]"
        >
          Read-only view. Only workspace owners can start checkouts or open the Stripe
          Customer Portal.
        </div>
      )}

      {loading ? (
        <Card title="Current Subscription">
          <LoadingState>Loading billing details...</LoadingState>
        </Card>
      ) : error ? (
        <Card title="Current Subscription">
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-4 text-sm text-[var(--accent-ink)]"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={() => void loadBillingData()}
              className="rounded-lg border border-[var(--accent-ink)]/40 px-3 py-1.5 text-xs font-medium"
            >
              Retry
            </button>
          </div>
        </Card>
      ) : subscription ? (
        <>
          <Card
            title="Current Subscription"
            action={
              <span
                className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-medium ${getStatusClass(subscription.status)}`}
              >
                {formatStatusLabel(subscription.status)}
              </span>
            }
          >
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">Plan</p>
                <p className="mt-1 text-lg font-bold text-[var(--text)]">
                  {subscription.plan_name}
                </p>
                <p className="mt-0.5 font-mono text-xs text-[var(--muted)]">
                  {subscription.plan_code}
                </p>
              </div>

              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">Billing Cycle</p>
                <p className="mt-1 text-sm font-semibold text-[var(--text)]">
                  {subscription.currency} &middot;{" "}
                  {subscription.billing_interval === "year" ? "Yearly" : "Monthly"}
                </p>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  {subscription.stripe_subscription_id
                    ? "Managed by Stripe"
                    : "Free tier (no card required)"}
                </p>
              </div>

              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">
                  {subscription.cancel_at_period_end ? "Cancels On" : "Current Period Ends"}
                </p>
                <p className="mt-1 text-sm font-semibold text-[var(--text)]">
                  {new Date(subscription.current_period_end).toLocaleDateString()}
                </p>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  Started {new Date(subscription.current_period_start).toLocaleDateString()}
                </p>
              </div>

              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">Renewal Status</p>
                <p className="mt-1 text-sm font-semibold text-[var(--text)]">
                  {subscription.cancel_at_period_end
                    ? "Cancellation scheduled"
                    : subscription.status === "past_due"
                      ? "Payment action required"
                      : subscription.stripe_subscription_id
                        ? "Auto-renewing"
                        : "Always free"}
                </p>
                {subscription.canceled_at && (
                  <p className="mt-1 text-xs text-[var(--muted)]">
                    Canceled {new Date(subscription.canceled_at).toLocaleDateString()}
                  </p>
                )}
              </div>
            </div>

            <div className="mt-5 flex flex-wrap items-center gap-3">
              {isOwner && subscription.stripe_customer_id && (
                <button
                  type="button"
                  disabled={openingPortal}
                  onClick={() => void handleOpenPortal()}
                  className="button button-primary disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {openingPortal ? "Opening portal..." : "Manage Billing in Stripe"}
                </button>
              )}
              <button
                type="button"
                onClick={() => void loadBillingData()}
                className="button button-secondary"
              >
                Refresh Status
              </button>
            </div>
          </Card>

          {usage && (
            <Card
              title="Usage & Limits"
              action={
                <span className="text-xs text-[var(--muted)]">
                  Period resets {new Date(usage.reset_at).toLocaleDateString()}
                </span>
              }
            >
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--muted)]">
                  <span>
                    Usage period:{" "}
                    <strong className="text-[var(--text)]">
                      {new Date(usage.period_start).toLocaleDateString()}
                    </strong>{" "}
                    to{" "}
                    <strong className="text-[var(--text)]">
                      {new Date(usage.period_end).toLocaleDateString()}
                    </strong>
                  </span>
                  <span>
                    Active plan:{" "}
                    <strong className="text-[var(--text)]">{usage.plan_name}</strong>
                    {usage.cancel_at_period_end ? " (paid access until period end)" : ""}
                  </span>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  {[
                    usage.storage,
                    usage.processing_minutes,
                    usage.exports,
                    usage.kuro_credits,
                  ].map((metric) => {
                    const barPct = Math.min(100, Math.max(0, metric.percent_used));
                    const isNearLimit = barPct >= 85;
                    const presentation = getMeterPresentation(metric);
                    const limitLabel = metric.is_unlimited
                      ? "Unlimited"
                      : metric.limit_value !== null
                        ? formatMetricValue(metric, metric.limit_value)
                        : "—";

                    return (
                      <div
                        key={metric.feature_key}
                        className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <p className="text-sm font-semibold text-[var(--text)]">
                              {metric.label}
                            </p>
                            <p className="text-[11px] text-[var(--muted)]">
                              {metric.reset_period === "lifetime"
                                ? "Lifetime total (does not reset monthly)"
                                : "Monthly allowance"}
                            </p>
                          </div>
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                              presentation.isOperational
                                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                                : "border-[var(--control-border)] text-[var(--muted)]"
                            }`}
                          >
                            {getMeterBadgeLabel(presentation.isOperational)}
                          </span>
                        </div>

                        <div className="mt-3 flex items-baseline justify-between gap-2 text-xs">
                          <span className="font-semibold text-[var(--text)]">
                            {formatMetricValue(metric, metric.used_value)}
                          </span>
                          <span className="text-[var(--muted)]">of {limitLabel}</span>
                        </div>

                        <div
                          role="progressbar"
                          aria-label={metric.label}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={Math.round(barPct)}
                          className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[var(--control-border)]/40"
                        >
                          <div
                            className={`h-full rounded-full transition-all ${
                              isNearLimit ? "bg-amber-500" : "bg-[var(--accent-ink)]"
                            }`}
                            style={{ width: `${barPct}%` }}
                          />
                        </div>

                        {presentation.description && (
                          <p className="mt-2 text-[11px] text-[var(--muted)]">
                            {presentation.description}
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                  <p className="text-xs font-semibold text-[var(--text)]">
                    Plan Entitlements &amp; Limits
                  </p>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {usage.limits.map((item) => (
                      <div
                        key={item.feature_key}
                        className="flex items-start justify-between gap-2 rounded-lg border border-[var(--control-border)]/60 px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="text-[var(--text)]">{item.label}</p>
                          {!item.is_operational && (
                            <p className="text-[10px] text-[var(--muted)]">
                              {item.status_note ?? "Not yet operational"}
                            </p>
                          )}
                        </div>
                        <span className="shrink-0 font-semibold text-[var(--text)]">
                          {formatLimitItemValue(item)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </Card>
          )}

          <Card
            title="Available Plans"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <div
                  role="group"
                  aria-label="Currency"
                  className="inline-flex rounded-lg border border-[var(--control-border)] p-0.5 text-xs"
                >
                  {(["USD", "PKR"] as const).map((curr) => (
                    <button
                      key={curr}
                      type="button"
                      aria-pressed={currency === curr}
                      onClick={() => setCurrency(curr)}
                      className={`rounded-md px-2.5 py-1 font-medium transition ${
                        currency === curr
                          ? "bg-[var(--accent-ink)] text-white"
                          : "text-[var(--muted)] hover:text-[var(--text)]"
                      }`}
                    >
                      {curr}
                    </button>
                  ))}
                </div>
                <div
                  role="group"
                  aria-label="Billing interval"
                  className="inline-flex rounded-lg border border-[var(--control-border)] p-0.5 text-xs"
                >
                  {(["month", "year"] as const).map((iv) => (
                    <button
                      key={iv}
                      type="button"
                      aria-pressed={interval === iv}
                      onClick={() => setInterval(iv)}
                      className={`rounded-md px-2.5 py-1 font-medium transition ${
                        interval === iv
                          ? "bg-[var(--accent-ink)] text-white"
                          : "text-[var(--muted)] hover:text-[var(--text)]"
                      }`}
                    >
                      {iv === "month" ? "Monthly" : "Yearly"}
                    </button>
                  ))}
                </div>
              </div>
            }
          >
            {plans.length === 0 ? (
              <EmptyState icon="packages" title="No published plans available">
                Published plans configured by platform administrators will appear here.
              </EmptyState>
            ) : (
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
                {plans.map((plan) => {
                  const free = isFreePlan(plan);
                  const price = getCurrentPrice(plan, currency, interval);
                  const isCurrentPlan = subscription.plan_id === plan.id;
                  const canCheckout =
                    isOwner &&
                    !free &&
                    !hasActivePaidSub &&
                    Boolean(price?.stripe_price_id) &&
                    busyPlanId === null;

                  const keyEntitlements = plan.entitlements.filter(
                    (ent) => ent.feature_key in HIGHLIGHTED_FEATURES
                  );

                  return (
                    <div
                      key={plan.id}
                      className={`flex flex-col justify-between rounded-xl border p-4 ${
                        isCurrentPlan
                          ? "border-[var(--accent-ink)] bg-[var(--accent-ink)]/5"
                          : "border-[var(--control-border)] bg-[var(--background)]"
                      }`}
                    >
                      <div className="space-y-3">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <h3 className="text-base font-bold text-[var(--text)]">
                              {plan.name}
                            </h3>
                            <p className="mt-0.5 text-xs text-[var(--muted)]">
                              {plan.description ?? "Kureator subscription tier."}
                            </p>
                          </div>
                          {isCurrentPlan && <Badge>Current</Badge>}
                        </div>

                        <div>
                          {price ? (
                            <p className="text-2xl font-bold text-[var(--text)]">
                              {formatCurrencyAmount(price.unit_amount, price.currency)}
                              <span className="text-xs font-normal text-[var(--muted)]">
                                {" "}
                                / {interval === "year" ? "year" : "month"}
                              </span>
                            </p>
                          ) : (
                            <p className="text-sm text-[var(--muted)]">
                              Not configured for {currency} / {interval}
                            </p>
                          )}
                        </div>

                        <ul className="space-y-1.5 border-t border-[var(--control-border)] pt-3 text-xs">
                          {keyEntitlements.map((ent) => (
                            <li
                              key={ent.feature_key}
                              className="flex items-center justify-between gap-2"
                            >
                              <span className="text-[var(--muted)]">
                                {HIGHLIGHTED_FEATURES[ent.feature_key]}
                              </span>
                              <span className="font-medium text-[var(--text)]">
                                {formatEntitlementSummary(ent)}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>

                      <div className="mt-4 pt-2">
                        {free ? (
                          <button
                            type="button"
                            disabled
                            className="button button-secondary w-full cursor-not-allowed opacity-60"
                          >
                            {isCurrentPlan ? "Current Plan" : "Default Free Plan"}
                          </button>
                        ) : hasActivePaidSub ? (
                          <button
                            type="button"
                            disabled={!isOwner || !subscription.stripe_customer_id || openingPortal}
                            onClick={() => void handleOpenPortal()}
                            className="button button-secondary w-full disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {isCurrentPlan ? "Manage in Portal" : "Switch in Portal"}
                          </button>
                        ) : !price?.stripe_price_id ? (
                          <button
                            type="button"
                            disabled
                            className="button button-secondary w-full cursor-not-allowed opacity-60"
                          >
                            {price ? "Not synced to Stripe" : "Price unavailable"}
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={!canCheckout}
                            onClick={() => void handleCheckout(plan)}
                            className="button button-primary w-full disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {busyPlanId === plan.id
                              ? "Redirecting..."
                              : isOwner
                                ? `Choose ${plan.name}`
                                : "Owner required"}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
}
