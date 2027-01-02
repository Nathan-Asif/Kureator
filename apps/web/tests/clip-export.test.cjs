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
      AbortController,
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
  for (const child of [node.props?.children].flat(Infinity)) {
    const found = find(child, match);
    if (found) return found;
  }
  return undefined;
}

function findAll(node, match, out = []) {
  if (!node || typeof node !== "object") return out;
  if (match(node)) out.push(node);
  for (const child of [node.props?.children].flat(Infinity)) {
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

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

function createHarness(componentFile, componentName, props, imports = {}, extraUi = {}) {
  const stateSlots = { values: [], cursor: 0 };
  const refSlots = { values: [], cursor: 0 };
  const callbackSlots = { values: [], cursor: 0 };
  const effectSlots = { values: [], cursor: 0 };
  let dirty = true;
  const intervals = [];

  function depsEqual(a, b) {
    if (!a || !b || a.length !== b.length) return false;
    return a.every((value, index) => Object.is(value, b[index]));
  }

  const react = {
    useState(initial) {
      const index = stateSlots.cursor++;
      if (!(index in stateSlots.values)) {
        stateSlots.values[index] = typeof initial === "function" ? initial() : initial;
      }
      return [
        stateSlots.values[index],
        (next) => {
          const value = typeof next === "function" ? next(stateSlots.values[index]) : next;
          if (!Object.is(value, stateSlots.values[index])) dirty = true;
          stateSlots.values[index] = value;
        },
      ];
    },
    useRef(initial) {
      const index = refSlots.cursor++;
      if (!(index in refSlots.values)) refSlots.values[index] = { current: initial };
      return refSlots.values[index];
    },
    useCallback(fn, deps) {
      const index = callbackSlots.cursor++;
      const existing = callbackSlots.values[index];
      if (existing && depsEqual(existing.deps, deps)) return existing.fn;
      callbackSlots.values[index] = { fn, deps };
      return fn;
    },
    useEffect(effect, deps) {
      const index = effectSlots.cursor++;
      const existing = effectSlots.values[index];
      if (!existing || !depsEqual(existing.deps, deps)) {
        if (existing?.cleanup) existing.cleanup();
        effectSlots.values[index] = { deps, cleanup: undefined, effect, pending: true };
        dirty = true;
      }
    },
  };

  const { ApiClientError } = loadSource("lib/api-client.ts", {}, {
    fetch: async () => ({ ok: true, json: async () => ({}) }),
  });

  const format = {
    formatDuration: (s) => `${Math.round(s)}s`,
    formatTimestamp: (s) => {
      const safe = Math.max(0, Math.floor(s));
      return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
    },
    formatDate: () => "Jan 2, 2027",
    statusLabel: (s) => s,
  };

  const mod = loadSource(
    componentFile,
    {
      react,
      "react/jsx-runtime": {
        jsx: (type, props) => ({ type, props }),
        jsxs: (type, props) => ({ type, props }),
        Fragment: "Fragment",
      },
      "@/components/ui": {
        Badge: "Badge",
        Card: "Card",
        EmptyState: "EmptyState",
        LoadingState: "LoadingState",
        ...extraUi,
      },
      "@/lib/api-client": { ApiClientError },
      "@/modules/media/api": imports.mediaApi,
      "@/modules/media/format": format,
      "./format": format,
      "./api": imports.api,
    },
    { setInterval: (fn) => { intervals.push(fn); return intervals.length; }, clearInterval: () => {} }
  );
  const Component = mod[componentName];

  async function render() {
    for (let pass = 0; pass < 10; pass++) {
      dirty = false;
      stateSlots.cursor = 0;
      refSlots.cursor = 0;
      callbackSlots.cursor = 0;
      effectSlots.cursor = 0;
      const tree = Component(props);
      for (const slot of Object.values(effectSlots.values)) {
        if (slot.pending) {
          slot.pending = false;
          slot.cleanup = slot.effect();
        }
      }
      await tick();
      if (!dirty) return tree;
    }
    return Component(props);
  }

  return { render, intervals, ApiClientError };
}

const baseState = {
  media_id: "m1",
  active: false,
  transcript_ready: true,
  highlights_count: 1,
  job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.generate_highlights", state: "succeeded", progress: 100 },
};

const candidate = {
  id: "h1",
  media_id: "m1",
  transcript_id: "t1",
  workspace_id: "w1",
  start_seconds: 10,
  end_seconds: 25,
  score: 0.8125,
  rank: 1,
  explanation: "Baseline heuristic score 0.81 (baseline_heuristic_v1): strong hook.",
  scoring_method: "baseline_heuristic_v1",
  features_json: {},
  created_at: "2026-01-02T10:00:00Z",
  updated_at: "2026-01-02T10:00:00Z",
};

function clip(overrides = {}) {
  return {
    id: "c1",
    workspace_id: "w1",
    media_id: "m1",
    highlight_candidate_id: "h1",
    render_job_id: "j2",
    title: "My Export",
    start_seconds: 10,
    end_seconds: 25,
    storage_key: null,
    width: 1280,
    height: 720,
    duration_seconds: 15,
    status: "queued",
    error_message: null,
    render_config_json: { watermark: true, resolution: "720p" },
    created_at: "2026-01-02T10:00:00Z",
    updated_at: "2026-01-02T10:00:00Z",
    ...overrides,
  };
}

const emptyClips = { items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } };

test("HighlightPanel exports a ranked highlight, polls states, and downloads completed MP4", async () => {
  let clips = emptyClips;
  const exportCalls = [];
  const downloadCalls = [];
  let resolveExport;
  const harness = createHarness(
    "modules/media/HighlightPanel.tsx",
    "HighlightPanel",
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => baseState,
        listHighlights: async () => ({ items: [candidate], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } }),
        listClips: async () => clips,
        startHighlightGeneration: async () => ({}),
        exportHighlightClip: (id) => {
          exportCalls.push(id);
          return new Promise((resolve) => {
            resolveExport = () => {
              clips = { items: [clip()], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } };
              resolve({ clip: clip(), job: { id: "j2", state: "queued" } });
            };
          });
        },
        downloadClipFile: async (id, name) => {
          downloadCalls.push([id, name]);
        },
      },
    }
  );

  let tree = await harness.render();
  const exportButton = find(tree, (n) => n.type === "button" && textOf(n) === "Export Clip");
  assert.ok(exportButton);

  const click = exportButton.props.onClick();
  tree = await harness.render();
  // Duplicate submission is blocked while the request is pending.
  const pendingButton = find(tree, (n) => n.type === "button" && textOf(n) === "Starting…");
  assert.ok(pendingButton);
  assert.equal(pendingButton.props.disabled, true);
  await pendingButton.props.onClick();
  assert.deepEqual(exportCalls, ["h1"]);

  resolveExport();
  await click;
  tree = await harness.render();
  assert.match(textOf(tree), /Queued/);
  assert.match(textOf(tree), /Export queued for background rendering/);
  assert.ok(harness.intervals.length >= 1);

  // Worker moves to rendering.
  clips = { items: [clip({ status: "rendering" })], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } };
  await harness.intervals.at(-1)();
  tree = await harness.render();
  assert.match(textOf(tree), /Rendering/);

  // Worker completes: Download MP4 appears and triggers secure download.
  clips = { items: [clip({ status: "ready", storage_key: "clips/w1/c1.mp4" })], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } };
  await harness.intervals.at(-1)();
  tree = await harness.render();
  assert.match(textOf(tree), /Completed/);
  const downloadButton = find(tree, (n) => n.type === "button" && textOf(n) === "Download MP4");
  assert.ok(downloadButton);
  await downloadButton.props.onClick();
  tree = await harness.render();
  assert.deepEqual(downloadCalls, [["c1", "My Export"]]);
  assert.equal(textOf(tree).includes("Download MP4"), true);
});

