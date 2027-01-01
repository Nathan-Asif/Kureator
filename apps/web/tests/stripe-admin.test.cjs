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

test("stripe admin API client targets exact M3-03A endpoints", async () => {
  const calls = [];
  const api = loadTsModule("modules/billing/api.ts", {
    "@/lib/api-client": {
      apiRequest: async (url, init) => {
        calls.push({ url, method: init?.method });
        return {};
      },
    },
  });

  await api.fetchAdminStripeStatus();
  await api.verifyAdminStripeConnection();
  await api.syncAdminStripeCatalog();

  assert.deepEqual(
    calls.map((c) => `${c.method} ${c.url}`),
    [
      "GET /admin/billing/stripe/status",
      "POST /admin/billing/stripe/verify",
      "POST /admin/billing/stripe/sync",
    ]
  );
});

test("/admin/settings page enforces requireAdminSession and mounts StripeSettingsSection", () => {
  const pageSource = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/settings/page.tsx"),
    "utf8"
  );
  assert.match(pageSource, /requireAdminSession\(\)/);
  assert.match(pageSource, /StripeSettingsSection/);
  assert.doesNotMatch(pageSource, /Coming in a future milestone/);
});

test("StripeSettingsSection exposes status, masked key, webhook state, and actions", () => {
  const source = fs.readFileSync(
    path.join(__dirname, "../src/modules/billing/components/StripeSettingsSection.tsx"),
    "utf8"
  );
  assert.match(source, /Stripe Sandbox Integration/);
  assert.match(source, /STRIPE_SECRET_KEY/);
  assert.match(source, /STRIPE_WEBHOOK_SECRET/);
  assert.match(source, /Verify Connection/);
  assert.match(source, /Sync Products &amp; Prices|Sync Products & Prices/);
  assert.match(source, /Synchronization Results/);
});
