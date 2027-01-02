export type PlanPublicationStatus = "draft" | "published" | "archived";
export type BillingCurrency = "USD" | "PKR";
export type BillingInterval = "month" | "year";
export type EntitlementValueType = "limit" | "boolean" | "string" | "json";
export type QuotaResetPeriod = "monthly" | "lifetime" | "none";

export interface FeatureDefinitionItem {
  key: string;
  name: string;
  description: string;
  value_type: EntitlementValueType;
  unit: string | null;
  reset_period: QuotaResetPeriod;
  default_limit: number | null;
  default_is_unlimited: boolean;
  default_bool: boolean | null;
  default_config: Record<string, unknown> | null;
  is_future_capability: boolean;
}

export interface PlanPriceItem {
  id: string;
  plan_id: string;
  currency: BillingCurrency;
  billing_interval: BillingInterval;
  unit_amount: number;
  version: number;
  is_current: boolean;
  is_active: boolean;
  stripe_price_id: string | null;
  effective_from: string;
  retired_at: string | null;
  created_at: string;
}

export interface PlanEntitlementItem {
  id: string;
  plan_id: string;
  feature_key: string;
  value_type: EntitlementValueType;
  limit_value: number | null;
  is_unlimited: boolean;
  bool_value: boolean | null;
  config_json: Record<string, unknown> | null;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface PlanItem {
  id: string;
  code: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_default: boolean;
  is_active: boolean;
  publication_status: PlanPublicationStatus;
  stripe_product_id: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  prices: PlanPriceItem[];
  entitlements: PlanEntitlementItem[];
}

export interface AdminPlanCreateRequest {
  code: string;
  name: string;
  description?: string | null;
  sort_order?: number;
  is_default?: boolean;
  is_active?: boolean;
  publication_status?: PlanPublicationStatus;
  stripe_product_id?: string | null;
  metadata_json?: Record<string, unknown>;
}

export interface AdminPlanUpdateRequest {
  name?: string;
  description?: string | null;
  sort_order?: number;
  is_default?: boolean;
  is_active?: boolean;
  stripe_product_id?: string | null;
  metadata_json?: Record<string, unknown>;
}

export interface AdminPlanPriceCreateRequest {
  currency: BillingCurrency;
  billing_interval: BillingInterval;
  unit_amount: number;
  is_active?: boolean;
  stripe_price_id?: string | null;
}

export interface AdminPlanEntitlementUpsertRequest {
  value_type: EntitlementValueType;
  limit_value?: number | null;
  is_unlimited?: boolean;
  bool_value?: boolean | null;
  config_json?: Record<string, unknown> | null;
  description?: string | null;
}

export interface AdminAuditLogItem {
  id: string;
  actor_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface PaginatedAdminAuditLogsResponse {
  items: AdminAuditLogItem[];
  pagination: PaginationMeta;
}

export type StripeMode = "sandbox" | "invalid" | "not_configured";
export type StripeApiKeyStatus =
  | "valid_sandbox"
  | "live_key_rejected"
  | "invalid_format"
  | "not_configured";

export interface StripeStatusResponse {
  mode: StripeMode;
  configured: boolean;
  api_key_configured: boolean;
  api_key_masked: string | null;
  api_key_status: StripeApiKeyStatus;
  webhook_secret_configured: boolean;
  webhook_secret_valid_prefix: boolean;
  sdk_installed: boolean;
  error_code: string | null;
  error_message: string | null;
}

export interface StripeConnectionVerifyResponse {
  connected: boolean;
  mode: "sandbox";
  account_id: string | null;
  country: string | null;
  default_currency: string | null;
  livemode: boolean;
  checked_at: string;
}

export type StripeObjectSyncStatus =
  | "created"
  | "already_synced"
  | "skipped"
  | "failed";

export interface StripePriceSyncResult {
  price_id: string;
  currency: BillingCurrency;
  billing_interval: BillingInterval;
  unit_amount: number;
  version: number;
  stripe_price_id: string | null;
  status: StripeObjectSyncStatus;
  reason: string | null;
  error: string | null;
}

export interface StripePlanSyncResult {
  plan_id: string;
  plan_code: string;
  plan_name: string;
  publication_status: PlanPublicationStatus;
  stripe_product_id: string | null;
  product_status: StripeObjectSyncStatus;
  reason: string | null;
  error: string | null;
  prices: StripePriceSyncResult[];
}

export interface StripeSyncSummary {
  products_created: number;
  products_existing: number;
  prices_created: number;
  prices_existing: number;
  skipped: number;
  failed: number;
}

export interface StripeSyncResponse {
  status: "synced" | "partial_failure" | "failed";
  synced_at: string;
  summary: StripeSyncSummary;
  plans: StripePlanSyncResult[];
}

export type SubscriptionStatus =
  | "trialing"
  | "active"
  | "past_due"
  | "canceled"
  | "expired";

export interface ResolvedEntitlementItem {
  feature_key: string;
  value_type: EntitlementValueType;
  limit_value: number | null;
  is_unlimited: boolean;
  bool_value: boolean | null;
  config_json: Record<string, unknown> | null;
  unit: string | null;
  reset_period: QuotaResetPeriod;
  is_future_capability: boolean;
  used_value: number | null;
  remaining_value: number | null;
}

export interface WorkspaceBillingSummary {
  workspace_id: string;
  subscription_id: string;
  plan_id: string;
  plan_price_id: string | null;
  plan_code: string;
  plan_name: string;
  status: SubscriptionStatus;
  billing_interval: BillingInterval;
  currency: BillingCurrency;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  canceled_at: string | null;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  entitlements: Record<string, ResolvedEntitlementItem>;
}

export interface CreateCheckoutSessionRequest {
  plan_id: string;
  plan_price_id: string;
}

export interface CreateCheckoutSessionResponse {
  checkout_url: string;
  session_id: string;
  plan_id: string;
  plan_price_id: string;
  currency: BillingCurrency;
  billing_interval: BillingInterval;
}

export interface CreatePortalSessionResponse {
  portal_url: string;
}

export interface AdminSubscriptionItem {
  id: string;
  workspace_id: string;
  workspace_name: string;
  workspace_slug: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  plan_price_id: string | null;
  price_version: number | null;
  unit_amount: number | null;
  status: SubscriptionStatus;
  billing_interval: BillingInterval;
  currency: BillingCurrency;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  canceled_at: string | null;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedAdminSubscriptionsResponse {
  items: AdminSubscriptionItem[];
  pagination: PaginationMeta;
}

export interface UsageMetricSummary {
  feature_key: string;
  label: string;
  unit: string | null;
  reset_period: QuotaResetPeriod;
  used_value: number;
  limit_value: number | null;
  remaining_value: number | null;
  is_unlimited: boolean;
  percent_used: number;
  is_operational: boolean;
  status_note: string | null;
}

export interface EntitlementLimitSummary {
  feature_key: string;
  label: string;
  value_type: EntitlementValueType;
  limit_value: number | null;
  is_unlimited: boolean;
  bool_value: boolean | null;
  config_json: Record<string, unknown> | null;
  unit: string | null;
  is_operational: boolean;
  status_note: string | null;
}

export interface WorkspaceUsageSummaryResponse {
  workspace_id: string;
  subscription_id: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  status: SubscriptionStatus;
  billing_interval: BillingInterval;
  currency: BillingCurrency;
  period_start: string;
  period_end: string;
  reset_at: string;
  cancel_at_period_end: boolean;
  canceled_at: string | null;
  storage: UsageMetricSummary;
  processing_minutes: UsageMetricSummary;
  exports: UsageMetricSummary;
  kuro_credits: UsageMetricSummary;
  limits: EntitlementLimitSummary[];
}
