/*
 * Content script trên youtube.com (design D15): nút Vietsub, poll job, overlay phụ đề,
 * khung thuật ngữ, ẩn phụ đề gốc. Không gọi server trực tiếp — mọi request đi qua
 * background (api.js) bằng message theo ý nghĩa.
 * Bảng "Kiểm tra bản dịch" (panel.js, D35) có khi video có phụ đề từ server local; sau thao tác
 * làm đổi bản dịch/glossary, phụ đề được tải lại tại chỗ (không tải lại trang).
 * Popup hỏi trạng thái qua message `getStatus` và bật/tắt qua `setEnabled` (D38). Phụ đề nạp tay
 * (`srt:<id>` trong storage.local, D42) đổi thì tải lại phụ đề của video đang xem.
 */
(() => {
  "use strict";

  const SEL = self.VietsubSelectors;
  const C = self.VietsubCues;
  const POLL_MS = 2000;
  const NOTICE_MS = 9000;
  const SERVER_HINT = "Khởi động server: mở Terminal, chạy\n  cd vietsub-youtube/server && uv run vietsub serve";

  const STAGE_LABELS = C.STAGE_LABELS;

  /** Trạng thái nút: checking | no_subs | processing | on | off | error | unreachable */
  const state = {
    session: 0, // tăng mỗi lần đổi video → bỏ kết quả bất đồng bộ cũ
    videoId: null,
    status: "checking",
    cues: [],
    glossaryMap: new Map(),
    stage: null,
    progress: 0,
    message: "",
    serverUrl: null,
    source: null, // nguồn đọc của phụ đề đang dùng: "file" | "local" | … (D38)
    files: null, // {en?, vi?} tên file khi source === "file"
    staleFrom: null, // bước sớm nhất có kết quả cũ trên server (align-cue-timing D75), chỉ nguồn local
    refresh: null, // {from: "on"|"off"} khi đang chạy "Làm mới" — phụ đề cũ vẫn hiện (D76)
    refreshError: "", // lỗi của lần "Làm mới" gần nhất, hiện trong popup
    retry: null,
    pollTimer: 0,
    rafId: 0,
    lastIdx: -2,
    dirty: true,
  };
  let settings = { ...C.DEFAULT_SETTINGS };
  const ui = { button: null, floatButton: null, label: null, root: null, stack: null, terms: null, en: null, vi: null, notice: null, noticeTimer: 0 };
  let resizeObserver = null;

  // ---------------------------------------------------------------- DOM helpers

  const getPlayer = () => document.querySelector(SEL.player);
  const getVideo = () => {
    const player = getPlayer();
    return (player && player.querySelector(SEL.video)) || document.querySelector(SEL.video);
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /** Quy tắc CSS phụ thuộc selector YouTube — sinh từ selectors.js để selector chỉ nằm một chỗ. */
  function injectDynamicStyle() {
    if (document.getElementById("vietsub-dynamic-style")) return;
    const style = el("style");
    style.id = "vietsub-dynamic-style";
    style.textContent = [
      `${SEL.player}.vietsub-hide-native ${SEL.nativeCaptions} { display: none !important; }`,
      `${SEL.player}.${SEL.autohideClass} .vietsub-stack { bottom: var(--vietsub-bottom); }`,
    ].join("\n");
    (document.head || document.documentElement).appendChild(style);
  }

  // ---------------------------------------------------------------- messaging

  function send(msg) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(msg, (res) => {
          if (chrome.runtime.lastError || !res) {
            resolve({ ok: false, error: { kind: "extension", message: "Không liên lạc được với extension — hãy tải lại trang." } });
          } else {
            resolve(res);
          }
        });
      } catch (_) {
        // Extension vừa được tải lại: content script cũ mất kết nối.
        resolve({ ok: false, error: { kind: "extension", message: "Extension vừa được cập nhật — hãy tải lại trang." } });
      }
    });
  }

  // ---------------------------------------------------------------- bảng Kiểm tra (D35)

  const panel = self.VietsubPanel.create({ send, getVideo, onChanged: () => refreshSubs() });

  // ---------------------------------------------------------------- hộp nổi (add-floating-caption)

  /** Hộp nổi đang mở → phụ đề trên video ẩn, vòng của trang dừng (D62). */
  let floatingOpen = false;
  const floating = self.VietsubFloating.create({
    getPlayer,
    getVideo,
    getView: () => ({
      status: subsVisible() ? "on" : state.status,
      message: state.message,
      cues: state.cues,
      glossaryMap: state.glossaryMap,
      settings,
      videoId: state.videoId,
    }),
    // mọi đường đóng (nút trên player, nút của cửa sổ, popup, Chrome tự đóng) đều qua đây (D64)
    onClose: () => {
      floatingOpen = false;
      setStatus(state.status); // phụ đề hiện lại trên video tại câu đang phát
    },
  });

  /** Tải lại phụ đề tại chỗ sau khi bản dịch/glossary đổi: giữ trạng thái bật/tắt, không nháy. */
  async function refreshSubs() {
    if (state.status !== "on" && state.status !== "off") return loadSubs();
    const session = state.session;
    const res = await send({ type: "getSubs", videoId: state.videoId });
    if (session !== state.session || !res.ok || res.result.status !== "found") return;
    const data = res.result.data || {};
    state.cues = Array.isArray(data.cues) ? data.cues : [];
    state.glossaryMap = C.buildGlossaryMap(data.glossary);
    rememberSource(res.result);
    state.lastIdx = -2;
    state.dirty = true;
    floating.refresh();
  }

  function rememberSource(result) {
    state.source = result.source || null;
    state.files = result.source === "file" ? (result.data && result.data.files) || {} : null;
    state.staleFrom = result.source === "local" ? result.staleFrom || null : null;
  }

  /** Trạng thái cho thẻ trong popup (D38) — đúng những gì nút trên player đang thể hiện. */
  function statusSnapshot() {
    const hasSubs = state.status === "on" || state.status === "off";
    return {
      videoId: state.videoId,
      status: state.status,
      stage: state.stage,
      progress: state.progress || 0,
      message: state.message || "",
      serverUrl: state.serverUrl,
      source: hasSubs ? state.source : null,
      cueCount: hasSubs ? state.cues.length : 0,
      files: hasSubs ? state.files : null,
      staleFrom: hasSubs ? state.staleFrom : null,
      refreshError: hasSubs ? state.refreshError : "",
      floating: { supported: floating.supported, open: floatingOpen },
    };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg) return;
    if (msg.type === "openReviewPanel") {
      sendResponse({ ok: panel.open() });
    } else if (msg.type === "getStatus") {
      sendResponse({ ok: true, result: statusSnapshot() });
    } else if (msg.type === "refreshStale") {
      // popup bấm "Làm mới" (D76) — coi như Accept thao tác có thể tốn phí
      sendResponse({ ok: startRefresh(), result: statusSnapshot() });
    } else if (msg.type === "setEnabled") {
      // như bấm nút Vietsub, nhưng chỉ khi đã có phụ đề — popup không tạo job dịch
      if (state.status === "on" || state.status === "off") setStatus(msg.on ? "on" : "off");
      sendResponse({ ok: true, result: statusSnapshot() });
    } else if (msg.type === "closeFloating") {
      // popup chỉ đóng được hộp, không mở được: click trong popup không tạo activation cho trang (D63)
      // trả lời sau khi hộp đóng hẳn (pagehide không đồng bộ) để popup thấy ngay trạng thái mới
      floating.close().then(() => sendResponse({ ok: true, result: statusSnapshot() }));
      return true;
    } else if (msg.type === "previewSettings") {
      // popup đang kéo thanh trượt (D39, sửa 2026-11-15): áp ngay, storage.sync được ghi khi thả tay
      const next = { ...settings };
      for (const key of ["bottomOffset", "bgOpacity"]) {
        if (msg.settings && key in msg.settings) next[key] = msg.settings[key];
      }
      settings = C.normalizeSettings(next);
      applySettings();
      sendResponse({ ok: true });
    }
  });

  // ---------------------------------------------------------------- button

  function ensureButton() {
    const controls = document.querySelector(SEL.rightControls);
    if (!controls) return;
    const floatPlaced = !floating.supported || (ui.floatButton && ui.floatButton.parentElement === controls);
    if (ui.button && ui.button.isConnected && ui.button.parentElement === controls && floatPlaced) return;
    if (!ui.button) {
      ui.button = el("button", "ytp-button vietsub-btn");
      ui.button.type = "button";
      ui.button.setAttribute("aria-label", "Vietsub");
      ui.label = el("span", "vietsub-btn-label", "Vietsub");
      ui.button.append(ui.label, el("span", "vietsub-btn-bar"));
      ui.button.addEventListener("click", onButtonClick);
    }
    controls.insertBefore(ui.button, controls.firstChild);
    if (floating.supported) {
      if (!ui.floatButton) {
        ui.floatButton = el("button", "ytp-button vietsub-float-btn");
        ui.floatButton.type = "button";
        ui.floatButton.append(el("span", "vietsub-btn-label", "Hộp nổi"), el("span", "vietsub-btn-bar"));
        ui.floatButton.addEventListener("click", onFloatButtonClick);
      }
      ui.button.after(ui.floatButton);
    }
    renderButton();
  }

  function removeButton() {
    if (ui.button) ui.button.remove();
    if (ui.floatButton) ui.floatButton.remove();
  }

  function buttonText() {
    switch (state.status) {
      case "checking":
        return ["Vietsub…", "Đang kiểm tra phụ đề…"];
      case "no_subs":
        return ["Vietsub +", "Chưa có phụ đề Vietsub — bấm để dịch video này"];
      case "processing": {
        const pct = Math.round(state.progress * 100);
        const stage = STAGE_LABELS[state.stage] || "đang chờ";
        return [`Vietsub ${pct}%`, `Đang xử lý: ${stage} (${pct}%)`];
      }
      case "on":
        return ["Vietsub", "Phụ đề Vietsub đang bật — bấm để tắt"];
      case "off":
        return ["Vietsub", "Phụ đề Vietsub đang tắt — bấm để bật"];
      case "error":
        return ["Vietsub !", `Lỗi: ${state.message} — bấm để thử lại`];
      case "unreachable":
        return ["Vietsub ✕", `Không kết nối được server vietsub${state.serverUrl ? ` tại ${state.serverUrl}` : ""}.\n${SERVER_HINT}\n(bấm để thử lại)`];
      default:
        return ["Vietsub", ""];
    }
  }

  function renderButton() {
    if (!ui.button) return;
    const [label, title] = buttonText();
    ui.button.dataset.state = state.status;
    ui.button.style.setProperty("--vietsub-progress", String(Math.max(0, Math.min(1, state.progress || 0))));
    ui.label.textContent = label;
    ui.button.title = title;
    ui.button.setAttribute("aria-pressed", String(state.status === "on"));
    renderFloatButton();
  }

  /** Nút "Hộp nổi" (D62): chỉ khi trình duyệt hỗ trợ và video có phụ đề — hoặc hộp đang mở, để đóng được từ player. */
  function renderFloatButton() {
    if (!ui.floatButton) return;
    const hasSubs = state.status === "on" || state.status === "off";
    ui.floatButton.hidden = !(floating.supported && (hasSubs || floatingOpen));
    ui.floatButton.setAttribute("aria-pressed", String(floatingOpen));
    ui.floatButton.title = floatingOpen
      ? "Hộp phụ đề nổi đang mở — bấm để đóng"
      : "Mở hộp phụ đề nổi trên mọi cửa sổ";
    ui.floatButton.setAttribute("aria-label", ui.floatButton.title);
  }

  function onFloatButtonClick(event) {
    event.preventDefault();
    event.stopPropagation();
    if (floatingOpen) {
      floating.close(); // dọn dẹp qua onClose (pagehide)
      return;
    }
    // requestWindow cần user activation của click này → gọi ngay, không await gì trước (D57)
    floating
      .open()
      .then((opened) => {
        if (!opened) return;
        floatingOpen = true;
        setStatus(state.status); // ẩn phụ đề trên video, dừng vòng của trang
      })
      .catch((err) => showNotice(`Không mở được hộp nổi: ${(err && err.message) || err}`));
  }

  function onButtonClick(event) {
    event.preventDefault();
    event.stopPropagation();
    switch (state.status) {
      case "no_subs":
        startJob();
        break;
      case "on":
        setStatus("off");
        break;
      case "off":
        setStatus("on");
        break;
      case "error":
        showNotice(`Lỗi: ${state.message}`);
        if (state.retry) state.retry();
        break;
      case "unreachable":
        showNotice(buttonText()[1].replace("\n(bấm để thử lại)", ""));
        loadSubs();
        break;
      case "processing":
        showNotice(buttonText()[1]);
        break;
      default:
        break;
    }
  }

  // ---------------------------------------------------------------- overlay

  function ensureOverlay() {
    const player = getPlayer();
    const host = player || (getVideo() && getVideo().parentElement);
    if (!host) return;
    if (!ui.root) {
      ui.root = el("div", "vietsub-root");
      ui.root.hidden = true;
      ui.stack = el("div", "vietsub-stack");
      ui.notice = el("div", "vietsub-notice");
      ui.notice.hidden = true;
      ui.terms = el("div", "vietsub-terms");
      ui.terms.hidden = true;
      const subs = el("div", "vietsub-subs");
      ui.en = el("div", "vietsub-line vietsub-line-en");
      ui.vi = el("div", "vietsub-line vietsub-line-vi");
      ui.en.appendChild(el("span"));
      ui.vi.appendChild(el("span"));
      subs.append(ui.en, ui.vi);
      ui.stack.append(ui.notice, ui.terms, subs);
      ui.root.appendChild(ui.stack);
      applySettings();
    }
    if (ui.root.parentElement !== host) {
      host.appendChild(ui.root);
      observeSize(host);
    }
  }

  function observeSize(host) {
    if (resizeObserver) resizeObserver.disconnect();
    resizeObserver = new ResizeObserver(() => updateBaseFont(host));
    resizeObserver.observe(host);
    updateBaseFont(host);
  }

  /** Cỡ chữ gốc theo chiều cao player → đúng tỉ lệ ở chế độ mặc định, rạp, toàn màn hình. */
  function updateBaseFont(host) {
    if (!ui.root) return;
    const base = Math.max(12, Math.min(48, host.clientHeight * 0.042));
    ui.root.style.setProperty("--vietsub-base", `${base.toFixed(1)}px`);
  }

  function showNotice(text) {
    ensureOverlay();
    if (!ui.notice) return;
    ui.notice.textContent = text;
    ui.notice.hidden = false;
    ui.root.hidden = false;
    clearTimeout(ui.noticeTimer);
    ui.noticeTimer = setTimeout(hideNotice, NOTICE_MS);
  }

  function hideNotice() {
    clearTimeout(ui.noticeTimer);
    if (!ui.notice) return;
    ui.notice.hidden = true;
    if ((!subsVisible() || floatingOpen) && ui.root) ui.root.hidden = true;
  }

  function setLine(line, text) {
    line.firstChild.textContent = text || "";
    line.classList.toggle("vietsub-empty", !text);
  }

  /** Vẽ cue thứ `idx` (-1 = không có gì: khoảng lặng, quảng cáo, tắt). */
  function renderCue(idx) {
    if (!ui.root) return;
    const cue = idx >= 0 ? state.cues[idx] : null;
    setLine(ui.en, cue ? cue.en : "");
    setLine(ui.vi, cue ? cue.vi : "");
    ui.terms.replaceChildren();
    const lines = cue && settings.showTerms ? C.termLines(cue, state.glossaryMap) : [];
    for (const { en, vi } of lines) {
      const row = el("div", "vietsub-term");
      row.append(el("b", null, en), document.createTextNode(` — ${vi}`));
      ui.terms.appendChild(row);
    }
    ui.terms.hidden = lines.length === 0;
  }

  function frame() {
    state.rafId = requestAnimationFrame(frame);
    const player = getPlayer();
    const video = getVideo();
    const ad = !!(player && player.classList.contains(SEL.adShowingClass));
    const idx = ad || !video ? -1 : C.findCueIndex(state.cues, video.currentTime);
    if (idx !== state.lastIdx || state.dirty) {
      state.lastIdx = idx;
      state.dirty = false;
      renderCue(idx);
    }
  }

  function startLoop() {
    if (!state.rafId) {
      state.dirty = true;
      state.rafId = requestAnimationFrame(frame);
    }
  }

  function stopLoop() {
    if (state.rafId) cancelAnimationFrame(state.rafId);
    state.rafId = 0;
    state.lastIdx = -2;
    renderCue(-1);
  }

  function applyHideNative() {
    const player = getPlayer();
    if (player) player.classList.toggle("vietsub-hide-native", subsVisible() && settings.hideNative);
  }

  function applySettings() {
    if (ui.root) {
      ui.root.dataset.mode = settings.mode;
      ui.root.dataset.order = settings.viFirst ? "vi-first" : "en-first";
      ui.root.style.setProperty("--vietsub-scale", String(settings.fontScale / 100));
      ui.root.style.setProperty("--vietsub-bottom", `${settings.bottomOffset}%`);
      ui.root.style.setProperty("--vietsub-bg", String(settings.bgOpacity / 100));
    }
    applyHideNative();
    state.dirty = true;
  }

  // ---------------------------------------------------------------- state machine

  /** Phụ đề đang hiện trên video: bật, hoặc đang "Làm mới" từ trạng thái bật (D76). */
  function subsVisible() {
    return state.status === "on" || (state.status === "processing" && !!state.refresh && state.refresh.from === "on");
  }

  function setStatus(status, extra = {}) {
    state.status = status;
    Object.assign(state, extra);
    floating.refresh();
    if (subsVisible() && !floatingOpen) {
      ensureOverlay();
      if (ui.root) ui.root.hidden = false;
      startLoop();
    } else {
      stopLoop();
      if (ui.root && (!ui.notice || ui.notice.hidden)) ui.root.hidden = true;
    }
    applyHideNative();
    renderButton();
  }

  function handleError(error, retry) {
    if (error && error.kind === "unreachable") {
      setStatus("unreachable", { serverUrl: error.serverUrl || null, retry: null });
    } else {
      setStatus("error", { message: (error && error.message) || "lỗi không rõ", retry });
    }
  }

  function stopPolling() {
    clearTimeout(state.pollTimer);
    state.pollTimer = 0;
  }

  async function loadSubs() {
    const session = state.session;
    const videoId = state.videoId;
    stopPolling();
    setStatus("checking");
    const res = await send({ type: "getSubs", videoId });
    if (session !== state.session) return;
    if (!res.ok) return handleError(res.error, loadSubs);
    if (res.result.status !== "found") {
      panel.setVideo(null);
      return setStatus("no_subs");
    }
    const data = res.result.data || {};
    state.cues = Array.isArray(data.cues) ? data.cues : [];
    state.glossaryMap = C.buildGlossaryMap(data.glossary);
    rememberSource(res.result);
    setStatus("on"); // video đã dịch → hiện ngay, không phải bấm
    panel.setVideo(res.result.source === "local" ? videoId : null); // nguồn file không có báo cáo
  }

  async function startJob() {
    const session = state.session;
    setStatus("processing", { stage: null, progress: 0 });
    const res = await send({ type: "createJob", videoId: state.videoId });
    if (session !== state.session) return;
    if (!res.ok) return jobFailed(res.error);
    if (res.result.status === "done") return jobDone(session);
    poll(res.result.job_id, session);
  }

  /** Job xong: tải phụ đề (lần đầu), hoặc thay phụ đề tại chỗ sau "Làm mới". */
  function jobDone(session) {
    return state.refresh ? finishRefresh(session) : loadSubs();
  }

  /** Job lỗi: như cũ, trừ khi đang "Làm mới" — khi đó giữ phụ đề cũ (D76). */
  function jobFailed(error) {
    return state.refresh ? failRefresh(error) : handleError(error, startJob);
  }

  /** "Làm mới" phụ đề cũ (D76): job không kèm force, server tự chạy lại từ bước đã cũ. */
  function startRefresh() {
    const hasSubs = state.status === "on" || state.status === "off";
    if (!hasSubs || state.source !== "local" || !state.staleFrom || state.refresh) return false;
    state.refresh = { from: state.status };
    state.refreshError = "";
    startJob();
    return true;
  }

  async function finishRefresh(session) {
    const res = await send({ type: "getSubs", videoId: state.videoId });
    if (session !== state.session) return;
    if (!res.ok) return failRefresh(res.error);
    if (res.result.status !== "found") return failRefresh({ message: "server không trả phụ đề sau khi làm mới" });
    const data = res.result.data || {};
    state.cues = Array.isArray(data.cues) ? data.cues : [];
    state.glossaryMap = C.buildGlossaryMap(data.glossary);
    rememberSource(res.result);
    const from = state.refresh.from;
    state.refresh = null;
    state.lastIdx = -2;
    state.dirty = true;
    setStatus(from, { stage: null, progress: 0 });
    panel.setVideo(res.result.source === "local" ? state.videoId : null);
  }

  function failRefresh(error) {
    const message = (error && error.message) || "lỗi không rõ";
    const from = state.refresh ? state.refresh.from : "on";
    state.refresh = null;
    state.refreshError = message;
    setStatus(from, { stage: null, progress: 0 }); // phụ đề cũ vẫn hiện, bật/tắt như trước
    showNotice(`Làm mới phụ đề thất bại: ${message}`);
  }

  function poll(jobId, session) {
    state.pollTimer = setTimeout(async () => {
      const res = await send({ type: "getJob", jobId });
      if (session !== state.session) return;
      if (!res.ok) {
        if (res.error.kind === "http" && res.error.status === 404) {
          // server khởi động lại → registry job trong bộ nhớ đã mất
          return jobFailed({ kind: "http", message: "server đã khởi động lại, job bị mất" });
        }
        return jobFailed(res.error);
      }
      const job = res.result;
      if (job.status === "done") return jobDone(session);
      if (job.status === "error") return jobFailed({ kind: "http", message: job.message || "job thất bại" });
      setStatus("processing", { stage: job.stage, progress: job.progress || 0 });
      poll(jobId, session);
    }, POLL_MS);
  }

  function teardown() {
    state.session += 1;
    panel.setVideo(null, true); // đang chuyển video: bảng mở lại nếu video mới đã dịch
    stopPolling();
    hideNotice();
    state.cues = [];
    state.glossaryMap = new Map();
    state.source = null;
    state.files = null;
    state.staleFrom = null;
    state.refresh = null;
    state.refreshError = "";
    state.retry = null;
    floating.refresh(); // hộp bỏ chữ của video cũ
    setStatus("checking", { stage: null, progress: 0, message: "" });
  }

  function onNavigate() {
    const videoId = C.videoIdFromUrl(location.href);
    if (videoId && videoId === state.videoId) {
      ensureUi();
      return;
    }
    teardown();
    state.videoId = videoId;
    if (!videoId) {
      removeButton();
      return;
    }
    ensureUi();
    loadSubs();
  }

  function ensureUi() {
    if (!state.videoId) return;
    injectDynamicStyle();
    ensureButton();
    ensureOverlay();
  }

  // ---------------------------------------------------------------- settings

  chrome.storage.sync.get(null, (raw) => {
    settings = C.normalizeSettings(raw);
    applySettings();
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === "sync") {
      const next = { ...settings };
      for (const [key, change] of Object.entries(changes)) next[key] = change.newValue;
      settings = C.normalizeSettings(next);
      applySettings();
    } else if (area === "local" && changes.serverUrl && state.videoId) {
      teardown(); // đổi địa chỉ server → tải lại phụ đề theo địa chỉ mới
      ensureUi();
      loadSubs();
    } else if (area === "local" && state.videoId && changes[`srt:${state.videoId}`]) {
      // nạp hoặc gỡ .srt của video đang xem (D42) → tải lại theo thứ tự nguồn đọc
      panel.setVideo(null);
      loadSubs();
    }
  });

  // ---------------------------------------------------------------- navigation

  document.addEventListener("yt-navigate-start", () => {
    // Video cũ biến mất ngay khi bắt đầu chuyển trang, không đợi trang mới tải xong.
    teardown();
    state.videoId = null;
  });
  document.addEventListener("yt-navigate-finish", onNavigate);

  // Dự phòng: sự kiện bị lỡ, hoặc YouTube dựng lại thanh điều khiển/player.
  setInterval(() => {
    if (C.videoIdFromUrl(location.href) !== state.videoId) onNavigate();
    else ensureUi();
  }, 1000);

  onNavigate();
})();
