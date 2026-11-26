/*
 * Hộp tra từ trên overlay (remove-glossary-add-word-lookup D111, D112, D122, task 7.3).
 *
 * - Mở hộp: dừng video nếu đang phát (nhớ `wasPlaying`), tìm từ trong sổ từ. Không gửi request nào.
 * - Từ chưa có: "Thêm vào glossary", "Dịch nghĩa", "Phát âm". "Dịch nghĩa" tra một lần (không lưu); "Thêm" sau đó
 *   dùng lại kết quả (`saveLookup`, không gọi server); "Thêm" thẳng thì tra rồi lưu (`lookupWord save=true`).
 * - Từ đã có: hiện mục đã lưu ngay, "Tra lại" (tra và ghi đè) và "Phát âm".
 * - Đóng bằng ×, Esc hoặc bấm ra ngoài (content.js gọi `close`) → phát tiếp nếu trước đó đang phát.
 * - Mọi nội dung gán qua `textContent` (kết quả AI không bao giờ thành HTML).
 *
 * `createLookupBox(deps)` nhận DOM, `send` (message tới service worker), sổ từ, bộ phát âm và điều khiển video qua
 * tham số để test bằng Node.
 */
(function (root) {
  "use strict";

  const G = root.VietsubGlossary || (typeof require === "function" ? require("./glossary-store.js") : null);
  const Langs = root.VietsubLangs || (typeof require === "function" ? require("./langs.js") : null);

  /**
   * @param {{doc: Document, send: (msg: object) => Promise<{ok: boolean, result?: any, error?: {message: string}}>,
   *          store: {get: Function}, speaker: {speak: (text: string, lang: string) => Promise<{ok: boolean,
   *          message?: string}>}, getTarget: () => Promise<string>, video: {isPlaying: () => boolean,
   *          pause: () => void, play: () => void}}} deps
   */
  function createLookupBox(deps) {
    const { doc, send, store, speaker, video } = deps;
    const src = Langs.SOURCE_LANG;

    const box = doc.createElement("div");
    box.className = "vietsub-lookup";
    box.hidden = true;
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Tra từ");

    let st = null; // {text, sentence, videoId, tgt, saved, lookup, busy, error, note, wasPlaying}
    let opened = 0; // tăng mỗi lần mở → bỏ kết quả của hộp cũ

    function el(tag, cls, text) {
      const n = doc.createElement(tag);
      if (cls) n.className = cls;
      if (text !== undefined) n.textContent = text;
      return n;
    }

    function button(label, cls, onClick) {
      const b = el("button", `vietsub-lookup-btn ${cls || ""}`.trim(), label);
      b.type = "button";
      b.disabled = !!(st && st.busy);
      b.addEventListener("click", (e) => {
        if (e && e.stopPropagation) e.stopPropagation();
        if (e && e.preventDefault) e.preventDefault();
        return onClick();
      });
      return b;
    }

    function resultLine(entry) {
      const { head, rest } = G.entryLabel(entry);
      const p = el("p", "vietsub-lookup-result");
      p.append(el("b", null, head), doc.createTextNode(rest));
      return p;
    }

    function render() {
      if (!st) {
        box.replaceChildren();
        box.hidden = true;
        return;
      }
      const head = el("div", "vietsub-lookup-head");
      head.append(el("span", "vietsub-lookup-term", st.text), button("×", "vietsub-lookup-close", () => close()));
      const parts = [head];
      const shown = st.saved || st.lookup;
      if (shown) parts.push(resultLine(st.saved || { ...st.lookup, pos: st.lookup.part_of_speech }));
      if (st.note) parts.push(el("p", "vietsub-lookup-note", st.note));
      if (st.busy) parts.push(el("p", "vietsub-lookup-note", "Đang tra…"));
      if (st.error) parts.push(el("p", "vietsub-lookup-error", st.error));
      const row = el("div", "vietsub-lookup-actions");
      if (st.saved) {
        row.append(button("Tra lại", "", relookup));
      } else {
        row.append(button("Thêm vào glossary", "vietsub-lookup-primary", add));
        if (!st.lookup) row.append(button("Dịch nghĩa", "", translate));
      }
      row.append(button("Phát âm", "", pronounce));
      parts.push(row);
      box.replaceChildren(...parts);
      box.hidden = false;
    }

    async function open({ text, sentence, videoId }) {
      const t = String(text || "").replace(/\s+/g, " ").trim();
      if (!t) return;
      const id = ++opened;
      const wasPlaying = st ? st.wasPlaying : !!video.isPlaying();
      if (!st && wasPlaying) video.pause();
      const tgt = Langs.normalizeTarget(await deps.getTarget());
      st = { text: t, sentence, videoId, tgt, saved: null, lookup: null, busy: false, error: "", note: "", wasPlaying };
      render();
      let saved = null;
      try {
        saved = await store.get(src, tgt, t);
      } catch (_) {
        saved = null;
      }
      if (id !== opened || !st) return;
      if (saved) {
        st.saved = saved;
        st.note = "Đã có trong glossary.";
      }
      render();
    }

    /** Đóng hộp; phát tiếp chỉ khi video đang phát lúc mở. */
    function close() {
      if (!st) return;
      const resume = st.wasPlaying;
      st = null;
      opened += 1;
      render();
      if (resume) video.play();
    }

    async function run(msg, onOk) {
      if (!st || st.busy) return;
      const id = opened;
      st.busy = true;
      st.error = "";
      render();
      let res;
      try {
        res = await send(msg);
      } catch (err) {
        res = { ok: false, error: { message: String((err && err.message) || err) } };
      }
      if (id !== opened || !st) return;
      st.busy = false;
      if (res && res.ok) onOk(res.result || {});
      else st.error = (res && res.error && res.error.message) || "Tra từ lỗi.";
      render();
    }

    function base() {
      return { text: st.text, sentence: st.sentence, videoId: st.videoId };
    }

    const translate = () => run({ type: "lookupWord", ...base(), save: false }, (r) => {
      st.lookup = r.lookup;
    });

    function add() {
      const onSaved = (r) => {
        st.saved = (r.saved && r.saved.entry) || null;
        st.lookup = null;
        st.note = "Đã thêm vào glossary.";
      };
      if (st && st.lookup) return run({ type: "saveLookup", lookup: st.lookup, sentence: st.sentence, videoId: st.videoId }, onSaved);
      return run({ type: "lookupWord", ...base(), save: true }, onSaved);
    }

    const relookup = () => run({ type: "lookupWord", ...base(), save: true }, (r) => {
      st.saved = (r.saved && r.saved.entry) || st.saved;
      st.note = "Đã cập nhật glossary.";
    });

    async function pronounce() {
      if (!st) return;
      const res = await speaker.speak(st.text, Langs.TTS_LANGS[src]);
      if (!st) return;
      st.error = res && res.ok ? "" : (res && res.message) || "Không phát âm được.";
      render();
    }

    return {
      element: box,
      open,
      close,
      isOpen: () => !!st,
      /** Cho test: thao tác như bấm nút. */
      actions: { translate, add, relookup, pronounce },
    };
  }

  const api = { createLookupBox };
  root.VietsubWordLookup = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
