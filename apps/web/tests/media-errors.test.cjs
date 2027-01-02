const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function loadSource(file, imports = {}, globals = {}) {
  const text = fs.readFileSync(path.join(__dirname, "../src", file), "utf8");
  const { outputText } = ts.transpileModule(text, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    exports, require: (name) => imports[name], Error, process: { env: {} }, ...globals,
  }, { filename: file });
  return exports;
}

function find(node, match) {
  if (!node || typeof node !== "object") return;
  if (match(node)) return node;
  for (const child of [node.props?.children].flat(Infinity)) {
    const found = find(child, match);
    if (found) return found;
  }
}

function frontend(file, name, props, imports) {
  const values = [];
  let cursor = 0;
  const jsx = (type, attributes) => ({ type, props: attributes });
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!(index in values)) values[index] = initial;
      return [values[index], (value) => {
        values[index] = typeof value === "function" ? value(values[index]) : value;
      }];
    },
    useRef(initial) {
      return values[cursor++] ??= { current: initial };
    },
    useCallback: (callback) => callback,
    useEffect: () => {},
    useId: () => "validation-fixture",
    createContext: () => ({ Provider: "Provider" }),
  };
  const component = loadSource(file, {
    react,
    "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: "Fragment" },
    "@/components/ui": { Badge: "Badge", ButtonLink: "ButtonLink", Card: "Card", EmptyState: "EmptyState", LoadingState: "LoadingState" },
    "@/components/icons": { Icon: "Icon" },
    "./format": { formatSize: String },
    ...imports,
  })[name];

  return () => {
    cursor = 0;
    return component(props);
  };
}

const video = { name: "video.mp4", size: 42 };
const FILE_LIMIT = 500 * 1024 * 1024;
const event = { preventDefault() {} };
const fileInput = (tree) => find(tree, (node) => node.props.type === "file");
const submitButton = (tree) => find(tree, (node) => node.props.type === "submit");
const fieldset = (tree) => find(tree, (node) => node.type === "fieldset");
const fileAlert = (tree) => find(tree, (node) => node.props.id === "upload-file-error");
const uploadAlert = (tree) => find(tree, (node) => node.type === "p" && node.props.role === "alert" && node.props.id !== "upload-file-error") ?? find(tree, (node) => node.type === "div" && node.props.role === "alert");
const choose = (render, ...files) => fileInput(render()).props.onChange({ currentTarget: { files } });
const submit = (render) => find(render(), (node) => node.type === "form").props.onSubmit(event);

function transport(replies, refreshResponse) {
  const requests = [];
  const refreshes = [];
  class Request extends EventTarget {
    upload = new EventTarget();
    setRequestHeader() {}
    open(method, url) { this.method = method; this.url = url; }
    send(body) {
      requests.push({ method: this.method, url: this.url, body });
      this.reply = replies.shift();
      if (!this.reply) throw new Error("Unexpected upload request");
    }
    finish() {
      if (typeof this.reply === "string") {
        this.dispatchEvent(new Event(this.reply));
      } else {
        [this.status, this.response] = this.reply;
        this.dispatchEvent(new Event("load"));
      }
    }
    constructor() { super(); current = this; }
  }
  let current;
  const fetch = async (url) => {
    refreshes.push(url);
    return refreshResponse;
  };
  const api = loadSource("lib/api-client.ts", {}, { fetch, XMLHttpRequest: Request });
  return {
    api, requests, refreshes,
    finish: () => current.finish(),
    transferred: () => current.upload.dispatchEvent(new Event("load")),
  };
}

function uploader(queue = [], refreshResponse, onMediaChanged = () => {}) {
  const connection = transport(queue, refreshResponse);
  const notifications = [];
  const dismissed = [];
  const render = frontend("modules/media/MediaUpload.tsx", "MediaUpload", { onMediaChanged }, {
    "@/lib/api-client": connection.api,
    "@/components/toast": { useToast: () => ({
      notify: (toast) => notifications.push(toast),
      dismiss: (key) => dismissed.push(key),
    }) },
    "./api": { uploadMedia: (_input, callbacks) => connection.api.uploadMultipart("/media", {}, callbacks) },
  });
  return { render, notifications, dismissed, ...connection };
}

