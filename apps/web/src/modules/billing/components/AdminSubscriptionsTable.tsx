"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge, Card, EmptyState, LoadingState } from "@/components/ui";
import { ApiClientError } from "@/lib/api-client";
import { fetchAdminSubscriptions } from "../api";
import { formatCurrencyAmount } from "../format";
import type {
  AdminSubscriptionItem,
  PaginationMeta,
  SubscriptionStatus,
} from "../types";

const STATUS_OPTIONS: Array<{ value: SubscriptionStatus | "all"; label: string }> = [
  { value: "all", label: "All statuses" },
  { value: "active", label: "Active" },
  { value: "trialing", label: "Trialing" },
  { value: "past_due", label: "Past due" },
  { value: "canceled", label: "Canceled" },
  { value: "expired", label: "Expired" },
];

function getStatusBadgeClass(status: SubscriptionStatus): string {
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

export function AdminSubscriptionsTable() {
  const [items, setItems] = useState<AdminSubscriptionItem[]>([]);
  const [pagination, setPagination] = useState<PaginationMeta | null>(null);
  const [statusFilter, setStatusFilter] = useState<SubscriptionStatus | "all">("all");
  const [searchInput, setSearchInput] = useState("");
  const [activeSearch, setActiveSearch] = useState("");
  const [page, setPage] = useState(1);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSubscriptions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchAdminSubscriptions({
        page,
        pageSize: 20,
        status: statusFilter,
        search: activeSearch,
      });
      setItems(res.items);
      setPagination(res.pagination);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to load workspace subscriptions."
      );
    } finally {
      setLoading(false);
    }
  }, [activeSearch, page, statusFilter]);

  useEffect(() => {
    void loadSubscriptions();
  }, [loadSubscriptions]);

  function handleSearchSubmit(event: React.FormEvent) {
    event.preventDefault();
    setPage(1);
    setActiveSearch(searchInput.trim());
  }

  return (
    <Card
      title="Workspace Subscriptions"
      action={
        <Badge>
          {pagination ? `${pagination.total_items} total` : "Loading"}
        </Badge>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Search workspace, plan, or Stripe ID..."
              aria-label="Search subscriptions"
              className="rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--muted)]"
            />
            <button type="submit" className="button button-secondary text-xs">
              Search
            </button>
            {activeSearch && (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setActiveSearch("");
                  setPage(1);
                }}
                className="rounded-lg border border-[var(--control-border)] px-2.5 py-1.5 text-xs text-[var(--muted)] hover:text-[var(--text)]"
              >
                Clear
              </button>
            )}
          </form>

          <div className="flex items-center gap-2">
            <label htmlFor="sub-status-filter" className="text-xs text-[var(--muted)]">
              Status
            </label>
            <select
              id="sub-status-filter"
              value={statusFilter}
              onChange={(event) => {
                setStatusFilter(event.target.value as SubscriptionStatus | "all");
                setPage(1);
              }}
              className="rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-2.5 py-1.5 text-xs text-[var(--text)]"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={loading}
              onClick={() => void loadSubscriptions()}
              className="rounded-lg border border-[var(--control-border)] px-2.5 py-1.5 text-xs text-[var(--muted)] hover:text-[var(--text)] disabled:opacity-50"
            >
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <LoadingState>Loading workspace subscriptions...</LoadingState>
        ) : error ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-4 text-sm text-[var(--accent-ink)]"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={() => void loadSubscriptions()}
              className="rounded-lg border border-[var(--accent-ink)]/40 px-3 py-1.5 text-xs font-medium"
            >
              Retry
            </button>
          </div>
        ) : items.length === 0 ? (
          <EmptyState icon="subscriptions" title="No subscriptions found">
            No workspace subscriptions match the current filters.
          </EmptyState>
        ) : (
          <>
            <div className="overflow-x-auto rounded-xl border border-[var(--control-border)]">
              <table className="w-full min-w-[820px] text-left text-xs">
                <thead className="border-b border-[var(--control-border)] bg-[var(--background)] text-[var(--muted)]">
                  <tr>
                    <th className="px-4 py-3 font-medium">Workspace</th>
                    <th className="px-4 py-3 font-medium">Plan</th>
                    <th className="px-4 py-3 font-medium">Price</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 font-medium">Billing Period</th>
                    <th className="px-4 py-3 font-medium">Stripe IDs</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--control-border)]">
                  {items.map((sub) => (
                    <tr key={sub.id}>
                      <td className="px-4 py-3">
                        <p className="font-medium text-[var(--text)]">{sub.workspace_name}</p>
                        <p className="font-mono text-[11px] text-[var(--muted)]">
                          {sub.workspace_slug}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-medium text-[var(--text)]">{sub.plan_name}</p>
                        <p className="font-mono text-[11px] text-[var(--muted)]">
                          {sub.plan_code}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-[var(--text)]">
                        {sub.unit_amount !== null
                          ? `${formatCurrencyAmount(sub.unit_amount, sub.currency)} / ${sub.billing_interval}`
                          : `${sub.currency} / ${sub.billing_interval}`}
                        {sub.price_version !== null && (
                          <span className="ml-1 text-[11px] text-[var(--muted)]">
                            (v{sub.price_version})
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${getStatusBadgeClass(sub.status)}`}
                        >
                          {sub.status}
                        </span>
                        {sub.cancel_at_period_end && (
                          <p className="mt-1 text-[11px] text-amber-600 dark:text-amber-400">
                            Cancels {new Date(sub.current_period_end).toLocaleDateString()}
                          </p>
                        )}
                        {sub.canceled_at && !sub.cancel_at_period_end && (
                          <p className="mt-1 text-[11px] text-[var(--muted)]">
                            Canceled {new Date(sub.canceled_at).toLocaleDateString()}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-[var(--muted)]">
                        <p>{new Date(sub.current_period_start).toLocaleDateString()}</p>
                        <p>to {new Date(sub.current_period_end).toLocaleDateString()}</p>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-[var(--muted)]">
                        <p>cus: {sub.stripe_customer_id ?? "—"}</p>
                        <p>sub: {sub.stripe_subscription_id ?? "—"}</p>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {pagination && pagination.total_pages > 1 && (
              <div className="flex items-center justify-between pt-2 text-xs text-[var(--muted)]">
                <span>
                  Page {pagination.page} of {pagination.total_pages}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1 || loading}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded-lg border border-[var(--control-border)] px-3 py-1 disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={page >= pagination.total_pages || loading}
                    onClick={() => setPage((p) => p + 1)}
                    className="rounded-lg border border-[var(--control-border)] px-3 py-1 disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
