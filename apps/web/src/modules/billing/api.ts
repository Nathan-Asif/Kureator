import { apiRequest } from "@/lib/api-client";
import type {
  AdminPlanCreateRequest,
  AdminPlanEntitlementUpsertRequest,
  AdminPlanPriceCreateRequest,
  AdminPlanUpdateRequest,
  CreateCheckoutSessionRequest,
  CreateCheckoutSessionResponse,
  CreatePortalSessionResponse,
  FeatureDefinitionItem,
  PaginatedAdminAuditLogsResponse,
  PaginatedAdminSubscriptionsResponse,
  PlanEntitlementItem,
  PlanItem,
  PlanPriceItem,
  PlanPublicationStatus,
  StripeConnectionVerifyResponse,
  StripeStatusResponse,
  StripeSyncResponse,
  SubscriptionStatus,
  WorkspaceBillingSummary,
  WorkspaceUsageSummaryResponse,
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

export function fetchPublishedBillingPlans(): Promise<PlanItem[]> {
  return apiRequest<PlanItem[]>("/billing/plans", { method: "GET" });
}

export function fetchWorkspaceBillingSummary(): Promise<WorkspaceBillingSummary> {
  return apiRequest<WorkspaceBillingSummary>("/billing/subscription", {
    method: "GET",
  });
}

export function fetchWorkspaceUsageSummary(): Promise<WorkspaceUsageSummaryResponse> {
  return apiRequest<WorkspaceUsageSummaryResponse>("/billing/usage", {
    method: "GET",
  });
}

export function createBillingCheckoutSession(
  payload: CreateCheckoutSessionRequest
): Promise<CreateCheckoutSessionResponse> {
  return apiRequest<CreateCheckoutSessionResponse>("/billing/checkout-session", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createBillingPortalSession(): Promise<CreatePortalSessionResponse> {
  return apiRequest<CreatePortalSessionResponse>("/billing/portal-session", {
    method: "POST",
  });
}

export function fetchAdminSubscriptions(params?: {
  page?: number;
  pageSize?: number;
  status?: SubscriptionStatus | "all";
  search?: string;
}): Promise<PaginatedAdminSubscriptionsResponse> {
  const query = new URLSearchParams();
  query.set("page", String(params?.page ?? 1));
  query.set("page_size", String(params?.pageSize ?? 20));
  if (params?.status && params.status !== "all") {
    query.set("status", params.status);
  }
  if (params?.search && params.search.trim()) {
    query.set("search", params.search.trim());
  }
  return apiRequest<PaginatedAdminSubscriptionsResponse>(
    `/admin/billing/subscriptions?${query.toString()}`,
    { method: "GET" }
  );
}
