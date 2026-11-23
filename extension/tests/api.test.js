// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const { normalizeServerUrl, createClient, createFileSource, handleMessage, readSubs, ApiError, DEFAULT_SERVER_URL } = require("../api.js");

const VID = "6FkRvTtUc-o";

function jsonResponse(status, body) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

/** fetch giả: ghi lại các lần gọi, trả theo bảng `routes` (key "METHOD path"). */
function fakeFetch(routes) {
  const calls = [];
  const fn = async (url, init = {}) => {
    const u = new URL(url);
    const key = `${init.method || "GET"} ${u.pathname}`;
    calls.push({ url, key, body: init.body ? JSON.parse(init.body) : undefined });
    const handler = routes[key];
    if (!handler) return jsonResponse(404, { detail: "Not Found" });
    return handler();
  };
  fn.calls = calls;
  return fn;
}

const networkDown = async () => {
  throw new TypeError("Failed to fetch");
};

function client(fetch, serverUrl = DEFAULT_SERVER_URL, extra = {}) {
  return createClient({ fetch, getServerUrl: async () => serverUrl, ...extra });
}

test("normalizeServerUrl nhận loopback và chuẩn hoá về origin", () => {
  assert.equal(normalizeServerUrl("http://127.0.0.1:8765"), "http://127.0.0.1:8765");
  assert.equal(normalizeServerUrl("  http://127.0.0.1:8765/  "), "http://127.0.0.1:8765");
  assert.equal(normalizeServerUrl("http://localhost:9000"), "http://localhost:9000");
  assert.equal(normalizeServerUrl("http://LOCALHOST:9000"), "http://localhost:9000");
  assert.equal(normalizeServerUrl("http://127.0.0.1"), "http://127.0.0.1");
});

test("normalizeServerUrl loại địa chỉ không phải loopback hoặc có path/query", () => {
  for (const bad of [
    "",
    "   ",
    "127.0.0.1:8765",
    "https://127.0.0.1:8765",
    "http://192.168.1.5:8765",
    "http://example.com",
    "http://127.0.0.1.evil.com:8765",
    "http://127.0.0.1:8765/api",
    "http://127.0.0.1:8765/?x=1",
    "http://user:pw@127.0.0.1:8765",
    "file:///etc/passwd",
    null,
  ]) {
    assert.throws(() => normalizeServerUrl(bad), (e) => e instanceof ApiError && e.kind === "invalid", String(bad));
  }
});

test("getSubs: server có phụ đề → found, gọi đúng địa chỉ cấu hình", async () => {
  const cues = { video_id: VID, glossary: [], cues: [] };
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, cues) });
  const res = await client(fetch, "http://localhost:9000").getSubs(VID);
  assert.deepEqual(res, { status: "found", source: "local", data: cues, staleFrom: null });
  assert.equal(fetch.calls[0].url, `http://localhost:9000/subs/${VID}`);
});

test("getSubs: 404 → not_found", async () => {
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(404, { detail: "Video chưa có phụ đề" }) });
  assert.deepEqual(await client(fetch).getSubs(VID), { status: "not_found" });
});

test("getSubs: lỗi mạng → unreachable kèm địa chỉ server", async () => {
  await assert.rejects(client(networkDown).getSubs(VID), (e) => {
    assert.equal(e.kind, "unreachable");
    assert.equal(e.serverUrl, DEFAULT_SERVER_URL);
    return true;
  });
});

test("getSubs: quá thời gian chờ → unreachable", async () => {
  const hang = (_url, init) =>
    new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(new Error("aborted"))));
  const c = createClient({ fetch: hang, getServerUrl: async () => DEFAULT_SERVER_URL, timeoutMs: 20 });
  await assert.rejects(c.getSubs(VID), (e) => e.kind === "unreachable");
});

test("getSubs: server lỗi 500 → http, không coi là not_found", async () => {
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(500, { detail: "hỏng" }) });
  await assert.rejects(client(fetch).getSubs(VID), (e) => e.kind === "http" && e.status === 500 && e.message === "hỏng");
});

test("readSubs: nguồn sau thắng khi nguồn đầu không kết nối được", async () => {
  const cues = { video_id: VID, cues: [] };
  const c = client(networkDown, DEFAULT_SERVER_URL, {
    extraReadSources: [{ name: "extra", getSubs: async () => cues }],
  });
  assert.deepEqual(await c.getSubs(VID), { status: "found", source: "extra", data: cues, staleFrom: null });
});

