// Chạy: cd extension && node --test
// Tab "Dịch vụ AI" (task 6.3, spec ai-providers, D124): fetch/background giả, Web Crypto của Node.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { fakeDocument, serialize, memoryStorage } = require("./fake-dom.js");
const { encryptKey, createKeysTab, statusText, normalizeAiSettings, SERVER_HINT, PYTHON_HINT, NO_STORE_HINT } = require("../popup-keys.js");
const { PROVIDER_IDS } = require("../providers.js");
const EXT_ID = "abcdefghijklmnopabcdefghijklmnop";

const KEY = "sk-proj-AbCdEf123456";
const SERVER_DIR = path.join(__dirname, "..", "..", "server");

async function rsaPair() {
  const pair = await crypto.subtle.generateKey(
    { name: "RSA-OAEP", modulusLength: 3072, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true,
    ["encrypt", "decrypt"],
  );
  const spki = Buffer.from(await crypto.subtle.exportKey("spki", pair.publicKey)).toString("base64");
  const pkcs8 = Buffer.from(await crypto.subtle.exportKey("pkcs8", pair.privateKey)).toString("base64");
  const pem = `-----BEGIN PRIVATE KEY-----\n${pkcs8.match(/.{1,64}/g).join("\n")}\n-----END PRIVATE KEY-----\n`;
  return { pair, spki, pem };
}

const STORE_MESSAGES = {
  key_store_error: "macOS Keychain: không xoá được key, kho key bị khoá, từ chối hoặc báo lỗi (KeyringLocked).",
  key_store_unavailable: "Máy này không có kho key mà vietsub dùng được.",
};

let PAIR;
test.before(async () => {
  PAIR = await rsaPair();
});

/** Server giả phía sau background: trạng thái key trong bộ nhớ, ghi lại mọi message. */
function fakeBackground(opts = {}) {
  const store = {}; // provider → key (giả kho key)
  const env = opts.env || {};
  const sent = [];
  const mask = (v) => v.slice(0, Math.min(6, Math.floor(v.length / 2))) + "****";
  const status = (p) => {
    if (store[p]) return { provider: p, present: true, source: "keychain", mask: mask(store[p]), updated_at: "t" };
    if (env[p]) return { provider: p, present: true, source: "env", mask: mask(env[p]), updated_at: null };
    return { provider: p, present: false, source: null, mask: null, updated_at: null };
  };
  // như api.js trả khi server phản hồi 503 {error, message}
  const storeError = (code) => ({ ok: false, error: { kind: "http", status: 503, code, message: STORE_MESSAGES[code] } });
  const ids = PROVIDER_IDS;
  // Dịch vụ chép lời (D213): `opts.transcribers` là thứ tự trong server/.env; null = server bản cũ
  const names = opts.transcribers === undefined ? ["deepgram", "revai", "assemblyai", "whisper"] : opts.transcribers;
  const choice = { selected: opts.selected || null };
  const transcriber = () => ({
    selected: choice.selected,
    order: choice.selected ? [choice.selected, ...names.filter((n) => n !== choice.selected)] : names,
    options: names.map((name) => ({ name, key_provider: name === "whisper" ? "openai" : name })),
  });
  async function send(msg) {
    sent.push(structuredClone(msg));
    if (opts.down) return { ok: false, error: { kind: "unreachable", message: "down" } };
    if (opts.forbidden) return { ok: false, error: { kind: "http", status: 403, code: opts.forbidden, message: "Server chưa đặt VIETSUB_EXTENSION_ID." } };
    switch (msg.type) {
      case "getKeys":
        return { ok: true, result: { keys: ids.map(status), dedicated_python: opts.dedicated === undefined ? true : opts.dedicated,
          ...(opts.keyStore === null ? {} : { key_store: opts.keyStore || { label: "macOS Keychain", available: true } }),
          ...(names ? { transcriber: transcriber() } : {}),
          default_lookup_model: "gpt-5.4-mini" } };
      case "setTranscriber":
        if (opts.pickGate) await opts.pickGate;
        if (opts.pickError) return { ok: false, error: opts.pickError };
        choice.selected = msg.provider;
        return { ok: true, result: transcriber() };
      case "getPublicKey":
        return { ok: true, result: { public_key: PAIR.spki } };
      case "putKey": {
        if (opts.storeError) return storeError(opts.storeError);
        const wrapped = Buffer.from(msg.payload.wrapped_key, "base64");
        const raw = await crypto.subtle.decrypt({ name: "RSA-OAEP" }, PAIR.pair.privateKey, wrapped);
        const aes = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["decrypt"]);
        const plain = await crypto.subtle.decrypt(
          { name: "AES-GCM", iv: Buffer.from(msg.payload.iv, "base64") }, aes, Buffer.from(msg.payload.ciphertext, "base64"));
        const data = JSON.parse(Buffer.from(plain).toString("utf8"));
        assert.equal(data.provider, msg.provider);
        store[msg.provider] = data.key;
        return { ok: true, result: status(msg.provider) };
      }
      case "deleteKey":
        if (opts.storeError) return storeError(opts.storeError);
        delete store[msg.provider];
        return { ok: true, result: status(msg.provider) };
      case "verifyKey":
        if (typeof opts.verify === "object") return { ok: true, result: { valid: false, ...opts.verify, status: status(msg.provider) } };
        return { ok: true, result: { valid: opts.verify !== 401, reason: opts.verify === 401 ? "invalid_key" : "ok",
          message: opts.verify === 401 ? "Key sai hoặc đã bị thu hồi." : "Key hợp lệ.", status: status(msg.provider) } };
      default:
        return { ok: false, error: { kind: "invalid", message: msg.type } };
    }
  }
  return { send, sent, store, choice };
}

