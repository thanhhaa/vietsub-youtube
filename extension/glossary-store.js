/*
 * Glossary của người dùng (remove-glossary-add-word-lookup D112): `chrome.storage.local`, mỗi cặp ngôn ngữ một
 * khoá `glossary:<src>-<tgt>` chứa map `normKey → entry`.
 * Entry: {term, src, tgt, lemma, reading, pos, meaning, context, videoId, addedAt, updatedAt} (thời gian: ms).
 *
 * `createGlossaryStore(storage)` nhận một đối tượng giống `chrome.storage.local` (`get(key)` → Promise
 * `{[key]: value}`, `set(obj)` → Promise, `remove(key)` → Promise), để test không cần `chrome`.
 * Mục chỉ được tạo/sửa qua `upsert`, gọi khi người dùng bấm "Thêm vào glossary" hoặc "Tra lại" (spec term-glossary).
 */
(function (root) {
  "use strict";

  const LIMIT = 5000;
  const MAX = { term: 100, lemma: 100, reading: 200, pos: 20, meaning: 300, context: 1000, videoId: 20 };

  const Langs = root.VietsubLangs || (typeof require === "function" ? require("./langs.js") : null);

  /** Khoá so trùng: chữ thường, gộp khoảng trắng. */
  function normKey(term) {
    return String(term == null ? "" : term).replace(/\s+/g, " ").trim().toLowerCase();
  }

  const storageKey = (src, tgt) => `glossary:${Langs.pairKey(src, tgt)}`;
  const evictionKey = (src, tgt) => `glossaryEvicted:${Langs.pairKey(src, tgt)}`;

  function clip(value, max) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim().slice(0, max);
  }

  /**
   * Dạng hiển thị `<Từ> /<IPA>/ (<từ loại>): <Nghĩa>` (D112): `head` in đậm, `rest` là phần còn lại. Chữ cái đầu của
   * từ viết hoa (từ đã có chữ hoa như "AI", "AlexNet", "iPhone" giữ nguyên).
   */
  function entryLabel(entry) {
    const e = entry || {};
    const word = String(e.lemma || e.term || "");
    // đã có chữ hoa (AI, AlexNet, iPhone) → giữ nguyên cách viết; toàn chữ thường → viết hoa chữ cái đầu
    const head = /\p{Lu}/u.test(word) ? word : word.charAt(0).toUpperCase() + word.slice(1);
    const reading = e.reading ? ` /${e.reading}/` : "";
    const pos = e.pos || e.part_of_speech ? ` (${e.pos || e.part_of_speech})` : "";
    return { head, rest: `${reading}${pos}: ${e.meaning || ""}` };
  }

  /**
   * Dòng của khung thuật ngữ cho một cue (task 8.1): các mục sổ từ có trong câu EN (`glossaryLines`, D113) theo
   * dạng `entryLabel`. Dùng chung cho overlay và hộp nổi.
   */
  function termRows(cue, entries) {
    const Cues = root.VietsubCues || (typeof require === "function" ? require("./cues.js") : null);
    return Cues.glossaryLines(cue, entries).map(entryLabel);
  }

  const byNewest = (a, b) => (b.updatedAt || 0) - (a.updatedAt || 0);

  function createGlossaryStore(storage, options) {
    const now = (options && options.now) || (() => Date.now());

    async function readMap(src, tgt) {
      const key = storageKey(src, tgt);
      const got = (await storage.get(key)) || {};
      const map = got[key];
      return map && typeof map === "object" && !Array.isArray(map) ? map : {};
    }

    /** Mọi mục của cặp ngôn ngữ, mới nhất trước; `filter` lọc theo chữ trong từ/cụm hoặc dạng gốc. */
    async function list(src, tgt, filter) {
      const want = normKey(filter);
      const entries = Object.values(await readMap(src, tgt)).filter((e) => e && typeof e.term === "string");
      const shown = want
        ? entries.filter((e) => normKey(e.term).includes(want) || normKey(e.lemma).includes(want))
        : entries;
      return shown.sort(byNewest);
    }

    async function get(src, tgt, term) {
      return (await readMap(src, tgt))[normKey(term)] || null;
    }

    /**
     * Thêm hoặc cập nhật tại chỗ mục của `fields.term` (không tạo mục trùng). Quá `LIMIT` → gỡ mục có `updatedAt`
     * cũ nhất và ghi số mục đã gỡ để tab "Glossary" báo.
     * @returns {Promise<{entry: object, created: boolean, evicted: object[]}>}
     */
    async function upsert(src, tgt, fields) {
      const key = normKey(fields && fields.term);
      if (!key) throw new Error("Thiếu từ cần lưu");
      if (!clip(fields.meaning, MAX.meaning)) throw new Error("Thiếu nghĩa");
      const map = await readMap(src, tgt);
      const old = map[key];
      const t = now();
      const entry = {
        term: old ? old.term : clip(fields.term, MAX.term),
        src,
        tgt,
        lemma: clip(fields.lemma, MAX.lemma),
        reading: clip(fields.reading, MAX.reading).replace(/^\/+|\/+$/g, ""),
        pos: clip(fields.pos, MAX.pos),
        meaning: clip(fields.meaning, MAX.meaning),
        context: clip(fields.context, MAX.context),
        videoId: clip(fields.videoId, MAX.videoId),
        addedAt: old ? old.addedAt : t,
        updatedAt: t,
      };
      map[key] = entry;

      const evicted = [];
      const keys = Object.keys(map);
      if (keys.length > LIMIT) {
        const oldest = keys.filter((k) => k !== key).sort((a, b) => (map[a].updatedAt || 0) - (map[b].updatedAt || 0));
        for (const k of oldest.slice(0, keys.length - LIMIT)) {
          evicted.push(map[k]);
          delete map[k];
        }
      }
      const write = { [storageKey(src, tgt)]: map };
      if (evicted.length) {
        const prev = (await storage.get(evictionKey(src, tgt)))[evictionKey(src, tgt)];
        write[evictionKey(src, tgt)] = { count: ((prev && prev.count) || 0) + evicted.length, at: t };
      }
      await storage.set(write);
      return { entry, created: !old, evicted };
    }

    /** Gỡ mục; trả `true` nếu có mục để gỡ. */
    async function remove(src, tgt, term) {
      const map = await readMap(src, tgt);
      const key = normKey(term);
      if (!map[key]) return false;
      delete map[key];
      await storage.set({ [storageKey(src, tgt)]: map });
      return true;
    }

    /** Số mục đã bị gỡ vì vượt giới hạn (chưa báo), hoặc null. */
    async function eviction(src, tgt) {
      const got = (await storage.get(evictionKey(src, tgt)))[evictionKey(src, tgt)];
      return got && got.count ? got : null;
    }

    async function clearEviction(src, tgt) {
      await storage.remove(evictionKey(src, tgt));
    }

    return { list, get, upsert, remove, eviction, clearEviction };
  }

  const api = { LIMIT, normKey, storageKey, evictionKey, entryLabel, termRows, createGlossaryStore };
  root.VietsubGlossary = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
