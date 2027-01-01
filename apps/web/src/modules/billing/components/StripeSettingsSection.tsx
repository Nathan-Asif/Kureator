"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge, Card, LoadingState } from "@/components/ui";
import { useToast } from "@/components/toast";
import { ApiClientError } from "@/lib/api-client";
import {
  fetchAdminStripeStatus,
  syncAdminStripeCatalog,
  verifyAdminStripeConnection,
} from "../api";
import { formatCurrencyAmount } from "../format";
import type {
  StripeConnectionVerifyResponse,
  StripeObjectSyncStatus,
  StripeStatusResponse,
  StripeSyncResponse,
} from "../types";

function getStatusBadgeLabel(
  status: StripeStatusResponse | null,
  verification: StripeConnectionVerifyResponse | null
): string {
  if (verification?.connected) return "Connected (Sandbox)";
  if (!status) return "Unknown";
  if (status.api_key_status === "live_key_rejected") return "Live Key Rejected";
  if (status.api_key_status === "invalid_format") return "Invalid Key";
  if (!status.configured) return "Not Configured";
  if (!status.sdk_installed) return "SDK Missing";
  return "Sandbox Ready";
}

function getSyncBadgeClass(status: StripeObjectSyncStatus): string {
  switch (status) {
    case "created":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400";
    case "already_synced":
      return "border-sky-500/40 bg-sky-500/10 text-sky-600 dark:text-sky-400";
    case "failed":
      return "border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 text-[var(--accent-ink)]";
    default:
      return "border-[var(--control-border)] text-[var(--muted)]";
  }
}

function formatSyncStatus(status: StripeObjectSyncStatus): string {
  switch (status) {
    case "created":
      return "Created";
    case "already_synced":
      return "Already synced";
    case "failed":
      return "Failed";
    default:
      return "Skipped";
  }
}