test("readSubs: nguồn đầu không kết nối được, nguồn sau trả 'không có' → not_found", async () => {
  const c = client(networkDown, DEFAULT_SERVER_URL, {
    extraReadSources: [{ name: "extra", getSubs: async () => null }],
  });
  assert.deepEqual(await c.getSubs(VID), { status: "not_found" });
});

test("readSubs: nguồn đầu có phụ đề thì không hỏi nguồn sau", async () => {
  let asked = false;
  const sources = [
    { name: "local", getSubs: async () => ({ cues: [1] }) },
    { name: "extra", getSubs: async () => ((asked = true), null) },
  ];
  const res = await readSubs(sources, VID);
  assert.equal(res.source, "local");
  assert.equal(asked, false);
});

test("createJob gửi body {video_id, force}; bỏ force khi không truyền", async () => {
  const fetch = fakeFetch({ "POST /jobs": () => jsonResponse(200, { job_id: "abc123", status: "queued" }) });
  const c = client(fetch);
  assert.deepEqual(await c.createJob(VID), { job_id: "abc123", status: "queued" });
  assert.deepEqual(fetch.calls[0].body, { video_id: VID });
  await c.createJob(VID, "translation");
  assert.deepEqual(fetch.calls[1].body, { video_id: VID, force: "translation" });
});

test("handleMessage: tham số sai → invalid, không gọi mạng", async () => {
  const fetch = fakeFetch({});
  const c = client(fetch);
  for (const msg of [
    null,
    {},
    { type: "deleteEverything" },
    { type: "getSubs", videoId: "abc" },
    { type: "getSubs", videoId: "../../etc/pw" },
    { type: "createJob", videoId: VID, force: "abc" },
    { type: "getJob", jobId: "../x" },
  ]) {
    const res = await handleMessage(c, msg);
    assert.equal(res.ok, false, JSON.stringify(msg));
    assert.equal(res.error.kind, "invalid", JSON.stringify(msg));
  }
  assert.equal(fetch.calls.length, 0);
});

test("handleMessage: thành công → {ok, result}; lỗi mạng → {ok:false, error:{kind:'unreachable'}}", async () => {
  const fetch = fakeFetch({ "GET /health": () => jsonResponse(200, { ok: true, version: "0.1.0" }) });
  assert.deepEqual(await handleMessage(client(fetch), { type: "health" }), {
    ok: true,
    result: { ok: true, version: "0.1.0" },
  });
  const down = await handleMessage(client(networkDown), { type: "health" });
  assert.equal(down.ok, false);
  assert.equal(down.error.kind, "unreachable");
  assert.equal(down.error.serverUrl, DEFAULT_SERVER_URL);
});

test("địa chỉ server sai trong cấu hình → invalid, không gọi mạng", async () => {
  const fetch = fakeFetch({});
  const res = await handleMessage(client(fetch, "http://example.com"), { type: "health" });
  assert.equal(res.error.kind, "invalid");
  assert.equal(fetch.calls.length, 0);
});

// --- add-translation-review 8.1: message của bảng Kiểm tra (D35) ---------------------------

test("message kiểm tra: URL và body đúng, chỉ tới server local", async () => {
  const ok = () => jsonResponse(200, { ok: true });
  const fetch = fakeFetch({
    [`GET /subs/${VID}/review`]: () => jsonResponse(200, { open: 3 }),
    [`POST /subs/${VID}/review/retranslate`]: ok,
    [`POST /subs/${VID}/review/suggest`]: ok,
    [`POST /subs/${VID}/review/glossary`]: ok,
    [`POST /subs/${VID}/review/ignore`]: ok,
    "POST /review/allowlist": ok,
  });
  const c = client(fetch, "http://localhost:9000");
  const msgs = [
    { type: "getReview", videoId: VID },
    { type: "retranslate", videoId: VID, ids: [152, 7] },
    { type: "suggest", videoId: VID, phrases: ["linear layer"] },
    { type: "saveGlossary", videoId: VID, terms: [{ en: "linear layer", vi: "lớp tuyến tính" }], exclude: ["jailbreak"] },
    { type: "setIgnored", videoId: VID, key: "gloss:sigmoid:self_term", ignored: true },
    { type: "allowWord", word: " internet " },
  ];
  for (const m of msgs) assert.equal((await handleMessage(c, m)).ok, true, m.type);
  assert.deepEqual(fetch.calls.map((x) => [x.key, x.body]), [
    [`GET /subs/${VID}/review`, undefined],
    [`POST /subs/${VID}/review/retranslate`, { ids: [152, 7] }],
    [`POST /subs/${VID}/review/suggest`, { phrases: ["linear layer"] }],
    [`POST /subs/${VID}/review/glossary`, { terms: [{ en: "linear layer", vi: "lớp tuyến tính" }], exclude: ["jailbreak"] }],
    [`POST /subs/${VID}/review/ignore`, { key: "gloss:sigmoid:self_term", ignored: true }],
    ["POST /review/allowlist", { word: "internet" }],
  ]);
  assert.ok(fetch.calls.every((x) => x.url.startsWith("http://localhost:9000/")));
});

