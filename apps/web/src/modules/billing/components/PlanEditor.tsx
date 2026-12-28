"use client";

import { useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { useToast } from "@/components/toast";
import {
  createAdminPlanPriceVersion,
  deleteAdminPlanEntitlement,
  updateAdminBillingPlan,
  upsertAdminPlanEntitlement,
} from "../api";
import {
  formatCurrencyAmount,
  getCurrentPrice,
  parseMajorToMinorUnits,
} from "../format";
import type {
  BillingCurrency,
  BillingInterval,
  FeatureDefinitionItem,
  PlanEntitlementItem,
  PlanItem,
} from "../types";

interface PlanEditorProps {
  plan: PlanItem;
  features: FeatureDefinitionItem[];
  onClose: () => void;
  onPlanUpdated: (updated: PlanItem) => void;
  onRefreshPlan: (planId: string) => Promise<void>;
}

type EditorTab = "metadata" | "pricing" | "entitlements";

export function PlanEditor({
  plan,
  features,
  onClose,
  onPlanUpdated,
  onRefreshPlan,
}: PlanEditorProps) {
  const { notify } = useToast();
  const [tab, setTab] = useState<EditorTab>("metadata");

  // Metadata state
  const [name, setName] = useState(plan.name);
  const [description, setDescription] = useState(plan.description ?? "");
  const [sortOrder, setSortOrder] = useState(String(plan.sort_order));
  const [isActive, setIsActive] = useState(plan.is_active);
  const [savingMeta, setSavingMeta] = useState(false);

  // Price versioning state
  const [priceCurrency, setPriceCurrency] = useState<BillingCurrency>("USD");
  const [priceInterval, setPriceInterval] = useState<BillingInterval>("month");
  const [majorAmountInput, setMajorAmountInput] = useState("");
  const [confirmingPrice, setConfirmingPrice] = useState(false);
  const [savingPrice, setSavingPrice] = useState(false);

  // Entitlements state
  const [busyFeatureKey, setBusyFeatureKey] = useState<string | null>(null);
  const [draftLimits, setDraftLimits] = useState<Record<string, { value: string; unlimited: boolean }>>({});
  const [draftConfigs, setDraftConfigs] = useState<Record<string, string>>({});

  const currentPriceForSelection = getCurrentPrice(plan, priceCurrency, priceInterval);
  const parsedMinorUnits = parseMajorToMinorUnits(majorAmountInput);

  async function handleSaveMetadata(e: React.FormEvent) {
    e.preventDefault();
    const parsedOrder = Number(sortOrder);
    if (!name.trim() || !Number.isInteger(parsedOrder) || parsedOrder < 0) {
      notify({
        variant: "error",
        title: "Invalid plan details",
        message: "Provide a valid plan name and non-negative sort order.",
      });
      return;
    }

    setSavingMeta(true);
    try {
      const updated = await updateAdminBillingPlan(plan.id, {
        name: name.trim(),
        description: description.trim() || null,
        sort_order: parsedOrder,
        is_active: isActive,
      });
      onPlanUpdated(updated);
      notify({
        variant: "success",
        title: "Plan updated",
        message: `Saved metadata for ${updated.name}.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Update failed",
        message: err instanceof ApiClientError ? err.message : "Could not update plan.",
      });
    } finally {
      setSavingMeta(false);
    }
  }

  async function handleCreatePriceVersion() {
    if (parsedMinorUnits === null) {
      notify({
        variant: "error",
        title: "Invalid price",
        message: "Enter a non-negative numeric amount.",
      });
      return;
    }

    setSavingPrice(true);
    try {
      const created = await createAdminPlanPriceVersion(plan.id, {
        currency: priceCurrency,
        billing_interval: priceInterval,
        unit_amount: parsedMinorUnits,
        is_active: true,
      });
      await onRefreshPlan(plan.id);
      setMajorAmountInput("");
      setConfirmingPrice(false);
      notify({
        variant: "success",
        title: "New price version created",
        message: `${created.currency}/${created.billing_interval} v${created.version} is now active; previous version preserved.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Price update failed",
        message: err instanceof ApiClientError ? err.message : "Could not create price version.",
      });
    } finally {
      setSavingPrice(false);
    }
  }

  const entByKey = new Map<string, PlanEntitlementItem>(
    plan.entitlements.map((e) => [e.feature_key, e])
  );

  async function handleToggleBoolean(feature: FeatureDefinitionItem, nextValue: boolean) {
    if (feature.is_future_capability && nextValue) {
      notify({
        variant: "warning",
        title: "Unsupported capability",
        message: `${feature.name} is a reserved future capability and cannot be enabled yet.`,
      });
      return;
    }

    setBusyFeatureKey(feature.key);
    try {
      await upsertAdminPlanEntitlement(plan.id, feature.key, {
        value_type: "boolean",
        bool_value: nextValue,
        description: feature.name,
      });
      await onRefreshPlan(plan.id);
      notify({
        variant: "success",
        title: "Entitlement saved",
        message: `${feature.name} set to ${nextValue ? "Enabled" : "Disabled"}.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Save failed",
        message: err instanceof ApiClientError ? err.message : "Failed to save entitlement.",
      });
    } finally {
      setBusyFeatureKey(null);
    }
  }

  async function handleSaveLimit(feature: FeatureDefinitionItem) {
    const existing = entByKey.get(feature.key);
    const draft = draftLimits[feature.key] ?? {
      value: existing?.limit_value !== null && existing?.limit_value !== undefined ? String(existing.limit_value) : String(feature.default_limit ?? 0),
      unlimited: existing?.is_unlimited ?? feature.default_is_unlimited,
    };

    const numericLimit = draft.unlimited ? null : Number(draft.value);
    if (!draft.unlimited && (numericLimit === null || !Number.isInteger(numericLimit) || numericLimit < 0)) {
      notify({
        variant: "error",
        title: "Invalid quota",
        message: "Limit must be a non-negative integer.",
      });
      return;
    }

    setBusyFeatureKey(feature.key);
    try {
      await upsertAdminPlanEntitlement(plan.id, feature.key, {
        value_type: "limit",
        limit_value: numericLimit,
        is_unlimited: draft.unlimited,
        description: feature.name,
      });
      await onRefreshPlan(plan.id);
      notify({
        variant: "success",
        title: "Quota updated",
        message: `Updated ${feature.name} for ${plan.name}.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Save failed",
        message: err instanceof ApiClientError ? err.message : "Failed to save quota.",
      });
    } finally {
      setBusyFeatureKey(null);
    }
  }

  async function handleSaveConfig(feature: FeatureDefinitionItem) {
    if (feature.is_future_capability) {
      notify({
        variant: "warning",
        title: "Future capability",
        message: `${feature.name} is reserved for an upcoming release.`,
      });
      return;
    }

    const existing = entByKey.get(feature.key);
    const raw =
      draftConfigs[feature.key] ??
      (feature.value_type === "string"
        ? String((existing?.config_json?.value ?? feature.default_config?.value ?? ""))
        : JSON.stringify(existing?.config_json ?? feature.default_config ?? {}));

    let configJson: Record<string, unknown>;
    if (feature.value_type === "string") {
      if (!raw.trim()) {
        notify({ variant: "error", title: "Invalid value", message: "Value cannot be empty." });
        return;
      }
      configJson = { value: raw.trim() };
    } else {
      try {
        configJson = JSON.parse(raw) as Record<string, unknown>;
      } catch {
        notify({ variant: "error", title: "Invalid JSON", message: "Provide valid JSON object." });
        return;
      }
    }

    setBusyFeatureKey(feature.key);
    try {
      await upsertAdminPlanEntitlement(plan.id, feature.key, {
        value_type: feature.value_type,
        config_json: configJson,
        description: feature.name,
      });
      await onRefreshPlan(plan.id);
      notify({
        variant: "success",
        title: "Configuration saved",
        message: `Updated ${feature.name} for ${plan.name}.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Save failed",
        message: err instanceof ApiClientError ? err.message : "Failed to save configuration.",
      });
    } finally {
      setBusyFeatureKey(null);
    }
  }

  async function handleResetOverride(feature: FeatureDefinitionItem) {
    setBusyFeatureKey(feature.key);
    try {
      await deleteAdminPlanEntitlement(plan.id, feature.key);
      await onRefreshPlan(plan.id);
      notify({
        variant: "info",
        title: "Override removed",
        message: `${feature.name} now falls back to registry default.`,
      });
    } catch (err) {
      notify({
        variant: "error",
        title: "Reset failed",
        message: err instanceof ApiClientError ? err.message : "Could not remove override.",
      });
    } finally {
      setBusyFeatureKey(null);
    }
  }

  const coreFeatures = features.filter((f) => !f.is_future_capability);
  const futureFeatures = features.filter((f) => f.is_future_capability);

  return (
    <div className="rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--control-border)] pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-ink)]">
            Editing Plan ({plan.code})
          </p>
          <h2 className="text-xl font-bold text-[var(--text)]">{plan.name}</h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg border border-[var(--control-border)] px-3 py-1.5 text-xs font-medium text-[var(--muted)] hover:text-[var(--text)]"
        >
          Back to Plans
        </button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2 border-b border-[var(--control-border)] pb-3">
        {(
          [
            ["metadata", "Plan Details"],
            ["pricing", `Pricing & History (${plan.prices.length})`],
            ["entitlements", `Features & Perks (${features.length})`],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              tab === key
                ? "bg-[var(--accent)] text-white"
                : "border border-[var(--control-border)] text-[var(--muted)] hover:text-[var(--text)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "metadata" && (
        <form onSubmit={handleSaveMetadata} className="mt-6 max-w-xl space-y-4">
          <div>
            <label className="block text-xs font-medium text-[var(--muted)]">Plan Name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
              required
              className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-2 text-sm text-[var(--text)]"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[var(--muted)]">Description</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              maxLength={1000}
              className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-2 text-sm text-[var(--text)]"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-[var(--muted)]">Sort Order</label>
              <input
                type="number"
                min={0}
                value={sortOrder}
                onChange={(e) => setSortOrder(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--background)] px-3 py-2 text-sm text-[var(--text)]"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-sm text-[var(--text)]">
                <input
                  type="checkbox"
                  checked={isActive}
                  onChange={(e) => setIsActive(e.target.checked)}
                />
                Plan Active
              </label>
            </div>
          </div>
          <button
            type="submit"
            disabled={savingMeta}
            className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {savingMeta ? "Saving..." : "Save Plan Details"}
          </button>
        </form>
      )}

      {tab === "pricing" && (
        <div className="mt-6 space-y-6">
          <div className="rounded-xl border border-[var(--control-border)] bg-[var(--background)]/60 p-4">
            <h3 className="text-sm font-semibold text-[var(--text)]">
              Create New Immutable Price Version
            </h3>
            <p className="mt-1 text-xs text-[var(--muted)]">
              Updating a price creates a new version and retires the previous active version without
              modifying historical subscriber records.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-[var(--muted)]">Currency</label>
                <select
                  value={priceCurrency}
                  onChange={(e) => {
                    setPriceCurrency(e.target.value as BillingCurrency);
                    setConfirmingPrice(false);
                  }}
                  className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]"
                >
                  <option value="USD">USD ($)</option>
                  <option value="PKR">PKR (Rs.)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--muted)]">Interval</label>
                <select
                  value={priceInterval}
                  onChange={(e) => {
                    setPriceInterval(e.target.value as BillingInterval);
                    setConfirmingPrice(false);
                  }}
                  className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]"
                >
                  <option value="month">Monthly</option>
                  <option value="year">Yearly</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--muted)]">
                  New Amount ({priceCurrency})
                </label>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  placeholder={priceCurrency === "USD" ? "e.g. 9.00" : "e.g. 2499"}
                  value={majorAmountInput}
                  onChange={(e) => {
                    setMajorAmountInput(e.target.value);
                    setConfirmingPrice(false);
                  }}
                  className="mt-1 w-full rounded-lg border border-[var(--control-border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]"
                />
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--muted)]">
              <span>
                Current active:{" "}
                <strong className="text-[var(--text)]">
                  {currentPriceForSelection
                    ? `${formatCurrencyAmount(
                        currentPriceForSelection.unit_amount,
                        priceCurrency
                      )} (v${currentPriceForSelection.version})`
                    : "None"}
                </strong>
              </span>
              {parsedMinorUnits !== null && (
                <span>
                  Minor units to store: <strong className="text-[var(--text)]">{parsedMinorUnits}</strong>
                </span>
              )}
            </div>

            {!confirmingPrice ? (
              <div className="mt-4">
                <button
                  type="button"
                  disabled={parsedMinorUnits === null}
                  onClick={() => setConfirmingPrice(true)}
                  className="rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-40"
                >
                  Review Price Change
                </button>
              </div>
            ) : (
              <div className="mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs">
                <p className="font-medium text-amber-200">
                  Confirm creating {priceCurrency}/{priceInterval} v
                  {(currentPriceForSelection?.version ?? 0) + 1} at{" "}
                  {parsedMinorUnits !== null
                    ? formatCurrencyAmount(parsedMinorUnits, priceCurrency)
                    : ""}
                  ?
                </p>
                <p className="mt-1 text-[var(--muted)]">
                  The existing price version will be marked retired (`is_current = false`) and
                  preserved in history.
                </p>
                <div className="mt-3 flex gap-2">
                  <button
                    type="button"
                    disabled={savingPrice}
                    onClick={handleCreatePriceVersion}
                    className="rounded-lg bg-[var(--accent)] px-3 py-1.5 font-semibold text-white disabled:opacity-50"
                  >
                    {savingPrice ? "Creating..." : "Confirm & Create Version"}
                  </button>
                  <button
                    type="button"
                    disabled={savingPrice}
                    onClick={() => setConfirmingPrice(false)}
                    className="rounded-lg border border-[var(--control-border)] px-3 py-1.5 text-[var(--text)]"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="overflow-x-auto rounded-xl border border-[var(--control-border)]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--control-border)] bg-[var(--background)]/60 uppercase tracking-wider text-[var(--muted)]">
                <tr>
                  <th className="px-4 py-2.5">Currency</th>
                  <th className="px-4 py-2.5">Interval</th>
                  <th className="px-4 py-2.5">Version</th>
                  <th className="px-4 py-2.5">Amount</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Effective</th>
                  <th className="px-4 py-2.5">Retired</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--control-border)]">
                {plan.prices.map((p) => (
                  <tr key={p.id}>
                    <td className="px-4 py-2.5 font-medium text-[var(--text)]">{p.currency}</td>
                    <td className="px-4 py-2.5 text-[var(--muted)]">{p.billing_interval}</td>
                    <td className="px-4 py-2.5 font-mono text-[var(--text)]">v{p.version}</td>
                    <td className="px-4 py-2.5 font-medium text-[var(--text)]">
                      {formatCurrencyAmount(p.unit_amount, p.currency)}
                    </td>
                    <td className="px-4 py-2.5">
                      {p.is_current ? (
                        <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 font-medium text-emerald-400">
                          Current
                        </span>
                      ) : (
                        <span className="text-[var(--muted)]">Historical</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-[var(--muted)]">
                      {new Date(p.effective_from).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-2.5 text-[var(--muted)]">
                      {p.retired_at ? new Date(p.retired_at).toLocaleDateString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "entitlements" && (
        <div className="mt-6 space-y-6">
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-[var(--text)]">
              Core Quotas, Perks &amp; Configuration
            </h3>
            {coreFeatures.map((feature) => {
              const existing = entByKey.get(feature.key);
              const isBusy = busyFeatureKey === feature.key;

              const limitDraft = draftLimits[feature.key] ?? {
                value:
                  existing?.limit_value !== null && existing?.limit_value !== undefined
                    ? String(existing.limit_value)
                    : String(feature.default_limit ?? 0),
                unlimited: existing?.is_unlimited ?? feature.default_is_unlimited,
              };

              const configDraft =
                draftConfigs[feature.key] ??
                (feature.value_type === "string"
                  ? String(existing?.config_json?.value ?? feature.default_config?.value ?? "")
                  : JSON.stringify(existing?.config_json ?? feature.default_config ?? {}));

              const currentBool = existing?.bool_value ?? feature.default_bool ?? false;

              return (
                <div
                  key={feature.key}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-[var(--control-border)] bg-[var(--background)]/50 p-4 sm:flex-row sm:items-center"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-[var(--text)]">
                        {feature.name}
                      </span>
                      <span className="rounded border border-[var(--control-border)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--muted)]">
                        {feature.key}
                      </span>
                      {feature.unit && (
                        <span className="text-[11px] text-[var(--muted)]">({feature.unit})</span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-[var(--muted)]">{feature.description}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {feature.value_type === "boolean" && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleToggleBoolean(feature, !currentBool)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                          currentBool
                            ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/40"
                            : "border border-[var(--control-border)] text-[var(--muted)]"
                        }`}
                      >
                        {currentBool ? "Enabled" : "Disabled"}
                      </button>
                    )}

                    {feature.value_type === "limit" && (
                      <>
                        <label className="flex items-center gap-1.5 text-xs text-[var(--muted)]">
                          <input
                            type="checkbox"
                            checked={limitDraft.unlimited}
                            onChange={(e) =>
                              setDraftLimits((prev) => ({
                                ...prev,
                                [feature.key]: { ...limitDraft, unlimited: e.target.checked },
                              }))
                            }
                          />
                          Unlimited
                        </label>
                        <input
                          type="number"
                          min={0}
                          disabled={limitDraft.unlimited}
                          value={limitDraft.unlimited ? "" : limitDraft.value}
                          onChange={(e) =>
                            setDraftLimits((prev) => ({
                              ...prev,
                              [feature.key]: { ...limitDraft, value: e.target.value },
                            }))
                          }
                          className="w-32 rounded-lg border border-[var(--control-border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)] disabled:opacity-40"
                        />
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleSaveLimit(feature)}
                          className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-40"
                        >
                          Save
                        </button>
                      </>
                    )}

                    {(feature.value_type === "string" || feature.value_type === "json") && (
                      <>
                        <input
                          type="text"
                          value={configDraft}
                          onChange={(e) =>
                            setDraftConfigs((prev) => ({
                              ...prev,
                              [feature.key]: e.target.value,
                            }))
                          }
                          className="w-36 rounded-lg border border-[var(--control-border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)]"
                        />
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleSaveConfig(feature)}
                          className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-40"
                        >
                          Save
                        </button>
                      </>
                    )}

                    {existing && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleResetOverride(feature)}
                        className="rounded-lg border border-[var(--control-border)] px-2.5 py-1.5 text-xs text-[var(--muted)] hover:text-[var(--text)]"
                      >
                        Reset
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="space-y-3 border-t border-[var(--control-border)] pt-5">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text)]">
                Future Capabilities (Reserved)
              </h3>
              <p className="text-xs text-[var(--muted)]">
                These flags are registered for upcoming releases and cannot be activated until
                their backend capabilities ship.
              </p>
            </div>
            {futureFeatures.map((feature) => (
              <div
                key={feature.key}
                className="flex flex-col justify-between gap-3 rounded-xl border border-dashed border-[var(--control-border)] bg-[var(--background)]/30 p-4 opacity-80 sm:flex-row sm:items-center"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-[var(--text)]">{feature.name}</span>
                    <span className="rounded border border-[var(--control-border)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--muted)]">
                      {feature.key}
                    </span>
                    <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                      Future Capability
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--muted)]">{feature.description}</p>
                </div>
                <button
                  type="button"
                  disabled
                  aria-disabled="true"
                  title="Unsupported future capability"
                  className="shrink-0 cursor-not-allowed rounded-lg border border-[var(--control-border)] px-3 py-1.5 text-xs font-medium text-[var(--muted)] opacity-60"
                >
                  Locked (Disabled)
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
