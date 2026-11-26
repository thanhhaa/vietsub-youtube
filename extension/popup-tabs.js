/*
 * Thanh tab của popup (remove-glossary-add-word-lookup D118): "Phụ đề", "Glossary", "Dịch vụ AI".
 * Ba tabpanel cùng một trang nên state của tab "Phụ đề" (file đang chọn, kết nối server) không mất khi đổi tab.
 * Tab đang chọn nhớ ở `chrome.storage.local["popupTab"]`. Đổi tab phát sự kiện `vietsub-tab` (detail = tên tab).
 */
(function (root) {
  "use strict";

  const TABS = ["subs", "glossary", "ai"];
  const DEFAULT_TAB = "subs";
  const normalizeTab = (t) => (TABS.includes(t) ? t : DEFAULT_TAB);

  function createTabs(deps) {
    const { buttons, panels, storage, onChange } = deps; // buttons/panels: {tên: Element}

    function show(tab) {
      const t = normalizeTab(tab);
      for (const name of TABS) {
        const on = name === t;
        buttons[name].setAttribute("aria-selected", on ? "true" : "false");
        buttons[name].tabIndex = on ? 0 : -1;
        panels[name].hidden = !on;
      }
      if (onChange) onChange(t);
      return t;
    }

    async function select(tab) {
      const t = show(tab);
      await storage.set({ popupTab: t });
      return t;
    }

    async function restore() {
      const got = (await storage.get("popupTab")) || {};
      return show(got.popupTab);
    }

    for (const name of TABS) {
      buttons[name].addEventListener("click", () => select(name));
      buttons[name].addEventListener("keydown", (e) => {
        const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!step) return;
        const next = TABS[(TABS.indexOf(name) + step + TABS.length) % TABS.length];
        select(next).then(() => buttons[next].focus && buttons[next].focus());
      });
    }
    return { show, select, restore };
  }

  const api = { TABS, DEFAULT_TAB, normalizeTab, createTabs };
  root.VietsubPopupTabs = api;
  if (typeof module === "object" && module.exports) module.exports = api;

  if (typeof document !== "undefined" && typeof chrome !== "undefined" && chrome.storage && document.getElementById("tab-subs")) {
    const pick = (prefix) => Object.fromEntries(TABS.map((t) => [t, document.getElementById(`${prefix}-${t}`)]));
    const tabs = createTabs({
      buttons: pick("tab"),
      panels: pick("panel"),
      storage: chrome.storage.local,
      onChange: (t) => document.dispatchEvent(new CustomEvent("vietsub-tab", { detail: t })),
    });
    tabs.restore();
  }
})(typeof self !== "undefined" ? self : globalThis);