test("message kiểm tra: payload sai → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const c = client(fetch);
  const many = Array.from({ length: 21 }, (_, i) => `w${i}`);
  for (const msg of [
    { type: "getReview", videoId: "bad" },
    { type: "retranslate", videoId: VID, ids: [] },
    { type: "retranslate", videoId: VID, ids: [1.5] },
    { type: "retranslate", videoId: VID, ids: ["3"] },
    { type: "retranslate", videoId: VID },
    { type: "suggest", videoId: VID, phrases: [] },
    { type: "suggest", videoId: VID, phrases: ["  "] },
    { type: "suggest", videoId: VID, phrases: many },
    { type: "saveGlossary", videoId: VID, terms: [], exclude: [] },
    { type: "saveGlossary", videoId: VID, terms: [{ en: "a", vi: " " }] },
    { type: "saveGlossary", videoId: VID, exclude: [""] },
    { type: "setIgnored", videoId: VID, key: "", ignored: true },
    { type: "setIgnored", videoId: VID, key: "k", ignored: "yes" },
    { type: "allowWord", word: "" },
    { type: "allowWord" },
  ]) {
    const res = await handleMessage(c, msg);
    assert.equal(res.ok, false, JSON.stringify(msg));
    assert.equal(res.error.kind, "invalid", JSON.stringify(msg));
  }
  assert.equal(fetch.calls.length, 0);
});

test("getReview không đi qua nguồn đọc phụ", async () => {
  let asked = false;
  const c = client(networkDown, DEFAULT_SERVER_URL, {
    extraReadSources: [{ name: "extra", getSubs: async () => ((asked = true), { cues: [] }) }],
  });
  const res = await handleMessage(c, { type: "getReview", videoId: VID });
  assert.equal(res.ok, false);
  assert.equal(res.error.kind, "unreachable");
  assert.equal(asked, false);
});

test("409 → lỗi http có status", async () => {
  const fetch = fakeFetch({
    [`POST /subs/${VID}/review/retranslate`]: () => jsonResponse(409, { detail: "Video đang có job translate chưa xong" }),
  });
  const res = await handleMessage(client(fetch), { type: "retranslate", videoId: VID, ids: [10] });
  assert.deepEqual(res, {
    ok: false,
    error: { kind: "http", message: "Video đang có job translate chưa xong", status: 409, serverUrl: DEFAULT_SERVER_URL },
  });
});

test("saveGlossary dùng timeout 30 giây, các message khác 5 giây", async () => {
  const seen = [];
  const realSetTimeout = global.setTimeout;
  global.setTimeout = (fn, ms) => (seen.push(ms), realSetTimeout(fn, 2 ** 30));
  try {
    const fetch = fakeFetch({ [`POST /subs/${VID}/review/glossary`]: () => jsonResponse(200, {}), [`GET /subs/${VID}/review`]: () => jsonResponse(200, {}) });
    const c = client(fetch);
    await c.saveGlossary(VID, [{ en: "a b", vi: "c" }], []);
    await c.getReview(VID);
  } finally {
    global.setTimeout = realSetTimeout;
  }
  assert.deepEqual(seen, [30000, 5000]);
});


// --- improve-extension-ux 4.1: nguồn đọc "file" (D42) ----------------------------------------

const SRT_VALUE = {
  v: 1,
  files: { en: "en.srt", vi: "vi.srt" },
  cues: [{ start: 1, end: 2, en: "Hello", vi: "Xin chào", terms: [] }],
  savedAt: 1,
};

function fileClient(fetch, store) {
  const asked = [];
  const getItem = async (key) => (asked.push(key), store[key]);
  const c = client(fetch, DEFAULT_SERVER_URL, { firstReadSources: [createFileSource({ getItem })] });
  return { c, asked };
}

