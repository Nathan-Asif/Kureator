const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

class RedirectSignal extends Error {
  constructor(destination) {
    super(`NEXT_REDIRECT:${destination}`);
    this.destination = destination;
  }
}

function loadSessionModule({ cookieValues = [], fetchImpl }) {
  const text = fs.readFileSync(
    path.join(__dirname, "../src/lib/session.ts"),
    "utf8"
  );
  const { outputText } = ts.transpileModule(text, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  });

  const imports = {
    "next/headers": {
      cookies: async () => ({
        getAll: () => cookieValues,
      }),
    },
    "next/navigation": {
      redirect: (destination) => {
        throw new RedirectSignal(destination);
      },
    },
    "@/lib/api-client": {
      getApiBaseUrl: () => "http://localhost:8000/api/v1",
    },
  };

  const exports = {};
  vm.runInNewContext(
    outputText,
    {
      exports,
      require: (name) => imports[name] ?? {},
      fetch: fetchImpl,
      encodeURIComponent,
    },
    { filename: "lib/session.ts" }
  );
  return exports;
}

test("requireAdminSession redirects unauthenticated users to /admin/login", async () => {
  const sessionMod = loadSessionModule({
    cookieValues: [],
    fetchImpl: async () => {
      throw new Error("fetch should not be called without cookies");
    },
  });

  await assert.rejects(
    () => sessionMod.requireAdminSession(),
    (err) => err instanceof RedirectSignal && err.destination === "/admin/login"
  );
});

test("requireAdminSession redirects workspace owners with creator platform_role to /admin/forbidden", async () => {
  const sessionMod = loadSessionModule({
    cookieValues: [{ name: "kureator_access_token", value: "token-123" }],
    fetchImpl: async () => ({
      ok: true,
      json: async () => ({
        user: {
          id: "u1",
          email: "owner@example.com",
          display_name: "Workspace Owner",
          platform_role: "creator",
          is_active: true,
        },
        workspace: {
          id: "w1",
          name: "Creator WS",
          slug: "creator-ws",
          owner_user_id: "u1",
          workspace_role: "owner",
        },
        platform_role: "creator",
        workspace_role: "owner",
        auth_method: "session",
      }),
    }),
  });

  await assert.rejects(
    () => sessionMod.requireAdminSession(),
    (err) => err instanceof RedirectSignal && err.destination === "/admin/forbidden"
  );
});

test("requireAdminSession allows authenticated platform_admin users", async () => {
  const expectedSession = {
    user: {
      id: "u2",
      email: "admin@example.com",
      display_name: "Platform Admin",
      platform_role: "platform_admin",
      is_active: true,
    },
    workspace: {
      id: "w2",
      name: "Admin WS",
      slug: "admin-ws",
      owner_user_id: "u2",
      workspace_role: "owner",
    },
    platform_role: "platform_admin",
    workspace_role: "owner",
    auth_method: "session",
  };

  const sessionMod = loadSessionModule({
    cookieValues: [{ name: "kureator_access_token", value: "admin-token" }],
    fetchImpl: async (url, init) => {
      assert.equal(url, "http://localhost:8000/api/v1/auth/me");
      assert.equal(init.headers.Cookie, "kureator_access_token=admin-token");
      return {
        ok: true,
        json: async () => expectedSession,
      };
    },
  });

  const session = await sessionMod.requireAdminSession();
  assert.deepEqual(session, expectedSession);
});

test("admin portal layout, redirect entry, and moved pages enforce admin authorization", () => {
  const adminPage = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/page.tsx"),
    "utf8"
  );
  const adminPortalLayout = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/layout.tsx"),
    "utf8"
  );
  const adminUsersPage = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/users/page.tsx"),
    "utf8"
  );
  const adminPackagesPage = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/packages/page.tsx"),
    "utf8"
  );
  const adminDashboardPage = fs.readFileSync(
    path.join(__dirname, "../src/app/(admin)/admin/(portal)/dashboard/page.tsx"),
    "utf8"
  );
  assert.match(adminPage, /redirect\("\/admin\/login"\)/);
  assert.match(adminPage, /redirect\("\/admin\/forbidden"\)/);
  assert.match(adminPage, /redirect\("\/admin\/dashboard"\)/);
  assert.match(adminPortalLayout, /requireAdminSession\(\)/);
  assert.match(adminUsersPage, /requireAdminSession\(\)/);
  assert.match(adminPackagesPage, /requireAdminSession\(\)/);
  assert.match(adminDashboardPage, /requireAdminSession\(\)/);
});