test("HighlightPanel shows clear export quota errors and keeps candidates intact", async () => {
  const harness = createHarness(
    "modules/media/HighlightPanel.tsx",
    "HighlightPanel",
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => baseState,
        listHighlights: async () => ({ items: [candidate], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } }),
        listClips: async () => emptyClips,
        startHighlightGeneration: async () => ({}),
        exportHighlightClip: async () => {
          throw new harness.ApiClientError(402, {
            code: "QUOTA_EXCEEDED",
            message: "Workspace quota exceeded for 'clip_exports_monthly'.",
          });
        },
        downloadClipFile: async () => {},
      },
    }
  );
  let tree = await harness.render();
  const exportButton = find(tree, (n) => n.type === "button" && textOf(n) === "Export Clip");
  await exportButton.props.onClick();
  tree = await harness.render();
  const alert = find(tree, (n) => n.props.role === "alert");
  assert.ok(alert);
  assert.match(textOf(alert), /Export quota reached/);
  assert.match(textOf(alert), /clip_exports_monthly/);
  assert.match(textOf(alert), /Upgrade your plan/);
});

test("HighlightPanel shows failed export state and retries", async () => {
  let clips = { items: [clip({ status: "failed", error_message: "FFmpeg render failed" })], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } };
  let exportCalls = 0;
  const harness = createHarness(
    "modules/media/HighlightPanel.tsx",
    "HighlightPanel",
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => baseState,
        listHighlights: async () => ({ items: [candidate], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } }),
        listClips: async () => clips,
        startHighlightGeneration: async () => ({}),
        exportHighlightClip: async () => {
          exportCalls += 1;
          clips = emptyClips;
          return { clip: clip({ status: "queued" }), job: { id: "j3", state: "queued" } };
        },
        downloadClipFile: async () => {},
      },
    }
  );
  let tree = await harness.render();
  assert.match(textOf(tree), /Failed/);
  assert.match(textOf(tree), /FFmpeg render failed/);
  const retry = find(tree, (n) => n.type === "button" && textOf(n) === "Retry Export");
  assert.ok(retry);
  await retry.props.onClick();
  tree = await harness.render();
  assert.equal(exportCalls, 1);
});