test("nguồn file: có bản nạp tay → source file, không gọi server", async () => {
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, { cues: [{ start: 9, end: 10 }] }) });
  const { c, asked } = fileClient(fetch, { [`srt:${VID}`]: SRT_VALUE });
  const res = await handleMessage(c, { type: "getSubs", videoId: VID });
  assert.deepEqual(res, {
    ok: true,
    result: { status: "found", source: "file", data: { cues: SRT_VALUE.cues, glossary: [], files: SRT_VALUE.files }, staleFrom: null },
  });
  assert.deepEqual(asked, [`srt:${VID}`]);
  assert.equal(fetch.calls.length, 0);
});

test("nguồn file: không có bản nạp tay → gọi server như cũ", async () => {
  const cues = { cues: [{ start: 9, end: 10 }], glossary: [] };
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, cues) });
  const { c } = fileClient(fetch, { "srt:zzzzzzzzzzz": SRT_VALUE });
  const res = await handleMessage(c, { type: "getSubs", videoId: VID });
  assert.deepEqual(res.result, { status: "found", source: "local", data: cues, staleFrom: null });
  assert.equal(fetch.calls.length, 1);
  const missing = await handleMessage(client(fakeFetch({}), DEFAULT_SERVER_URL, {
    firstReadSources: [createFileSource({ getItem: async () => undefined })],
  }), { type: "getSubs", videoId: VID });
  assert.deepEqual(missing.result, { status: "not_found" });
});

test("nguồn file: server không chạy nhưng có bản nạp tay → found, không unreachable", async () => {
  const { c } = fileClient(networkDown, { [`srt:${VID}`]: SRT_VALUE });
  const res = await handleMessage(c, { type: "getSubs", videoId: VID });
  assert.equal(res.ok, true);
  assert.equal(res.result.status, "found");
  assert.equal(res.result.source, "file");
  const none = fileClient(networkDown, {});
  const down = await handleMessage(none.c, { type: "getSubs", videoId: VID });
  assert.equal(down.ok, false);
  assert.equal(down.error.kind, "unreachable");
});

test("nguồn file: dữ liệu hỏng hoặc storage lỗi → đi tiếp tới server", async () => {
  const cues = { cues: [], glossary: [] };
  for (const bad of [{ v: 1, cues: "x" }, { v: 1 }, "chuỗi", null]) {
    const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, cues) });
    const { c } = fileClient(fetch, { [`srt:${VID}`]: bad });
    const res = await handleMessage(c, { type: "getSubs", videoId: VID });
    assert.equal(res.result.source, "local", JSON.stringify(bad));
  }
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, cues) });
  const broken = client(fetch, DEFAULT_SERVER_URL, {
    firstReadSources: [createFileSource({ getItem: async () => { throw new Error("storage hỏng"); } })],
  });
  assert.equal((await handleMessage(broken, { type: "getSubs", videoId: VID })).result.source, "local");
});

test("nguồn file thiếu `files` → files rỗng", async () => {
  const src = createFileSource({ getItem: async () => ({ cues: [] }) });
  assert.deepEqual(await src.getSubs(VID), { cues: [], glossary: [], files: {} });
});

// --- add-cues-json-import 2.1: nguồn file trả glossary (D48) ---------------------------------

test("nguồn file: bản nạp từ cues.json → getSubs trả glossary và files.cues", async () => {
  const value = {
    v: 1,
    kind: "cues",
    files: { cues: "cues.json" },
    cues: [{ start: 1, end: 2, en: "Use gradient descent", vi: "Dùng gradient descent", terms: ["gradient descent"] }],
    glossary: [{ en: "gradient descent", vi: "phương pháp giảm dần độ dốc" }],
    savedAt: 1,
  };
  const { c } = fileClient(networkDown, { [`srt:${VID}`]: value });
  const res = await handleMessage(c, { type: "getSubs", videoId: VID });
  assert.deepEqual(res, {
    ok: true,
    result: { status: "found", source: "file", data: { cues: value.cues, glossary: value.glossary, files: { cues: "cues.json" } }, staleFrom: null },
  });
});

test("nguồn file: giá trị cũ không có glossary hoặc glossary sai kiểu → glossary rỗng", async () => {
  for (const glossary of [undefined, null, "x", { en: "a" }]) {
    const src = createFileSource({ getItem: async () => ({ ...SRT_VALUE, glossary }) });
    assert.deepEqual((await src.getSubs(VID)).glossary, [], String(glossary));
  }
  const old = await createFileSource({ getItem: async () => SRT_VALUE }).getSubs(VID);
  assert.deepEqual(old, { cues: SRT_VALUE.cues, glossary: [], files: SRT_VALUE.files });
});

// --- improve-extension-ux 4.2: resolve / unallow (D45) ---------------------------------------

