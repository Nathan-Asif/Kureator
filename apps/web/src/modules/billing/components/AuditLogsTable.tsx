"use client";

import type { AdminAuditLogItem, PaginationMeta, PlanItem } from "../types";

interface AuditLogsTableProps {
  logs: AdminAuditLogItem[];
  pagination: PaginationMeta;
  plans: PlanItem[];
  userEmailsById: Record<string, string>;
  loading: boolean;
  error: string | null;
  onPageChange: (page: number) => void;
  onRetry: () => void;
}

function summarizeChange(log: AdminAuditLogItem): string {
  const after = log.after_json;
  if (!after) {
    return log.before_json ? `Removed (${Object.keys(log.before_json).join(", ")})` : "—";
  }
  if (log.action === "plan_price.version_created") {
    return `${after.currency} / ${after.billing_interval} v${after.version} (${after.unit_amount} minor)`;
  }
  if (log.action === "plan.publication_changed") {
    const prev = log.before_json?.publication_status ?? "?";
    return `${prev} -> ${after.publication_status}`;
  }
  if (log.action === "plan_entitlement.upserted") {
    return `${after.feature_key} (${after.value_type})`;
  }
  if (log.action === "plan.created" || log.action === "plan.updated") {
    return `${after.name ?? ""} (${after.code ?? ""})`.trim() || "Plan updated";
  }
  return Object.keys(after).slice(0, 3).join(", ") || "—";
}

export function AuditLogsTable({
  logs,
  pagination,
  plans,
  userEmailsById,
  loading,
  error,
  onPageChange,
  onRetry,
}: AuditLogsTableProps) {
  const planNamesById = new Map(plans.map((p) => [p.id, `${p.name} (${p.code})`]));

  if (loading) {
    return (
      <div className="rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-6 text-sm text-[var(--muted)]">
        Loading billing audit logs...
      </div>
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-6 text-sm text-[var(--accent-ink)]"
      >
        <span>{error}</span>
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg border border-[var(--accent-ink)]/40 px-3 py-1.5 text-xs font-medium hover:bg-[var(--accent-ink)]/15"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-[var(--control-border)] bg-[var(--surface)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--control-border)] px-6 py-4">
        <div>
          <h2 className="text-sm font-semibold text-[var(--text)]">
            Billing Administration Audit Logs
          </h2>
          <p className="text-xs text-[var(--muted)]">
            Immutable record of plan, pricing version, publication, and entitlement changes.
          </p>
        </div>
        <span className="text-xs text-[var(--muted)]">
          {pagination.total_items} total events
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[var(--control-border)] bg-[var(--background)]/60 text-xs uppercase tracking-wider text-[var(--muted)]">
            <tr>
              <th className="px-6 py-3">Timestamp</th>
              <th className="px-6 py-3">Action</th>
              <th className="px-6 py-3">Administrator</th>
              <th className="px-6 py-3">Target</th>
              <th className="px-6 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--control-border)]">
            {logs.map((log) => {
              const actorLabel = log.actor_user_id
                ? userEmailsById[log.actor_user_id] ?? `${log.actor_user_id.slice(0, 8)}...`
                : "System";
              const targetPlanId =
                log.target_type === "plan"
                  ? log.target_id
                  : (log.after_json?.plan_id as string | undefined) ??
                    (log.before_json?.plan_id as string | undefined);
              const targetLabel =
                (targetPlanId && planNamesById.get(targetPlanId)) ||
                `${log.target_type}:${log.target_id.slice(0, 8)}`;

              return (
                <tr key={log.id} className="hover:bg-[var(--background)]/40">
                  <td className="whitespace-nowrap px-6 py-3.5 text-xs text-[var(--muted)]">
                    {new Date(log.created_at).toLocaleString()}
                  </td>
                  <td className="px-6 py-3.5">
                    <span className="rounded-md border border-[var(--control-border)] bg-[var(--background)] px-2 py-0.5 font-mono text-xs text-[var(--text)]">
                      {log.action}
                    </span>
                  </td>
                  <td className="px-6 py-3.5 text-xs text-[var(--text)]">{actorLabel}</td>
                  <td className="px-6 py-3.5 text-xs text-[var(--text)]">{targetLabel}</td>
                  <td className="px-6 py-3.5 text-xs text-[var(--muted)]">
                    {summarizeChange(log)}
                  </td>
                </tr>
              );
            })}
            {logs.length === 0 && (
              <tr>
                <td colSpan={5} className="px-6 py-8 text-center text-sm text-[var(--muted)]">
                  No audit log entries recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {pagination.total_pages > 1 && (
        <div className="flex items-center justify-between border-t border-[var(--control-border)] px-6 py-3 text-xs text-[var(--muted)]">
          <span>
            Page {pagination.page} of {pagination.total_pages}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={pagination.page <= 1}
              onClick={() => onPageChange(pagination.page - 1)}
              className="rounded-lg border border-[var(--control-border)] px-3 py-1 font-medium text-[var(--text)] disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={pagination.page >= pagination.total_pages}
              onClick={() => onPageChange(pagination.page + 1)}
              className="rounded-lg border border-[var(--control-border)] px-3 py-1 font-medium text-[var(--text)] disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
