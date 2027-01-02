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
  assert.match(src, /getMeterPresentation/);
  assert.match(src, /getMeterBadgeLabel/);
  assert.match(src, /metric\.percent_used/);
  assert.match(src, /style=\{\{ width: `\$\{barPct\}%` \}\}/);
  assert.match(src, /formatMetricValue\(metric, metric\.used_value\)/);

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

test("usage meters follow API operational state and descriptions", () => {
  const { getMeterPresentation, getMeterBadgeLabel } = loadTsModule(
    "modules/billing/usage-presentation.ts"
  );

  const processing = getMeterPresentation({
    is_operational: true,
    status_note: "Processing minutes used during transcription and highlight generation.",
  });
  assert.equal(processing.isOperational, true);
  assert.equal(getMeterBadgeLabel(processing.isOperational), "Active");
  assert.equal(
    processing.description,
    "Processing minutes used during transcription and highlight generation."
  );

  const exports = getMeterPresentation({
    is_operational: true,
    status_note: "Completed and reserved clip exports count toward your monthly allowance.",
  });
  assert.equal(exports.isOperational, true);
  assert.equal(getMeterBadgeLabel(exports.isOperational), "Active");
  assert.equal(
    exports.description,
    "Completed and reserved clip exports count toward your monthly allowance."
  );

  const kuro = getMeterPresentation({
    is_operational: false,
    status_note: "Reserved allowance; Kuro AI generation is not yet active.",
  });
  assert.equal(kuro.isOperational, false);
  assert.equal(getMeterBadgeLabel(kuro.isOperational), "Not yet metered");
  assert.equal(kuro.description, "Reserved allowance; Kuro AI generation is not yet active.");

  const storage = getMeterPresentation({
    is_operational: true,
    status_note: null,
  });
  assert.equal(storage.isOperational, true);
  assert.equal(getMeterBadgeLabel(storage.isOperational), "Active");
  assert.equal(storage.description, null);

  // The UI must not override an API non-operational flag.
  const nonOperational = getMeterPresentation({
    is_operational: false,
    status_note: "Future capability",
  });
  assert.equal(nonOperational.isOperational, false);
  assert.equal(getMeterBadgeLabel(nonOperational.isOperational), "Not yet metered");
  assert.equal(nonOperational.description, "Future capability");
});