export function StripeSettingsSection() {
  const { notify } = useToast();
  const [status, setStatus] = useState<StripeStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [verifying, setVerifying] = useState(false);
  const [verification, setVerification] =
    useState<StripeConnectionVerifyResponse | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [syncing, setSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<StripeSyncResponse | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await fetchAdminStripeStatus();
      setStatus(data);
    } catch (err) {
      setLoadError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to load Stripe Sandbox configuration status."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  async function handleVerifyConnection() {
    setVerifying(true);
    setActionError(null);
    try {
      const res = await verifyAdminStripeConnection();
      setVerification(res);
      notify({
        variant: "success",
        title: "Stripe Sandbox connected",
        message: res.account_id
          ? `Verified test-mode account ${res.account_id}.`
          : "Verified Stripe Sandbox API connectivity.",
      });
    } catch (err) {
      setVerification(null);
      const message =
        err instanceof ApiClientError
          ? err.message
          : "Stripe Sandbox connection verification failed.";
      setActionError(message);
      notify({
        variant: "error",
        title: "Connection failed",
        message,
      });
    } finally {
      setVerifying(false);
    }
  }

  async function handleSyncCatalog() {
    setSyncing(true);
    setActionError(null);
    try {
      const res = await syncAdminStripeCatalog();
      setSyncResult(res);
      const { summary } = res;
      if (res.status === "synced") {
        notify({
          variant: "success",
          title: "Catalog synced to Stripe Sandbox",
          message: `${summary.products_created} products created, ${summary.prices_created} prices created, ${summary.skipped} skipped.`,
        });
      } else {
        notify({
          variant: "warning",
          title:
            res.status === "partial_failure"
              ? "Sync completed with partial failures"
              : "Sync failed",
          message: `${summary.failed} item(s) failed. Review the results below and retry.`,
        });
      }
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.message
          : "Unable to synchronize products and prices with Stripe Sandbox.";
      setActionError(message);
      notify({
        variant: "error",
        title: "Sync failed",
        message,
      });
    } finally {
      setSyncing(false);
    }
  }

  const canInvokeStripe = Boolean(status?.configured && status?.sdk_installed);

  return (
    <div className="space-y-6">
      <Card
        title="Stripe Sandbox Integration"
        action={<Badge>{getStatusBadgeLabel(status, verification)}</Badge>}
      >
        {loading ? (
          <LoadingState>Loading Stripe Sandbox status...</LoadingState>
        ) : loadError ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-4 text-sm text-[var(--accent-ink)]"
          >
            <span>{loadError}</span>
            <button
              type="button"
              onClick={() => void loadStatus()}
              className="rounded-lg border border-[var(--accent-ink)]/40 px-3 py-1.5 text-xs font-medium"
            >
              Retry
            </button>
          </div>
        ) : status ? (
          <div className="space-y-5">
            <p className="text-sm text-[var(--muted)]">
              Sandbox/test-mode only. Live Stripe keys are rejected and secret values are
              configured exclusively through backend environment variables. Only published
              paid plans (Creator, Pro, Studio) sync to Stripe; Free is excluded.
            </p>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">
                  API Key (STRIPE_SECRET_KEY)
                </p>
                <p className="mt-1 font-mono text-sm font-semibold text-[var(--text)]">
                  {status.api_key_masked ?? "Not configured"}
                </p>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  {status.api_key_status === "valid_sandbox"
                    ? "Valid Sandbox test key"
                    : status.api_key_status === "live_key_rejected"
                      ? "Live key rejected"
                      : status.api_key_status === "invalid_format"
                        ? "Expected sk_test_... prefix"
                        : "Missing in backend environment"}
                </p>
              </div>

              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">
                  Webhook Secret (STRIPE_WEBHOOK_SECRET)
                </p>
                <p className="mt-1 text-sm font-semibold text-[var(--text)]">
                  {status.webhook_secret_configured ? "Configured" : "Not configured"}
                </p>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  {status.webhook_secret_configured
                    ? status.webhook_secret_valid_prefix
                      ? "Valid whsec_ prefix (webhook processing deferred)"
                      : "Set (expected whsec_ prefix for webhooks)"
                    : "Optional for M3-03A; required before webhook processing"}
                </p>
              </div>

              <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] p-4">
                <p className="text-xs font-medium text-[var(--muted)]">
                  Connection &amp; SDK
                </p>
                <p className="mt-1 text-sm font-semibold text-[var(--text)]">
                  {verification?.connected
                    ? `Connected (${verification.account_id ?? "test"})`
                    : status.sdk_installed
                      ? "SDK Installed"
                      : "SDK Not Installed"}
                </p>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  {verification?.connected
                    ? `Checked ${new Date(verification.checked_at).toLocaleString()}`
                    : status.sdk_installed
                      ? "Use Verify Connection to test API access"
                      : "Run pip install -r services/api/requirements.txt"}
                </p>
              </div>
            </div>

            {status.error_message && (
              <div
                role="alert"
                className="rounded-xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-4 text-sm text-[var(--accent-ink)]"
              >
                <strong className="font-semibold">Configuration issue:</strong>{" "}
                {status.error_message}
              </div>
            )}

            {actionError && (
              <div
                role="alert"
                className="rounded-xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-4 text-sm text-[var(--accent-ink)]"
              >
                {actionError}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={!canInvokeStripe || verifying || syncing}
                onClick={() => void handleVerifyConnection()}
                className="button button-secondary disabled:cursor-not-allowed disabled:opacity-50"
              >
                {verifying ? "Verifying..." : "Verify Connection"}
              </button>
              <button
                type="button"
                disabled={!canInvokeStripe || syncing || verifying}
                onClick={() => void handleSyncCatalog()}
                className="button button-primary disabled:cursor-not-allowed disabled:opacity-50"
              >
                {syncing ? "Syncing..." : "Sync Products & Prices"}
              </button>
              <button
                type="button"
                disabled={loading || verifying || syncing}
                onClick={() => void loadStatus()}
                className="rounded-lg border border-[var(--control-border)] px-3 py-2 text-xs font-medium text-[var(--muted)] hover:text-[var(--text)]"
              >
                Refresh Status
              </button>
            </div>
          </div>
        ) : null}
      </Card>

      {syncResult && (
        <Card
          title="Synchronization Results"
          action={
            <Badge>
              {syncResult.status === "synced"
                ? "Synced"
                : syncResult.status === "partial_failure"
                  ? "Partial Failure"
                  : "Failed"}
            </Badge>
          }
        >
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <SummaryStat label="Products Created" value={syncResult.summary.products_created} />
              <SummaryStat label="Products Existing" value={syncResult.summary.products_existing} />
              <SummaryStat label="Prices Created" value={syncResult.summary.prices_created} />
              <SummaryStat label="Prices Existing" value={syncResult.summary.prices_existing} />
              <SummaryStat label="Skipped" value={syncResult.summary.skipped} />
              <SummaryStat label="Failed" value={syncResult.summary.failed} />
            </div>

            <div className="overflow-x-auto rounded-xl border border-[var(--control-border)]">
              <table className="w-full min-w-[680px] text-left text-xs">
                <thead className="border-b border-[var(--control-border)] bg-[var(--background)] text-[var(--muted)]">
                  <tr>
                    <th className="px-4 py-3 font-medium">Plan</th>
                    <th className="px-4 py-3 font-medium">Product ID</th>
                    <th className="px-4 py-3 font-medium">Price</th>
                    <th className="px-4 py-3 font-medium">Stripe Price ID</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 font-medium">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--control-border)]">
                  {syncResult.plans.flatMap((plan) => {
                    if (plan.prices.length === 0) {
                      return [
                        <tr key={`plan-${plan.plan_id}`}>
                          <td className="px-4 py-3 font-medium text-[var(--text)]">
                            {plan.plan_name}{" "}
                            <span className="text-[var(--muted)]">({plan.plan_code})</span>
                          </td>
                          <td className="px-4 py-3 font-mono text-[var(--muted)]">
                            {plan.stripe_product_id ?? "—"}
                          </td>
                          <td className="px-4 py-3 text-[var(--muted)]">—</td>
                          <td className="px-4 py-3 font-mono text-[var(--muted)]">—</td>
                          <td className="px-4 py-3">
                            <span
                              className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${getSyncBadgeClass(plan.product_status)}`}
                            >
                              {formatSyncStatus(plan.product_status)}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-[var(--muted)]">
                            {plan.error ?? plan.reason ?? "—"}
                          </td>
                        </tr>,
                      ];
                    }

                    return plan.prices.map((price) => (
                      <tr key={`price-${price.price_id}`}>
                        <td className="px-4 py-3 font-medium text-[var(--text)]">
                          {plan.plan_name}{" "}
                          <span className="text-[var(--muted)]">({plan.plan_code})</span>
                        </td>
                        <td className="px-4 py-3 font-mono text-[var(--muted)]">
                          {plan.stripe_product_id ?? "—"}
                        </td>
                        <td className="px-4 py-3 text-[var(--text)]">
                          {formatCurrencyAmount(price.unit_amount, price.currency)} /{" "}
                          {price.billing_interval} (v{price.version})
                        </td>
                        <td className="px-4 py-3 font-mono text-[var(--muted)]">
                          {price.stripe_price_id ?? "—"}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${getSyncBadgeClass(price.status)}`}
                          >
                            {formatSyncStatus(price.status)}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-[var(--muted)]">
                          {price.error ?? price.reason ?? "—"}
                        </td>
                      </tr>
                    ));
                  })}
                </tbody>
              </table>
            </div>

            <p className="text-xs text-[var(--muted)]">
              Last sync run: {new Date(syncResult.synced_at).toLocaleString()}. Repeated
              syncs are idempotent and preserve existing Stripe Price IDs.
            </p>
          </div>
        </Card>
      )}
    </div>
  );
}

function SummaryStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)] px-3 py-2.5">
      <p className="text-[11px] text-[var(--muted)]">{label}</p>
      <p className="mt-0.5 text-lg font-bold text-[var(--text)]">{value}</p>
    </div>
  );
}
