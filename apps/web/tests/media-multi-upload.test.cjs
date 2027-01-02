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
      Math,
      encodeURIComponent,
      process: { env: {} },
      ...globals,
    },
    { filename: file },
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
  if (typeof node === "object" && node.props?.children != null) return textOf(node.props.children);
  return "";
}

class ApiClientError extends Error {
  constructor(statusCode, detail) {
    super(detail.message);
    this.statusCode = statusCode;
    this.detail = detail;
    this.name = "ApiClientError";
  }
}

function createUploaderHarness(uploadHandler, onMediaChanged = () => {}) {
  const values = [];
  let cursor = 0;
  const notifications = [];
  const dismissed = [];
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
    useId: () => "multi-upload-test",
  };
  const mod = loadSource("modules/media/MediaUpload.tsx", {
    react,
    "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: "Fragment" },
    "@/components/ui": { Badge: "Badge", Card: "Card", LoadingState: "LoadingState" },
    "@/components/icons": { Icon: "Icon" },
    "@/lib/api-client": { ApiClientError },
    "@/components/toast": {
      useToast: () => ({
        notify: (t) => notifications.push(t),
        dismiss: (k) => dismissed.push(k),
      }),
    },
    "./format": { formatSize: (n) => `${n} B` },
    "./api": { uploadMedia: uploadHandler },
  });
  const render = () => {
    cursor = 0;
    return mod.MediaUpload({ onMediaChanged });
  };
  return { render, notifications, dismissed };
}

const preventEvent = { preventDefault() {} };

function selectViaPicker(render, files) {
  const input = find(render(), (n) => n.props.type === "file");
  input.props.onChange({ currentTarget: { files, value: "selected" } });
}

function selectViaDrop(render, files) {
  const zone = find(render(), (n) => typeof n.props.onDrop === "function");
  zone.props.onDrop({ ...preventEvent, dataTransfer: { files } });
}

function submitForm(render) {
  return find(render(), (n) => n.type === "form").props.onSubmit(preventEvent);
}

test("multi-file picker sets multiple attribute and defaults titles to filename without extension", async () => {
  const uploaded = [];
  let refreshes = 0;
  const { render } = createUploaderHarness(
    async ({ file, title }, callbacks) => {
      callbacks.onProgress(50, 100);
      callbacks.onTransferComplete();
      uploaded.push({ name: file.name, title });
      return { media: { id: `id-${file.name}`, title } };
    },
    () => refreshes++,
  );

  const input = find(render(), (n) => n.props.type === "file");
  assert.equal(input.props.multiple, true);

  selectViaPicker(render, [
    { name: "intro.clip.mp4", size: 100, lastModified: 1 },
    { name: "highlight.WEBM", size: 200, lastModified: 2 },
  ]);

  let tree = render();
  // Single optional title input is replaced with multi-file helper copy
  assert.equal(find(tree, (n) => n.type === "input" && n.props.maxLength === 200), undefined);
  assert.match(textOf(tree), /filename without extension/i);

  const rows = findAll(tree, (n) => n.type === "li");
  assert.equal(rows.length, 2);
  assert.match(textOf(rows[0]), /intro\.clip\.mp4/);
  assert.match(textOf(rows[1]), /highlight\.WEBM/);

  await submitForm(render);
  assert.deepEqual(uploaded, [
    { name: "intro.clip.mp4", title: "intro.clip" },
    { name: "highlight.WEBM", title: "highlight" },
  ]);
  assert.equal(refreshes, 1);
});

test("single-file upload preserves optional custom title", async () => {
  const uploaded = [];
  let refreshes = 0;
  const { render, notifications } = createUploaderHarness(
    async ({ file, title }, callbacks) => {
      callbacks.onProgress(100, 100);
      uploaded.push({ name: file.name, title });
      return { media: { id: "single-1", title } };
    },
    () => refreshes++,
  );

  selectViaDrop(render, [{ name: "stream.mov", size: 512, lastModified: 1 }]);
  let tree = render();
  const titleInput = find(tree, (n) => n.type === "input" && n.props.maxLength === 200);
  assert.ok(titleInput, "Single upload should preserve optional title field");
  titleInput.props.onChange({ target: { value: "My Custom Stream" } });

  await submitForm(render);
  assert.deepEqual(uploaded, [{ name: "stream.mov", title: "My Custom Stream" }]);
  assert.equal(refreshes, 1);
  assert.equal(notifications.at(-1).variant, "success");
  assert.equal(notifications.at(-1).action.href, "/dashboard/library/single-1");
});