function setup(opts = {}) {
  const bg = fakeBackground(opts);
  const els = {
    list: fakeDocument.createElement("div"),
    notice: fakeDocument.createElement("p"),
    target: fakeDocument.createElement("select"),
    model: fakeDocument.createElement("input"),
    modelMsg: fakeDocument.createElement("p"),
    storeLabel: fakeDocument.createElement("span"),
    transcriber: {
      section: fakeDocument.createElement("section"),
      select: fakeDocument.createElement("select"),
      order: fakeDocument.createElement("p"),
      warn: fakeDocument.createElement("p"),
      msg: fakeDocument.createElement("p"),
    },
  };
  const storage = memoryStorage(opts.storage);
  const tab = createKeysTab({ doc: fakeDocument, els, send: bg.send, storage, crypto: globalThis.crypto, extensionId: EXT_ID });
  const row = (p) => tab.rows.get(p);
  const pick = els.transcriber;
  /** Người dùng đổi ô chọn: đặt giá trị rồi phát `change` như trình duyệt. */
  const choose = (value) => {
    pick.select.value = value;
    return pick.select.dispatch("change");
  };
  return { bg, els, storage, tab, row, pick, choose };
}

test("encryptKey: định dạng Web Crypto, giải mã ra đúng {provider, key, ts}", async () => {
  const payload = await encryptKey(PAIR.spki, "openai", KEY, 1234, globalThis.crypto);
  assert.deepEqual(Object.keys(payload).sort(), ["ciphertext", "iv", "wrapped_key"]);
  assert.equal(Buffer.from(payload.iv, "base64").length, 12);
  assert.equal(Buffer.from(payload.wrapped_key, "base64").length, 384); // RSA 3072
  const text = JSON.stringify(payload);
  for (let i = 0; i + 7 <= KEY.length; i += 1) assert.ok(!text.includes(KEY.slice(i, i + 7)));
});

test("Mở tab lần đầu: 5 dòng 'Chưa có', không có ô thêm dịch vụ", async () => {
  const { tab, els, row } = setup();
  await tab.refresh();
  const items = els.list.findAll((n) => n.dataset.provider);
  assert.deepEqual(items.map((n) => n.dataset.provider), ["openai", "deepgram", "revai", "assemblyai", "google"]);
  for (const p of PROVIDER_IDS) {
    assert.equal(row(p).status.textContent, "Chưa có");
    assert.equal(row(p).del.hidden, true);
    assert.equal(row(p).verify.disabled, true);
  }
  assert.equal(els.notice.hidden, true);
  assert.equal(els.model.placeholder, "gpt-5.4-mini");
});

