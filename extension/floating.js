/*
 * Hộp phụ đề nổi (add-floating-caption): cửa sổ Document Picture-in-Picture mở từ click của nút
 * "Hộp nổi" trên player (D57). Chỉ hiện câu đang nói (D59), vòng đồng bộ chạy bằng
 * requestAnimationFrame của cửa sổ PiP nên vẫn chạy khi tab YouTube bị ẩn (D58).
 * Module không giữ trạng thái phụ đề: mỗi khung hình đọc `getView()` của content.js (D62).
 * DOM chỉ dựng bằng createElement/textContent — document PiP theo Trusted Types của YouTube (D60).
 */
(function (root) {
  "use strict";

  const C = root.VietsubCues;
  const SEL = root.VietsubSelectors;
  const G = root.VietsubGlossary;

  const BASE_FONT_PX = 20; // × fontScale / 100 (D60)
  const LINE_HEIGHT = 1.45;
  const PAD_PX = 10; // padding trên/dưới của hộp
  const WIDTH_PX = 640;
  const INITIAL_LINES = 3; // 1 thuật ngữ + 1 câu song ngữ × 2 dòng (D60)

  const MSG = {
    ad: "Đang chiếu quảng cáo — phụ đề tạm ẩn",
    off: "Phụ đề Vietsub đang tắt",
    noVideo: "Không có video đang phát",
    noSubs: "Video này chưa có phụ đề Vietsub",
    unreachable: "Không kết nối được server vietsub",
  };

  const CSS = `
html, body { margin: 0; height: 100%; background: #000; overflow: hidden; }
body {
  color: #fff;
  font-family: Roboto, "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
.vf-root {
  --vf-font: 20px;
  box-sizing: border-box;
  height: 100%;
  padding: ${PAD_PX}px 14px;
  display: flex;
  flex-direction: column;
  /* khối thuật ngữ + câu nằm chính giữa hộp, cả ngang lẫn dọc; tràn thì bám mép trên (safe) (D60) */
  justify-content: safe center;
  align-items: center;
  text-align: center;
  font-size: var(--vf-font);
  line-height: ${LINE_HEIGHT};
}
.vf-root [hidden] { display: none !important; }
.vf-terms {
  flex: none;
  margin: 0 0 0.2em;
  padding: 0 0.5em;
  border-left: 3px solid #ffd54a;
  font-size: 0.72em;
  text-align: left;
}
.vf-term b { color: #ffd54a; font-weight: 600; }
.vf-notice {
  flex: none;
  color: #bdbdbd;
  font-size: 0.8em;
}
.vf-lines {
  flex: 0 1 auto;
  min-height: 0;
  max-width: 100%;
  overflow: hidden;
}
.vf-cue { flex: none; opacity: 0.6; }
.vf-cue.vf-current { opacity: 1; }
.vf-en, .vf-vi { overflow-wrap: anywhere; }
/* song ngữ: dòng ở trên luôn nhỏ và nhạt hơn */
.vf-root[data-mode="bilingual"]:not([data-order="vi-first"]) .vf-en,
.vf-root[data-mode="bilingual"][data-order="vi-first"] .vf-vi { font-size: 0.82em; color: #e0e0e0; }
.vf-root[data-mode="en"] .vf-vi,
.vf-root[data-mode="vi"] .vf-en { display: none; }
`;

  const fontPx = (settings) => (BASE_FONT_PX * ((settings && settings.fontScale) || 100)) / 100;
  /** Chiều cao nội dung (innerHeight) cho `lines` dòng chữ ở cỡ chữ hiện tại. */
  const heightFor = (lines, settings) => Math.round(PAD_PX * 2 + lines * LINE_HEIGHT * fontPx(settings));

  /** Thông báo thay cho chữ, theo thứ tự ở D62; null = vẽ chữ. */
  function noticeFor(view, ad) {
    if (ad) return MSG.ad;
    if (view.status === "off") return MSG.off;
    if (!view.videoId) return MSG.noVideo;
    if (view.status === "error") return view.message ? `Lỗi: ${view.message}` : MSG.noSubs;
    if (view.status === "unreachable") return MSG.unreachable;
    if (view.status === "no_subs" || view.status === "processing") return MSG.noSubs;
    return null;
  }

  function create({ getPlayer, getVideo, getView, onClose } = {}) {
    const dpip = root.documentPictureInPicture;
    const supported = !!(dpip && typeof dpip.requestWindow === "function");

    let pipWindow = null;
    let opening = false;
    let dom = null;
    let rafId = 0;
    let win3 = null; // kết quả captionWindow của khung hình gần nhất
    let lastCues = null;
    let lastVideoId = null;
    let dirty = true; // vẽ lại ở khung hình kế tiếp dù chỉ số không đổi (đổi video, tải lại phụ đề)
    let lastKey = "";

    const isOpen = () => !!pipWindow;

    // ------------------------------------------------------------ DOM

    function build(win) {
      const doc = win.document;
      const mk = (tag, className, text) => {
        const node = doc.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
      };
      doc.title = "Vietsub";
      const style = mk("style");
      style.textContent = CSS;
      doc.head.appendChild(style);

      const rootEl = mk("div", "vf-root");
      const terms = mk("div", "vf-terms");
      terms.hidden = true;
      const notice = mk("div", "vf-notice");
      notice.hidden = true;
      const lines = mk("div", "vf-lines");
      rootEl.append(terms, notice, lines);
      doc.body.appendChild(rootEl);
      dom = { win, mk, root: rootEl, terms, notice, lines };
    }

    function render(view, notice) {
      const { mk } = dom;
      const settings = view.settings || C.DEFAULT_SETTINGS;
      dom.root.dataset.mode = settings.mode;
      dom.root.dataset.order = settings.viFirst ? "vi-first" : "en-first";
      dom.root.style.setProperty("--vf-font", `${fontPx(settings)}px`);

      dom.notice.textContent = notice || "";
      dom.notice.hidden = !notice;

      const items = notice || !win3 ? [] : win3.items;
      dom.lines.replaceChildren(
        ...items.map((i) => {
          const cue = view.cues[i] || {};
          const node = mk("div", i === win3.current ? "vf-cue vf-current" : "vf-cue");
          const en = cue.en ? mk("div", "vf-en", cue.en) : null;
          const vi = cue.vi ? mk("div", "vf-vi", cue.vi) : null;
          for (const line of settings.viFirst ? [vi, en] : [en, vi]) if (line) node.appendChild(line);
          return node;
        }),
      );

      const cur = !notice && win3 && win3.current >= 0 ? view.cues[win3.current] : null;
      const termLines = cur && settings.showTerms ? G.termRows(cur, view.glossaryEntries || []) : [];
      dom.terms.replaceChildren(
        ...termLines.map(({ head, rest }) => {
          const row = mk("div", "vf-term");
          row.append(mk("b", null, head), dom.win.document.createTextNode(rest));
          return row;
        }),
      );
      dom.terms.hidden = termLines.length === 0;
    }

    // ------------------------------------------------------------ vòng đồng bộ (D58)

    function frame() {
      if (!pipWindow) return;
      rafId = pipWindow.requestAnimationFrame(frame);
      const view = getView() || {};
      const player = getPlayer && getPlayer();
      const video = getVideo && getVideo();
      const ad = !!(player && player.classList.contains(SEL.adShowingClass));
      const notice = noticeFor(view, ad);
      const cues = Array.isArray(view.cues) ? view.cues : [];

      // cùng chỉ số nhưng khác mảng cues (đổi video, tải lại phụ đề) → vẫn phải vẽ lại
      if (cues !== lastCues || view.videoId !== lastVideoId) dirty = true;
      lastCues = cues;
      lastVideoId = view.videoId;

      win3 = notice ? null : C.captionWindow(cues, video ? video.currentTime : NaN);

      const s = view.settings || {};
      const key = notice
        ? `n|${notice}|${s.fontScale}`
        : `w|${win3.items.join(",")}|${win3.current}|${s.mode}|${s.viFirst}|${s.fontScale}|${s.showTerms}`;
      if (dirty || key !== lastKey) {
        dirty = false;
        lastKey = key;
        render({ ...view, cues }, notice);
      }
    }

    // ------------------------------------------------------------ mở / đóng

    function cleanup() {
      if (pipWindow && rafId) pipWindow.cancelAnimationFrame(rafId);
      rafId = 0;
      pipWindow = null;
      dom = null;
      win3 = null;
      lastCues = null;
      lastVideoId = null;
      lastKey = "";
      dirty = true;
    }

    let closeWaiters = [];

    function handlePageHide() {
      if (!pipWindow) return;
      cleanup();
      if (onClose) onClose();
      const waiters = closeWaiters;
      closeWaiters = [];
      for (const resolve of waiters) resolve();
    }

    /** Phải gọi ngay trong handler `click` trên trang (cần transient user activation, D57). */
    async function open() {
      if (!supported) return false;
      if (pipWindow || opening) return isOpen();
      opening = true;
      try {
        const settings = (getView() || {}).settings;
        const win = await dpip.requestWindow({
          width: WIDTH_PX,
          height: heightFor(INITIAL_LINES, settings),
          disallowReturnToOpener: true,
        });
        pipWindow = win;
        win.addEventListener("pagehide", handlePageHide, { once: true });
        build(win);
        dirty = true;
        rafId = win.requestAnimationFrame(frame);
        return true;
      } finally {
        opening = false;
      }
    }

    /**
     * Đóng cửa sổ; dọn dẹp và `onClose` chạy qua `pagehide` như mọi đường đóng khác (D64).
     * `pagehide` đến sau `close()` (không đồng bộ) → Promise xong khi hộp đã đóng hẳn (tối đa 1 giây).
     */
    function close() {
      if (!pipWindow) return Promise.resolve();
      const done = new Promise((resolve) => {
        closeWaiters.push(resolve);
        setTimeout(resolve, 1000);
      });
      pipWindow.close();
      return done;
    }

    /** Khung hình kế tiếp vẽ lại hộp (đổi video, tải lại phụ đề, đổi trạng thái). */
    function refresh() {
      dirty = true;
    }

    return { supported, isOpen, open, close, refresh };
  }

  root.VietsubFloating = { create, noticeFor };
})(typeof self !== "undefined" ? self : this);
