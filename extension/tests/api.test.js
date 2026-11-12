// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const { normalizeServerUrl, createClient, handleMessage, readSubs, ApiError, DEFAULT_SERVER_URL } = require("../api.js");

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
  assert.deepEqual(res, { status: "found", source: "local", data: cues });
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
    extraReadSources: [{ name: "cloud", getSubs: async () => cues }],
  });
  assert.deepEqual(await c.getSubs(VID), { status: "found", source: "cloud", data: cues });
});

test("readSubs: nguồn đầu không kết nối được, nguồn sau trả 'không có' → not_found", async () => {
  const c = client(networkDown, DEFAULT_SERVER_URL, {
    extraReadSources: [{ name: "cloud", getSubs: async () => null }],
  });
  assert.deepEqual(await c.getSubs(VID), { status: "not_found" });
});

test("readSubs: nguồn đầu có phụ đề thì không hỏi nguồn sau", async () => {
  let asked = false;
  const sources = [
    { name: "local", getSubs: async () => ({ cues: [1] }) },
    { name: "cloud", getSubs: async () => ((asked = true), null) },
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
