const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function loadSource(file, imports = {}, globals = {}) {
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
      require: (name) => imports[name],
      Error,
      Promise,
      Set,
      Array,
      encodeURIComponent,
      process: { env: {} },
      ...globals,
    },
    { filename: file }
  );
  return exports;
}

function find(node, match) {
  if (!node || typeof node !== "object") return undefined;
  if (match(node)) return node;
  const children = node.props?.children;
  for (const child of [children].flat(Infinity)) {
    const found = find(child, match);
    if (found) return found;
  }
  return undefined;
}

function findAll(node, match, out = []) {
  if (!node || typeof node !== "object") return out;
  if (match(node)) out.push(node);
  const children = node.props?.children;
  for (const child of [children].flat(Infinity)) {
    findAll(child, match, out);
  }
  return out;
}

function textOf(node) {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (typeof node === "object" && node.props?.children != null) {
    return textOf(node.props.children);
  }
  return "";
}

function createHarness(file, exportName, props, imports = {}) {
  const values = [];
  let cursor = 0;
  const jsx = (type, attributes) => ({ type, props: attributes || {} });
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!(index in values)) {
        values[index] = typeof initial === "function" ? initial() : initial;
      }
      return [
        values[index],
        (value) => {
          values[index] = typeof value === "function" ? value(values[index]) : value;
        },
      ];
    },
    useRef(initial) {
      const index = cursor++;
      if (!(index in values)) values[index] = { current: initial };
      return values[index];
    },
    useCallback: (cb) => cb,
    useEffect: () => {},
    useId: () => "dialog-id",
  };
  const mod = loadSource(file, {
    react,
    "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: "Fragment" },
    "@/components/ui": {
      Badge: "Badge",
      ButtonLink: "ButtonLink",
      Card: "Card",
      EmptyState: "EmptyState",
      LoadingState: "LoadingState",
    },
    "@/components/icons": { Icon: "Icon" },
    "./format": {
      formatDate: (v) => v,
      formatDuration: (v) => `${v}s`,
      formatResolution: (w, h) => `${w}x${h}`,
      formatSize: (b) => `${b} B`,
      formatTimestamp: (s) => `${s}s`,
      statusLabel: (s) => s,
    },
    "./MediaUpload": { MediaUpload: "MediaUpload" },
    "./DeleteMediaDialog": { DeleteMediaDialog: "DeleteMediaDialog" },
    "./TranscriptPanel": { TranscriptPanel: "TranscriptPanel" },
    "./HighlightPanel": { HighlightPanel: "HighlightPanel" },
    ...imports,
  });
  const Component = mod[exportName];
  return () => {
    cursor = 0;
    return Component(props);
  };
}

const sampleItems = [
  {
    id: "m1",
    workspace_id: "ws1",
    owner_user_id: "u1",
    title: "Clip One",
    source_type: "upload",
    original_filename: "clip1.mp4",
    storage_key: "media/ws1/m1.mp4",
    mime_type: "video/mp4",
    file_size_bytes: 1000,
    duration_seconds: 10,
    width: 1920,
    height: 1080,
    fps: 30,
    video_codec: "h264",
    audio_codec: "aac",
    status: "ready",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "m2",
    workspace_id: "ws1",
    owner_user_id: "u1",
    title: "Clip Two",
    source_type: "upload",
    original_filename: "clip2.mp4",
    storage_key: "media/ws1/m2.mp4",
    mime_type: "video/mp4",
    file_size_bytes: 2000,
    duration_seconds: 20,
    width: 1920,
    height: 1080,
    fps: 30,
    video_codec: "h264",
    audio_codec: "aac",
    status: "ready",
    created_at: "2026-01-02T00:00:00Z",
    updated_at: "2026-01-02T00:00:00Z",
  },
];

test("apiRequest handles 204 No Content without JSON parse error", async () => {
  const fetchCalls = [];
  const api = loadSource(
    "lib/api-client.ts",
    {},
    {
      fetch: async (url, init) => {
        fetchCalls.push({ url, method: init.method });
        return {
          ok: true,
          status: 204,
          statusText: "No Content",
          json: async () => {
            throw new Error("Should not call json() on 204");
          },
        };
      },
    }
  );
  const result = await api.apiRequest("/media/m1", { method: "DELETE" });
  assert.equal(result, undefined);
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].method, "DELETE");
  assert.ok(fetchCalls[0].url.endsWith("/media/m1"));
});

