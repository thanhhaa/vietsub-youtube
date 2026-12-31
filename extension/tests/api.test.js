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
    calls.push({ url, key, body: init.body ? JSON.parse(init.body) : undefined, headers: init.headers });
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
  await assert.rejects(c.getSubs(VID), (e) => e.kind === "unreachable" && e.code === "timeout");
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
    [`POST /subs/${VID}/review/ignore`]: ok,
    "POST /review/allowlist": ok,
    "DELETE /review/allowlist": ok,
  });
  const c = client(fetch, "http://localhost:9000");
  const msgs = [
    { type: "getReview", videoId: VID },
    { type: "retranslate", videoId: VID, ids: [152, 7] },
    { type: "setIgnored", videoId: VID, key: "english_word:3:layer", ignored: true },
    { type: "allowWord", word: " internet " },
    { type: "unallowWord", word: " data set " },
  ];
  for (const m of msgs) assert.equal((await handleMessage(c, m)).ok, true, m.type);
  assert.deepEqual(fetch.calls.map((x) => [x.key, x.body]), [
    [`GET /subs/${VID}/review`, undefined],
    [`POST /subs/${VID}/review/retranslate`, { ids: [152, 7] }],
    [`POST /subs/${VID}/review/ignore`, { key: "english_word:3:layer", ignored: true }],
    ["POST /review/allowlist", { word: "internet" }],
    ["DELETE /review/allowlist", { word: "data set" }],
  ]);
  assert.ok(fetch.calls.every((x) => x.url.startsWith("http://localhost:9000/")));
});

test("message kiểm tra: payload sai → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const c = client(fetch);
  for (const msg of [
    { type: "getReview", videoId: "bad" },
    { type: "retranslate", videoId: VID, ids: [] },
    { type: "retranslate", videoId: VID, ids: [1.5] },
    { type: "retranslate", videoId: VID, ids: ["3"] },
    { type: "retranslate", videoId: VID },
    { type: "setIgnored", videoId: VID, key: "", ignored: true },
    { type: "setIgnored", videoId: VID, key: "k", ignored: "yes" },
    { type: "allowWord", word: "" },
    { type: "allowWord" },
    { type: "unallowWord", word: "x".repeat(101) },
  ]) {
    const res = await handleMessage(c, msg);
    assert.equal(res.ok, false, JSON.stringify(msg));
    assert.equal(res.error.kind, "invalid", JSON.stringify(msg));
  }
  assert.equal(fetch.calls.length, 0);
});

test("message glossary cũ đã bỏ → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  for (const type of ["reglossary", "suggest", "saveGlossary"]) {
    const res = await handleMessage(client(fetch), { type, videoId: VID });
    assert.equal(res.error.kind, "invalid", type);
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

test("giọng đọc chờ 45 giây, tra từ 25 giây, kiểm tra key 20 giây, các message khác 5 giây", async () => {
  const seen = [];
  const realSetTimeout = global.setTimeout;
  global.setTimeout = (fn, ms) => (seen.push(ms), realSetTimeout(fn, 2 ** 30));
  try {
    const fetch = fakeFetch({
      "POST /lookup": () => jsonResponse(200, {}),
      "POST /keys/openai/verify": () => jsonResponse(200, {}),
      [`GET /subs/${VID}/review`]: () => jsonResponse(200, {}),
      [`POST /subs/${VID}/voice`]: () => jsonResponse(200, {}),
    });
    const c = client(fetch);
    await c.getVoice(VID, 12);
    await c.lookup({ text: "loss", sentence: "We minimize the loss.", src: "en", tgt: "vi" });
    await c.verifyKey("openai");
    await c.getReview(VID);
  } finally {
    global.setTimeout = realSetTimeout;
  }
  assert.deepEqual(seen, [45000, 25000, 20000, 5000]);
});

// --- improve-extension-ux 4.1: nguồn đọc "file" (D42) ----------------------------------------

const SRT_VALUE = {
  v: 1,
  files: { en: "en.srt", vi: "vi.srt" },
  cues: [{ start: 1, end: 2, en: "Hello", vi: "Xin chào" }],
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
    result: { status: "found", source: "file", data: { cues: SRT_VALUE.cues, files: SRT_VALUE.files }, staleFrom: null },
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
  assert.deepEqual(await src.getSubs(VID), { cues: [], files: {} });
});

// --- remove-glossary-add-word-lookup: bản lưu cũ từ cues.json còn glossary/terms (D116) ------

test("nguồn file: bản lưu cũ từ cues.json có glossary và terms → getSubs bỏ cả hai", async () => {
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
    result: {
      status: "found",
      source: "file",
      data: { cues: [{ start: 1, end: 2, en: "Use gradient descent", vi: "Dùng gradient descent" }], files: { cues: "cues.json" } },
      staleFrom: null,
    },
  });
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