test("picker and drop surface unsupported files in the same persistent, associated alert", () => {
  const { render, notifications } = uploader();
  assert.equal(fileInput(render()).props.accept, undefined);
  assert.equal(fileAlert(render()).props.role, "alert");
  choose(render, { name: "document.pdf", size: 20 });
  assert.match(fileAlert(render()).props.children, /document\.pdf.*unsupported format/);
  assert.equal(notifications[0].variant, "warning");
  assert.equal(notifications[0].announce, false);
  assert.equal(submitButton(render()).props.disabled, true);
  assert.match(find(render(), (node) => node.props["aria-describedby"])?.props["aria-describedby"], /upload-file-error/);

  const zone = find(render(), (node) => node.props.onDrop);
  zone.props.onDrop({ ...event, dataTransfer: { files: [{ name: "notes.txt", size: 5 }] } });
  assert.match(fileAlert(render()).props.children, /notes\.txt.*unsupported format/);
  zone.props.onDrop({ ...event, dataTransfer: { files: [] } });
  assert.match(fileAlert(render()).props.children, /No file was dropped/);
  zone.props.onDrop({ ...event, dataTransfer: { files: [video, { name: "second.mov", size: 64 }] } });
  assert.equal(fileAlert(render()).props.children, null);
  assert.equal(submitButton(render()).props.disabled, false);
  const queueItems = find(render(), (node) => node.props["aria-label"] === "Upload queue").props.children;
  assert.equal(queueItems.length, 2);
});

test("empty and oversized files are rejected, and the exact 500 MiB boundary is allowed", () => {
  const { render } = uploader();
  choose(render, { ...video, size: 0 });
  assert.match(fileAlert(render()).props.children, /file is empty/);
  assert.equal(submitButton(render()).props.disabled, true);
  choose(render, { ...video, size: FILE_LIMIT + 1 });
  assert.match(fileAlert(render()).props.children, /exceeds the 500 MiB/);
  assert.equal(submitButton(render()).props.disabled, true);
  choose(render, { ...video, name: "video.WEBM", size: FILE_LIMIT });
  assert.equal(fileAlert(render()).props.children, null);
  assert.equal(submitButton(render()).props.disabled, false);
});

for (const refreshed of [true, false]) {
  test(`expired upload session: refresh ${refreshed ? "succeeds" : "fails"}, no upload replay`, async () => {
    const { render, finish, requests, refreshes, notifications } = uploader([[401, null]], {
      ok: refreshed, json: async () => ({ csrf_token: "renewed" }),
    });
    choose(render, video);
    const pending = submit(render);
    finish();
    await pending;
    assert.equal(requests.length, 1);
    assert.equal(refreshes.length, 1);
    assert.match(refreshes[0], /\/auth\/refresh$/);
    assert.match(uploadAlert(render()).props.children,
      refreshed ? /session was refreshed/ : /Sign in again/);
    assert.equal(notifications[0].variant, refreshed ? "info" : "warning");
    assert.equal(notifications[0].announce, false);
    assert.equal(fieldset(render()).props.disabled, false);
    assert.equal(submitButton(render()).props.disabled, false);
  });
}

test("interrupted uploads leave the form usable and recover on explicit resubmission", async () => {
  const { render, finish, transferred, requests, notifications } = uploader([
    "error", "abort", "timeout", [201, { media: { id: "recovered-id", title: "Recovered" } }],
  ]);
  choose(render, video);
  for (let attempt = 1; attempt <= 3; attempt++) {
    const pending = submit(render);
    transferred();
    assert(find(render(), (node) => node.type === "LoadingState"));
    finish();
    await pending;
    assert.match(uploadAlert(render()).props.children, /Check the Library/);
    assert.equal(fieldset(render()).props.disabled, false);
    assert.equal(submitButton(render()).props.disabled, false);
    assert.equal(find(render(), (node) => node.type === "LoadingState" || node.type === "progress"), undefined);
    assert.equal(requests.length, attempt);
  }
  const retry = submit(render);
  finish();
  await retry;
  assert.equal(requests.length, 4);
  assert.equal(submitButton(render()).props.disabled, true);
  assert.equal(find(render(), (node) => node.props.role === "status").props.children, null);
  assert.ok(find(render(), (node) => node.type === "button" && node.props.children === "Remove"));
  assert.equal(notifications[0].variant, "error");
  assert.equal(notifications[0].announce, false);
  assert.equal(notifications.at(-1).variant, "success");
  assert.match(notifications.at(-1).message, /Recovered is ready/);
  assert.equal(notifications.at(-1).action.href, "/dashboard/library/recovered-id");
});

