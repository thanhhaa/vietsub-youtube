/*
 * Tra từ trong service worker (remove-glossary-add-word-lookup D110, D112, task 7.1).
 *
 * - `lookupWord {text, sentence, videoId, save}`: gọi `POST /lookup` của server local (không kèm key, cặp ngôn ngữ và
 *   model lấy từ cài đặt tab "Dịch vụ AI"). `save=false` cho "Dịch nghĩa"; `save=true` cho "Thêm vào glossary" và
 *   "Tra lại" — chỉ khi tra thành công mới `upsert` vào sổ từ.
 * - `saveLookup {lookup, sentence, videoId}`: lưu kết quả "Dịch nghĩa" đã có mà không gọi server.
 * - Lỗi đổi thành `{code, message}` tiếng Việt; `server_down` khi không kết nối được server.
 *
 * `createLookupHandler({client, store, storage})` nhận client của `api.js`, sổ từ của `glossary-store.js` và
 * `chrome.storage.local` (để đọc cài đặt) qua tham số để test bằng Node.
 */
(function (root) {
  "use strict";

  const Langs = root.VietsubLangs || (typeof require === "function" ? require("./langs.js") : null);

  const AI_SETTINGS_KEY = "aiSettings";
  const MODEL_RE = /^[A-Za-z0-9._:-]{1,64}$/;
  const TAB_HINT = 'Mở popup Vietsub, tab "Dịch vụ AI".';

  /** Thông báo theo mã lỗi; không bao giờ chứa key (server không trả key, extension không có key). */
  const MESSAGES = Object.freeze({
    server_down: "Cần chạy server local để tra từ: mở Terminal, vào thư mục server/ của vietsub rồi chạy uv run vietsub serve.",
    no_key: `Chưa có key OpenAI. ${TAB_HINT}`,
    invalid_key: `Key OpenAI không hợp lệ hoặc đã bị thu hồi. Kiểm tra lại ở tab "Dịch vụ AI".`,
    quota: "Tài khoản OpenAI đã hết quota hoặc vượt hạn mức chi tiêu.",
    rate_limit: "OpenAI đang giới hạn tốc độ, thử lại sau ít giây.",
    timeout: "OpenAI không trả lời kịp hoặc lỗi mạng, thử lại sau.",
    bad_response: "Kết quả tra từ không đúng định dạng, thử lại.",
    extension_id_missing: 'Server chưa đặt VIETSUB_EXTENSION_ID trong server/.env. Mở tab "Dịch vụ AI" để xem dòng cần thêm.',
    forbidden_origin: 'Server từ chối extension này (VIETSUB_EXTENSION_ID khác). Mở tab "Dịch vụ AI" để xem dòng cần sửa.',
  });

  /** Cài đặt không bí mật của tab "Dịch vụ AI": `{targetLang, lookupModel}` (model rỗng = mặc định của server). */
  function normalizeAiSettings(raw) {
    const s = raw || {};
    const model = typeof s.lookupModel === "string" && MODEL_RE.test(s.lookupModel.trim()) ? s.lookupModel.trim() : "";
    return { targetLang: Langs.normalizeTarget(s.targetLang), lookupModel: model };
  }

  /** ApiError (hoặc lỗi bất kỳ) → `{code, message}` để hộp tra từ hiện. */
  function lookupError(err) {
    const e = err || {};
    if (e.kind === "unreachable") return { code: "server_down", message: MESSAGES.server_down };
    if (e.code && Object.prototype.hasOwnProperty.call(MESSAGES, e.code)) return { code: e.code, message: MESSAGES[e.code] };
    if (e.kind === "invalid") return { code: "invalid", message: String(e.message || "Yêu cầu tra từ không hợp lệ.") };
    return { code: "error", message: `Tra từ lỗi: ${String(e.message || "không rõ")}` };
  }

  /** Kết quả server → trường của mục sổ từ. */
  function entryFields(lookup, sentence, videoId) {
    return {
      term: lookup.text,
      lemma: lookup.lemma,
      reading: lookup.reading,
      pos: lookup.part_of_speech,
      meaning: lookup.meaning,
      context: sentence,
      videoId,
    };
  }

  function createLookupHandler(deps) {
    const { client, store, storage } = deps;

    async function settings() {
      const got = (await storage.get(AI_SETTINGS_KEY)) || {};
      return normalizeAiSettings(got[AI_SETTINGS_KEY]);
    }

    async function lookupWord(msg) {
      const s = await settings();
      const src = Langs.SOURCE_LANG;
      const request = { text: msg.text, sentence: msg.sentence, src, tgt: s.targetLang };
      if (s.lookupModel) request.model = s.lookupModel;
      let lookup;
      try {
        lookup = await client.lookup(request);
      } catch (err) {
        return { ok: false, error: lookupError(err) };
      }
      if (!msg.save) return { ok: true, result: { lookup, saved: null } };
      const saved = await store.upsert(lookup.src || src, lookup.tgt || s.targetLang,
        entryFields(lookup, msg.sentence, msg.videoId));
      return { ok: true, result: { lookup, saved } };
    }

    async function saveLookup(msg) {
      const lookup = msg.lookup || {};
      const src = lookup.src || Langs.SOURCE_LANG;
      const tgt = lookup.tgt || (await settings()).targetLang;
      try {
        const saved = await store.upsert(src, tgt, entryFields(lookup, msg.sentence, msg.videoId));
        return { ok: true, result: { lookup, saved } };
      } catch (err) {
        return { ok: false, error: { code: "invalid", message: String((err && err.message) || err) } };
      }
    }

    /** `null` nếu message không thuộc tra từ (để background chuyển cho `handleMessage` của api.js). */
    function handle(msg) {
      if (!msg) return null;
      if (msg.type === "lookupWord") return lookupWord(msg);
      if (msg.type === "saveLookup") return saveLookup(msg);
      return null;
    }

    return { handle, lookupWord, saveLookup };
  }

  const api = { createLookupHandler, lookupError, normalizeAiSettings, MESSAGES, AI_SETTINGS_KEY };
  root.VietsubLookup = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