test("ClipsStudio lists exported clips with source video, duration, status, and download", async () => {
  const downloadCalls = [];
  const harness = createHarness(
    "modules/clips/ClipsStudio.tsx",
    "ClipsStudio",
    {},
    {
      mediaApi: {
        listClips: async () => ({
          items: [
            clip({ status: "ready", storage_key: "clips/w1/c1.mp4" }),
            clip({ id: "c2", status: "rendering", title: "Second Export", highlight_candidate_id: "h2" }),
          ],
          pagination: { page: 1, page_size: 50, total_items: 2, total_pages: 1 },
        }),
        listMedia: async () => ({
          items: [{ id: "m1", title: "Creator Livestream" }],
          pagination: { page: 1, page_size: 100, total_items: 1, total_pages: 1 },
        }),
        downloadClipFile: async (id, name) => downloadCalls.push([id, name]),
      },
    }
  );
  const tree = await harness.render();
  const items = findAll(tree, (n) => n.type === "li");
  assert.equal(items.length, 2);
  assert.match(textOf(items[0]), /Completed/);
  assert.match(textOf(items[0]), /Creator Livestream/);
  assert.match(textOf(items[0]), /15s/);
  assert.match(textOf(items[0]), /Kureator watermark/);
  assert.match(textOf(items[1]), /Rendering/);
  const downloadButton = find(items[0], (n) => n.type === "button" && textOf(n) === "Download MP4");
  assert.ok(downloadButton);
  await downloadButton.props.onClick();
  assert.deepEqual(downloadCalls, [["c1", "My Export"]]);
});
