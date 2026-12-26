/*
 * Năm dịch vụ AI hiện trong tab "Dịch vụ AI" (remove-glossary-add-word-lookup D109, add-voice-sub D160): chỉ id, nhãn, loại key.
 * Extension KHÔNG gọi thẳng dịch vụ nào — kiểm tra key, tra từ đều đi qua server local; manifest không có
 * host của dịch vụ AI. Thêm dịch vụ = thêm một mục ở đây và ở `server/vietsub/providers.py`.
 */
(function (root) {
  "use strict";

  const PROVIDERS = Object.freeze([
    Object.freeze({ id: "openai", label: "OpenAI", keyKind: "API key", note: "Dịch, tra từ, Whisper" }),
    Object.freeze({ id: "deepgram", label: "Deepgram", keyKind: "API key", note: "Chép lời" }),
    Object.freeze({ id: "revai", label: "Rev.ai", keyKind: "Access token", note: "Chép lời" }),
    Object.freeze({ id: "assemblyai", label: "AssemblyAI", keyKind: "API key", note: "Chép lời" }),
    Object.freeze({ id: "google", label: "Google Cloud", keyKind: "API key", note: "Voice sub" }),
  ]);
  const PROVIDER_IDS = Object.freeze(PROVIDERS.map((p) => p.id));

  const isProvider = (id) => PROVIDER_IDS.includes(id);

  const api = { PROVIDERS, PROVIDER_IDS, isProvider };
  root.VietsubProviders = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