test("Lưu key OpenAI: body PUT đã mã hoá, ô nhập trắng, hiện mask, storage và DOM không có key", async () => {
  const { tab, els, row, bg, storage } = setup();
  await tab.refresh();
  row("openai").input.value = `  ${KEY} `;
  await row("openai").save.dispatch("click");
  const put = bg.sent.find((m) => m.type === "putKey");
  assert.ok(put, "không có request putKey");
  const body = JSON.stringify(put);
  for (let i = 0; i + 7 <= KEY.length; i += 1) assert.ok(!body.includes(KEY.slice(i, i + 7)), "body chứa đoạn key");
  assert.equal(bg.store.openai, KEY);
  assert.equal(row("openai").input.value, "");
  assert.equal(row("openai").input.type, "password");
  assert.equal(row("openai").status.textContent, "Đã lưu · sk-pro****");
  assert.equal(row("openai").del.hidden, false);
  assert.ok(!serialize(els.list).includes(KEY));
  assert.ok(!JSON.stringify(storage.data).includes("AbCdEf"));
});

test("Kiểm tra lưu trữ của extension: lưu đủ 5 key, storage và DOM chỉ có dạng che", async () => {
  const { tab, els, row, storage } = setup();
  await tab.refresh();
  const keys = { openai: "sk-proj-ZyXw987654", deepgram: "dg0123456789abcdefZZ", revai: "rv-QwErTy-555666", assemblyai: "aaiKEY0099887766",
    google: "test-google-SECRET123" };
  assert.deepEqual(Object.keys(keys), [...PROVIDER_IDS]);
  for (const [p, k] of Object.entries(keys)) {
    row(p).input.value = k;
    await row(p).save.dispatch("click");
  }
  const dump = JSON.stringify(storage.data) + serialize(els.list);
  for (const k of Object.values(keys)) {
    for (let i = 0; i + 8 <= k.length; i += 1) assert.ok(!dump.includes(k.slice(i, i + 8)), `lộ đoạn key ${k.slice(0, 4)}…`);
  }
  for (const p of Object.keys(keys)) assert.match(row(p).status.textContent, /^Đã lưu · .+\*\*\*\*$/);
});

test("Ô nhập rỗng: không gửi request nào, báo cần nhập key", async () => {
  const { tab, row, bg } = setup();
  await tab.refresh();
  const before = bg.sent.length;
  row("openai").input.value = "   ";
  await row("openai").save.dispatch("click");
  assert.equal(bg.sent.length, before);
  assert.match(row("openai").msg.textContent, /Cần nhập key/);
});

test("Xoá key: về 'Chưa có', hoặc 'Từ server/.env' (không có nút Xoá)", async () => {
  const { tab, row, bg } = setup({ env: { deepgram: "dg-env-123456789" } });
  await tab.refresh();
  assert.equal(row("deepgram").status.textContent, "Từ server/.env · dg-env****");
  assert.equal(row("deepgram").del.hidden, true);
  for (const p of ["deepgram", "revai"]) {
    row(p).input.value = `${p}-chain-key-000`;
    await row(p).save.dispatch("click");
    assert.equal(row(p).del.hidden, false);
    await row(p).del.dispatch("click");
  }
  assert.equal(row("deepgram").status.textContent, "Từ server/.env · dg-env****");
  assert.equal(row("revai").status.textContent, "Chưa có");
  assert.deepEqual(bg.sent.filter((m) => m.type === "deleteKey").map((m) => m.provider), ["deepgram", "revai"]);
});

test("Kiểm tra: hợp lệ / không hợp lệ kèm lý do", async () => {
  for (const [verify, want] of [[200, /hợp lệ$/], [401, /không hợp lệ: Key sai/]]) {
    const { tab, row } = setup({ env: { assemblyai: "aai-env-123456" }, verify });
    await tab.refresh();
    await row("assemblyai").verify.dispatch("click");
    assert.match(row("assemblyai").status.textContent, want);
  }
});

for (const [reason, message, want] of [
  ["api_disabled", "Dự án chưa bật Cloud Text-to-Speech API: vào APIs & Services.", /không hợp lệ: API chưa bật$/],
  ["no_credit", "Dự án chưa bật thanh toán (billing).", /không hợp lệ: Dự án chưa bật thanh toán/],
]) {
  test(`Kiểm tra Google Cloud (${reason}): trạng thái không hợp lệ, hướng dẫn đầy đủ ở dòng riêng`, async () => {
    const opts = { env: { google: "test-google-SECRET123" }, verify: { reason, message } };
    const { tab, row } = setup(opts);
    await tab.refresh();
    await row("google").verify.dispatch("click");
    assert.match(row("google").status.textContent, want);
    assert.equal(row("google").msg.hidden, false);
    assert.equal(row("google").msg.textContent, message);
    opts.verify = 200; // sửa xong, kiểm tra lại: hướng dẫn cũ biến mất
    await row("google").verify.dispatch("click");
    assert.match(row("google").status.textContent, /hợp lệ$/);
    assert.equal(row("google").msg.hidden, true);
  });
}

