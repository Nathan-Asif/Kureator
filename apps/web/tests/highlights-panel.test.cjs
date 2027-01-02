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

function createHighlightHarness(props, imports = {}) {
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

  const mod = loadSource(
    "modules/media/HighlightPanel.tsx",
    {
      react,
      "react/jsx-runtime": {
        jsx: (type, props) => ({ type, props }),
        jsxs: (type, props) => ({ type, props }),
        Fragment: "Fragment",
      },
      "@/components/ui": { Badge: "Badge", Card: "Card" },
      "@/lib/api-client": { ApiClientError },
      "./format": {
        formatDuration: (s) => `${Math.round(s)}s`,
        formatTimestamp: (s) => {
          const safe = Math.max(0, Math.floor(s));
          return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
        },
        statusLabel: (s) => s,
      },
      "./api": imports.api,
    },
    { setInterval: (fn) => { intervals.push(fn); return intervals.length; }, clearInterval: () => {} }
  );
  const Component = mod.HighlightPanel;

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
  highlights_count: 0,
  job: null,
};

const candidate = {
  id: "h1",
  media_id: "m1",
  transcript_id: "t1",
  workspace_id: "w1",
  start_seconds: 65,
  end_seconds: 93,
  score: 0.8125,
  rank: 1,
  explanation: "Baseline heuristic score 0.81 (baseline_heuristic_v1): strong opening hook.",
  scoring_method: "baseline_heuristic_v1",
  features_json: {},
  created_at: "2026-01-02T10:00:00Z",
  updated_at: "2026-01-02T10:00:00Z",
};

const completedState = {
  ...baseState,
  highlights_count: 1,
  job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.generate_highlights", state: "succeeded", progress: 100 },
};

test("HighlightPanel blocks generation until a transcript is ready", async () => {
  const harness = createHighlightHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => ({ ...baseState, transcript_ready: false }),
        listHighlights: async () => ({ items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } }),
        startHighlightGeneration: async () => ({}),
      },
    }
  );
  const tree = await harness.render();
  const button = find(tree, (n) => n.type === "button" && textOf(n) === "Generate Highlights");
  assert.ok(button);
  assert.equal(button.props.disabled, true);
  assert.match(textOf(tree), /Generate a transcript first/);
  assert.equal(textOf(tree.props.action), "Needs transcript");
});

test("HighlightPanel starts generation, shows queued/running progress, then renders ranked suggestions", async () => {
  let generation = baseState;
  let highlights = { items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } };
  const startCalls = [];
  const harness = createHighlightHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => generation,
        listHighlights: async () => highlights,
        startHighlightGeneration: async (mediaId) => {
          startCalls.push(mediaId);
          generation = {
            ...baseState,
            active: true,
            job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.generate_highlights", state: "queued", progress: 0 },
          };
          return { media_id: "m1", job: generation.job };
        },
      },
    }
  );

  let tree = await harness.render();
  await find(tree, (n) => n.type === "button" && textOf(n) === "Generate Highlights").props.onClick();
  tree = await harness.render();
  assert.deepEqual(startCalls, ["m1"]);
  assert.match(textOf(tree), /Queued for highlight generation… 0%/);
  assert.ok(harness.intervals.length >= 1);

  generation = {
    ...baseState,
    active: true,
    job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.generate_highlights", state: "running", progress: 60 },
  };
  await harness.intervals.at(-1)();
  tree = await harness.render();
  assert.match(textOf(tree), /Ranking highlight suggestions… 60%/);
  const progress = find(tree, (n) => n.props.role === "progressbar");
  assert.ok(progress);
  assert.equal(progress.props["aria-valuenow"], 60);

  generation = completedState;
  highlights = { items: [candidate], pagination: { page: 1, page_size: 50, total_items: 1, total_pages: 1 } };
  await harness.intervals.at(-1)();
  tree = await harness.render();
  const items = findAll(tree, (n) => n.type === "li");
  assert.equal(items.length, 1);
  assert.match(textOf(items[0]), /#1/);
  assert.match(textOf(items[0]), /1:05 – 1:33/);
  assert.match(textOf(items[0]), /28s/);
  assert.match(textOf(items[0]), /Score 0\.81/);
  assert.match(textOf(items[0]), /Baseline heuristic/);
  assert.match(textOf(items[0]), /strong opening hook/);
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Regenerate Highlights"));
  assert.match(textOf(tree), /not trained ML predictions/);
});

test("HighlightPanel shows an empty state when no usable highlights exist", async () => {
  const harness = createHighlightHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => completedState,
        listHighlights: async () => ({ items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } }),
        startHighlightGeneration: async () => ({}),
      },
    }
  );
  const tree = await harness.render();
  assert.match(textOf(tree), /No usable highlights were found/);
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Generate Highlights"));
});

test("HighlightPanel shows failure state and retries", async () => {
  let generation = {
    ...baseState,
    job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.generate_highlights", state: "failed", progress: 100, error_message: "Transcript missing" },
  };
  const startCalls = [];
  const harness = createHighlightHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => generation,
        listHighlights: async () => ({ items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } }),
        startHighlightGeneration: async () => {
          startCalls.push("start");
          generation = baseState;
          return { media_id: "m1", job: { id: "j2", state: "queued" } };
        },
      },
    }
  );
  let tree = await harness.render();
  assert.match(textOf(find(tree, (n) => n.props.role === "alert")), /Transcript missing/);
  await find(tree, (n) => n.type === "button" && textOf(n) === "Retry highlight generation").props.onClick();
  tree = await harness.render();
  assert.deepEqual(startCalls, ["start"]);
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Generate Highlights"));
});

test("HighlightPanel surfaces start errors and loads with retry", async () => {
  let failLoad = true;
  const readyHarness = createHighlightHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => baseState,
        listHighlights: async () => ({ items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } }),
        startHighlightGeneration: async () => {
          throw new readyHarness.ApiClientError(402, {
            code: "QUOTA_EXCEEDED",
            message: "Workspace quota exceeded for 'processing_minutes_monthly'.",
          });
        },
      },
    }
  );
  let tree = await readyHarness.render();
  await find(tree, (n) => n.type === "button" && textOf(n) === "Generate Highlights").props.onClick();
  tree = await readyHarness.render();
  assert.match(textOf(find(tree, (n) => n.props.role === "alert")), /quota exceeded/i);

  const errorHarness = createHighlightHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getHighlightGeneration: async () => {
          if (failLoad) throw new Error("Network down");
          return baseState;
        },
        listHighlights: async () => ({ items: [], pagination: { page: 1, page_size: 50, total_items: 0, total_pages: 0 } }),
        startHighlightGeneration: async () => ({}),
      },
    }
  );
  tree = await errorHarness.render();
  assert.match(textOf(find(tree, (n) => n.props.role === "alert")), /Network down/);
  failLoad = false;
  await find(tree, (n) => n.type === "button" && textOf(n) === "Retry").props.onClick();
  tree = await errorHarness.render();
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Generate Highlights"));
});