// --- remove-glossary-add-word-lookup 6.5: key dịch vụ AI và tra từ (D109, D110, D124) -------------

const PAYLOAD = { wrapped_key: "QUJD", iv: "AAAAAAAAAAAAAAAA", ciphertext: "ZGVm" };

test("key và tra từ: URL, method, body đúng, chỉ tới server đã cấu hình", async () => {
  const ok = () => jsonResponse(200, { ok: true });
  const fetch = fakeFetch({
    "GET /keys": ok,
    "GET /keys/public-key": ok,
    "PUT /keys/openai": ok,
    "DELETE /keys/deepgram": ok,
    "POST /keys/revai/verify": ok,
    "POST /lookup": ok,
  });
  const c = client(fetch, "http://localhost:9000");
  const msgs = [
    { type: "getKeys" },
    { type: "getPublicKey" },
    { type: "putKey", provider: "openai", payload: PAYLOAD },
    { type: "deleteKey", provider: "deepgram" },
    { type: "verifyKey", provider: "revai" },
    { type: "lookup", request: { text: " loss ", sentence: "We  minimize the loss.", src: "en", tgt: "vi", model: " gpt-5.4 " } },
  ];
  for (const m of msgs) assert.equal((await handleMessage(c, m)).ok, true, m.type);
  assert.deepEqual(fetch.calls.map((x) => [x.key, x.body]), [
    ["GET /keys", undefined],
    ["GET /keys/public-key", undefined],
    ["PUT /keys/openai", PAYLOAD],
    ["DELETE /keys/deepgram", undefined],
    ["POST /keys/revai/verify", undefined],
    ["POST /lookup", { text: "loss", sentence: "We minimize the loss.", src: "en", tgt: "vi", model: "gpt-5.4" }],
  ]);
  assert.ok(fetch.calls.every((x) => x.url.startsWith("http://localhost:9000/")));
});

test("setTranscriber: PUT /transcriber kèm tên dịch vụ hoặc null, trả nguyên phản hồi của server", async () => {
  const reply = { selected: "revai", order: ["revai", "whisper"], options: [] };
  const fetch = fakeFetch({ "PUT /transcriber": () => jsonResponse(200, reply) });
  const c = client(fetch, "http://localhost:9000");
  assert.deepEqual(await handleMessage(c, { type: "setTranscriber", provider: "revai" }), { ok: true, result: reply });
  // tên do server quyết định: `whisper` không phải tên key nhưng là tên dịch vụ chép lời
  for (const provider of ["whisper", null]) assert.equal((await handleMessage(c, { type: "setTranscriber", provider })).ok, true);
  assert.deepEqual(fetch.calls.map((x) => [x.key, x.body]), [
    ["PUT /transcriber", { provider: "revai" }],
    ["PUT /transcriber", { provider: "whisper" }],
    ["PUT /transcriber", { provider: null }],
  ]);
});

test("setTranscriber: không phải chuỗi tên hoặc null → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const c = client(fetch);
  for (const provider of [undefined, "", " ", "../jobs", "Rev.ai", "x".repeat(33), 1, true, ["revai"], { name: "revai" }]) {
    const res = await handleMessage(c, { type: "setTranscriber", provider });
    assert.equal(res.ok, false, String(provider));
    assert.equal(res.error.kind, "invalid", String(provider));
  }
  assert.equal(fetch.calls.length, 0);
});

test("setTranscriber: server không ghi được file → giữ mã và thông báo", async () => {
  const fetch = fakeFetch({ "PUT /transcriber": () => jsonResponse(500, { error: "settings_write_failed", message: "Không lưu được cài đặt vào settings.json" }) });
  const res = await handleMessage(client(fetch), { type: "setTranscriber", provider: "revai" });
  assert.deepEqual(res.error, { kind: "http", message: "Không lưu được cài đặt vào settings.json", status: 500, serverUrl: DEFAULT_SERVER_URL,
    code: "settings_write_failed" });
});

test("tra từ không có model → body không có model (server dùng model mặc định)", async () => {
  const fetch = fakeFetch({ "POST /lookup": () => jsonResponse(200, {}) });
  await client(fetch).lookup({ text: "loss", sentence: "s", src: "en", tgt: "vi", model: "  " });
  assert.deepEqual(fetch.calls[0].body, { text: "loss", sentence: "s", src: "en", tgt: "vi" });
});

