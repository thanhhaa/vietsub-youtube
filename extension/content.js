/*
 * Content script trên youtube.com (design D15): nút Vietsub, poll job, overlay phụ đề,
 * khung thuật ngữ, ẩn phụ đề gốc. Không gọi server trực tiếp — mọi request đi qua
 * background (api.js) bằng message theo ý nghĩa.
 * Bảng "Kiểm tra bản dịch" (panel.js, D35) có khi video có phụ đề từ server local; sau thao tác
 * làm đổi bản dịch, phụ đề được tải lại tại chỗ (không tải lại trang). Khung thuật ngữ lấy từ glossary của người
 * dùng (`glossary:<src>-<tgt>` trong storage.local, D112) và vẽ lại khi glossary đổi.
 * Popup hỏi trạng thái qua message `getStatus` và bật/tắt qua `setEnabled` (D38). Phụ đề nạp tay
 * (`srt:<id>` trong storage.local, D42) đổi thì tải lại phụ đề của video đang xem.
 * Voice sub: hai bộ điều khiển, voice-sub.js đọc từng câu từ server (add-voice-sub D158) và voice-track.js phát file giọng
 * nạp tay (`voice:<id>` trong storage.local, add-voice-audio-file D199); file này chỉ báo phụ đề, file giọng, quảng cáo,
 * cài đặt và vẽ nút.
 */
