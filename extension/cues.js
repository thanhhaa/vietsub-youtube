/*
 * Hàm thuần dùng chung cho content script và popup; unit test bằng `node --test`.
 */
(function (root) {
  "use strict";

  const MODES = ["en", "vi", "bilingual"];
  const FONT_SCALES = [75, 90, 100, 115, 130, 150, 175, 200];

  /** Cài đặt hiển thị mặc định (chrome.storage.sync). */
  const DEFAULT_SETTINGS = Object.freeze({
    mode: "bilingual",
    fontScale: 100,
    showTerms: true,
    hideNative: true,
  });

  /**
   * Tìm cue chứa thời điểm `t` (start <= t < end) bằng binary search.
   * `cues` sắp theo `start` tăng dần, không chồng thời gian (bất biến của resegment.py).
   * Trả chỉ số cue, hoặc -1 khi `t` rơi vào khoảng lặng / ngoài phạm vi.
   */
  function findCueIndex(cues, t) {
    if (!Array.isArray(cues) || cues.length === 0 || typeof t !== "number" || Number.isNaN(t)) return -1;
    let lo = 0;
    let hi = cues.length - 1;
    let found = -1;
    // cue cuối cùng có start <= t
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cues[mid].start <= t) {
        found = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    if (found === -1) return -1;
    return t < cues[found].end ? found : -1;
  }

  /** Bảng tra glossary theo thuật ngữ (không phân biệt hoa thường). */
  function buildGlossaryMap(glossary) {
    const map = new Map();
    for (const entry of glossary || []) {
      if (entry && typeof entry.en === "string") map.set(entry.en.toLowerCase(), entry);
    }
    return map;
  }

  /**
   * Các dòng của khung thuật ngữ cho một cue: `[{en, vi}]` theo thứ tự `cue.terms`,
   * bỏ thuật ngữ không có trong glossary hoặc trùng lặp.
   */
  function termLines(cue, glossaryMap) {
    const lines = [];
    const seen = new Set();
    for (const term of (cue && cue.terms) || []) {
      const key = String(term).toLowerCase();
      if (seen.has(key)) continue;
      const entry = glossaryMap.get(key);
      if (!entry || !entry.vi) continue;
      seen.add(key);
      lines.push({ en: entry.en, vi: entry.vi });
    }
    return lines;
  }

  /** Chuẩn hoá cài đặt đọc từ storage: giá trị thiếu/sai → mặc định. */
  function normalizeSettings(raw) {
    const s = raw || {};
    return {
      mode: MODES.includes(s.mode) ? s.mode : DEFAULT_SETTINGS.mode,
      fontScale: FONT_SCALES.includes(s.fontScale) ? s.fontScale : DEFAULT_SETTINGS.fontScale,
      showTerms: typeof s.showTerms === "boolean" ? s.showTerms : DEFAULT_SETTINGS.showTerms,
      hideNative: typeof s.hideNative === "boolean" ? s.hideNative : DEFAULT_SETTINGS.hideNative,
    };
  }

  /** ID video của trang xem video (`/watch?v=<id>`); trang khác → null. */
  function videoIdFromUrl(href) {
    let url;
    try {
      url = new URL(href);
    } catch (_) {
      return null;
    }
    if (url.pathname !== "/watch") return null;
    const v = url.searchParams.get("v");
    return v && /^[A-Za-z0-9_-]{11}$/.test(v) ? v : null;
  }

  const api = {
    MODES,
    FONT_SCALES,
    DEFAULT_SETTINGS,
    findCueIndex,
    buildGlossaryMap,
    termLines,
    normalizeSettings,
    videoIdFromUrl,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubCues = api;
})(typeof self !== "undefined" ? self : this);