test("key và tra từ: tham số sai → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const c = client(fetch);
  const good = { text: "loss", sentence: "s", src: "en", tgt: "vi" };
  for (const msg of [
    { type: "putKey", provider: "gemini", payload: PAYLOAD },
    { type: "putKey", provider: "openai", payload: { ...PAYLOAD, key: "sk-x" } },
    { type: "putKey", provider: "openai", payload: { ...PAYLOAD, iv: "not base64!" } },
    { type: "putKey", provider: "openai", payload: { wrapped_key: "QUJD", iv: "AAAA" } },
    { type: "putKey", provider: "openai", payload: "sk-proj-AbCdEf123456" },
    { type: "deleteKey", provider: "../jobs" },
    { type: "verifyKey", provider: "whisper" },
    { type: "lookup", request: { ...good, text: "" } },
    { type: "lookup", request: { ...good, text: "x".repeat(101) } },
    { type: "lookup", request: { ...good, sentence: "" } },
    { type: "lookup", request: { ...good, tgt: "fr" } },
    { type: "lookup", request: { ...good, model: "gpt 5; rm" } },
    { type: "lookup" },
  ]) {
    const res = await handleMessage(c, msg);
    assert.equal(res.ok, false, JSON.stringify(msg));
    assert.equal(res.error.kind, "invalid", JSON.stringify(msg));
  }
  assert.equal(fetch.calls.length, 0);
});

test("lỗi tra từ của server giữ mã `code` và thông báo", async () => {
  const fetch = fakeFetch({ "POST /lookup": () => jsonResponse(400, { error: "no_key", message: "Chưa có key OpenAI" }) });
  const res = await handleMessage(client(fetch), {
    type: "lookup", request: { text: "loss", sentence: "s", src: "en", tgt: "vi" },
  });
  assert.deepEqual(res, {
    ok: false,
    error: { kind: "http", message: "Chưa có key OpenAI", status: 400, serverUrl: DEFAULT_SERVER_URL, code: "no_key" },
  });
});

test("createJob/retranslate không bao giờ gửi trường key", async () => {
  const fetch = fakeFetch({
    "POST /jobs": () => jsonResponse(200, {}),
    [`POST /subs/${VID}/review/retranslate`]: () => jsonResponse(200, {}),
  });
  const c = client(fetch);
  await handleMessage(c, { type: "createJob", videoId: VID, force: "translation", keys: { openai: "sk-x" } });
  await handleMessage(c, { type: "retranslate", videoId: VID, ids: [1], keys: { openai: "sk-x" } });
  assert.deepEqual(fetch.calls.map((x) => Object.keys(x.body).sort()), [["force", "video_id"], ["ids"]]);
  assert.ok(!JSON.stringify(fetch.calls).includes("sk-x"));
});

test("force 'glossary' không còn hợp lệ", async () => {
  const fetch = fakeFetch({});
  const res = await handleMessage(client(fetch), { type: "createJob", videoId: VID, force: "glossary" });
  assert.equal(res.error.kind, "invalid");
});

test("api.js không chứa host nào ngoài loopback", () => {
  const src = require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "api.js"), "utf8");
  const hosts = [...src.matchAll(/https?:\/\/([A-Za-z0-9.-]+)/g)].map((m) => m[1]);
  assert.ok(hosts.length > 0);
  for (const h of hosts) assert.ok(["127.0.0.1", "localhost"].includes(h), `api.js có host ${h}`);
});

test("Mọi request tới server kèm X-Vietsub-Extension khi biết ID extension (D125)", async () => {
  const fetch = fakeFetch({ "GET /keys": () => jsonResponse(200, { keys: [] }), "GET /health": () => jsonResponse(200, { ok: true }) });
  const c = client(fetch, DEFAULT_SERVER_URL, { extensionId: "abcdefghijklmnopabcdefghijklmnop" });
  await c.getKeys();
  await c.health();
  for (const call of fetch.calls) assert.equal(call.headers["X-Vietsub-Extension"], "abcdefghijklmnopabcdefghijklmnop");
  const plain = fakeFetch({ "GET /health": () => jsonResponse(200, { ok: true }) });
  await client(plain).health();
  assert.equal(plain.calls[0].headers, undefined);
});

// --- add-voice-sub 3.1: giọng đọc của một câu (D154, D161) ------------------------------------------

test("getVoice: chỉ gửi ID video và số thứ tự câu tới server local, trả nguyên phản hồi", async () => {
  const voice = { sid: 12, mime: "audio/ogg", audio: "QUJD", cached: false, usage: { chars: 9, cost_usd: 0.00027 } };
  const fetch = fakeFetch({ [`POST /subs/${VID}/voice`]: () => jsonResponse(200, voice) });
  const msg = { type: "getVoice", videoId: VID, sid: 12, text: "chữ của câu", key: "test-google-SECRET123" };
  assert.deepEqual(await handleMessage(client(fetch, "http://localhost:9000"), msg), { ok: true, result: voice });
  assert.deepEqual(fetch.calls.map((x) => [x.url, x.key, x.body]), [
    [`http://localhost:9000/subs/${VID}/voice`, `POST /subs/${VID}/voice`, { sid: 12 }],
  ]);
});