test("Server không chạy: báo cần chạy server, mọi nút và ô bị vô hiệu", async () => {
  const { tab, row, els } = setup({ down: true });
  assert.equal(await tab.refresh(), false);
  assert.equal(els.notice.hidden, false);
  assert.equal(els.notice.textContent, SERVER_HINT);
  for (const p of PROVIDER_IDS) {
    for (const b of ["input", "save", "verify", "del", "toggle"]) assert.equal(row(p)[b].disabled, true, `${p}.${b}`);
  }
});

for (const code of ["extension_id_missing", "forbidden_origin"]) {
  test(`Server từ chối origin (${code}): chỉ đúng dòng VIETSUB_EXTENSION_ID, không bảo chạy server`, async () => {
    const { tab, row, els } = setup({ forbidden: code });
    assert.equal(await tab.refresh(), false);
    assert.match(els.notice.textContent, new RegExp(`VIETSUB_EXTENSION_ID=${EXT_ID}`));
    assert.match(els.notice.textContent, /server\/\.env/);
    assert.ok(!els.notice.textContent.includes(SERVER_HINT));
    assert.equal(row("openai").input.disabled, true);
  });
}

test("Server chạy bằng Python dùng chung → nhắc chạy setup-python.sh", async () => {
  const { tab, els } = setup({ dedicated: false });
  await tab.refresh();
  assert.equal(els.notice.textContent, PYTHON_HINT);
  assert.match(PYTHON_HINT, /setup-python\.sh/);
});

test("Windows: lưu, xoá và phần 'Key được cất ở đâu' hiện Windows Credential Manager, không có chữ Keychain", async () => {
  const { tab, els, row } = setup({ keyStore: { label: "Windows Credential Manager", available: true }, dedicated: null,
    env: { deepgram: "dg-env-123456789" } });
  await tab.refresh();
  const seen = [els.notice.textContent, els.storeLabel.textContent];
  assert.equal(els.storeLabel.textContent, "Windows Credential Manager");
  row("deepgram").input.value = "dg-new-key-0000";
  await row("deepgram").save.dispatch("click");
  assert.equal(row("deepgram").msg.textContent, "Đã lưu vào Windows Credential Manager.");
  seen.push(row("deepgram").msg.textContent, serialize(els.list));
  await row("deepgram").del.dispatch("click");
  assert.equal(row("deepgram").msg.textContent, "Đã xoá khỏi Windows Credential Manager; đang dùng key trong server/.env.");
  seen.push(row("deepgram").msg.textContent, serialize(els.list));
  assert.ok(!seen.join("\n").includes("Keychain"));
});

test("Ngoài macOS (dedicated_python null): không nhắc setup-python.sh", async () => {
  const { tab, els } = setup({ dedicated: null, keyStore: { label: "Secret Service", available: true } });
  await tab.refresh();
  assert.equal(els.notice.hidden, true);
});

test("Server cũ không trả key_store: hiện 'kho key của hệ điều hành', vẫn lưu được", async () => {
  const { tab, els, row } = setup({ keyStore: null });
  await tab.refresh();
  assert.equal(els.notice.hidden, true);
  assert.equal(els.storeLabel.textContent, "kho key của hệ điều hành");
  row("openai").input.value = KEY;
  await row("openai").save.dispatch("click");
  assert.equal(row("openai").msg.textContent, "Đã lưu vào kho key của hệ điều hành.");
});