test("FastAPI validation reaches the upload alert and a persisted probe failure refreshes page one", async () => {
  let refreshes = 0;
  let requestedPage;
  const library = frontend("modules/media/MediaLibrary.tsx", "MediaLibrary", {}, {
    "@/lib/api-client": {},
    "@/components/toast": { useToast: () => ({ notify() {} }) },
    "@/modules/billing/api": { fetchWorkspaceUsageSummary: async () => ({ storage: null }) },
    "./DeleteMediaDialog": { DeleteMediaDialog: "DeleteMediaDialog" },
    "./api": { listMedia(page) { requestedPage = page; } },
    "./MediaUpload": { MediaUpload: "MediaUpload" },
    "./useMediaRequest": { useMediaRequest(load) {
      load();
      return {
        refresh: () => refreshes++,
        result: { status: "ready", data: {
          items: [{ id: "fixture", title: "Fixture", status: "ready" }], pagination: { total_pages: 2 },
        } },
      };
    } },
    "./format": { formatSize: String, statusLabel: String, formatDate: String },
  });
  find(library(), (node) => node.props.children === "Next").props.onClick();
  const list = library();
  assert.equal(requestedPage, 2);

  const { render, finish, transferred } = uploader([
    [422, { detail: [{ loc: ["body", "title"], msg: "Too long" }] }],
    [503, { error: { code: "FFPROBE_UNAVAILABLE", message: "FFprobe unavailable", details: { media_id: "fixture" } } }],
  ], undefined, find(list, (node) => node.type === "MediaUpload").props.onMediaChanged);
  choose(render, video);
  let pending = submit(render);
  finish();
  await pending;
  assert.match(uploadAlert(render()).props.children, /title: Too long/);
  assert.equal(submitButton(render()).props.disabled, false);
  assert.equal(refreshes, 0);

  pending = submit(render);
  transferred();
  finish();
  await pending;
  assert.match(uploadAlert(render()).props.children, /FFprobe unavailable/);
  assert.equal(fieldset(render()).props.disabled, false);
  assert.equal(submitButton(render()).props.disabled, true);
  assert.equal(refreshes, 1);
  library();
  assert.equal(requestedPage, 1);
});

test("missing and malformed media responses render the not-found state", () => {
  const { ApiClientError } = transport([]).api;
  for (const status of [404, 422]) {
    const render = frontend("modules/media/MediaDetails.tsx", "MediaDetails", { mediaId: "fixture" }, {
      "next/navigation": { useRouter: () => ({ push() {} }) },
      "@/components/toast": { useToast: () => ({ notify() {} }) },
      "./DeleteMediaDialog": { DeleteMediaDialog: "DeleteMediaDialog" },
      "./TranscriptPanel": { TranscriptPanel: "TranscriptPanel" },
      "./HighlightPanel": { HighlightPanel: "HighlightPanel" },
      "@/lib/api-client": { ApiClientError },
      "./useMediaRequest": { useMediaRequest: () => ({
        result: { status: "error", error: new ApiClientError(status, { code: "FIXTURE", message: "Missing" }) },
      }) },
    });
    assert(find(render(), (node) => node.type === "EmptyState" && node.props.title === "Media not found"));
  }
});


test("global toast deduplicates, bounds the stack and skips messages already announced inline", () => {
  const render = frontend("components/toast.tsx", "ToastProvider", {}, {
    "next/link": { default: "Link" },
    "./icons": { Icon: "Icon" },
    "./toast.module.css": { default: {} },
  });
  const { notify, dismiss } = render().props.value;
  const region = () => find(render(), (node) => node.props.role === "region");
  const live = (role) => find(render(), (node) => node.props.role === role).props.children;
  const warning = { variant: "warning", title: "Bad file", message: "Choose a video", announce: false, dismissKey: "file-validation" };
  notify(warning);
  notify(warning);
  assert.equal(region().props.children.length, 1);
  assert.equal(live("alert"), undefined);
  assert.equal(live("status"), undefined);

  const success = { variant: "success", title: "Uploaded", message: "Video is ready" };
  notify({ ...success, action: { label: "View media", href: "/dashboard/library/first" } });
  notify({ ...success, action: { label: "View media", href: "/dashboard/library/latest" } });
  assert.equal(region().props.children.length, 2);
  assert.equal(region().props.children.at(-1).props.toast.action.href, "/dashboard/library/latest");
  assert.equal(live("status").props.children[0], "Uploaded");

  notify({ ...warning, message: "The file is empty" });
  dismiss("file-validation");
  assert.equal(region().props.children.length, 1);
  assert.equal(region().props.children[0].props.toast.variant, "success");

  notify({ variant: "info", title: "Info", message: "Details" });
  notify({ variant: "error", title: "Error", message: "Connection reset" });
  notify({ variant: "warning", title: "Warning", message: "Another message", announce: false });
  assert.equal(region().props.children.length, 3);
  assert.equal(region().props.children[0].props.toast.variant, "info");
  assert.equal(live("alert").props.children[0], "Error");
  assert.equal(live("status"), false);
});


