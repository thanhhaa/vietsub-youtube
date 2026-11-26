// Chạy: cd extension && node --test
// Tra từ trong service worker (task 7.1, spec word-lookup, D110, D112): fetch giả, sổ từ trong bộ nhớ.
const test = require("node:test");
const assert = require("node:assert/strict");
const { memoryStorage } = require("./fake-dom.js");
const { createClient, DEFAULT_SERVER_URL } = require("../api.js");
const { createGlossaryStore, storageKey } = require("../glossary-store.js");
const { createLookupHandler, lookupError, MESSAGES } = require("../lookup.js");

const SENTENCE = "We minimize the loss with gradient descent.";
const LOSS = { text: "loss", lemma: "Loss", reading: "lɒs", part_of_speech: "n", meaning: "Hàm mất mát",
  src: "en", tgt: "vi", model: "gpt-5.4-mini" };

function jsonResponse(status, body) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function setup({ respond, down = false, settings } = {}) {
  const calls = [];
  const fetch = async (url, init = {}) => {
    calls.push({ url, method: init.method || "GET", headers: init.headers || {}, body: init.body });
    if (down) throw new TypeError("Failed to fetch");
    return respond ? respond(url, init) : jsonResponse(200, LOSS);
  };
  const storage = memoryStorage(settings ? { aiSettings: settings } : {});
  const client = createClient({ fetch, getServerUrl: async () => DEFAULT_SERVER_URL, extensionId: "abcdefghijklmnopabcdefghijklmnop" });
  const store = createGlossaryStore(storage, { now: () => 1000 });
  const handler = createLookupHandler({ client, store, storage });
  const glossary = () => storage.data[storageKey("en", "vi")] || {};
  return { handler, calls, storage, glossary };
}

test("Request tra từ không có key: đủ câu ngữ cảnh, cặp ngôn ngữ, model; không header Authorization", async () => {
  const { handler, calls } = setup({ settings: { targetLang: "vi", lookupModel: "gpt-5.4" } });
  const res = await handler.handle({ type: "lookupWord", text: "loss", sentence: SENTENCE, videoId: "abcdefghijk", save: false });
  assert.equal(res.ok, true);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, `${DEFAULT_SERVER_URL}/lookup`);
  assert.equal(calls[0].method, "POST");
  assert.deepEqual(JSON.parse(calls[0].body), { text: "loss", sentence: SENTENCE, src: "en", tgt: "vi", model: "gpt-5.4" });
  const headerNames = Object.keys(calls[0].headers).map((h) => h.toLowerCase());
  assert.ok(!headerNames.includes("authorization"));
  assert.ok(!/sk-|api[_-]?key/i.test(calls[0].body));
});

test("Model trống trong cài đặt → không gửi model (server dùng mặc định)", async () => {
  const { handler, calls } = setup();
  await handler.handle({ type: "lookupWord", text: "loss", sentence: SENTENCE, save: false });
  assert.equal("model" in JSON.parse(calls[0].body), false);
});

test("Dịch nghĩa (save=false): sổ từ không đổi", async () => {
  const { handler, glossary } = setup();
  const res = await handler.handle({ type: "lookupWord", text: "loss", sentence: SENTENCE, save: false });
  assert.equal(res.result.lookup.meaning, "Hàm mất mát");
  assert.equal(res.result.saved, null);
  assert.deepEqual(glossary(), {});
});

test("Thêm vào glossary (save=true): sổ từ có mục en→vi kèm ngữ cảnh và video", async () => {
  const { handler, glossary } = setup();
  const res = await handler.handle({ type: "lookupWord", text: "loss", sentence: SENTENCE, videoId: "abcdefghijk", save: true });
  assert.equal(res.ok, true);
  assert.equal(res.result.saved.created, true);
  const entry = glossary().loss;
  assert.equal(entry.src, "en");
  assert.equal(entry.tgt, "vi");
  assert.equal(entry.reading, "lɒs");
  assert.equal(entry.pos, "n");
  assert.equal(entry.meaning, "Hàm mất mát");
  assert.equal(entry.context, SENTENCE);
  assert.equal(entry.videoId, "abcdefghijk");
});

test("saveLookup lưu kết quả đã có, không gọi fetch", async () => {
  const { handler, calls, glossary } = setup();
  const res = await handler.handle({ type: "saveLookup", lookup: LOSS, sentence: SENTENCE, videoId: "abcdefghijk" });
  assert.equal(res.ok, true);
  assert.equal(calls.length, 0);
  assert.equal(glossary().loss.meaning, "Hàm mất mát");
});

test("Server không chạy: báo server_down, sổ từ không đổi", async () => {
  const { handler, glossary } = setup({ down: true });
  const res = await handler.handle({ type: "lookupWord", text: "loss", sentence: SENTENCE, save: true });
  assert.equal(res.ok, false);
  assert.equal(res.error.code, "server_down");
  assert.match(res.error.message, /server local/);
  assert.deepEqual(glossary(), {});
});

for (const [code, status, pattern] of [
  ["no_key", 400, /Chưa có key OpenAI.*Dịch vụ AI/],
  ["invalid_key", 502, /không hợp lệ.*Dịch vụ AI/],
  ["quota", 502, /hết quota/],
  ["rate_limit", 429, /giới hạn tốc độ/],
  ["timeout", 504, /không trả lời kịp/],
  ["bad_response", 502, /định dạng/],
  ["forbidden_origin", 403, /VIETSUB_EXTENSION_ID/],
]) {
  test(`Lỗi ${code}: thông báo tiếng Việt đúng, sổ từ không đổi`, async () => {
    const { handler, glossary } = setup({ respond: () => jsonResponse(status, { error: code, message: "server text" }) });
    const res = await handler.handle({ type: "lookupWord", text: "loss", sentence: SENTENCE, save: true });
    assert.equal(res.ok, false);
    assert.equal(res.error.code, code);
    assert.match(res.error.message, pattern);
    assert.deepEqual(glossary(), {});
  });
}

test("Thông báo lỗi không chứa key", () => {
  for (const msg of Object.values(MESSAGES)) assert.ok(!/sk-[A-Za-z0-9]/.test(msg));
  assert.equal(lookupError({ kind: "http", message: "HTTP 500" }).code, "error");
});

test("Message khác không thuộc tra từ → null (background chuyển cho api.js)", () => {
  const { handler } = setup();
  assert.equal(handler.handle({ type: "getKeys" }), null);
  assert.equal(handler.handle(null), null);
});