test("deleteMediaBatch uses bounded concurrency and reports partial failures", async () => {
  let active = 0;
  let maxActive = 0;
  const apiClient = {
    apiRequest: async (url, init) => {
      assert.equal(init.method, "DELETE");
      active++;
      maxActive = Math.max(maxActive, active);
      await new Promise((resolve) => setTimeout(resolve, 10));
      active--;
      if (url.endsWith("/m2") || url.endsWith("/m4")) {
        throw new Error("Server error");
      }
      return undefined;
    },
    uploadMultipart: () => {
      throw new Error("unused");
    },
  };
  const mediaApi = loadSource("modules/media/api.ts", {
    "@/lib/api-client": apiClient,
  });

  const res = await mediaApi.deleteMediaBatch(["m1", "m2", "m3", "m4", "m5", "m2"], 2);
  assert.ok(maxActive <= 2, `Expected concurrency <= 2, got ${maxActive}`);
  assert.equal(JSON.stringify(Array.from(res.succeededIds).sort()), JSON.stringify(["m1", "m3", "m5"]));
  assert.equal(
    JSON.stringify(res.failed.map((f) => f.id).sort()),
    JSON.stringify(["m2", "m4"])
  );
});

test("MediaLibrary supports selection, Select All, checkbox stopPropagation, confirm and cancel", async () => {
  const notifications = [];
  let refreshedCount = 0;
  let usageRefreshed = 0;
  const deleteCalls = [];

  const render = createHarness(
    "modules/media/MediaLibrary.tsx",
    "MediaLibrary",
    {},
    {
      "@/lib/api-client": { ApiClientError: class ApiClientError extends Error {} },
      "@/components/toast": { useToast: () => ({ notify: (n) => notifications.push(n) }) },
      "@/modules/billing/api": {
        fetchWorkspaceUsageSummary: async () => {
          usageRefreshed++;
          return { storage: { used_value: 1000, limit_value: 5000, is_unlimited: false } };
        },
      },
      "./useMediaRequest": {
        useMediaRequest: () => ({
          result: {
            status: "ready",
            data: {
              items: sampleItems,
              pagination: { page: 1, page_size: 20, total_items: 2, total_pages: 1 },
            },
          },
          refresh: () => {
            refreshedCount++;
          },
        }),
      },
      "./api": {
        listMedia: async () => ({}),
        deleteMediaBatch: async (ids) => {
          deleteCalls.push(ids);
          return { succeededIds: ids, failed: [] };
        },
      },
    }
  );

  // Initially no Delete Selected button
  let tree = render();
  const checkboxes = findAll(tree, (n) => n.type === "input" && n.props.type === "checkbox");
  assert.equal(checkboxes.length, 2);
  assert.equal(
    find(tree, (n) => n.type === "button" && textOf(n).includes("Delete Selected")),
    undefined
  );

  // Checkbox click stops propagation so it cannot trigger navigation
  let propagated = true;
  checkboxes[0].props.onClick({
    stopPropagation() {
      propagated = false;
    },
  });
  assert.equal(propagated, false);

  // Toggle first item on
  checkboxes[0].props.onChange();
  tree = render();
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Delete Selected (1)"));

  // Select All selects both displayed items
  find(tree, (n) => n.type === "button" && textOf(n) === "Select All").props.onClick();
  tree = render();
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Delete Selected (2)"));
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Deselect All"));

  // Open dialog and cancel -> no delete call
  find(tree, (n) => n.type === "button" && textOf(n) === "Delete Selected (2)").props.onClick();
  tree = render();
  let dialog = find(tree, (n) => n.type === "DeleteMediaDialog");
  assert.equal(dialog.props.open, true);
  assert.equal(dialog.props.count, 2);
  dialog.props.onCancel();
  tree = render();
  assert.equal(find(tree, (n) => n.type === "DeleteMediaDialog").props.open, false);
  assert.equal(deleteCalls.length, 0);

  // Open dialog and confirm -> deletes, clears selection, refreshes list and storage
  find(tree, (n) => n.type === "button" && textOf(n) === "Delete Selected (2)").props.onClick();
  tree = render();
  await find(tree, (n) => n.type === "DeleteMediaDialog").props.onConfirm();
  tree = render();
  assert.equal(JSON.stringify(deleteCalls), JSON.stringify([["m1", "m2"]]));
  assert.equal(refreshedCount, 1);
  assert.equal(usageRefreshed, 1);
  assert.equal(
    find(tree, (n) => n.type === "button" && textOf(n).includes("Delete Selected")),
    undefined
  );
  assert.equal(notifications[0].variant, "success");
});

