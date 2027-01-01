import { apiRequest } from "@/lib/api-client";
import type {
  AdminPlanCreateRequest,
  AdminPlanEntitlementUpsertRequest,
  AdminPlanPriceCreateRequest,
  AdminPlanUpdateRequest,
  FeatureDefinitionItem,
  PaginatedAdminAuditLogsResponse,
  PlanEntitlementItem,
  PlanItem,
  PlanPriceItem,
  PlanPublicationStatus,
  StripeConnectionVerifyResponse,
  StripeStatusResponse,
  StripeSyncResponse,
} from "./types";

export function fetchAdminBillingFeatures(
  includeFuture = true
): Promise<FeatureDefinitionItem[]> {
  return apiRequest<FeatureDefinitionItem[]>(
    `/admin/billing/features?include_future=${includeFuture ? "true" : "false"}`,
    { method: "GET" }
  );
}

export function fetchAdminBillingPlans(): Promise<PlanItem[]> {
  return apiRequest<PlanItem[]>("/admin/billing/plans", { method: "GET" });
}

export function fetchAdminBillingPlan(planId: string): Promise<PlanItem> {
  return apiRequest<PlanItem>(`/admin/billing/plans/${planId}`, { method: "GET" });
}

export function createAdminBillingPlan(
  payload: AdminPlanCreateRequest
): Promise<PlanItem> {
  return apiRequest<PlanItem>("/admin/billing/plans", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateAdminBillingPlan(
  planId: string,
  payload: AdminPlanUpdateRequest
): Promise<PlanItem> {
  return apiRequest<PlanItem>(`/admin/billing/plans/${planId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function updateAdminPlanPublication(
  planId: string,
  publicationStatus: PlanPublicationStatus
): Promise<PlanItem> {
  return apiRequest<PlanItem>(`/admin/billing/plans/${planId}/publication`, {
    method: "PATCH",
    body: JSON.stringify({ publication_status: publicationStatus }),
  });
}

export function createAdminPlanPriceVersion(
  planId: string,
  payload: AdminPlanPriceCreateRequest
): Promise<PlanPriceItem> {
  return apiRequest<PlanPriceItem>(`/admin/billing/plans/${planId}/prices`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function upsertAdminPlanEntitlement(
  planId: string,
  featureKey: string,
  payload: AdminPlanEntitlementUpsertRequest
): Promise<PlanEntitlementItem> {
  return apiRequest<PlanEntitlementItem>(
    `/admin/billing/plans/${planId}/entitlements/${encodeURIComponent(featureKey)}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}

export function deleteAdminPlanEntitlement(
  planId: string,
  featureKey: string
): Promise<void> {
  return apiRequest<void>(
    `/admin/billing/plans/${planId}/entitlements/${encodeURIComponent(featureKey)}`,
    { method: "DELETE" }
  );
}

export function fetchAdminBillingAuditLogs(
  page = 1,
  pageSize = 20
): Promise<PaginatedAdminAuditLogsResponse> {
  return apiRequest<PaginatedAdminAuditLogsResponse>(
    `/admin/billing/audit-logs?page=${page}&page_size=${pageSize}`,
    { method: "GET" }
  );
}

export function fetchAdminStripeStatus(): Promise<StripeStatusResponse> {
  return apiRequest<StripeStatusResponse>("/admin/billing/stripe/status", {
    method: "GET",
  });
}

export function verifyAdminStripeConnection(): Promise<StripeConnectionVerifyResponse> {
  return apiRequest<StripeConnectionVerifyResponse>("/admin/billing/stripe/verify", {
    method: "POST",
  });
}

export function syncAdminStripeCatalog(): Promise<StripeSyncResponse> {
  return apiRequest<StripeSyncResponse>("/admin/billing/stripe/sync", {
    method: "POST",
  });
}
