const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function loadTsModule(file, imports = {}) {
  const text = fs.readFileSync(path.join(__dirname, "../src", file), "utf8");
  const { outputText } = ts.transpileModule(text, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
    },
  });
  const exports = {};
  vm.runInNewContext(
    outputText,
    {
      exports,
      require: (name) => imports[name] ?? {},
      Error,
      process: { env: {} },
      Intl,
      Math,
      Number,
      String,
      JSON,
      URLSearchParams,
    },
    { filename: file }
  );
  return exports;
}

test("creator billing and admin subscriptions API clients target exact M3-03B endpoints", async () => {
  const calls = [];
  const api = loadTsModule("modules/billing/api.ts", {
    "@/lib/api-client": {
      apiRequest: async (url, init) => {
        calls.push({ url, method: init?.method, body: init?.body });
        return {};
      },
    },
  });

  await api.fetchPublishedBillingPlans();
  await api.fetchWorkspaceBillingSummary();
  await api.createBillingCheckoutSession({
    plan_id: "plan-1",
    plan_price_id: "price-1",
  });
  await api.createBillingPortalSession();
  await api.fetchAdminSubscriptions({
    page: 2,
    pageSize: 10,
    status: "active",
    search: "studio",
  });

  assert.deepEqual(
    calls.map((c) => `${c.method} ${c.url}`),
    [
      "GET /billing/plans",
      "GET /billing/subscription",
      "POST /billing/checkout-session",
      "POST /billing/portal-session",
      "GET /admin/billing/subscriptions?page=2&page_size=10&status=active&search=studio",
    ]
  );
  assert.deepEqual(JSON.parse(calls[2].body), {
    plan_id: "plan-1",
    plan_price_id: "price-1",
  });
});

test("workspace navigation includes /dashboard/billing", () => {
  const source = fs.readFileSync(
    path.join(__dirname, "../src/components/workspace-destinations.ts"),
    "utf8"
  );
  assert.match(source, /href:\s*"\/dashboard\/billing"/);
  assert.match(source, /label:\s*"Billing"/);
});

test("/dashboard/billing page enforces requireServerSession and mounts CreatorBillingPortal", () => {
  const source = fs.readFileSync(
    path.join(__dirname, "../src/app/(creator)/dashboard/billing/page.tsx"),
    "utf8"
  );
  assert.match(source, /requireServerSession\(\)/);
  assert.match(source, /CreatorBillingPortal/);
  assert.match(source, /workspaceRole=\{session\.workspace_role\}/);
});

test("CreatorBillingPortal never stores card details and does not activate on redirect", () => {
  const source = fs.readFileSync(
    path.join(__dirname, "../src/modules/billing/components/CreatorBillingPortal.tsx"),
    "utf8"
  );
  assert.match(source, /createBillingCheckoutSession/);
  assert.match(source, /createBillingPortalSession/);
  assert.match(source, /verified webhook confirmation/i);
  assert.match(source, /card details are never stored/i);
  assert.doesNotMatch(source, /cardNumber|cvv|cvc/i);
});

test("/admin/subscriptions replaces placeholder with AdminSubscriptionsTable", () => {
  const pageSource = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/subscriptions/page.tsx"),
    "utf8"
  );
  assert.match(pageSource, /requireAdminSession\(\)/);
  assert.match(pageSource, /AdminSubscriptionsTable/);
  assert.doesNotMatch(pageSource, /Coming in a future milestone/);
});

test("creator billing usage API and Usage & Limits UI use correct registry keys", () => {
  const src = fs.readFileSync(
    path.join(__dirname, "../src/modules/billing/components/CreatorBillingPortal.tsx"),
    "utf8"
  );
  assert.match(src, /Usage & Limits/);
  assert.match(src, /fetchWorkspaceUsageSummary/);
  assert.match(src, /processing_minutes_monthly/);
  assert.match(src, /clip_exports_monthly/);
  assert.match(src, /kuro_credits_monthly/);
  assert.match(src, /custom_branding_watermark_removal/);
  assert.match(src, /Not yet metered/);

  const adminSrc = fs.readFileSync(
    path.join(__dirname, "../src/modules/billing/components/AdminSubscriptionsTable.tsx"),
    "utf8"
  );
  assert.match(adminSrc, /Cancels \{new Date\(sub\.current_period_end\)/);

  const apiSrc = fs.readFileSync(
    path.join(__dirname, "../src/modules/billing/api.ts"),
    "utf8"
  );
  assert.match(apiSrc, /\/billing\/usage/);
});
