/*
 * Popup: tuỳ chọn hiển thị (chrome.storage.sync — content script áp ngay qua onChanged)
 * và địa chỉ server (chrome.storage.local — mỗi máy một giá trị, design D15).
 * Kiểm tra kết nối qua background (message `health`), không tự gọi fetch.
 */
(() => {
  "use strict";

  const { normalizeServerUrl, DEFAULT_SERVER_URL } = self.VietsubApi;
  const { normalizeSettings, FONT_SCALES } = self.VietsubCues;
  const SERVER_HINT = "Khởi động server:\ncd vietsub-youtube/server && uv run vietsub serve";

  const $ = (id) => document.getElementById(id);
  const fontSelect = $("fontScale");
  const urlInput = $("serverUrl");
  const status = $("server-status");

  for (const scale of FONT_SCALES) {
    const opt = document.createElement("option");
    opt.value = String(scale);
    opt.textContent = `${scale}%`;
    fontSelect.appendChild(opt);
  }

  // ---------------------------------------------------------------- hiển thị

  function renderSettings(settings) {
    for (const radio of document.querySelectorAll('input[name="mode"]')) radio.checked = radio.value === settings.mode;
    fontSelect.value = String(settings.fontScale);
    $("showTerms").checked = settings.showTerms;
    $("hideNative").checked = settings.hideNative;
  }

  chrome.storage.sync.get(null, (raw) => renderSettings(normalizeSettings(raw)));

  for (const radio of document.querySelectorAll('input[name="mode"]')) {
    radio.addEventListener("change", () => radio.checked && chrome.storage.sync.set({ mode: radio.value }));
  }
  fontSelect.addEventListener("change", () => chrome.storage.sync.set({ fontScale: Number(fontSelect.value) }));
  $("showTerms").addEventListener("change", (e) => chrome.storage.sync.set({ showTerms: e.target.checked }));
  $("hideNative").addEventListener("change", (e) => chrome.storage.sync.set({ hideNative: e.target.checked }));

  // ---------------------------------------------------------------- server

  function setStatus(text, cls) {
    status.textContent = text;
    status.className = cls || "";
  }

  function checkHealth() {
    setStatus("Đang kiểm tra…");
    chrome.runtime.sendMessage({ type: "health" }, (res) => {
      if (chrome.runtime.lastError || !res) return setStatus("Không liên lạc được với extension.", "bad");
      if (res.ok) return setStatus(`Đã kết nối — vietsub ${res.result.version || ""}`.trim(), "ok");
      if (res.error.kind === "unreachable") {
        return setStatus(`Không kết nối được server tại ${res.error.serverUrl}.\n${SERVER_HINT}`, "bad");
      }
      setStatus(`Lỗi: ${res.error.message}`, "bad");
    });
  }

  chrome.storage.local.get("serverUrl", ({ serverUrl }) => {
    urlInput.value = serverUrl || DEFAULT_SERVER_URL;
    checkHealth();
  });

  function save() {
    let url;
    try {
      url = normalizeServerUrl(urlInput.value);
    } catch (err) {
      return setStatus(err.message, "bad");
    }
    urlInput.value = url;
    const done = () => checkHealth();
    if (url === DEFAULT_SERVER_URL) chrome.storage.local.remove("serverUrl", done);
    else chrome.storage.local.set({ serverUrl: url }, done);
  }

  $("saveServer").addEventListener("click", save);
  urlInput.addEventListener("keydown", (e) => e.key === "Enter" && save());
  $("resetServer").addEventListener("click", () => {
    urlInput.value = DEFAULT_SERVER_URL;
    save();
  });
})();
