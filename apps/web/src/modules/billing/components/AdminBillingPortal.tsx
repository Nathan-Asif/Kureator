"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { useToast } from "@/components/toast";
import { fetchAdminUsers } from "@/modules/users/api";
import {
  createAdminBillingPlan,
  fetchAdminBillingAuditLogs,
  fetchAdminBillingFeatures,
  fetchAdminBillingPlan,
  fetchAdminBillingPlans,
  updateAdminPlanPublication,
} from "../api";
import type {
  AdminAuditLogItem,
  FeatureDefinitionItem,
  PaginationMeta,
  PlanItem,
  PlanPublicationStatus,
} from "../types";
import { AuditLogsTable } from "./AuditLogsTable";
import { PlanEditor } from "./PlanEditor";
import { PlansDashboard } from "./PlansDashboard";

type PortalTab = "plans" | "audit";

export function AdminBillingPortal() {
  const { notify } = useToast();
  const [activeTab, setActiveTab] = useState<PortalTab>("plans");

  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [features, setFeatures] = useState<FeatureDefinitionItem[]>([]);
  const [loadingPlans, setLoadingPlans] = useState(true);
  const [plansError, setPlansError] = useState<string | null>(null);

  const [editingPlan, setEditingPlan] = useState<PlanItem | null>(null);
  const [busyPlanId, setBusyPlanId] = useState<string | null>(null);

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [creatingPlan, setCreatingPlan] = useState(false);

  const [auditLogs, setAuditLogs] = useState<AdminAuditLogItem[]>([]);
  const [auditPagination, setAuditPagination] = useState<PaginationMeta>({
    page: 1,
    page_size: 20,
    total_items: 0,
    total_pages: 1,
  });
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [userEmailsById, setUserEmailsById] = useState<Record<string, string>>({});

  const loadPlansAndFeatures = useCallback(async () => {
    setLoadingPlans(true);
    setPlansError(null);
    try {
      const [plansRes, featuresRes] = await Promise.all([
        fetchAdminBillingPlans(),
        fetchAdminBillingFeatures(true),
      ]);
      setPlans(plansRes);
      setFeatures(featuresRes);
    } catch (err) {
      setPlansError(
        err instanceof ApiClientError ? err.message : "Unable to load billing catalog."
      );
    } finally {
      setLoadingPlans(false);
    }
  }, []);

  const loadAuditLogs = useCallback(async (page = 1) => {
    setLoadingAudit(true);
    setAuditError(null);
    try {
      const [logsRes, usersRes] = await Promise.all([
        fetchAdminBillingAuditLogs(page, 20),
        fetchAdminUsers(1, 100).catch(() => null),
      ]);
      setAuditLogs(logsRes.items);
      setAuditPagination(logsRes.pagination);
      if (usersRes) {
        const map: Record<string, string> = {};
        for (const u of usersRes.items) {
          map[u.id] = u.email;
        }
        setUserEmailsById(map);
      }
    } catch (err) {
      setAuditError(
        err instanceof ApiClientError ? err.message : "Unable to load audit logs."
      );
    } finally {
      setLoadingAudit(false);
    }
  }, []);

  useEffect(() => {
    void loadPlansAndFeatures();
  }, [loadPlansAndFeatures]);

  useEffect(() => {
    if (activeTab === "audit") {
      void loadAuditLogs(auditPagination.page);
    }
  }, [activeTab, auditPagination.page, loadAuditLogs]);

  async function handleRefreshPlan(planId: string) {
    const fresh = await fetchAdminBillingPlan(planId);
    setPlans((prev) => prev.map((p) => (p.id === planId ? fresh : p)));
    setEditingPlan((prev) => (prev?.id === planId ? fresh : prev));
  }

  async function handleChangePublication(plan: PlanItem, status: PlanPublicationStatus) {
    setBusyPlanId(plan.id);
    try {
      const updated = await updateAdminPlanPublication(plan.id, status);
      setPlans((prev) => prev.map((p) => (p.id === plan.id ? updated : p)));
      notify({
        variant: "success",
        title: "Publication updated",
        message: `${updated.name} is now ${updated.publication_status}.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Publication change failed",
        message: err instanceof ApiClientError ? err.message : "Unable to update status.",
      });
    } finally {
      setBusyPlanId(null);
    }
  }

  async function handleCreatePlan(e: React.FormEvent) {
    e.preventDefault();
    setCreatingPlan(true);
    try {
      const created = await createAdminBillingPlan({
        code: newCode.trim().toLowerCase(),
        name: newName.trim(),
        description: newDescription.trim() || null,
        sort_order: plans.length,
        publication_status: "draft",
      });
      setPlans((prev) => [...prev, created]);
      setShowCreateForm(false);
      setNewCode("");
      setNewName("");
      setNewDescription("");
      setEditingPlan(created);
      notify({
        variant: "success",
        title: "Draft plan created",
        message: `${created.name} created. Configure prices and perks before publishing.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Creation failed",
        message: err instanceof ApiClientError ? err.message : "Unable to create plan.",
      });
    } finally {
      setCreatingPlan(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2 border-b border-[var(--control-border)] pb-3">
        <button
          type="button"
          onClick={() => {
            setActiveTab("plans");
          }}
          className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
            activeTab === "plans"
              ? "bg-[var(--accent)] text-white"
              : "border border-[var(--control-border)] text-[var(--muted)] hover:text-[var(--text)]"
          }`}
        >
          Plans &amp; Pricing
        </button>
        <button
          type="button"
          onClick={() => {
            setActiveTab("audit");
            setEditingPlan(null);
            setShowCreateForm(false);
          }}
          className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
            activeTab === "audit"
              ? "bg-[var(--accent)] text-white"
              : "border border-[var(--control-border)] text-[var(--muted)] hover:text-[var(--text)]"
          }`}
        >
          Audit Logs
        </button>
      </div>

      {activeTab === "plans" && (
        <>
          {loadingPlans ? (
            <div className="rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-6 text-sm text-[var(--muted)]">
              Loading billing plans and feature registry...
            </div>
          ) : plansError ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--accent-ink)]/40 bg-[var(--accent-ink)]/10 p-6 text-sm text-[var(--accent-ink)]"
            >
              <span>{plansError}</span>
              <button
                type="button"
                onClick={loadPlansAndFeatures}
                className="rounded-lg border border-[var(--accent-ink)]/40 px-3 py-1.5 text-xs font-medium"
              >
                Retry
              </button>
            </div>
          ) : showCreateForm ? (
            <form
              onSubmit={handleCreatePlan}
              className="max-w-xl space-y-4 rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-6"
            >
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-[var(--text)]">Create Draft Plan</h2>
                <button
                  type="button"
                  onClick={() => setShowCreateForm(false)}
                  className="text-xs text-[var(--muted)] hover:text-[var(--text)]"
                >
                  Cancel
                </button>
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--muted)]">
                  Plan Code (lowercase slug)
                </label>
                <input
                  type="text"
                  required
                  pattern="^[a-z0-9][a-z0-9_-]*$"
                  placeholder="e.g. agency"
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-2 text-sm text-[var(--text)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--muted)]">Plan Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Agency"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-2 text-sm text-[var(--text)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--muted)]">Description</label>
                <textarea
                  rows={2}
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-2 text-sm text-[var(--text)]"
                />
              </div>
              <button
                type="submit"
                disabled={creatingPlan}
                className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {creatingPlan ? "Creating..." : "Create Draft Plan"}
              </button>
            </form>
          ) : editingPlan ? (
            <PlanEditor
              key={editingPlan.id}
              plan={editingPlan}
              features={features}
              onClose={() => setEditingPlan(null)}
              onPlanUpdated={(updated) => {
                setPlans((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
                setEditingPlan(updated);
              }}
              onRefreshPlan={handleRefreshPlan}
            />
          ) : (
            <PlansDashboard
              plans={plans}
              busyPlanId={busyPlanId}
              onEditPlan={(plan) => setEditingPlan(plan)}
              onCreatePlan={() => setShowCreateForm(true)}
              onChangePublication={handleChangePublication}
            />
          )}
        </>
      )}

      {activeTab === "audit" && (
        <AuditLogsTable
          logs={auditLogs}
          pagination={auditPagination}
          plans={plans}
          userEmailsById={userEmailsById}
          loading={loadingAudit}
          error={auditError}
          onPageChange={(page) => void loadAuditLogs(page)}
          onRetry={() => void loadAuditLogs(auditPagination.page)}
        />
      )}
    </div>
  );
}
