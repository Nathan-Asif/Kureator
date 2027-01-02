import type { UsageMetricSummary } from "./types";

export interface MeterPresentation {
  isOperational: boolean;
  description: string | null;
}

/**
 * Present each usage meter from the billing usage API response.
 *
 * Usage values, limits, progress percentages, operational state and
 * descriptions come from the API. The UI does not override them.
 */
export function getMeterPresentation(
  metric: Pick<UsageMetricSummary, "is_operational" | "status_note">
): MeterPresentation {
  return {
    isOperational: metric.is_operational,
    description: metric.status_note,
  };
}

export function getMeterBadgeLabel(isOperational: boolean): string {
  return isOperational ? "Active" : "Not yet metered";
}
