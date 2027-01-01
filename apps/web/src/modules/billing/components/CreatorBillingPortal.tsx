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
} from "../api";
import {
  formatCurrencyAmount,
  formatEntitlementSummary,
  getCurrentPrice,
} from "../format";
import type {
  BillingCurrency,
  BillingInterval,
  PlanItem,
  SubscriptionStatus,
  WorkspaceBillingSummary,
} from "../types";

const HIGHLIGHTED_FEATURES: Record<string, string> = {
  processing_minutes_per_month: "Processing minutes / mo",
  storage_bytes: "Cloud storage",
  max_upload_size_bytes: "Max upload size",
  clip_exports_per_month: "Clip exports / mo",
  kuro_credits_per_month: "Kuro AI credits / mo",
  export_resolution: "Export resolution",
  remove_watermark: "Watermark removal",
  priority_processing: "Priority processing",
  team_seats: "Workspace seats",
};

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
      const [subData, plansData] = await Promise.all([
        fetchWorkspaceBillingSummary(),
        fetchPublishedBillingPlans(),
      ]);
      setSubscription(subData);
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