test("Linux không có Secret Service: nêu cách khắc phục, khoá Lưu, Kiểm tra vẫn dùng được", async () => {
  const { tab, els, row, bg } = setup({ keyStore: { label: null, available: false }, dedicated: null,
    env: { openai: "sk-env-0123456789" } });
  assert.equal(await tab.refresh(), true);
  assert.equal(els.notice.textContent, NO_STORE_HINT);
  assert.match(NO_STORE_HINT, /Secret Service/);
  assert.match(NO_STORE_HINT, /gnome-keyring/);
  assert.match(NO_STORE_HINT, /server\/\.env/);
  for (const p of PROVIDER_IDS) assert.equal(row(p).save.disabled, true);
  row("openai").input.value = KEY;
  await row("openai").input.dispatch("keydown", { key: "Enter" }); // Enter cũng không gửi
  assert.ok(!bg.sent.some((m) => m.type === "putKey" || m.type === "getPublicKey"));
  assert.equal(row("openai").verify.disabled, false);
  await row("openai").verify.dispatch("click");
  assert.match(row("openai").status.textContent, /hợp lệ$/);
  assert.equal(row("openai").save.disabled, true);
});

test("Kho key bị khoá (503 key_store_error): báo bị khoá hoặc từ chối, key vẫn còn", async () => {
  const opts = {};
  const { tab, els, row, bg } = setup(opts);
  await tab.refresh();
  row("openai").input.value = KEY;
  await row("openai").save.dispatch("click");
  opts.storeError = "key_store_error";
  await row("openai").del.dispatch("click");
  assert.match(row("openai").msg.textContent, /^Không xoá được: .*bị khoá, từ chối/);
  assert.equal(row("openai").status.textContent, "Đã lưu · sk-pro****");
  assert.equal(row("openai").del.hidden, false);
  assert.equal(row("openai").save.disabled, false); // mở khoá xong thử lại được
  assert.equal(bg.store.openai, KEY);
  row("revai").input.value = "rv-key-123456";
  await row("revai").save.dispatch("click");
  assert.match(row("revai").msg.textContent, /^Không lưu được: .*bị khoá, từ chối/);
  assert.equal(els.notice.hidden, true);
});

test("Lưu bị từ chối vì không có kho (503 key_store_unavailable): nêu cách khắc phục và khoá Lưu", async () => {
  const { tab, els, row } = setup({ storeError: "key_store_unavailable" });
  await tab.refresh();
  row("openai").input.value = KEY;
  await row("openai").save.dispatch("click");
  assert.match(row("openai").msg.textContent, /^Không lưu được: .*không có kho key/);
  assert.equal(els.notice.textContent, NO_STORE_HINT);
  assert.equal(row("openai").save.disabled, true);
  assert.ok(!serialize(els.list).includes(KEY));
});

test("popup.html không ghi cứng tên kho key của một hệ điều hành", () => {
  const html = require("node:fs").readFileSync(path.join(__dirname, "..", "popup.html"), "utf8");
  assert.ok(!html.includes("Keychain"));
  assert.match(html, /id="keys-store-label"/);
});

test("Hiện/ẩn chỉ áp cho ô đang gõ", async () => {
  const { tab, row } = setup();
  await tab.refresh();
  row("openai").input.value = "sk-typing";
  await row("openai").toggle.dispatch("click");
  assert.equal(row("openai").input.type, "text");
  await row("openai").toggle.dispatch("click");
  assert.equal(row("openai").input.type, "password");
});

test("aiSettings: mặc định Tiếng Việt là lựa chọn duy nhất, model rỗng; lưu model hợp lệ, từ chối tên lạ", async () => {
  const { tab, els, storage } = setup();
  const s = await tab.loadAiSettings();
  assert.deepEqual(s, { targetLang: "vi", lookupModel: "" });
  assert.deepEqual(els.target.children.map((o) => [o.value, o.textContent]), [["vi", "Tiếng Việt"]]);
  els.model.value = " gpt-5.4 ";
  assert.equal(await tab.saveAiSettings(), true);
  assert.deepEqual(storage.data.aiSettings, { targetLang: "vi", lookupModel: "gpt-5.4" });
  els.model.value = "gpt 5; rm";
  assert.equal(await tab.saveAiSettings(), false);
  assert.equal(els.modelMsg.hidden, false);
  assert.deepEqual(storage.data.aiSettings, { targetLang: "vi", lookupModel: "gpt-5.4" });
  assert.deepEqual(normalizeAiSettings({ targetLang: "fr", lookupModel: "bad model" }), { targetLang: "vi", lookupModel: "" });
});

test("statusText: nguồn và kết quả kiểm tra", () => {
  assert.equal(statusText(null).text, "Chưa có");
  assert.equal(statusText({ present: true, source: "keychain", mask: "sk-pro****" }).text, "Đã lưu · sk-pro****");
});