(() => {
  "use strict";

  const SEL = self.VietsubSelectors;
  const C = self.VietsubCues;
  const POLL_MS = 2000;
  const NOTICE_MS = 9000;
  const SERVER_HINT = "Khởi động server: mở Terminal, vào thư mục server/ của bản vietsub đang dùng (repo hoặc worktree) rồi chạy\n  uv run vietsub serve";

  const STAGE_LABELS = C.STAGE_LABELS;

  /** Trạng thái nút: checking | no_subs | processing | on | off | error | unreachable */
  const state = {
    session: 0, // tăng mỗi lần đổi video → bỏ kết quả bất đồng bộ cũ
    videoId: null,
    status: "checking",
    cues: [],
    glossaryEntries: [], // glossary của người dùng (D112), nạp bằng loadGlossary()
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
  const ui = { button: null, floatButton: null, voiceButton: null, label: null, root: null, stack: null, terms: null, en: null, vi: null, notice: null, noticeTimer: 0 };
  let resizeObserver = null;
  const adWatch = { player: null, observer: null, showing: false }; // player đang được theo dõi class quảng cáo

  // ---------------------------------------------------------------- DOM helpers

  const getPlayer = () => document.querySelector(SEL.player);
  const getVideo = () => {
    const player = getPlayer();
    return (player && player.querySelector(SEL.video)) || document.querySelector(SEL.video);
  };
  const isAd = () => {
    const player = getPlayer();
    return !!player && player.classList.contains(SEL.adShowingClass);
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

  // ---------------------------------------------------------------- tra từ (D111, D122)

  const glossaryStore = self.VietsubGlossary.createGlossaryStore(chrome.storage.local);
  const lookupBox = self.VietsubWordLookup.createLookupBox({
    doc: document,
    send,
    store: glossaryStore,
    speaker: self.VietsubSpeak.createSpeaker({ synth: self.speechSynthesis, Utterance: self.SpeechSynthesisUtterance }),
    getTarget: () => targetLang(),
    video: {
      // video đang dừng để chờ giọng Voice sub cũng tính là đang phát: đóng hộp thì phát tiếp (add-voice-sub D158)
      isPlaying: () => {
        const v = getVideo();
        return voice.isHolding() || (!!v && !v.paused && !v.ended);
      },
      pause: () => {
        voice.pauseForLookup(); // trước video.pause(): bỏ chờ để video không tự phát sau lưng hộp
        const v = getVideo();
        if (v) v.pause();
      },
      play: () => {
        const v = getVideo();
        if (v) v.play().catch(() => {});
      },
    },
  });
  /** Ngôn ngữ đích từ cài đặt tab "Dịch vụ AI" (D119). */
  async function targetLang() {
    const got = await chrome.storage.local.get("aiSettings");
    return self.VietsubLangs.normalizeTarget(got.aiSettings && got.aiSettings.targetLang);
  }

  /** Nạp glossary của cặp ngôn ngữ đang dùng vào khung thuật ngữ (overlay và hộp nổi), task 8.1. */
  async function loadGlossary() {
    try {
      state.glossaryEntries = await glossaryStore.list(self.VietsubLangs.SOURCE_LANG, await targetLang());
    } catch (_) {
      state.glossaryEntries = [];
    }
    state.dirty = true;
    floating.refresh();
  }

  /** Vùng chọn trên dòng EN: chỉ số token của từ đầu/cuối, `dragging` khi đang giữ chuột. */
  const sel = { tokens: [], cue: null, anchor: -1, focus: -1, dragging: false };
  // Sự kiện chuột trên từ và trong hộp không được tới player (không phát/dừng, không toàn màn hình, D111).
  // Lưu ý: `preventDefault` trên `pointerdown` làm trình duyệt KHÔNG phát `mousedown`/`mouseup` nữa (chuẩn Pointer
  // Events), nên vùng chọn dùng pointer events, không dùng mouse events.
  const SWALLOW = ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "dblclick", "contextmenu", "wheel"];

  function wordIndex(target) {
    const w = target && target.closest ? target.closest(".vietsub-word") : null;
    return w && ui.en.contains(w) ? Number(w.dataset.i) : -1;
  }

  function paintSelection() {
    const lo = Math.min(sel.anchor, sel.focus);
    const hi = Math.max(sel.anchor, sel.focus);
    for (const w of ui.en.querySelectorAll(".vietsub-word")) {
      const i = Number(w.dataset.i);
      w.classList.toggle("vietsub-word-selected", lo >= 0 && i >= lo && i <= hi);
    }
  }

  function clearSelection() {
    sel.anchor = sel.focus = -1;
    sel.dragging = false;
    if (ui.en) paintSelection();
  }

  function finishSelection() {
    if (!sel.dragging) return;
    sel.dragging = false;
    const text = C.phraseOf(sel.tokens, sel.anchor, sel.focus);
    if (!text || !sel.cue) return clearSelection();
    lookupBox.open({ text, sentence: sel.cue.en, videoId: state.videoId });
  }

  function attachWordSelection() {
    for (const type of SWALLOW) {
      ui.root.addEventListener(type, (e) => {
        if (lookupBox.element.contains(e.target)) {
          e.stopPropagation(); // nút trong hộp vẫn chạy, chữ trong hộp vẫn bôi đen được
        } else if (wordIndex(e.target) >= 0) {
          e.stopPropagation();
          if (type !== "wheel") e.preventDefault(); // không bôi đen chữ, không focus player
        }
      });
    }
    ui.en.addEventListener("pointerdown", (e) => {
      const i = wordIndex(e.target);
      if (i < 0 || e.button !== 0 || settings.mode === "vi") return;
      sel.anchor = sel.focus = i;
      sel.dragging = true;
      paintSelection();
    });
    ui.en.addEventListener("pointerover", (e) => {
      if (!sel.dragging) return;
      const i = wordIndex(e.target);
      if (i >= 0 && i !== sel.focus) {
        sel.focus = i;
        paintSelection();
      }
    });
  }

  // Thả chuột ở đâu cũng kết thúc vùng chọn; bấm ra ngoài hộp/từ thì đóng hộp; Esc đóng hộp.
  document.addEventListener("pointerup", () => finishSelection(), true);
  document.addEventListener("pointerdown", (e) => {
    if (!lookupBox.isOpen()) return;
    if (lookupBox.element.contains(e.target) || (ui.en && wordIndex(e.target) >= 0)) return;
    closeLookup();
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !lookupBox.isOpen()) return;
    e.stopPropagation();
    closeLookup();
  }, true);

  function closeLookup() {
    lookupBox.close();
    clearSelection();
  }

  // ---------------------------------------------------------------- bảng Kiểm tra (D35)

  const panel = self.VietsubPanel.create({ send, getVideo, onChanged: () => refreshSubs() });

  // ---------------------------------------------------------------- phím tắt A/S/D (add-sentence-shortcuts D136)

  // Capture trên window: chạy trước bộ nghe của YouTube và của bảng Kiểm tra; phím bị bỏ qua không bị đụng tới.
  const shortcuts = self.VietsubShortcuts.create({
    getVideo,
    getCues: () => state.cues,
    isActive: () => subsVisible() && !isAd(),
    getSpeakingStart: () => voice.speakingStart(),
    isBlocked: (e) =>
      lookupBox.isOpen() ||
      self.VietsubShortcuts.isTypingTarget(e, [lookupBox.element, document.getElementById("vietsub-review-host")]),
  });
  window.addEventListener("keydown", shortcuts.onKeyDown, true);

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
      glossaryEntries: state.glossaryEntries,
      settings,
      videoId: state.videoId,
    }),
    // mọi đường đóng (nút trên player, nút của cửa sổ, popup, Chrome tự đóng) đều qua đây (D64)
    onClose: () => {
      floatingOpen = false;
      setStatus(state.status); // phụ đề hiện lại trên video tại câu đang phát
    },
  });

  // ---------------------------------------------------------------- Voice sub (add-voice-sub D158, D159)

  const voiceDeps = {
    send,
    getVideo,
    isAd,
    getDuck: () => settings.voiceDuck,
    notify: (text) => showNotice(text),
    onChange: () => renderVoiceButton(),
  };
  const voiceKey = (videoId) => `voice:${videoId}`; // voice-file.js ghi, D196
  const voice = self.VietsubVoiceTrack.createVoiceSwitch({
    server: self.VietsubVoiceSub.createController({ ...voiceDeps, serverHint: SERVER_HINT }),
    file: self.VietsubVoiceTrack.createTrackController(voiceDeps),
    readFile: async (videoId) => (await chrome.storage.local.get(voiceKey(videoId)))[voiceKey(videoId)],
    onChange: voiceDeps.onChange,
  });

  /** Điều kiện hiện nút "Voice sub": có file giọng, hoặc có phụ đề từ server local kể cả đang tắt hay đang "Làm mới". */
  function voiceAvailable() {
    if (voice.hasFile()) return true;
    const hasSubs = state.status === "on" || state.status === "off" || (state.status === "processing" && !!state.refresh);
    return hasSubs && state.source === "local";
  }

  /** Gọi mỗi khi `state.cues` được thay. Phụ đề nạp tay không có dữ liệu câu trên server nên không đọc từ server được. */
  function syncVoice() {
    voice.setSubs(state.source === "local" ? state.cues : null);
  }

  /** Báo ngay khi quảng cáo bắt đầu/kết thúc; class khác của player đổi liên tục nên chỉ xét `ad-showing`. */
  function watchAd() {
    const player = getPlayer();
    if (player === adWatch.player) return;
    if (adWatch.observer) adWatch.observer.disconnect();
    adWatch.player = player;
    adWatch.observer = null;
    if (!player) return;
    adWatch.showing = isAd();
    adWatch.observer = new MutationObserver(() => {
      const showing = isAd();
      if (showing === adWatch.showing) return;
      adWatch.showing = showing;
      voice.tick();
    });
    adWatch.observer.observe(player, { attributes: true, attributeFilter: ["class"] });
  }

  /** Tải lại phụ đề tại chỗ sau khi bản dịch đổi: giữ trạng thái bật/tắt, không nháy. */
  async function refreshSubs() {
    if (state.status !== "on" && state.status !== "off") return loadSubs();
    const session = state.session;
    const res = await send({ type: "getSubs", videoId: state.videoId });
    if (session !== state.session || !res.ok || res.result.status !== "found") return;
    const data = res.result.data || {};
    state.cues = Array.isArray(data.cues) ? data.cues : [];
    rememberSource(res.result);
    syncVoice();
    renderVoiceButton(); // nguồn có thể vừa đổi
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
      voice: { available: voiceAvailable(), ...voice.snapshot() },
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
      for (const key of ["bottomOffset", "bgOpacity", "voiceDuck"]) {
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
    const voicePlaced = ui.voiceButton && ui.voiceButton.parentElement === controls;
    if (ui.button && ui.button.isConnected && ui.button.parentElement === controls && floatPlaced && voicePlaced) return;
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
    if (!ui.voiceButton) {
      ui.voiceButton = el("button", "ytp-button vietsub-voice-btn");
      ui.voiceButton.type = "button";
      ui.voiceButton.append(el("span", "vietsub-btn-label", "Voice sub"), el("span", "vietsub-btn-bar"));
      ui.voiceButton.addEventListener("click", onVoiceButtonClick);
    }
    (ui.floatButton || ui.button).after(ui.voiceButton);
    renderButton();
  }

  function removeButton() {
    if (ui.button) ui.button.remove();
    if (ui.floatButton) ui.floatButton.remove();
    if (ui.voiceButton) ui.voiceButton.remove();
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
    renderVoiceButton();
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

  const VOICE_TITLES = {
    off: "Voice sub đang tắt — bấm để nghe bản dịch tiếng Việt",
    preparing: "Voice sub đang chuẩn bị giọng đọc — bấm để tắt",
    on: "Voice sub đang bật — bấm để tắt",
  };

  /** Nút "Voice sub": ẩn khi không có gì để đọc (`voiceAvailable`); ba trạng thái theo bộ điều khiển đang chọn. */
  function renderVoiceButton() {
    if (!ui.voiceButton) return;
    const voiceState = voice.snapshot().state;
    ui.voiceButton.hidden = !voiceAvailable();
    ui.voiceButton.dataset.state = voiceState;
    ui.voiceButton.setAttribute("aria-pressed", String(voiceState !== "off"));
    ui.voiceButton.title = VOICE_TITLES[voiceState];
    ui.voiceButton.setAttribute("aria-label", ui.voiceButton.title);
  }

  function onVoiceButtonClick(event) {
    event.preventDefault();
    event.stopPropagation();
    voice.toggle(); // gọi ngay trong click, không await gì trước: phát tiếng cần user activation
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
      ui.stack.append(ui.notice, ui.terms, lookupBox.element, subs);
      ui.root.appendChild(ui.stack);
      attachWordSelection();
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

  /**
   * Dòng EN: mỗi từ là một span bấm được (D111), phần còn lại là chữ thường. Chế độ VI ẩn hẳn dòng EN nên không có
   * từ nào bấm được.
   */
  function setEnLine(text) {
    const holder = ui.en.firstChild;
    sel.tokens = C.tokenizeLine(text || "");
    sel.anchor = sel.focus = -1;
    holder.replaceChildren(...sel.tokens.map((t, i) => {
      if (!t.word) return document.createTextNode(t.text);
      const w = el("span", "vietsub-word", t.text);
      w.dataset.i = String(i);
      return w;
    }));
    ui.en.classList.toggle("vietsub-empty", !text);
  }

  /** Vẽ cue thứ `idx` (-1 = không có gì: khoảng lặng, quảng cáo, tắt). */
  function renderCue(idx) {
    if (!ui.root) return;
    const cue = idx >= 0 ? state.cues[idx] : null;
    sel.cue = cue;
    setEnLine(cue ? cue.en : "");
    setLine(ui.vi, cue ? cue.vi : "");
    ui.terms.replaceChildren();
    const lines = cue && settings.showTerms ? self.VietsubGlossary.termRows(cue, state.glossaryEntries) : [];
    for (const { head, rest } of lines) {
      const row = el("div", "vietsub-term");
      row.append(el("b", null, head), document.createTextNode(rest));
      ui.terms.appendChild(row);
    }
    ui.terms.hidden = lines.length === 0;
  }

  function frame() {
    state.rafId = requestAnimationFrame(frame);
    const video = getVideo();
    const idx = isAd() || !video ? -1 : C.findCueIndex(state.cues, video.currentTime);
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
    voice.settingsChanged();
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
    voice.setSubs(null); // giọng từ server dừng; giọng từ file không phụ thuộc phụ đề nên vẫn đọc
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
    rememberSource(res.result);
    syncVoice();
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
    rememberSource(res.result);
    syncVoice();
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
    voice.closeVideo(); // trước khi đóng hộp tra từ: đóng hộp có thể phát lại video cũ
    if (lookupBox.isOpen()) closeLookup();
    panel.setVideo(null, true); // đang chuyển video: bảng mở lại nếu video mới đã dịch
    stopPolling();
    hideNotice();
    state.cues = [];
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
    voice.openVideo(videoId);
    ensureUi();
    loadSubs();
  }

  function ensureUi() {
    if (!state.videoId) return;
    injectDynamicStyle();
    ensureButton();
    ensureOverlay();
    watchAd();
  }

  // ---------------------------------------------------------------- settings

  chrome.storage.sync.get(null, (raw) => {
    settings = C.normalizeSettings(raw);
    applySettings();
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    // áp dụng, thay hoặc gỡ file giọng của video đang xem: nút "Voice sub" đổi theo ngay, không đụng tới phụ đề
    const voiceChange = area === "local" && state.videoId && changes[voiceKey(state.videoId)];
    if (voiceChange) voice.fileChanged(voiceChange.newValue);
    if (area === "sync") {
      const next = { ...settings };
      for (const [key, change] of Object.entries(changes)) next[key] = change.newValue;
      settings = C.normalizeSettings(next);
      applySettings();
    } else if (area === "local" && Object.keys(changes).some((k) => k.startsWith("glossary:") || k === "aiSettings")) {
      loadGlossary(); // thêm/sửa/xoá từ ở hộp tra từ hoặc tab Glossary → khung thuật ngữ vẽ lại ngay
    } else if (area === "local" && changes.serverUrl && state.videoId) {
      teardown(); // đổi địa chỉ server → tải lại phụ đề theo địa chỉ mới
      voice.openVideo(state.videoId);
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
    voice.tick();
  }, 1000);

  loadGlossary();
  onNavigate();
})();