test("getVoice: sid hoặc ID video sai → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const bad = [undefined, null, "12", 1.5, -1, NaN, Infinity, true, [12]].map((sid) => ({ type: "getVoice", videoId: VID, sid }));
  for (const msg of [...bad, { type: "getVoice", videoId: "../jobs", sid: 1 }, { type: "getVoice", sid: 1 }]) {
    const res = await handleMessage(client(fetch), msg);
    assert.equal(res.ok, false, String(msg.sid));
    assert.equal(res.error.kind, "invalid", String(msg.sid));
  }
  assert.equal(fetch.calls.length, 0);
});

test("getVoice: lỗi của server giữ mã `code` và HTTP status; 404 không có mã; mất server → unreachable", async () => {
  const route = `POST /subs/${VID}/voice`;
  const send = async (fetch) => (await handleMessage(client(fetch), { type: "getVoice", videoId: VID, sid: 12 })).error;
  for (const [status, code] of [[400, "no_key"], [502, "api_disabled"], [429, "rate_limit"], [504, "timeout"], [403, "extension_id_missing"]]) {
    assert.deepEqual(await send(fakeFetch({ [route]: () => jsonResponse(status, { error: code, message: "lý do" }) })),
      { kind: "http", message: "lý do", status, serverUrl: DEFAULT_SERVER_URL, code });
  }
  assert.deepEqual(await send(fakeFetch({ [route]: () => jsonResponse(404, { detail: "Phụ đề không có câu 12" }) })),
    { kind: "http", message: "Phụ đề không có câu 12", status: 404, serverUrl: DEFAULT_SERVER_URL });
  const down = await send(networkDown);
  assert.equal(down.kind, "unreachable");
  assert.equal(down.code, undefined); // chỉ hết giờ mới có mã `timeout`
});

// --- add-voice-audio-file 3.4: file giọng Việt trọn video (D192) ------------------------------------

test("getVoiceTrack, createVoiceTrack: URL, method, body đúng, chỉ tới server local", async () => {
  const quote = { state: "none", missing_chars: 10000, cost_usd: 0.3, sentences: 227, job: null };
  const route = `/subs/${VID}/voice-track`;
  const fetch = fakeFetch({
    [`GET ${route}`]: () => jsonResponse(200, quote),
    [`POST ${route}`]: () => jsonResponse(200, { job_id: "abc123", status: "queued" }),
  });
  const c = client(fetch, "http://localhost:9000");
  assert.deepEqual(await handleMessage(c, { type: "getVoiceTrack", videoId: VID }), { ok: true, result: quote });
  assert.deepEqual(await handleMessage(c, { type: "createVoiceTrack", videoId: VID, confirmedChars: 10000 }),
    { ok: true, result: { job_id: "abc123", status: "queued" } });
  assert.deepEqual(fetch.calls.map((x) => [x.url, x.key, x.body]), [
    [`http://localhost:9000${route}`, `GET ${route}`, undefined],
    [`http://localhost:9000${route}`, `POST ${route}`, { confirmed_chars: 10000 }],
  ]);
});

test("createVoiceTrack: số ký tự hoặc ID video sai → invalid, không gọi fetch", async () => {
  const fetch = fakeFetch({});
  const bad = [undefined, null, "10", 1.5, -1, NaN, Infinity, true].map((n) => ({ videoId: VID, confirmedChars: n }));
  for (const msg of [...bad, { videoId: "../jobs", confirmedChars: 1 }]) {
    const res = await handleMessage(client(fetch), { type: "createVoiceTrack", ...msg });
    assert.equal(res.error && res.error.kind, "invalid", String(msg.confirmedChars));
  }
  assert.equal((await handleMessage(client(fetch), { type: "getVoiceTrack", videoId: "x" })).error.kind, "invalid");
  assert.equal(fetch.calls.length, 0);
});

test("createVoiceTrack: 409 giữ mã `chars_changed` hoặc `busy` và thông báo; server cũ trả 404 không có mã", async () => {
  const send = async (fetch, type) =>
    (await handleMessage(client(fetch), { type, videoId: VID, confirmedChars: 0 })).error;
  for (const code of ["chars_changed", "busy"]) {
    const fetch = fakeFetch({ [`POST /subs/${VID}/voice-track`]: () => jsonResponse(409, { error: code, message: "lý do" }) });
    assert.deepEqual(await send(fetch, "createVoiceTrack"),
      { kind: "http", message: "lý do", status: 409, serverUrl: DEFAULT_SERVER_URL, code });
  }
  assert.deepEqual(await send(fakeFetch({}), "getVoiceTrack"),
    { kind: "http", message: "Not Found", status: 404, serverUrl: DEFAULT_SERVER_URL });
});