// --- add-transcriber-picker 2.2: nhóm "CHÉP LỜI" (D213–D216) ------------------------------------------------------

const ALL_KEYS = { openai: "sk-env-0123456789", deepgram: "dg-env-123456789", revai: "rv-env-123456789", assemblyai: "aai-env-12345678" };
const without = (...names) => Object.fromEntries(Object.entries(ALL_KEYS).filter(([p]) => !names.includes(p)));
const choices = (pick) => pick.select.children.map((o) => [o.value, o.textContent, o.disabled]);
const DEFAULT_ORDER = "Thứ tự thử: Deepgram → Rev.ai → AssemblyAI → Whisper";
const REVAI_ORDER = "Thứ tự thử: Rev.ai → Deepgram → AssemblyAI → Whisper";

test("Chép lời, chưa chọn gì: 'Mặc định của server' và bốn dịch vụ theo thứ tự server", async () => {
  const { tab, pick } = setup({ env: ALL_KEYS });
  await tab.refresh();
  assert.equal(pick.section.hidden, false);
  assert.equal(pick.select.disabled, false);
  assert.equal(pick.select.value, "");
  assert.deepEqual(choices(pick), [["", "Mặc định của server", false], ["deepgram", "Deepgram", false], ["revai", "Rev.ai", false],
    ["assemblyai", "AssemblyAI", false], ["whisper", "Whisper", false]]);
  assert.equal(pick.order.textContent, DEFAULT_ORDER);
  assert.equal(pick.order.hidden, false);
  assert.equal(pick.warn.hidden, true);
  assert.equal(pick.msg.hidden, true);
});

test("Chép lời, chọn Rev.ai: lưu ngay ở server, hiện thứ tự mới, mở lại vẫn thấy, storage trống", async () => {
  const { tab, pick, choose, bg, storage } = setup({ env: ALL_KEYS });
  await tab.refresh();
  await choose("revai");
  assert.deepEqual(bg.sent.at(-1), { type: "setTranscriber", provider: "revai" });
  assert.equal(pick.select.value, "revai");
  assert.equal(pick.select.disabled, false);
  assert.equal(pick.order.textContent, REVAI_ORDER);
  await tab.refresh();
  assert.equal(pick.select.value, "revai");
  assert.deepEqual(storage.data, {});
});

test("Chép lời, quay về mặc định: gửi null, thứ tự trở lại như cấu hình", async () => {
  const { tab, pick, choose, bg } = setup({ env: ALL_KEYS, selected: "revai" });
  await tab.refresh();
  assert.equal(pick.select.value, "revai");
  assert.equal(pick.order.textContent, REVAI_ORDER);
  await choose("");
  assert.deepEqual(bg.sent.at(-1), { type: "setTranscriber", provider: null });
  assert.equal(bg.choice.selected, null);
  assert.equal(pick.select.value, "");
  assert.equal(pick.order.textContent, DEFAULT_ORDER);
});

test("Chép lời, chưa có key OpenAI: mục Whisper ghi 'chưa có key' và không chọn được", async () => {
  const { tab, pick } = setup({ env: without("openai") });
  await tab.refresh();
  assert.deepEqual(choices(pick).filter(([, , off]) => off), [["whisper", "Whisper · chưa có key", true]]);
});

test("Chép lời, cấu hình chỉ cho hai dịch vụ: đúng hai mục, đúng thứ tự", async () => {
  const { tab, pick } = setup({ env: ALL_KEYS, transcribers: ["assemblyai", "deepgram"] });
  await tab.refresh();
  assert.deepEqual(choices(pick).map(([v]) => v), ["", "assemblyai", "deepgram"]);
  assert.equal(pick.order.textContent, "Thứ tự thử: AssemblyAI → Deepgram");
});

test("Chép lời, thứ tự hiện ra lấy nguyên từ `order` của server, không tính lại ở popup", async () => {
  const { tab, bg, els } = setup({ env: ALL_KEYS });
  const odd = { selected: "revai", order: ["whisper", "revai"], options: [{ name: "revai", key_provider: "revai" }] };
  const custom = createKeysTab({ doc: fakeDocument, els, storage: memoryStorage(), crypto: globalThis.crypto,
    send: async (msg) => {
      const res = await bg.send(msg);
      return { ...res, result: { ...res.result, transcriber: odd } };
    } });
  await tab.refresh();
  await custom.refresh();
  assert.equal(els.transcriber.order.textContent, "Thứ tự thử: Whisper → Rev.ai");
});

