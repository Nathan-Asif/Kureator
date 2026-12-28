import type {
  BillingCurrency,
  BillingInterval,
  PlanEntitlementItem,
  PlanItem,
  PlanPriceItem,
} from "./types";

export function formatCurrencyAmount(unitAmount: number, currency: BillingCurrency): string {
  const major = unitAmount / 100;
  if (currency === "USD") {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      minimumFractionDigits: unitAmount % 100 === 0 ? 0 : 2,
      maximumFractionDigits: 2,
    }).format(major);
  }
  return `PKR ${new Intl.NumberFormat("en-PK", {
    minimumFractionDigits: unitAmount % 100 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(major)}`;
}

export function getCurrentPrice(
  plan: PlanItem,
  currency: BillingCurrency,
  interval: BillingInterval
): PlanPriceItem | undefined {
  return plan.prices.find(
    (p) => p.currency === currency && p.billing_interval === interval && p.is_current
  );
}

export function formatBytes(bytes: number): string {
  const gib = 1024 ** 3;
  const mib = 1024 ** 2;
  if (bytes >= gib && bytes % gib === 0) {
    return `${bytes / gib} GB`;
  }
  if (bytes >= gib) {
    return `${(bytes / gib).toFixed(1)} GB`;
  }
  if (bytes >= mib) {
    return `${Math.round(bytes / mib)} MiB`;
  }
  return `${bytes} B`;
}

export function formatEntitlementSummary(ent: PlanEntitlementItem): string {
  if (ent.value_type === "boolean") {
    return ent.bool_value ? "Included" : "Not included";
  }
  if (ent.value_type === "limit") {
    if (ent.is_unlimited) {
      return "Unlimited";
    }
    if (ent.limit_value === null) {
      return "—";
    }
    if (ent.feature_key === "storage_bytes" || ent.feature_key === "max_upload_size_bytes") {
      return formatBytes(ent.limit_value);
    }
    return ent.limit_value.toLocaleString("en-US");
  }
  if (ent.config_json && "value" in ent.config_json) {
    return String(ent.config_json.value);
  }
  return ent.config_json ? JSON.stringify(ent.config_json) : "—";
}

export function parseMajorToMinorUnits(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) {
    return null;
  }
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num < 0) {
    return null;
  }
  return Math.round(num * 100);
}
