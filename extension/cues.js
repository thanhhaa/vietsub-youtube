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
    viFirst: false, // song ngữ: true → dòng tiếng Việt ở trên, tiếng Anh ở dưới
    voiceDuck: 20, // % âm lượng tiếng gốc trong lúc Voice sub đọc, 0–100 bước 5 (add-voice-sub D159)
  });

  /** Tên bước của job — dùng chung cho nút trên player và thẻ trạng thái trong popup (D38). */
  const STAGE_LABELS = Object.freeze({
    allowlist: "đọc danh sách cho phép",
    source: "lấy transcript",
    sentences: "ghép câu",
    summary: "tóm tắt chủ đề",
    translation: "dịch",
    cues: "chia cue",
    done: "xong",
  });

  /**
   * Dòng báo phụ đề cũ trong popup (align-cue-timing D76): nhãn bước theo `STAGE_LABELS`, viết hoa
   * chữ đầu, kèm lưu ý có thể tốn phí. `stage` rỗng/null → null (phụ đề không cũ).
   */
  function staleNotice(stage) {
    if (!stage || typeof stage !== "string") return null;
    const label = STAGE_LABELS[stage] || stage;
    const title = label.charAt(0).toUpperCase() + label.slice(1);
    return `⚠ Phụ đề tạo bằng phiên bản cũ (từ bước "${title}") — làm mới có thể tốn phí.`;
  }

  const VOICE_STATE_LABELS = Object.freeze({ off: "Đã tắt", preparing: "Đang chuẩn bị", on: "Đang bật" });

  /**
   * Dòng "Voice sub" của thẻ trong popup, vd. "Đang bật · 12.345 ký tự · ≈ $0.37" (add-voice-sub). `voice` là phần
   * `voice` của `getStatus`; thiếu (content script cũ) hoặc chưa bật lần nào trên video này → null. Chưa biết lượng
   * dùng (`usage` null) → chỉ trạng thái.
   */
  function voiceStatusText(voice) {
    if (!voice || !voice.used) return null;
    const parts = [VOICE_STATE_LABELS[voice.state] || VOICE_STATE_LABELS.off];
    const { chars, cost_usd: cost } = voice.usage || {};
    if (Number.isFinite(chars)) parts.push(`${chars.toLocaleString("vi-VN")} ký tự`);
    if (Number.isFinite(cost)) parts.push(cost > 0 && cost < 0.01 ? "< $0.01" : `≈ $${cost.toFixed(2)}`);
    return parts.join(" · ");
  }

  /**
   * Chỉ số cue cuối cùng có `start <= t` (binary search), hoặc -1 khi `t` trước cue đầu / dữ liệu không hợp lệ.
   * `cues` sắp theo `start` tăng dần, không chồng thời gian (bất biến của resegment.py). Dùng được cho mọi mảng có `start`.
   */
  function lastStartedIndex(cues, t) {
    if (!Array.isArray(cues) || cues.length === 0 || typeof t !== "number" || Number.isNaN(t)) return -1;
    let lo = 0;
    let hi = cues.length - 1;
    let found = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cues[mid].start <= t) {
        found = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    return found;
  }

  /**
   * Tìm cue chứa thời điểm `t` (start <= t < end).
   * Trả chỉ số cue, hoặc -1 khi `t` rơi vào khoảng lặng / ngoài phạm vi.
   */
  function findCueIndex(cues, t) {
    const found = lastStartedIndex(cues, t);
    if (found === -1) return -1;
    return t < cues[found].end ? found : -1;
  }

  /**
   * Câu hiển thị trong hộp nổi: chỉ câu đang nói (add-floating-caption D59).
   * Neo là cue cuối cùng đã bắt đầu; trong khoảng lặng giữ câu vừa nói nhưng `current = -1` (vẽ nhạt).
   * Trước cue đầu / dữ liệu không hợp lệ: không có câu nào.
   * @returns {{items: number[], current: number}} — `items` có tối đa một chỉ số cue.
   */
  function captionWindow(cues, t) {
    const anchor = lastStartedIndex(cues, t);
    if (anchor === -1) return { items: [], current: -1 };
    return { items: [anchor], current: t < cues[anchor].end ? anchor : -1 };
  }

  // ------------------------------------------------- tua theo câu bằng A/S/D (add-sentence-shortcuts D133, D134)

  /** Khoảng lặng (giây) từ đó coi là hết câu khi không có `sid` (D134). */
  const SENTENCE_GAP = 2;
  /** A: đã quá đầu câu hiện tại hơn chừng này giây thì về đầu câu hiện tại, không thì câu trước (D137). */
  const PREV_RESTART = 3;
  /** Dung sai khi trình duyệt tua tới hơi sớm hơn `start` (D133). */
  const SEEK_TOLERANCE = 0.05;
  const SENTENCE_END_RE = /[.?!…]$/;
  const CLOSERS_RE = /[\s"'”’)\]]+$/;

  /** Chữ dùng để xét hết câu: EN, rỗng thì VI. */
  const sentenceText = (c) => {
    const en = c && typeof c.en === "string" ? c.en.trim() : "";
    if (en) return en;
    return c && typeof c.vi === "string" ? c.vi.trim() : "";
  };

  /**
   * Chỉ số cue mở đầu mỗi câu (D133). Mọi cue có `sid` nguyên → theo `sid`; ngược lại (D134) cue `i+1` mở câu mới
   * khi chữ cue `i` (bỏ dấu đóng `" ' ” ’ ) ]` cuối) tận cùng bằng `. ? ! …`, hoặc trước khoảng lặng ≥ 2 s. Hai cue liền
   * nhau cùng chữ (lát cắt của một cue do `mergeTracks` tạo khi chỉ track kia đổi) không bị tách theo dấu câu.
   * @returns {number[]} tăng dần, phần tử đầu là 0; `cues` rỗng/sai → `[]`.
   */
  function sentenceStarts(cues) {
    if (!Array.isArray(cues) || !cues.length) return [];
    const bySid = cues.every((c) => c && Number.isInteger(c.sid));
    const starts = [0];
    for (let i = 0; i + 1 < cues.length; i += 1) {
      const a = cues[i];
      const b = cues[i + 1];
      let boundary;
      if (bySid) {
        boundary = b.sid !== a.sid;
      } else {
        const text = sentenceText(a);
        const ends = SENTENCE_END_RE.test(text.replace(CLOSERS_RE, "")) && text !== sentenceText(b);
        boundary = ends || b.start - a.end >= SENTENCE_GAP;
      }
      if (boundary) starts.push(i + 1);
    }
    return starts;
  }

  /**
   * Thời điểm cần tua khi nhấn `key` (`"A"` lùi, `"S"` câu hiện tại, `"D"` câu sau) tại thời điểm `t` (D133),
   * hoặc `null` khi không làm gì. Câu hiện tại = câu chứa cue cuối cùng đã bắt đầu tại `t + 0,05` (khoảng lặng sau
   * câu thuộc câu vừa nói). A kiểu nút "Previous" (D137): `t` quá đầu câu hiện tại hơn 3 s → đầu câu hiện tại, ngược lại
   * đầu câu trước (ở câu đầu thì đầu câu đầu). Ở câu cuối, D → `null`; trước cue đầu chỉ D có tác dụng.
   * `starts`: kết quả `sentenceStarts(cues)`.
   */
  function sentenceTarget(cues, starts, t, key) {
    if (!Array.isArray(starts) || !starts.length || typeof t !== "number" || Number.isNaN(t)) return null;
    const idx = lastStartedIndex(cues, t + SEEK_TOLERANCE);
    if (idx === -1) return key === "D" ? cues[starts[0]].start : null;
    let lo = 0;
    let hi = starts.length - 1;
    let g = 0;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (starts[mid] <= idx) {
        g = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    if (key === "S") return cues[starts[g]].start;
    if (key === "A") {
      const current = cues[starts[g]].start;
      return t - current > PREV_RESTART ? current : cues[starts[Math.max(g - 1, 0)]].start;
    }
    if (key === "D") return g + 1 < starts.length ? cues[starts[g + 1]].start : null;
    return null;
  }

  // ------------------------------------------------- glossary của người dùng trong câu EN (D113)

  const REGEX_CACHE_MAX = 10000; // > giới hạn 5000 mục của glossary
  const termRegexCache = new Map();

  /**
   * Regex của một từ/cụm: trọn từ (không nằm trong từ dài hơn), không phân biệt hoa thường, khoảng trắng giữa các
   * từ linh hoạt, chấp nhận đuôi số nhiều `s`/`es` ở từ cuối. Cache theo chữ đã chuẩn hoá.
   */
  function termRegex(term) {
    const key = String(term || "").replace(/\s+/g, " ").trim().toLowerCase();
    if (!key) return null;
    let re = termRegexCache.get(key);
    if (!re) {
      const body = key.split(" ").map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+");
      re = new RegExp(`(?<![\\p{L}\\p{N}])${body}(?:s|es)?(?![\\p{L}\\p{N}])`, "iu");
      if (termRegexCache.size >= REGEX_CACHE_MAX) termRegexCache.clear();
      termRegexCache.set(key, re);
    }
    return re;
  }

  /**
   * Các mục glossary có trong câu EN của cue, theo vị trí xuất hiện, không trùng (D113). Hai mục cùng vị trí →
   * mục dài hơn trước. `entries`: mảng mục `{term, …}` của glossary người dùng.
   */
  function glossaryLines(cue, entries) {
    const text = cue && typeof cue.en === "string" ? cue.en : "";
    if (!text || !Array.isArray(entries) || !entries.length) return [];
    const found = [];
    const seen = new Set();
    for (const entry of entries) {
      if (!entry || typeof entry.term !== "string") continue;
      const key = entry.term.replace(/\s+/g, " ").trim().toLowerCase();
      if (!key || seen.has(key)) continue;
      const re = termRegex(key);
      const m = re && re.exec(text);
      if (!m) continue;
      seen.add(key);
      found.push({ entry, at: m.index, len: m[0].length });
    }
    found.sort((a, b) => a.at - b.at || b.len - a.len);
    return found.map((f) => f.entry);
  }

  /** Một từ: chữ/số, cho phép `'`, `’`, `-`, `.` nằm giữa (don't, state-of-the-art, GPT-4, e.g). */
  const WORD_RE = /[\p{L}\p{N}]+(?:['’.\-][\p{L}\p{N}]+)*/gu;

  /**
   * Tách dòng EN thành token để vẽ span bấm được (D111): `{text, word}` theo thứ tự, ghép lại đúng chuỗi gốc.
   * `word=true` là từ; phần còn lại (khoảng trắng, dấu câu) là `word=false`.
   */
  function tokenizeLine(text) {
    const s = typeof text === "string" ? text : "";
    const out = [];
    let last = 0;
    for (const m of s.matchAll(WORD_RE)) {
      if (m.index > last) out.push({ text: s.slice(last, m.index), word: false });
      out.push({ text: m[0], word: true });
      last = m.index + m[0].length;
    }
    if (last < s.length) out.push({ text: s.slice(last), word: false });
    return out;
  }

  /**
   * Cụm từ giữa hai token từ `a` và `b` (chỉ số trong mảng của `tokenizeLine`, thứ tự nào cũng được), giữ dấu nối
   * ở giữa, gộp khoảng trắng. Token không phải từ ở hai đầu → bỏ.
   */
  function phraseOf(tokens, a, b) {
    if (!Array.isArray(tokens)) return "";
    let lo = Math.max(0, Math.min(a, b));
    let hi = Math.min(tokens.length - 1, Math.max(a, b));
    while (lo <= hi && !(tokens[lo] && tokens[lo].word)) lo += 1;
    while (hi >= lo && !(tokens[hi] && tokens[hi].word)) hi -= 1;
    if (lo > hi) return "";
    return tokens.slice(lo, hi + 1).map((t) => t.text).join("").replace(/\s+/g, " ").trim();
  }

  const isNum = (x) => typeof x === "number" && Number.isFinite(x);
  const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

  /** Phần trăm 0–100, làm tròn bội 5; không phải số → `fallback`. */
  const percentStep5 = (x, fallback) => (isNum(x) ? clamp(Math.round(x / 5) * 5, 0, 100) : fallback);

  /** Chuẩn hoá cài đặt đọc từ storage: giá trị thiếu/sai → mặc định, số ngoài khoảng → kẹp lại. */
  function normalizeSettings(raw) {
    const s = raw || {};
    return {
      mode: MODES.includes(s.mode) ? s.mode : DEFAULT_SETTINGS.mode,
      fontScale: FONT_SCALES.includes(s.fontScale) ? s.fontScale : DEFAULT_SETTINGS.fontScale,
      showTerms: typeof s.showTerms === "boolean" ? s.showTerms : DEFAULT_SETTINGS.showTerms,
      hideNative: typeof s.hideNative === "boolean" ? s.hideNative : DEFAULT_SETTINGS.hideNative,
      bottomOffset: isNum(s.bottomOffset) ? clamp(Math.round(s.bottomOffset), 2, 40) : DEFAULT_SETTINGS.bottomOffset,
      bgOpacity: percentStep5(s.bgOpacity, DEFAULT_SETTINGS.bgOpacity),
      viFirst: typeof s.viFirst === "boolean" ? s.viFirst : DEFAULT_SETTINGS.viFirst,
      voiceDuck: percentStep5(s.voiceDuck, DEFAULT_SETTINGS.voiceDuck),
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
   * `[{start, end, en, vi}]` bằng quét ranh giới (D41): sắp theo `start`, không chồng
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
        cues.push({ start: bounds[i], end: bounds[i + 1], en: e, vi: v });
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

  // ---------------------------------------------------------------- cues.json (D47)

  const NOT_CUES_JSON = "File không đọc được: không phải cues.json của Vietsub";
  const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);

  /**
   * Đọc nội dung `cues.json` do pipeline xuất ra (`VideoResult`) cho video `videoId` (D47)
   * → `{cues: [{start, end, en, vi, sid?}], skipped}`.
   * Cue hỏng (thời gian sai, `en`/`vi` không phải chuỗi hoặc cả hai rỗng) và cue chồng thời gian với cue
   * vừa nhận → `skipped`. `sid` (số thứ tự câu) được giữ khi mọi cue nhận được có `sid` nguyên dương, không giảm theo
   * thời gian; ngược lại bỏ ở mọi cue (D135). `glossary`, `terms` của file cũ, `meta`, `id` và mọi trường khác bị bỏ (D116).
   * Không phải JSON / không phải cues.json / sai `video_id` / không còn cue hợp lệ → ném lỗi tiếng Việt.
   */
  function parseCuesJson(text, videoId) {
    let data;
    try {
      data = JSON.parse(String(text == null ? "" : text).replace(/^﻿/, ""));
    } catch (_) {
      throw new Error("File không đọc được: không phải JSON");
    }
    if (!isObj(data) || !Array.isArray(data.cues) || typeof data.video_id !== "string") throw new Error(NOT_CUES_JSON);
    if (videoId && data.video_id !== videoId) {
      throw new Error(`File thuộc video ${data.video_id}, không phải video đang mở`);
    }

    let skipped = 0;
    const valid = [];
    for (const c of data.cues) {
      const ok =
        isObj(c) && isNum(c.start) && isNum(c.end) && c.end > c.start && typeof c.en === "string" && typeof c.vi === "string";
      const en = ok ? c.en.trim() : "";
      const vi = ok ? c.vi.trim() : "";
      if (!ok || !(en || vi)) {
        skipped += 1;
        continue;
      }
      valid.push({ start: c.start, end: c.end, en, vi, sid: c.sid });
    }
    valid.sort((a, b) => a.start - b.start || a.end - b.end);
    const cues = [];
    for (const c of valid) {
      const last = cues[cues.length - 1];
      if (last && c.start < last.end) skipped += 1;
      else cues.push(c);
    }
    if (!cues.length) throw new Error("File không đọc được: không có cue hợp lệ nào");
    const keepSid = cues.every((c, i) => Number.isInteger(c.sid) && c.sid > 0 && (i === 0 || c.sid >= cues[i - 1].sid));
    for (const c of cues) if (!keepSid) delete c.sid;
    return { cues, skipped };
  }

  /**
   * Dữ liệu ghi vào `srt:<id>` khi bấm "Áp dụng" trong popup (D40, D49).
   * @param draft   `{videoId, en?: {name, cues}, vi?: {name, cues}}` (nháp .srt)
   *                hoặc `{videoId, full: {name, cues}}` (nháp cues.json) — file đã chọn chưa áp dụng.
   * @param applied giá trị đang lưu cho video (`{files, cues, kind?}`), hoặc null.
   * Nháp cues.json → `{kind: "cues", files: {cues}, cues}`, thay hoàn toàn bản đang lưu.
   * Nháp .srt: ngôn ngữ có trong bản nháp lấy từ bản nháp; ngôn ngữ chỉ có trong bản `.srt` đang lưu được tách lại
   * bằng `splitTrack`, giữ tên file cũ (đổi riêng file VI không làm mất EN). Bản đang lưu là cues.json thì không
   * tách gì (mỗi video một nguồn). Bản nháp không có file nào → null.
   * @returns {{kind?: "cues", files: object, cues: object[]} | null}
   */
  function planSrtApply(draft, applied) {
    if (!draft || !(draft.en || draft.vi || draft.full)) return null;
    if (draft.full) {
      const { name, cues } = draft.full;
      return { kind: "cues", files: { cues: name }, cues };
    }
    const fromSrt = applied && applied.kind !== "cues";
    const files = {};
    const tracks = {};
    for (const lang of ["en", "vi"]) {
      if (draft[lang]) {
        files[lang] = draft[lang].name;
        tracks[lang] = draft[lang].cues;
      } else if (fromSrt && applied.files && applied.files[lang] && Array.isArray(applied.cues)) {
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
    staleNotice,
    voiceStatusText,
    lastStartedIndex,
    findCueIndex,
    captionWindow,
    sentenceStarts,
    sentenceTarget,
    glossaryLines,
    tokenizeLine,
    phraseOf,
    normalizeSettings,
    videoIdFromUrl,
    parseSrt,
    parseCuesJson,
    mergeTracks,
    splitTrack,
    planSrtApply,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubCues = api;
})(typeof self !== "undefined" ? self : this);