test("removing queued files before upload skips removed files", async () => {
  const uploaded = [];
  const { render } = createUploaderHarness(async ({ file, title }) => {
    uploaded.push(file.name);
    return { media: { id: file.name, title } };
  });

  selectViaDrop(render, [
    { name: "a.mp4", size: 10, lastModified: 1 },
    { name: "b.mkv", size: 20, lastModified: 2 },
    { name: "c.webm", size: 30, lastModified: 3 },
  ]);

  let tree = render();
  find(tree, (n) => n.type === "button" && n.props["aria-label"] === "Remove b.mkv").props.onClick();
  tree = render();
  assert.equal(findAll(tree, (n) => n.type === "li").length, 2);

  await submitForm(render);
  assert.deepEqual(uploaded, ["a.mp4", "c.webm"]);
});

test("enforces maximum 2 simultaneous uploads and refreshes library once after batch", async () => {
  let active = 0;
  let maxActive = 0;
  let refreshes = 0;
  const resolvers = [];

  const { render } = createUploaderHarness(
    ({ file, title }) =>
      new Promise((resolve) => {
        active += 1;
        maxActive = Math.max(maxActive, active);
        resolvers.push(() => {
          active -= 1;
          resolve({ media: { id: file.name, title } });
        });
      }),
    () => refreshes++,
  );

  selectViaPicker(render, [
    { name: "one.mp4", size: 10, lastModified: 1 },
    { name: "two.mp4", size: 10, lastModified: 2 },
    { name: "three.mp4", size: 10, lastModified: 3 },
    { name: "four.mp4", size: 10, lastModified: 4 },
  ]);

  const batchPromise = submitForm(render);
  // Duplicate submit while running must be ignored
  await submitForm(render);

  assert.equal(active, 2, "Only 2 uploads should start concurrently");
  assert.equal(maxActive, 2);
  assert.equal(refreshes, 0, "Library must not refresh until batch completes");

  // Resolve first 2 -> next 2 should start
  resolvers.shift()();
  resolvers.shift()();
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(active, 2);
  assert.equal(maxActive, 2);

  // Resolve remaining 2
  while (resolvers.length > 0) resolvers.shift()();
  await batchPromise;

  assert.equal(maxActive, 2);
  assert.equal(refreshes, 1, "Library must refresh exactly once after batch");
});

test("partial success keeps succeeded files completed and retries only failed files", async () => {
  const attempts = [];
  let failSecond = true;
  let refreshes = 0;

  const { render, notifications } = createUploaderHarness(
    async ({ file, title }) => {
      attempts.push(file.name);
      if (file.name === "fail.mp4" && failSecond) {
        throw new Error("Network reset");
      }
      return { media: { id: `id-${file.name}`, title } };
    },
    () => refreshes++,
  );

  selectViaDrop(render, [
    { name: "ok.mp4", size: 10, lastModified: 1 },
    { name: "fail.mp4", size: 20, lastModified: 2 },
  ]);

  await submitForm(render);
  assert.deepEqual(attempts, ["ok.mp4", "fail.mp4"]);
  assert.equal(refreshes, 1);
  assert.equal(notifications.at(-1).variant, "warning");

  let tree = render();
  const retryButton = find(tree, (n) => n.type === "button" && textOf(n).includes("Retry failed (1)"));
  assert.ok(retryButton, "Retry failed button should be visible after partial failure");

  // Retry succeeds; ok.mp4 must NOT be re-uploaded
  failSecond = false;
  attempts.length = 0;
  await retryButton.props.onClick();

  assert.deepEqual(attempts, ["fail.mp4"]);
  assert.equal(refreshes, 2);
  assert.equal(notifications.at(-1).variant, "success");
});

test("displays clear per-file errors for QUOTA_EXCEEDED and UPLOAD_TOO_LARGE", async () => {
  let refreshes = 0;
  const { render } = createUploaderHarness(
    async ({ file }) => {
      if (file.name === "quota.mp4") {
        throw new ApiClientError(402, {
          code: "QUOTA_EXCEEDED",
          message: "Upload exceeds workspace storage limit for plan 'Free'.",
        });
      }
      throw new ApiClientError(413, {
        code: "UPLOAD_TOO_LARGE",
        message: "Upload exceeds maximum allowed size of 524288000 bytes.",
      });
    },
    () => refreshes++,
  );

  selectViaDrop(render, [
    { name: "quota.mp4", size: 100, lastModified: 1 },
    { name: "huge.mov", size: 200, lastModified: 2 },
  ]);

  await submitForm(render);
  assert.equal(refreshes, 0);

  const rows = findAll(render(), (n) => n.type === "li");
  assert.match(textOf(rows[0]), /workspace storage limit/i);
  assert.match(textOf(rows[1]), /maximum allowed size/i);
});
