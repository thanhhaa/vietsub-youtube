/*
 * Tab "Glossary" của popup (remove-glossary-add-word-lookup D112, spec term-glossary): liệt kê mục của cặp ngôn ngữ
 * hiện hành, mới nhất trước, lọc theo chữ, xoá từng mục, báo khi đã gỡ mục cũ vì vượt giới hạn.
 * Mục chỉ được thêm/sửa từ hộp tra từ trên video, không thêm tay ở đây.
 *
 * `createGlossaryTab(deps)` nhận DOM và glossary store qua tham số để test bằng Node.
 */
(function (root) {
  "use strict";

  const G = root.VietsubGlossary || (typeof require === "function" ? require("./glossary-store.js") : null);
  const Langs = root.VietsubLangs || (typeof require === "function" ? require("./langs.js") : null);

  /** Một dòng hiển thị: `<Từ> /<IPA>/ (<từ loại>): <Nghĩa>` (D126). */
  function entryLabel(entry) {
    const head = entry.lemma || entry.term;
    const reading = entry.reading ? ` /${entry.reading}/` : "";
    const pos = entry.pos ? ` (${entry.pos})` : "";
    return { head, rest: `${reading}${pos}: ${entry.meaning}` };
  }

  /**
   * @param {{doc: Document, els: {filter: HTMLInputElement, list: Element, empty: Element, notice: Element,
   *          count: Element}, store: ReturnType<typeof G.createGlossaryStore>, getTarget: () => Promise<string>}} deps
   */
  function createGlossaryTab(deps) {
    const { doc, els, store } = deps;
    const getTarget = deps.getTarget || (async () => Langs.DEFAULT_TARGET);
    const src = Langs.SOURCE_LANG;

    function el(tag, cls, text) {
      const node = doc.createElement(tag);
      if (cls) node.className = cls;
      if (text !== undefined) node.textContent = text;
      return node;
    }

    async function render() {
      const tgt = await getTarget();
      const all = await store.list(src, tgt);
      const shown = els.filter.value.trim() ? await store.list(src, tgt, els.filter.value) : all;
      els.count.textContent = all.length ? `${all.length.toLocaleString("vi-VN")} mục` : "";
      els.list.textContent = "";
      for (const entry of shown) {
        const item = el("li", "gloss-item");
        item.dataset.term = entry.term;
        const text = el("div", "gloss-text");
        const { head, rest } = entryLabel(entry);
        text.append(el("b", null, head), el("span", null, rest));
        if (entry.term.toLowerCase() !== head.toLowerCase()) text.append(el("span", "hint", ` · tra từ “${entry.term}”`));
        const del = el("button", "btn btn-danger gloss-del", "Xoá");
        del.type = "button";
        del.title = `Xoá “${entry.term}” khỏi glossary`;
        del.addEventListener("click", async () => {
          await store.remove(src, tgt, entry.term);
          await render();
        });
        item.append(text, del);
        els.list.append(item);
      }
      els.empty.textContent = all.length
        ? "Không có mục nào khớp."
        : "Chưa có từ nào. Bấm vào một từ trên dòng tiếng Anh của phụ đề, rồi chọn “Thêm vào glossary”.";
      els.empty.hidden = shown.length > 0;

      const evicted = await store.eviction(src, tgt);
      els.notice.hidden = !evicted;
      els.notice.textContent = evicted
        ? `Glossary đã đủ ${G.LIMIT.toLocaleString("vi-VN")} mục nên đã gỡ ${evicted.count.toLocaleString("vi-VN")} mục cập nhật lâu nhất.`
        : "";
      return shown;
    }

    /** Người dùng đã thấy thông báo gỡ mục cũ → xoá để lần sau không hiện lại. */
    async function dismissEviction() {
      await store.clearEviction(src, await getTarget());
      await render();
    }

    els.filter.addEventListener("input", () => render());
    if (els.notice) els.notice.addEventListener("click", dismissEviction);
    return { render, dismissEviction };
  }

  const api = { entryLabel, createGlossaryTab };
  root.VietsubPopupGlossary = api;
  if (typeof module === "object" && module.exports) module.exports = api;

  if (typeof document !== "undefined" && typeof chrome !== "undefined" && chrome.storage && document.getElementById("gloss-list")) {
    const store = G.createGlossaryStore(chrome.storage.local);
    const tab = createGlossaryTab({
      doc: document,
      els: {
        filter: document.getElementById("gloss-filter"),
        list: document.getElementById("gloss-list"),
        empty: document.getElementById("gloss-empty"),
        notice: document.getElementById("gloss-notice"),
        count: document.getElementById("gloss-count"),
      },
      store,
      getTarget: async () => {
        const got = await chrome.storage.local.get("aiSettings");
        return Langs.normalizeTarget(got.aiSettings && got.aiSettings.targetLang);
      },
    });
    tab.render();
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === "local" && Object.keys(changes).some((k) => k.startsWith("glossary") || k === "aiSettings")) tab.render();
    });
  }
})(typeof self !== "undefined" ? self : globalThis);