test("toast timers auto-dismiss success and info; warnings and errors wait for dismissal", () => {
  const jsx = (type, props) => ({ type, props });
  let cursor = 0;
  let state = [];
  let timers = [];
  const react = {
    createContext: () => ({ Provider: "Provider" }),
    useRef: (current) => ({ current }),
    useCallback: (callback) => callback,
    useState(initial) {
      const index = cursor++;
      if (!(index in state)) state[index] = initial;
      return [state[index], (next) => {
        state[index] = typeof next === "function" ? next(state[index]) : next;
      }];
    },
    useEffect: (effect) => effect(),
  };
  const { ToastProvider } = loadSource("components/toast.tsx", {
    react,
    "react/jsx-runtime": { jsx, jsxs: jsx },
    "./icons": { Icon: "Icon" },
    "./toast.module.css": { default: {} },
    "next/link": { default: "Link" },
  }, { window: {
    setTimeout: (callback, delay) => timers.push({ callback, delay }),
    matchMedia: () => ({ matches: true }),
  } });

  const provider = () => { cursor = 0; return ToastProvider({}); };
  provider().props.value.notify({ variant: "success", title: "Done", message: "Ready" });
  const card = find(provider(), (node) => node.props.role === "region").props.children[0].type;
  for (const variant of ["success", "info", "warning", "error"]) {
    state = [];
    const removed = [];
    const toast = { id: 1, variant, title: "Status", message: "Details" };
    const render = () => {
      cursor = 0;
      timers = [];
      return card({ toast, onRemove: (id) => removed.push(id) });
    };
    const tree = render();
    if (variant === "success" || variant === "info") {
      assert.equal(timers[0].delay, 4000);
      timers[0].callback();
    } else {
      assert.equal(timers.length, 0);
      find(tree, (node) => node.props["aria-label"] === "Dismiss: Status").props.onClick();
    }
    assert.equal(render().props["data-closing"], true);
    assert.equal(timers[0].delay, 0, "Reduced motion skips the exit delay");
    timers[0].callback();
    assert.deepEqual(removed, [1]);
  }
});


test("valid picker and drop selections clear only file validation and announce readiness inline", async () => {
  const { render, notifications, dismissed, finish } = uploader([[503, { error: {
    code: "UNAVAILABLE", message: "Unrelated upload error",
  } }]]);
  const ready = () => find(render(), (node) => node.props.role === "status").props.children;
  choose(render, video);
  const pending = submit(render);
  finish();
  await pending;
  choose(render, { name: "broken.pdf", size: 1 });
  assert.match(fileAlert(render()).props.children, /unsupported format/);
  const validationKey = notifications.at(-1).dismissKey;
  choose(render, { name: "replacement.MOV", size: 100 });
  assert.equal(fileAlert(render()).props.children, null);
  assert.equal(dismissed.at(-1), validationKey);
  assert.equal(submitButton(render()).props.disabled, false);
  assert.match(ready(), /2 videos ready to upload/);
  assert(find(render(), (node) => node.props.role === "alert" && node.props.children === "Unrelated upload error"));
  assert(find(render(), (node) => node.type === "button" && Array.isArray(node.props.children) && node.props.children.includes("Add videos")));

  function drop(file) {
    find(render(), (node) => node.props.onDrop).props.onDrop({ ...event, dataTransfer: { files: [file] } });
  }
  drop({ name: "empty.mkv", size: 0 });
  assert.match(fileAlert(render()).props.children, /empty/);
  drop({ name: "recording.webm", size: 120 });
  assert.equal(fileAlert(render()).props.children, null);
  assert.equal(dismissed.at(-1), validationKey);
  assert.match(ready(), /3 videos ready to upload/);
  assert.equal(notifications.filter(({ variant }) => variant === "success").length, 0);

  find(render(), (node) => node.type === "button" && node.props["aria-label"] === "Remove recording.webm").props.onClick();
  assert.match(ready(), /2 videos ready to upload/);
  find(render(), (node) => node.type === "button" && node.props.children === "Clear list").props.onClick();
  assert.equal(ready(), null);
  assert.equal(submitButton(render()).props.disabled, true);
});
