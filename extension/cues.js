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
    bottomOffset: 4, // % chiều cao player, 2–40 (D43)
    bgOpacity: 75, // % độ đục nền chữ và khung thuật ngữ, 0–100 bước 5 (D43)
  });

  /** Tên bước của job — dùng chung cho nút trên player và thẻ trạng thái trong popup (D38). */
  const STAGE_LABELS = Object.freeze({
    overrides: "đọc glossary ghi đè",
    source: "lấy transcript",
    sentences: "ghép câu",
    glossary: "tạo glossary",
    translation: "dịch",
    cues: "chia cue",
    done: "xong",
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

  const isNum = (x) => typeof x === "number" && Number.isFinite(x);
  const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

  /** Chuẩn hoá cài đặt đọc từ storage: giá trị thiếu/sai → mặc định, số ngoài khoảng → kẹp lại. */
  function normalizeSettings(raw) {
    const s = raw || {};
    return {
      mode: MODES.includes(s.mode) ? s.mode : DEFAULT_SETTINGS.mode,
      fontScale: FONT_SCALES.includes(s.fontScale) ? s.fontScale : DEFAULT_SETTINGS.fontScale,
      showTerms: typeof s.showTerms === "boolean" ? s.showTerms : DEFAULT_SETTINGS.showTerms,
      hideNative: typeof s.hideNative === "boolean" ? s.hideNative : DEFAULT_SETTINGS.hideNative,
      bottomOffset: isNum(s.bottomOffset) ? clamp(Math.round(s.bottomOffset), 2, 40) : DEFAULT_SETTINGS.bottomOffset,
      bgOpacity: isNum(s.bgOpacity) ? clamp(Math.round(s.bgOpacity / 5) * 5, 0, 100) : DEFAULT_SETTINGS.bgOpacity,
    };
  }

  // ---------------------------------------------------------------- .srt (D41)

  const SRT_TIME = /^\s*(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})(?:\s.*)?$/;

  const seconds = (h, m, s, ms) => Math.round((+h * 3600 + +m * 60 + +s) * 1000 + +ms.padEnd(3, "0")) / 1000;

  /** Chữ của cue: bỏ thẻ `<…>` và `{\…}`, nối các dòng bằng khoảng trắng, gộp khoảng trắng. */
  function cleanCueText(lines) {
    return lines
      .join(" ")
      .replace(/<[^>]*>/g, "")
      .replace(/\{\\[^}]*\}/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  /**
   * Đọc nội dung file `.srt` → `{cues: [{start, end, text}], skipped}` (D41).
   * Nhận BOM, `\r\n`, mili giây sau `,` hoặc `.`, dòng số thứ tự tuỳ chọn, phần đuôi vị trí kiểu VTT.
   * Khối hỏng (không có dòng thời gian, `end <= start`, chữ rỗng) → `skipped`. Kết quả sắp theo `start`.
   * Không có cue hợp lệ nào → ném lỗi có thông điệp tiếng Việt.
   */
  function parseSrt(text) {
    const src = String(text == null ? "" : text).replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
    const cues = [];
    let skipped = 0;
    for (const block of src.split(/\n[ \t]*\n/)) {
      const lines = block.split("\n").filter((l) => l.trim());
      if (!lines.length) continue;
      let at = 0;
      if (!SRT_TIME.test(lines[0]) && /^\s*\d+\s*$/.test(lines[0])) at = 1;
      const m = lines[at] !== undefined ? SRT_TIME.exec(lines[at]) : null;
      if (!m) {
        skipped += 1;
        continue;
      }
      const start = seconds(m[1], m[2], m[3], m[4]);
      const end = seconds(m[5], m[6], m[7], m[8]);
      const body = cleanCueText(lines.slice(at + 1));
      if (!(end > start) || !body) {
        skipped += 1;
        continue;
      }
      cues.push({ start, end, text: body });
    }
    if (!cues.length) throw new Error("File không đọc được: không có cue .srt hợp lệ nào");
    cues.sort((a, b) => a.start - b.start || a.end - b.end);
    return { cues, skipped };
  }

  /** Chữ đang hiệu lực của một track trên từng khoảng `[t_i, t_{i+1})`; cue chồng nhau nối bằng khoảng trắng. */
  function activeTexts(track, bounds) {
    const sorted = [...(track || [])].sort((a, b) => a.start - b.start || a.end - b.end);
    const out = [];
    let next = 0;
    let active = [];
    for (let i = 0; i < bounds.length - 1; i += 1) {
      const t = bounds[i];
      while (next < sorted.length && sorted[next].start <= t) active.push(sorted[next++]);
      active = active.filter((c) => c.end > t);
      out.push(active.map((c) => c.text).join(" "));
    }
    return out;
  }

  /**
   * Ghép track EN và VI (mỗi track `[{start, end, text}]`, có thể rỗng) thành cue overlay
   * `[{start, end, en, vi, terms: []}]` bằng quét ranh giới (D41): sắp theo `start`, không chồng
   * thời gian (bất biến của `findCueIndex`); khoảng liền nhau trùng chữ được gộp.
   */
  function mergeTracks(en, vi) {
    const bounds = [...new Set([...(en || []), ...(vi || [])].flatMap((c) => [c.start, c.end]))].sort((a, b) => a - b);
    const enText = activeTexts(en, bounds);
    const viText = activeTexts(vi, bounds);
    const cues = [];
    for (let i = 0; i < bounds.length - 1; i += 1) {
      const e = enText[i];
      const v = viText[i];
      if (!e && !v) continue;
      const last = cues[cues.length - 1];
      if (last && last.end === bounds[i] && last.en === e && last.vi === v) {
        last.end = bounds[i + 1];
      } else {
        cues.push({ start: bounds[i], end: bounds[i + 1], en: e, vi: v, terms: [] });
      }
    }
    return cues;
  }

  /**
   * Tách lại track của một ngôn ngữ (`"en"`/`"vi"`) từ cue đã ghép bằng `mergeTracks` (D40): bỏ khoảng chữ rỗng,
   * gộp các cue liền nhau cùng chữ. Với hai file không có cue chồng nhau trong cùng track, kết quả trùng track gốc.
   * @returns {{start: number, end: number, text: string}[]}
   */
  function splitTrack(cues, lang) {
    const out = [];
    for (const c of cues || []) {
      const text = c && typeof c[lang] === "string" ? c[lang] : "";
      if (!text) continue;
      const last = out[out.length - 1];
      if (last && last.text === text && last.end === c.start) last.end = c.end;
      else out.push({ start: c.start, end: c.end, text });
    }
    return out;
  }

  /**
   * Dữ liệu ghi vào `srt:<id>` khi bấm "Áp dụng" trong popup (D40).
   * @param draft   `{videoId, en?: {name, cues}, vi?: {name, cues}}` — file đã chọn chưa áp dụng.
   * @param applied `{files: {en?, vi?}, cues}` đang lưu cho video, hoặc null.
   * Ngôn ngữ có trong bản nháp lấy từ bản nháp; ngôn ngữ chỉ có trong bản đang lưu được tách lại bằng `splitTrack`,
   * giữ tên file cũ (đổi riêng file VI không làm mất EN). Bản nháp không có file nào → null.
   * @returns {{files: {en?: string, vi?: string}, cues: {start, end, en, vi}[]} | null}
   */
  function planSrtApply(draft, applied) {
    if (!draft || !(draft.en || draft.vi)) return null;
    const files = {};
    const tracks = {};
    for (const lang of ["en", "vi"]) {
      if (draft[lang]) {
        files[lang] = draft[lang].name;
        tracks[lang] = draft[lang].cues;
      } else if (applied && applied.files && applied.files[lang] && Array.isArray(applied.cues)) {
        const track = splitTrack(applied.cues, lang);
        if (track.length) {
          files[lang] = applied.files[lang];
          tracks[lang] = track;
        }
      }
    }
    const cues = mergeTracks(tracks.en, tracks.vi).map(({ start, end, en, vi }) => ({ start, end, en, vi }));
    return { files, cues };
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

  /**
   * Ghi cài đặt, lỗi (vd. vượt hạn mức 120 lần/phút của storage.sync) thì thử lại sau `delayMs`,
   * tối đa `retries` lần (D39, sửa 2026-11-15). Trả `true` khi ghi được, `false` khi hết lượt.
   * `set` trả Promise; `wait(ms)` để test thay được đồng hồ.
   */
  async function saveWithRetry(set, value, { retries = 12, delayMs = 5000, wait } = {}) {
    const sleep = wait || ((ms) => new Promise((resolve) => setTimeout(resolve, ms)));
    for (let attempt = 0; ; attempt++) {
      try {
        await set(value);
        return true;
      } catch (_) {
        if (attempt >= retries) return false;
        await sleep(delayMs);
      }
    }
  }

  const api = {
    MODES,
    saveWithRetry,
    FONT_SCALES,
    DEFAULT_SETTINGS,
    STAGE_LABELS,
    findCueIndex,
    buildGlossaryMap,
    termLines,
    normalizeSettings,
    videoIdFromUrl,
    parseSrt,
    mergeTracks,
    splitTrack,
    planSrtApply,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubCues = api;
})(typeof self !== "undefined" ? self : this);