test("Chép lời, xoá key của dịch vụ đang chọn: ô chọn giữ Rev.ai, báo ngay dịch vụ kế tiếp có key", async () => {
  const { tab, row, pick, bg } = setup({ env: without("revai", "deepgram"), selected: "revai" });
  await tab.refresh();
  row("revai").input.value = "rv-chain-key-000";
  await row("revai").save.dispatch("click");
  assert.equal(pick.warn.hidden, true);
  const before = bg.sent.length;
  await row("revai").del.dispatch("click");
  assert.deepEqual(bg.sent.slice(before).map((m) => m.type), ["deleteKey"]); // không cần thêm request
  assert.equal(pick.select.value, "revai");
  assert.deepEqual(choices(pick)[2], ["revai", "Rev.ai · chưa có key", true]);
  assert.equal(pick.warn.hidden, false);
  assert.equal(pick.warn.textContent, "Rev.ai chưa có key nên dịch vụ kế tiếp có key, AssemblyAI, sẽ được dùng."); // Deepgram cũng thiếu key
});

test("Chép lời, dịch vụ đang chọn và mọi dịch vụ khác đều chưa có key: báo chưa chép lời được", async () => {
  const { tab, pick } = setup({ selected: "revai" });
  await tab.refresh();
  assert.equal(pick.select.value, "revai");
  assert.equal(pick.warn.textContent, "Rev.ai chưa có key, các dịch vụ còn lại cũng vậy nên chưa chép lời được.");
});

test("Chép lời, xoá key trong kho mà server/.env còn key: dịch vụ vẫn có key, không báo gì", async () => {
  const { tab, row, pick } = setup({ env: ALL_KEYS, selected: "revai" });
  await tab.refresh();
  row("revai").input.value = "rv-chain-key-000";
  await row("revai").save.dispatch("click");
  await row("revai").del.dispatch("click");
  assert.match(row("revai").status.textContent, /^Từ server\/\.env/);
  assert.deepEqual(choices(pick)[2], ["revai", "Rev.ai", false]);
  assert.equal(pick.warn.hidden, true);
});

test("Chép lời, lưu key mới: mục AssemblyAI chọn được ngay, không gọi lại GET /keys", async () => {
  const { tab, row, pick, bg } = setup({ env: without("assemblyai") });
  await tab.refresh();
  assert.deepEqual(choices(pick)[3], ["assemblyai", "AssemblyAI · chưa có key", true]);
  row("assemblyai").input.value = "aai-chain-key-000";
  await row("assemblyai").save.dispatch("click");
  assert.deepEqual(choices(pick)[3], ["assemblyai", "AssemblyAI", false]);
  assert.equal(bg.sent.filter((m) => m.type === "getKeys").length, 1);
});

test("Chép lời, server không chạy hoặc từ chối extension: ô chọn bị vô hiệu, đổi cũng không gửi", async () => {
  for (const opts of [{ down: true }, { forbidden: "extension_id_missing" }]) {
    const { tab, pick, choose, bg } = setup(opts);
    assert.equal(pick.select.disabled, true); // cả trước khi server trả lời
    await tab.refresh();
    assert.equal(pick.section.hidden, false);
    assert.equal(pick.select.disabled, true);
    assert.equal(pick.order.hidden, true);
    await choose("");
    assert.ok(!bg.sent.some((m) => m.type === "setTranscriber"));
  }
});

test("Chép lời, server tắt sau khi đã đọc: ô chọn bị vô hiệu, chạy lại thì dùng được", async () => {
  const opts = { env: ALL_KEYS, selected: "revai" };
  const { tab, pick } = setup(opts);
  await tab.refresh();
  opts.down = true;
  await tab.refresh();
  assert.equal(pick.select.disabled, true);
  opts.down = false;
  await tab.refresh();
  assert.equal(pick.select.disabled, false);
  assert.equal(pick.select.value, "revai");
});

test("Chép lời, server bản cũ: ẩn cả nhóm, các hàng key vẫn dùng được", async () => {
  const { tab, row, els, pick } = setup({ transcribers: null });
  assert.equal(await tab.refresh(), true);
  assert.equal(pick.section.hidden, true);
  assert.equal(els.notice.hidden, true);
  row("openai").input.value = KEY;
  await row("openai").save.dispatch("click");
  assert.equal(row("openai").status.textContent, "Đã lưu · sk-pro****");
});

