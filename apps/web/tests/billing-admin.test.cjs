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
    },
    { filename: file }
  );
  return exports;
}

test("billing formatters handle USD, PKR, bytes, and major-to-minor conversion", () => {
  const fmt = loadTsModule("modules/billing/format.ts");

  assert.equal(fmt.formatCurrencyAmount(900, "USD"), "$9");
  assert.equal(fmt.formatCurrencyAmount(1950, "USD"), "$19.50");
  assert.match(fmt.formatCurrencyAmount(249900, "PKR"), /PKR\s+2,499/);
  assert.equal(fmt.formatBytes(2 * 1024 ** 3), "2 GB");
  assert.equal(fmt.formatBytes(500 * 1024 ** 2), "500 MiB");

  assert.equal(fmt.parseMajorToMinorUnits("9.00"), 900);
  assert.equal(fmt.parseMajorToMinorUnits("2499"), 249900);
  assert.equal(fmt.parseMajorToMinorUnits("-5"), null);
  assert.equal(fmt.parseMajorToMinorUnits(""), null);
});

test("billing API client targets exact M3-01 FastAPI endpoints", async () => {
  const calls = [];
  const api = loadTsModule("modules/billing/api.ts", {
    "@/lib/api-client": {
      apiRequest: async (url, init) => {
        calls.push({ url, method: init?.method, body: init?.body });
        return {};
      },
    },
  });

  await api.fetchAdminBillingPlans();
  await api.fetchAdminBillingFeatures(true);
  await api.updateAdminPlanPublication("plan-1", "published");
  await api.createAdminPlanPriceVersion("plan-1", {
    currency: "PKR",
    billing_interval: "month",
    unit_amount: 249900,
  });
  await api.upsertAdminPlanEntitlement("plan-1", "clip_exports_monthly", {
    value_type: "limit",
    limit_value: 50,
    is_unlimited: false,
  });
  await api.fetchAdminBillingAuditLogs(2, 20);

  assert.deepEqual(
    calls.map((c) => `${c.method} ${c.url}`),
    [
      "GET /admin/billing/plans",
      "GET /admin/billing/features?include_future=true",
      "PATCH /admin/billing/plans/plan-1/publication",
      "POST /admin/billing/plans/plan-1/prices",
      "PUT /admin/billing/plans/plan-1/entitlements/clip_exports_monthly",
      "GET /admin/billing/audit-logs?page=2&page_size=20",
    ]
  );
});

test("/admin/packages page enforces requireAdminSession", () => {
  const pageSource = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/packages/page.tsx"),
    "utf8"
  );
  assert.match(pageSource, /requireAdminSession\(\)/);
  assert.match(pageSource, /AdminBillingPortal/);
});

test("PlanEditor keeps future capabilities locked and requires price confirmation", () => {
  const editorSource = fs.readFileSync(
    path.join(__dirname, "../src/modules/billing/components/PlanEditor.tsx"),
    "utf8"
  );
  assert.match(editorSource, /Future Capabilities \(Reserved\)/);
  assert.match(editorSource, /Locked \(Disabled\)/);
  assert.match(editorSource, /Confirm & Create Version/);
});