test("getServerSession returns null without calling /auth/me when only non-auth cookies exist", async () => {
  let called = false;
  const sessionMod = loadSessionModule({
    cookieValues: [{ name: "kureator-theme", value: "dark" }],
    fetchImpl: async () => {
      called = true;
      throw new Error("fetch should not be called without kureator_access_token");
    },
  });

  const session = await sessionMod.getServerSession();
  assert.equal(session, null);
  assert.equal(called, false);
  await assert.rejects(
    () => sessionMod.requireServerSession(),
    (err) => err instanceof RedirectSignal && err.destination === "/login"
  );
});

test("getServerSession ignores development fallback sessions so /login does not redirect", async () => {
  const sessionMod = loadSessionModule({
    cookieValues: [{ name: "kureator_access_token", value: "stale-or-placeholder" }],
    fetchImpl: async () => ({
      ok: true,
      json: async () => ({
        user: {
          id: "dev-u",
          email: "dev@kureator.local",
          display_name: "Development Creator",
          platform_role: "creator",
          is_active: true,
        },
        workspace: {
          id: "dev-w",
          name: "Development Workspace",
          slug: "development-workspace",
          owner_user_id: "dev-u",
          workspace_role: "owner",
        },
        platform_role: "creator",
        workspace_role: "owner",
        auth_method: "development",
      }),
    }),
  });

  const session = await sessionMod.getServerSession();
  assert.equal(session, null);
});

test("getServerSession returns null and requireServerSession redirects when /auth/me returns 401", async () => {
  const sessionMod = loadSessionModule({
    cookieValues: [{ name: "kureator_access_token", value: "expired-token" }],
    fetchImpl: async () => ({
      ok: false,
      status: 401,
      json: async () => ({ error: { code: "TOKEN_EXPIRED", message: "Expired" } }),
    }),
  });

  await assert.rejects(
    () => sessionMod.requireServerSession(),
    (err) => err instanceof RedirectSignal && err.destination === "/login"
  );
});

test("apiRequest does not refresh on /auth/logout 401 and clears CSRF token", async () => {
  const apiClientText = fs.readFileSync(
    path.join(__dirname, "../src/lib/api-client.ts"),
    "utf8"
  );
  const { outputText: apiClientJs } = ts.transpileModule(apiClientText, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });

  const calls = [];
  const apiClientExports = {};
  vm.runInNewContext(
    apiClientJs,
    {
      exports: apiClientExports,
      require: () => ({}),
      fetch: async (url) => {
        calls.push(url);
        return {
          ok: false,
          status: 401,
          statusText: "Unauthorized",
          json: async () => ({ error: { code: "TOKEN_EXPIRED", message: "Expired" } }),
        };
      },
      process: { env: {} },
    },
    { filename: "lib/api-client.ts" }
  );

  apiClientExports.setCsrfToken("csrf-123");
  assert.equal(apiClientExports.getCsrfToken(), "csrf-123");

  const authApiText = fs.readFileSync(
    path.join(__dirname, "../src/modules/auth/api.ts"),
    "utf8"
  );
  const { outputText: authApiJs } = ts.transpileModule(authApiText, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const authApiExports = {};
  vm.runInNewContext(
    authApiJs,
    {
      exports: authApiExports,
      require: (name) => (name === "@/lib/api-client" ? apiClientExports : {}),
    },
    { filename: "modules/auth/api.ts" }
  );

  await assert.rejects(() => authApiExports.logoutAccount());
  assert.deepEqual(calls, ["http://localhost:8000/api/v1/auth/logout"]);
  assert.equal(apiClientExports.getCsrfToken(), null);
});
