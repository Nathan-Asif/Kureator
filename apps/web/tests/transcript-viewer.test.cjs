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

function createTranscriptHarness(props, imports = {}) {
  const stateSlots = { values: [], cursor: 0 };
  const refSlots = { values: [], cursor: 0 };
  const callbackSlots = { values: [], cursor: 0 };
  const effectSlots = { values: [], cursor: 0 };
  let dirty = true;
  const intervals = [];
  const cleared = [];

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

  const { ApiClientError } = (() => {
    const api = loadSource("lib/api-client.ts", {}, { fetch: async () => ({ ok: true, json: async () => ({}) }) });
    return api;
  })();

  const mod = loadSource("modules/media/TranscriptPanel.tsx", {
    react,
    "react/jsx-runtime": { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }), Fragment: "Fragment" },
    "@/components/ui": { Badge: "Badge", Card: "Card" },
    "@/lib/api-client": { ApiClientError },
    "./format": {
      formatDate: (v) => `date:${v}`,
      formatTimestamp: (s) => {
        const safe = Math.max(0, Math.floor(s));
        return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
      },
      statusLabel: (s) => s,
    },
    "./api": imports.api,
    },
    { setInterval: (fn) => { intervals.push(fn); return intervals.length; }, clearInterval: (id) => cleared.push(id) }
  );
  const Component = mod.TranscriptPanel;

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

  function intervalsValid() {
    return intervals.length;
  }

  return { render, intervals, cleared, ApiClientError, intervalsValid };
}

const baseState = { media_id: "m1", active: false, job: null, transcript: null };

const readyState = {
  media_id: "m1",
  active: false,
  job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.transcribe", state: "succeeded", progress: 100 },
  transcript: {
    id: "t1",
    media_id: "m1",
    workspace_id: "w1",
    language: "en",
    full_text: "Hello world Second line",
    model_size: "base",
    provider: "faster-whisper",
    processing_duration_ms: 1250,
    status: "ready",
    completed_at: "2026-01-02T10:00:00Z",
    created_at: "2026-01-02T09:59:00Z",
    updated_at: "2026-01-02T10:00:00Z",
    segments: [
      { id: "s1", transcript_id: "t1", sequence_number: 0, start_seconds: 0, end_seconds: 2.5, text: "Hello world" },
      { id: "s2", transcript_id: "t1", sequence_number: 1, start_seconds: 2.5, end_seconds: 4, text: "Second line" },
    ],
  },
};

test("TranscriptPanel starts transcription and shows progress while polling", async () => {
  let current = baseState;
  const startCalls = [];
  const harness = createTranscriptHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getTranscription: async () => current,
        startTranscription: async (mediaId, force) => {
          startCalls.push([mediaId, force]);
          current = {
            media_id: "m1",
            active: true,
            job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.transcribe", state: "running", progress: 40 },
            transcript: { id: "t1", media_id: "m1", workspace_id: "w1", full_text: "", status: "processing", segments: [] },
          };
          return { media_id: "m1", job: current.job };
        },
      },
    }
  );

  let tree = await harness.render();
  const generate = find(tree, (n) => n.type === "button" && textOf(n) === "Generate Transcript");
  assert.ok(generate);
  assert.equal(generate.props.disabled, false);

  await generate.props.onClick();
  tree = await harness.render();
  assert.deepEqual(startCalls, [["m1", false]]);
  const progress = find(tree, (n) => n.props.role === "progressbar");
  assert.ok(progress);
  assert.equal(progress.props["aria-valuenow"], 40);
  assert.match(textOf(tree), /Transcribing audio… 40%/);
  assert.equal(find(tree, (n) => n.type === "button" && textOf(n) === "Generate Transcript"), undefined);
  assert.ok(harness.intervals.length >= 1, "polling interval registered while active");

  // Polling picks up the completed transcript.
  current = readyState;
  await harness.intervals.at(-1)();
  tree = await harness.render();
  const items = findAll(tree, (n) => n.type === "li");
  assert.equal(items.length, 2);
  assert.match(textOf(items[0]), /0:00 – 0:02.*Hello world/);
  assert.match(textOf(items[1]), /0:02 – 0:04.*Second line/);
  assert.match(textOf(tree), /faster-whisper/);
  assert.match(textOf(tree), /base/);
  assert.match(textOf(tree), /1\.3 s/);
  assert.match(textOf(tree), /Completed date:2026-01-02T10:00:00Z/);
});

test("TranscriptPanel shows failure reason and retries with force", async () => {
  let current = {
    media_id: "m1",
    active: false,
    job: { id: "j1", media_id: "m1", workspace_id: "w1", job_type: "media.transcribe", state: "failed", progress: 100, error_message: "model crashed" },
    transcript: { id: "t1", media_id: "m1", workspace_id: "w1", full_text: "", status: "failed", error_message: "model crashed", segments: [] },
  };
  const startCalls = [];
  const harness = createTranscriptHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getTranscription: async () => current,
        startTranscription: async (mediaId, force) => {
          startCalls.push([mediaId, force]);
          current = baseState;
          return { media_id: "m1", job: { id: "j2", state: "queued" } };
        },
      },
    }
  );

  let tree = await harness.render();
  const alert = find(tree, (n) => n.props.role === "alert");
  assert.ok(alert);
  assert.match(textOf(alert), /model crashed/);
  const retry = find(tree, (n) => n.type === "button" && textOf(n) === "Retry transcription");
  assert.ok(retry);
  await retry.props.onClick();
  tree = await harness.render();
  assert.deepEqual(startCalls, [["m1", true]]);
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Generate Transcript"));
});

test("TranscriptPanel surfaces quota and start errors and disables start for unready media", async () => {
  const harness = createTranscriptHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getTranscription: async () => baseState,
        startTranscription: async () => {
          throw new harness.ApiClientError(402, { code: "QUOTA_EXCEEDED", message: "Workspace quota exceeded for 'processing_minutes_monthly'." });
        },
      },
    }
  );

  let tree = await harness.render();
  await find(tree, (n) => n.type === "button" && textOf(n) === "Generate Transcript").props.onClick();
  tree = await harness.render();
  const alert = find(tree, (n) => n.props.role === "alert");
  assert.ok(alert);
  assert.match(textOf(alert), /quota exceeded/i);

  const unready = createTranscriptHarness(
    { mediaId: "m1", mediaStatus: "processing" },
    { api: { getTranscription: async () => baseState, startTranscription: async () => ({}) } }
  );
  const unreadyTree = await unready.render();
  const button = find(unreadyTree, (n) => n.type === "button" && textOf(n) === "Generate Transcript");
  assert.equal(button.props.disabled, true);
  assert.match(textOf(unreadyTree), /available when the video is ready/);
});

test("TranscriptPanel shows loading and load error states with retry", async () => {
  let fail = true;
  const harness = createTranscriptHarness(
    { mediaId: "m1", mediaStatus: "ready" },
    {
      api: {
        getTranscription: async () => {
          if (fail) throw new Error("Network down");
          return baseState;
        },
        startTranscription: async () => ({}),
      },
    }
  );

  let tree = await harness.render();
  const alert = find(tree, (n) => n.props.role === "alert");
  assert.ok(alert);
  assert.match(textOf(alert), /Network down/);
  fail = false;
  await find(tree, (n) => n.type === "button" && textOf(n) === "Retry").props.onClick();
  tree = await harness.render();
  assert.ok(find(tree, (n) => n.type === "button" && textOf(n) === "Generate Transcript"));
});