test("allowWord kèm resolve/videoId và saveGlossary kèm unallow: body đúng tên trường", async () => {
  const ok = () => jsonResponse(200, { ok: true });
  const fetch = fakeFetch({ "POST /review/allowlist": ok, [`POST /subs/${VID}/review/glossary`]: ok });
  const c = client(fetch);
  const msgs = [
    { type: "allowWord", word: "layer", resolve: true, videoId: VID },
    { type: "allowWord", word: "pixel", resolve: false },
    { type: "allowWord", word: "cluster" },
    { type: "saveGlossary", videoId: VID, terms: [], exclude: ["data set"], unallow: [" data set "] },
    { type: "saveGlossary", videoId: VID, terms: [], exclude: ["jailbreak"], unallow: [] },
  ];
  for (const m of msgs) assert.equal((await handleMessage(c, m)).ok, true, JSON.stringify(m));
  assert.deepEqual(fetch.calls.map((x) => x.body), [
    { word: "layer", resolve: true, video_id: VID },
    { word: "pixel", resolve: false },
    { word: "cluster" },
    { terms: [], exclude: ["data set"], unallow: ["data set"] },
    { terms: [], exclude: ["jailbreak"] },
  ]);
});

test("resolve/unallow sai → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const c = client(fetch);
  const many = Array.from({ length: 21 }, (_, i) => `w${i}`);
  const twenty = Array.from({ length: 20 }, (_, i) => `w${i}`);
  for (const msg of [
    { type: "allowWord", word: "layer", resolve: "yes" },
    { type: "allowWord", word: "layer", resolve: 1 },
    { type: "allowWord", word: "layer", resolve: true, videoId: "bad" },
    { type: "saveGlossary", videoId: VID, exclude: ["a"], unallow: "a" },
    { type: "saveGlossary", videoId: VID, exclude: ["a"], unallow: [""] },
    { type: "saveGlossary", videoId: VID, exclude: ["a"], unallow: [" "] },
    { type: "saveGlossary", videoId: VID, exclude: ["a"], unallow: [3] },
    { type: "saveGlossary", videoId: VID, exclude: ["a"], unallow: many },
    { type: "saveGlossary", videoId: VID, exclude: many, unallow: ["a"] },
    { type: "saveGlossary", videoId: VID, terms: [{ en: "x", vi: "y" }], exclude: twenty, unallow: ["a"] },
  ]) {
    const res = await handleMessage(c, msg);
    assert.equal(res.ok, false, JSON.stringify(msg));
    assert.equal(res.error.kind, "invalid", JSON.stringify(msg));
  }
  assert.equal(fetch.calls.length, 0);
});

test("allowWord kèm resolve dùng timeout 30 giây (có reglossary)", async () => {
  const seen = [];
  const realSetTimeout = global.setTimeout;
  global.setTimeout = (fn, ms) => (seen.push(ms), realSetTimeout(fn, 2 ** 30));
  try {
    const fetch = fakeFetch({ "POST /review/allowlist": () => jsonResponse(200, {}) });
    const c = client(fetch);
    await c.allowWord("layer", true, VID);
    await c.allowWord("pixel");
  } finally {
    global.setTimeout = realSetTimeout;
  }
  assert.deepEqual(seen, [30000, 5000]);
});

// --- align-cue-timing 6.1: stale_from ---------------------------------------------------------

test("getSubs: server trả stale_from → có trong kết quả", async () => {
  const cues = { video_id: VID, cues: [{ id: 1, start: 0, end: 1, en: "a", vi: "b" }], stale_from: "sentences" };
  const c = client(fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, cues) }));
  const res = await c.getSubs(VID);
  assert.equal(res.source, "local");
  assert.equal(res.staleFrom, "sentences");
  const fresh = client(fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, { ...cues, stale_from: null }) }));
  assert.equal((await fresh.getSubs(VID)).staleFrom, null);
});

test("getSubs: phụ đề nạp tay → staleFrom luôn null, kể cả khi bản trên server đã cũ", async () => {
  const value = { v: 1, files: { en: "a.srt" }, cues: [{ id: 1, start: 0, end: 1, en: "a", vi: "" }] };
  const fetch = fakeFetch({ [`GET /subs/${VID}`]: () => jsonResponse(200, { cues: [], stale_from: "glossary" }) });
  const c = client(fetch, DEFAULT_SERVER_URL, {
    firstReadSources: [createFileSource({ getItem: async () => value })],
  });
  const res = await c.getSubs(VID);
  assert.equal(res.source, "file");
  assert.equal(res.staleFrom, null);
});
