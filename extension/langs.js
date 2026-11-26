/*
 * Cặp ngôn ngữ của tra từ và glossary (remove-glossary-add-word-lookup D119, D122).
 * Thêm ngôn ngữ đích = thêm một dòng vào TARGET_LANGS; thêm ngôn ngữ nguồn = thêm hệ phiên âm và giọng đọc.
 * Dùng chung cho content script, popup và service worker; unit test bằng `node --test`.
 */
(function (root) {
  "use strict";

  /** Ngôn ngữ nguồn hiện cố định (phụ đề EN). */
  const SOURCE_LANG = "en";

  /** Ngôn ngữ đích: nhãn hiện trong popup và tên đưa vào prompt tra từ. */
  const TARGET_LANGS = Object.freeze({
    vi: Object.freeze({ label: "Tiếng Việt", promptName: "tiếng Việt" }),
  });

  /** Hệ phiên âm của ngôn ngữ nguồn (D126: IPA giọng Anh). */
  const READING_SYSTEMS = Object.freeze({ en: "IPA" });

  /** Giọng đọc `speechSynthesis` của ngôn ngữ nguồn (D122: en-GB khớp IPA giọng Anh). */
  const TTS_LANGS = Object.freeze({ en: "en-GB" });

  const DEFAULT_TARGET = "vi";

  /** `"en-vi"`; ngôn ngữ không hỗ trợ → lỗi (không lặng lẽ ghi vào khoá lạ). */
  function pairKey(src, tgt) {
    if (!Object.prototype.hasOwnProperty.call(READING_SYSTEMS, src)) throw new Error(`Ngôn ngữ nguồn không hỗ trợ: ${src}`);
    if (!Object.prototype.hasOwnProperty.call(TARGET_LANGS, tgt)) throw new Error(`Ngôn ngữ đích không hỗ trợ: ${tgt}`);
    return `${src}-${tgt}`;
  }

  /** Ngôn ngữ đích hợp lệ từ cài đặt; giá trị lạ → mặc định. */
  function normalizeTarget(tgt) {
    return Object.prototype.hasOwnProperty.call(TARGET_LANGS, tgt) ? tgt : DEFAULT_TARGET;
  }

  const api = { SOURCE_LANG, TARGET_LANGS, READING_SYSTEMS, TTS_LANGS, DEFAULT_TARGET, pairKey, normalizeTarget };
  root.VietsubLangs = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