test("MediaLibrary partial failure removes succeeded items and retains failed items selected", async () => {
  const notifications = [];
  const render = createHarness(
    "modules/media/MediaLibrary.tsx",
    "MediaLibrary",
    {},
    {
      "@/lib/api-client": { ApiClientError: class ApiClientError extends Error {} },
      "@/components/toast": { useToast: () => ({ notify: (n) => notifications.push(n) }) },
      "@/modules/billing/api": {
        fetchWorkspaceUsageSummary: async () => ({
          storage: { used_value: 2000, limit_value: 5000, is_unlimited: false },
        }),
      },
      "./useMediaRequest": {
        useMediaRequest: () => ({
          result: {
            status: "ready",
            data: {
              items: sampleItems,
              pagination: { page: 1, page_size: 20, total_items: 2, total_pages: 1 },
            },
          },
          refresh: () => {},
        }),
      },
      "./api": {
        listMedia: async () => ({}),
        deleteMediaBatch: async () => ({
          succeededIds: ["m1"],
          failed: [{ id: "m2", error: new Error("Failed") }],
        }),
      },
    }
  );

  let tree = render();
  find(tree, (n) => n.type === "button" && textOf(n) === "Select All").props.onClick();
  tree = render();
  find(tree, (n) => n.type === "button" && textOf(n) === "Delete Selected (2)").props.onClick();
  tree = render();
  await find(tree, (n) => n.type === "DeleteMediaDialog").props.onConfirm();
  tree = render();

  // Only m2 remains visible and selected for retry
  const remainingCheckboxes = findAll(tree, (n) => n.type === "input" && n.props.type === "checkbox");
  assert.equal(remainingCheckboxes.length, 1);
  assert.equal(remainingCheckboxes[0].props["aria-label"], "Select Clip Two");
  assert.equal(remainingCheckboxes[0].props.checked, true);
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Delete Selected (1)"));
  assert.equal(notifications[0].variant, "warning");
});

test("MediaDetails single deletion navigates back on success and stays with error on failure", async () => {
  const pushed = [];
  const notifications = [];
  let shouldFail = true;

  const render = createHarness(
    "modules/media/MediaDetails.tsx",
    "MediaDetails",
    { mediaId: "m1" },
    {
      "next/navigation": { useRouter: () => ({ push: (href) => pushed.push(href) }) },
      "@/lib/api-client": { ApiClientError: class ApiClientError extends Error {} },
      "@/components/toast": { useToast: () => ({ notify: (n) => notifications.push(n) }) },
      "./useMediaRequest": {
        useMediaRequest: () => ({
          result: { status: "ready", data: sampleItems[0] },
          refresh: () => {},
        }),
      },
      "./api": {
        getMedia: async () => sampleItems[0],
        deleteMedia: async () => {
          if (shouldFail) throw new Error("Workspace denied");
        },
      },
    }
  );

  let tree = render();
  const deleteBtn = find(tree, (n) => n.type === "button" && textOf(n) === "Delete Media");
  assert.ok(deleteBtn);

  // Failure path: stays on page and renders alert
  deleteBtn.props.onClick();
  tree = render();
  await find(tree, (n) => n.type === "DeleteMediaDialog").props.onConfirm();
  tree = render();
  assert.equal(pushed.length, 0);
  const alert = find(tree, (n) => n.props.role === "alert");
  assert.ok(alert);
  assert.match(textOf(alert), /Workspace denied/);

  // Success path: navigates back to Library
  shouldFail = false;
  find(tree, (n) => n.type === "button" && textOf(n) === "Delete Media").props.onClick();
  tree = render();
  await find(tree, (n) => n.type === "DeleteMediaDialog").props.onConfirm();
  tree = render();
  assert.deepEqual(pushed, ["/dashboard/library"]);
  assert.equal(notifications.at(-1).variant, "success");
});