test("Chép lời, server không lưu được: ô chọn về giá trị trước, hiện lý do; lưu lại được thì lý do biến mất", async () => {
  const message = "Không lưu được cài đặt vào /tmp/vietsub/settings.json: Permission denied";
  const opts = { env: ALL_KEYS, selected: "assemblyai", pickError: { kind: "http", status: 500, code: "settings_write_failed", message } };
  const { tab, pick, choose } = setup(opts);
  await tab.refresh();
  await choose("revai");
  assert.equal(pick.select.value, "assemblyai");
  assert.equal(pick.select.disabled, false);
  assert.equal(pick.order.textContent, "Thứ tự thử: AssemblyAI → Deepgram → Rev.ai → Whisper");
  assert.equal(pick.msg.hidden, false);
  assert.equal(pick.msg.textContent, message);
  opts.pickError = { kind: "unreachable", message: "down" };
  await choose("revai");
  assert.equal(pick.select.value, "assemblyai");
  assert.equal(pick.msg.textContent, "Không lưu được: Không kết nối được server local.");
  opts.pickError = null;
  await choose("revai");
  assert.equal(pick.select.value, "revai");
  assert.equal(pick.msg.hidden, true);
});

test("Chép lời, trong lúc lưu: ô chọn bị khoá, giữ giá trị vừa chọn; GET /keys cũ về sau không ghi đè", async () => {
  let release;
  const opts = { env: ALL_KEYS, pickGate: new Promise((resolve) => (release = resolve)) };
  const { tab, pick, choose, bg } = setup(opts);
  await tab.refresh();
  const saving = choose("revai");
  assert.equal(pick.select.disabled, true);
  assert.equal(pick.select.value, "revai");
  await tab.refresh(); // server chưa lưu xong nên vẫn trả `selected: null`
  assert.equal(pick.select.value, "revai");
  assert.equal(pick.select.disabled, true);
  release();
  await saving;
  assert.equal(pick.select.value, "revai");
  assert.equal(pick.select.disabled, false);
  assert.equal(bg.sent.filter((m) => m.type === "setTranscriber").length, 1);
});

test("popup.html có đủ phần tử của nhóm CHÉP LỜI, đứng trước TRA TỪ, nói rõ phạm vi áp dụng", () => {
  const html = require("node:fs").readFileSync(path.join(__dirname, "..", "popup.html"), "utf8");
  for (const id of ["transcriber-section", "transcriber", "transcriber-order", "transcriber-warn", "transcriber-msg"]) {
    assert.equal(html.split(`id="${id}"`).length, 2, id);
  }
  assert.ok(html.indexOf(">CHÉP LỜI<") > 0 && html.indexOf(">CHÉP LỜI<") < html.indexOf(">TRA TỪ<"));
  assert.match(html, /Chỉ dùng cho video không có phụ đề tác giả\. Video đã chép lời giữ nguyên\./);
});

// --- test chéo: payload do Node tạo giải mã được bằng transport_crypto.py ----------------------

const hasUv = spawnSync("uv", ["--version"]).status === 0;

test("payload của popup giải mã được bằng server/vietsub/transport_crypto.py", { skip: !hasUv && "không có uv" }, async () => {
  const payload = await encryptKey(PAIR.spki, "openai", KEY, Date.now(), globalThis.crypto);
  const code = [
    "import json, sys",
    "from cryptography.hazmat.primitives.serialization import load_pem_private_key",
    "from vietsub.transport_crypto import EncryptedKey, TransportKeys",
    "data = json.load(sys.stdin)",
    "keys = TransportKeys()",
    "keys._private = load_pem_private_key(data['pem'].encode(), password=None)", // khoá của test thay khoá tự tạo
    "key = keys.decrypt('openai', EncryptedKey(**data['payload']))",
    "print('MATCH' if key.get_secret_value() == data['expect'] else 'MISMATCH')",
  ].join("\n");
  const run = spawnSync("uv", ["run", "--quiet", "python", "-c", code], {
    cwd: SERVER_DIR,
    input: JSON.stringify({ pem: PAIR.pem, payload, expect: KEY }),
    encoding: "utf8",
    timeout: 60000,
  });
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.stdout.trim(), "MATCH");
});
