/*
 * Popup (improve-extension-ux, design D38–D40):
 * - Thẻ trạng thái video của tab đang mở: hỏi content script bằng `getStatus` lúc mở và mỗi 1 giây
 *   (popup không tự suy luận lại từ server); nút Bật/Tắt (`setEnabled`); số mục cần xem + nút "Kiểm tra"
 *   (D35) chỉ khi phụ đề lấy từ server local. Phụ đề server tạo bằng phiên bản cũ (`staleFrom`) → dòng báo
 *   kèm nút "Làm mới" (align-cue-timing D76), gửi `refreshStale` tới content script.
 * - Khối "FILE PHỤ ĐỀ" dưới thẻ (D40): chọn file `.srt` EN/VI, hoặc một `cues.json` ở dòng "Đầy đủ"
 *   (add-cues-json-import D49–D50), ngay trong popup; file chọn xong được đọc và lưu nháp ngay
 *   (`storage.local["srtDraft"]`) nên popup có đóng cũng không mất. Nháp `.srt` và nháp `cues.json` loại trừ nhau.
 *   "Áp dụng" ghi `srt:<id>` (content script nghe storage.onChanged và tự tải lại), "Bỏ chọn" xoá nháp,
 *   "Gỡ file" xoá `srt:<id>`.
 *   Dòng "Giọng Việt" (add-voice-audio-file D200) độc lập với phụ đề: nháp và file nằm ở kho của voice-file.js, nút × gỡ
 *   riêng; "Áp dụng" và "Bỏ chọn" áp cho mọi file đang chờ. Logic của dòng này và của phần tạo file ở popup-voice.js.
 * - Tuỳ chọn hiển thị và âm lượng tiếng gốc (chrome.storage.sync — content script áp ngay qua onChanged); các thanh kéo
 *   chỉ gửi `previewSettings` tới content script trong lúc kéo, thả tay mới ghi storage (D39, sửa 2026-11-15).
 * - Địa chỉ server (chrome.storage.local — mỗi máy một giá trị, D15); kiểm tra kết nối qua
 *   background (message `health`), không tự gọi fetch.
 * Tab đang mở lấy bằng chrome.tabs.query (đọc được `tab.url` nhờ host permission youtube.com).
 */
(() => {
  "use strict";

  const { normalizeServerUrl, DEFAULT_SERVER_URL } = self.VietsubApi;
  const {
    normalizeSettings,
    FONT_SCALES,
    STAGE_LABELS,
    staleNotice,
    voiceStatusText,
    videoIdFromUrl,
    parseSrt,
    parseCuesJson,
    planSrtApply,
    saveWithRetry,
  } = self.VietsubCues;
  const { createVoiceFileRow, createTrackMaker, hms } = self.VietsubPopupVoice;
  const SERVER_HINT = "Khởi động server: mở Terminal, vào thư mục server/ của bản vietsub đang dùng (repo hoặc worktree) rồi chạy\nuv run vietsub serve";
  /** Nhãn nguồn phụ đề. */
  const SOURCE_LABELS = { local: "Server local", file: "File .srt" };
  const MODE_HINTS = {
    en: "Chỉ dòng tiếng Anh.",
    vi: "Chỉ dòng tiếng Việt.",
    bilingual: "Tiếng Anh ở trên (nhỏ hơn), tiếng Việt ở dưới.",
  };
  const BILINGUAL_VI_FIRST_HINT = "Tiếng Việt ở trên (nhỏ hơn), tiếng Anh ở dưới.";
  const viFirstOn = () => $("viFirst").getAttribute("aria-pressed") === "true";
  const modeHint = (mode, viFirst) => (mode === "bilingual" && viFirst ? BILINGUAL_VI_FIRST_HINT : MODE_HINTS[mode]);
  const checkedMode = () => (document.querySelector('input[name="mode"]:checked') || {}).value;
  function renderOrder() {
    const bilingual = checkedMode() === "bilingual";
    $("viFirst").disabled = !bilingual;
    $("mode-hint").textContent = modeHint(checkedMode(), viFirstOn());
  }
  const POLL_MS = 1000;
  const SLIDER_SAVE_DEBOUNCE_MS = 300; // giữ phím mũi tên → chỉ ghi một lần sau khi nhả
  const NEED_VIDEO = "Mở một video YouTube để xem trạng thái phụ đề, kiểm tra bản dịch hoặc nạp file phụ đề.";
  const REPLACE_CUES_WARNING = "Áp dụng sẽ thay cues.json đang dùng.";
  const SRT_LOCKED_TITLE = "Đang chọn cues.json — bỏ file ở dòng Đầy đủ để chọn .srt.";

  const $ = (id) => document.getElementById(id);

  // ---------------------------------------------------------------- hiển thị

  const fontSelect = $("fontScale");
  for (const scale of FONT_SCALES) {
    const opt = document.createElement("option");
    opt.value = String(scale);
    opt.textContent = `${scale}%`;
    fontSelect.appendChild(opt);
  }

  const save = (obj) => chrome.storage.sync.set(obj).catch(() => {}); // vượt hạn mức ghi → bỏ, lần sau ghi lại

  function renderSettings(settings) {
    for (const radio of document.querySelectorAll('input[name="mode"]')) radio.checked = radio.value === settings.mode;
    $("viFirst").setAttribute("aria-pressed", String(settings.viFirst));
    renderOrder();
    fontSelect.value = String(settings.fontScale);
    $("showTerms").checked = settings.showTerms;
    $("hideNative").checked = settings.hideNative;
    for (const key of ["bottomOffset", "bgOpacity", "voiceDuck"]) {
      $(key).value = String(settings[key]);
      $(`${key}-out`).value = `${settings[key]}%`;
      paintSlider($(key));
    }
  }

  /** Phần đã kéo của thanh trượt tô màu nhấn (kiểu macOS) qua biến `--fill`. */
  function paintSlider(input) {
    const min = Number(input.min);
    const pct = ((Number(input.value) - min) / (Number(input.max) - min)) * 100;
    input.style.setProperty("--fill", `${pct}%`);
  }

  chrome.storage.sync.get(null, (raw) => renderSettings(normalizeSettings(raw)));

  for (const radio of document.querySelectorAll('input[name="mode"]')) {
    radio.addEventListener("change", () => {
      if (!radio.checked) return;
      renderOrder();
      save({ mode: radio.value });
    });
  }
  fontSelect.addEventListener("change", () => save({ fontScale: Number(fontSelect.value) }));
  $("showTerms").addEventListener("change", (e) => save({ showTerms: e.target.checked }));
  $("hideNative").addEventListener("change", (e) => save({ hideNative: e.target.checked }));
  $("viFirst").addEventListener("click", () => {
    const on = !viFirstOn();
    $("viFirst").setAttribute("aria-pressed", String(on));
    renderOrder();
    save({ viFirst: on });
  });

  /**
   * Thanh kéo (D39, sửa 2026-11-15). Hạn mức của storage.sync là 120 lần ghi/phút, nên:
   * - `input`: không ghi storage, chỉ gửi `previewSettings` tới content script để overlay đổi ngay khi kéo;
   * - `change` (thả chuột, hoặc mỗi lần bấm phím mũi tên): ghi storage sau 300ms (debounce), lỗi thì thử lại;
   * - popup đóng khi còn lần ghi đang chờ debounce → ghi ngay.
   */
  function bindSlider(key) {
    const input = $(key);
    const out = $(`${key}-out`);
    let timer = 0;
    let pending = false;
    const flush = () => {
      clearTimeout(timer);
      if (!pending) return;
      pending = false;
      saveWithRetry((v) => chrome.storage.sync.set(v), { [key]: Number(input.value) });
    };
    input.addEventListener("input", () => {
      out.value = `${input.value}%`;
      paintSlider(input);
      if (!tab) return; // không ở trang video → không có overlay để xem trước
      chrome.tabs.sendMessage(tab.id, { type: "previewSettings", settings: { [key]: Number(input.value) } }, () => {
        void chrome.runtime.lastError; // tab chưa có content script → bỏ qua
      });
    });
    input.addEventListener("change", () => {
      pending = true;
      clearTimeout(timer);
      timer = setTimeout(flush, SLIDER_SAVE_DEBOUNCE_MS);
    });
    window.addEventListener("pagehide", flush);
  }
  bindSlider("bottomOffset");
  bindSlider("bgOpacity");
  bindSlider("voiceDuck");

  // ---------------------------------------------------------------- thẻ trạng thái (D38)

  const card = {
    state: $("card-state"),
    stateText: $("card-state-text"),
    toggle: $("toggle"),
    meta: $("card-meta"),
    video: $("card-video"),
    sourceRow: $("card-source-row"),
    source: $("card-source"),
    progress: $("card-progress"),
    detail: $("card-detail"),
    actions: $("card-actions"),
    reviewRow: $("review-row"),
    reviewCount: $("review-count"),
    reviewOpen: $("review-open"),
    reviewStatus: $("review-status"),
    floating: $("card-floating"),
    voiceRow: $("card-voice-row"),
    voice: $("card-voice"),
    voiceNote: $("card-voice-note"),
    stale: $("card-stale"),
    staleText: $("card-stale-text"),
    staleError: $("card-stale-error"),
    refresh: $("card-refresh"),
  };

  function makeButton(text) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = text;
    btn.hidden = true;
    card.actions.appendChild(btn);
    return btn;
  }
  const btnReload = $("header-reload"); // ở header, thấy được ở mọi tab
  const btnDownload = makeButton("Tải cues.json"); // add-export-dir D56
  btnDownload.className = "btn btn-secondary";
  btnDownload.title = "Lưu cues.json của video vào thư mục tải về, để nạp ở dòng Đầy đủ trên máy khác";
  // add-floating-caption D63: popup chỉ đóng được hộp nổi — mở cần click ngay trên trang YouTube
  const btnCloseFloating = makeButton("Đóng hộp nổi");
  btnCloseFloating.className = "btn btn-secondary";
  const btnMakeVoice = makeButton("Tạo file giọng Việt"); // add-voice-audio-file D200
  btnMakeVoice.id = "voice-make-start";
  btnMakeVoice.className = "btn btn-secondary";
  btnMakeVoice.title = "Tạo một file giọng đọc trọn video để nghe Voice sub trên máy không chạy server; xem chi phí trước khi tạo";

  let tab = null;
  let current = null; // phản hồi getStatus gần nhất
  let downloadNote = null; // {videoId, text, cls} — kết quả lần bấm "Tải cues.json" gần nhất
  let review = { videoId: null, text: "", cls: "", count: undefined };
  let polling = false;

  /** Gửi message tới background; không bao giờ ném. */
  function send(msg) {
    return new Promise((resolve) => {
      chrome.runtime.sendMessage(msg, (res) => {
        const gone = { ok: false, error: { kind: "extension", message: "Không liên lạc được với extension." } };
        resolve(chrome.runtime.lastError || !res ? gone : res);
      });
    });
  }

  const trackMaker = createTrackMaker({
    els: {
      start: btnMakeVoice,
      box: $("voice-make"),
      text: $("voice-make-text"),
      create: $("voice-make-create"),
      cancel: $("voice-make-cancel"),
      progress: $("voice-make-progress"),
      bar: $("voice-make-progress").firstElementChild,
    },
    send,
    describeError: self.VietsubVoiceSub.describeError,
  });

  const fmtCount = (n) => `${Number(n || 0).toLocaleString("vi-VN")} cue`;

  function sourceText(s) {
    const label = SOURCE_LABELS[s.source] || s.source;
    let files = "";
    if (s.source === "file" && s.files && s.files.cues) {
      return `File cues.json (${s.files.cues}) · ${fmtCount(s.cueCount)}`;
    }
    if (s.source === "file" && s.files) {
      const names = [s.files.en && `EN: ${s.files.en}`, s.files.vi && `VI: ${s.files.vi}`].filter(Boolean);
      if (names.length) files = ` (${names.join(", ")})`;
    }
    return `${label}${files} · ${fmtCount(s.cueCount)}`;
  }

  function setPill(text, tone) {
    card.stateText.textContent = text;
    card.state.dataset.tone = tone;
  }

  function setDetail(text, cls) {
    card.detail.textContent = text || "";
    card.detail.className = `hint ${cls || ""}`.trim();
    card.detail.hidden = !text;
  }

  /** Trang không phải video (hoặc không có tab): chỉ dòng nhắc, không nút. */
  function renderNoVideo() {
    setPill("Chưa mở video", "idle");
    card.meta.hidden = true;
    card.toggle.hidden = true;
    card.progress.hidden = true;
    card.reviewRow.hidden = true;
    card.reviewStatus.hidden = true;
    card.stale.hidden = true;
    btnReload.hidden = true;
    btnDownload.hidden = true;
    hideFloating();
    hideVoice();
    trackMaker.setVideo(null);
    $("srt-section").hidden = true;
    setDetail(NEED_VIDEO);
  }

  /** Trang /watch nhưng không có content script (tab mở trước khi extension được tải lại). */
  function renderNeedReload(videoId) {
    setPill("Chưa sẵn sàng", "bad");
    card.meta.hidden = false;
    card.video.textContent = videoId;
    card.sourceRow.hidden = true;
    card.toggle.hidden = true;
    card.progress.hidden = true;
    card.reviewRow.hidden = true;
    card.reviewStatus.hidden = true;
    card.stale.hidden = true;
    $("srt-section").hidden = true;
    btnDownload.hidden = true;
    hideFloating();
    hideVoice();
    trackMaker.setVideo(null);
    btnReload.hidden = false;
    setDetail("Bấm \"Tải lại trang\" ở trên cùng để dùng Vietsub.");
  }

  function hideFloating() {
    card.floating.hidden = true;
    btnCloseFloating.hidden = true;
  }

  /** Hộp nổi (D63): đang mở → trạng thái + nút đóng; đang đóng → hướng dẫn mở từ player. */
  function renderFloating(s, hasSubs) {
    const f = s.floating;
    if (!(hasSubs && f && f.supported)) return hideFloating();
    card.floating.hidden = false;
    card.floating.textContent = f.open
      ? "Hộp nổi: đang mở"
      : "Bấm nút Hộp nổi trên player để xem phụ đề nổi trên mọi cửa sổ";
    btnCloseFloating.hidden = !f.open;
  }

  function hideVoice() {
    card.voiceRow.hidden = true;
    card.voiceNote.hidden = true;
  }

  /** Voice sub: trạng thái và lượng đã dùng khi đã bật trên video này; phụ đề nạp tay mà không có file giọng → nêu
   *  vì sao không có nút. */
  function renderVoice(s, hasSubs) {
    const text = voiceStatusText(s.voice);
    card.voiceRow.hidden = !text;
    card.voice.textContent = text || "";
    card.voiceNote.hidden = !(hasSubs && s.source === "file" && !(s.voice && s.voice.fromFile));
  }

  function render(s) {
    current = s;
    const hasSubs = s.status === "on" || s.status === "off";
    card.meta.hidden = false;
    card.video.textContent = s.videoId;
    card.sourceRow.hidden = !(hasSubs && s.source);
    if (hasSubs && s.source) card.source.textContent = sourceText(s);
    card.progress.hidden = s.status !== "processing";
    btnReload.hidden = true;

    switch (s.status) {
      case "checking":
        setPill("Đang kiểm tra…", "idle");
        setDetail("");
        break;
      case "no_subs":
        setPill("Chưa có phụ đề", "idle");
        setDetail("Bấm nút Vietsub trên player để dịch video này, hoặc chọn file phụ đề có sẵn ở bên dưới.");
        break;
      case "processing": {
        const pct = Math.round((s.progress || 0) * 100);
        setPill(`Đang xử lý — ${pct}%`, "busy");
        setDetail(`Bước: ${STAGE_LABELS[s.stage] || "đang chờ"} (${pct}%)`);
        card.progress.firstElementChild.style.width = `${pct}%`;
        break;
      }
      case "on":
        setPill("Đang bật", "on");
        setDetail("");
        break;
      case "off":
        setPill("Đang tắt", "idle");
        setDetail("");
        break;
      case "error":
        setPill("Lỗi", "bad");
        setDetail(s.message || "lỗi không rõ", "bad");
        break;
      case "unreachable":
        setPill("Không kết nối được server", "bad");
        // lệnh khởi động server nằm ở khu Kết nối bên dưới (đã tự mở), không lặp lại ở đây
        setDetail(`Server${s.serverUrl ? ` tại ${s.serverUrl}` : ""} không trả lời — xem mục Kết nối bên dưới, hoặc chọn file phụ đề.`);
        break;
      default:
        setPill(String(s.status), "idle");
        setDetail("");
    }

    // Tải cues.json: chỉ phụ đề từ server local (D56); kết quả lần bấm gần nhất hiện ở dòng chi tiết
    const canDownload = hasSubs && s.source === "local";
    btnDownload.hidden = !canDownload;
    if (canDownload && downloadNote && downloadNote.videoId === s.videoId) setDetail(downloadNote.text, downloadNote.cls);

    // Bật/Tắt chỉ khi đã có phụ đề — popup không tạo job dịch
    card.toggle.hidden = !hasSubs;
    card.toggle.textContent = s.status === "on" ? "Tắt" : "Bật";
    card.toggle.className = s.status === "off" ? "btn btn-primary" : "btn btn-secondary";

    renderFloating(s, hasSubs);
    renderVoice(s, hasSubs);
    renderStale(s, hasSubs);
    trackMaker.setVideo(hasSubs && s.source === "local" ? s.videoId : null);

    // Số mục cần xem: chỉ phụ đề từ server local (nguồn file không có báo cáo)
    const showReview = hasSubs && s.source === "local";
    if (showReview && review.videoId !== s.videoId) loadReview(s.videoId);
    card.reviewRow.hidden = !(showReview && review.count !== undefined);
    card.reviewStatus.hidden = !(showReview && review.text);
    if (showReview) {
      card.reviewCount.textContent = review.count === 0 ? "Không có mục nào cần xem" : `${review.count} mục cần xem`;
      card.reviewOpen.className = s.status === "off" ? "btn btn-secondary" : "btn btn-primary";
      card.reviewStatus.textContent = review.text;
      card.reviewStatus.className = `hint ${review.cls}`.trim();
    }

    renderSrt();
  }

  /** Dòng báo phụ đề cũ + nút "Làm mới" (D76): chỉ phụ đề từ server local có `staleFrom`. */
  function renderStale(s, hasSubs) {
    const text = hasSubs && s.source === "local" ? staleNotice(s.staleFrom) : null;
    card.stale.hidden = !text;
    if (!text) return;
    card.staleText.textContent = text;
    card.staleError.textContent = s.refreshError ? `Làm mới thất bại: ${s.refreshError}` : "";
    card.staleError.hidden = !s.refreshError;
  }

  function loadReview(videoId) {
    review = { videoId, text: "Đang đếm mục cần xem…", cls: "", count: undefined };
    chrome.runtime.sendMessage({ type: "getReview", videoId }, (res) => {
      if (review.videoId !== videoId) return;
      if (chrome.runtime.lastError || !res) review = { videoId, text: "Không liên lạc được với extension.", cls: "bad" };
      else if (res.ok) review = { videoId, text: "", cls: "", count: res.result.open || 0 };
      else if (res.error.kind === "unreachable") review = { videoId, text: "Không kết nối được server để đếm mục cần xem.", cls: "bad" };
      else review = { videoId, text: `Không đếm được mục cần xem: ${res.error.message}`, cls: "bad" };
      if (current) render(current);
    });
  }

  function poll() {
    if (!tab || polling) return;
    polling = true;
    chrome.tabs.sendMessage(tab.id, { type: "getStatus" }, (res) => {
      polling = false;
      const urlVideo = videoIdFromUrl(tab.url);
      if (chrome.runtime.lastError || !res || !res.ok) return renderNeedReload(urlVideo);
      if (!res.result.videoId) return renderNoVideo(); // đang chuyển trang
      render(res.result);
    });
  }

  // "Làm mới" (D76): bấm là đồng ý thao tác có thể tốn phí; content script tạo job không kèm force
  card.refresh.addEventListener("click", () => {
    if (!tab || !current) return;
    card.refresh.disabled = true;
    chrome.tabs.sendMessage(tab.id, { type: "refreshStale" }, (res) => {
      card.refresh.disabled = false;
      if (chrome.runtime.lastError || !res) return;
      review = { videoId: null, text: "", cls: "", count: undefined }; // đếm lại sau khi có bản mới
      render(res.result);
    });
  });

  card.toggle.addEventListener("click", () => {
    if (!tab || !current) return;
    chrome.tabs.sendMessage(tab.id, { type: "setEnabled", on: current.status === "off" }, (res) => {
      if (chrome.runtime.lastError || !res || !res.ok) return;
      render(res.result);
    });
  });

  /** Lưu `cues.json` của server cho video đang mở về thư mục tải về, tên `<video_id>.cues.json` (D56). */
  btnDownload.addEventListener("click", () => {
    if (!current || !current.videoId) return;
    const videoId = current.videoId;
    btnDownload.disabled = true;
    chrome.runtime.sendMessage({ type: "getSubs", videoId }, (res) => {
      btnDownload.disabled = false;
      let error = "";
      if (chrome.runtime.lastError || !res) error = "không liên lạc được với extension";
      else if (!res.ok) error = res.error.kind === "unreachable" ? "không kết nối được server" : res.error.message;
      else if (res.result.status !== "found" || res.result.source !== "local") error = "server không có phụ đề cho video này";
      if (error) {
        downloadNote = { videoId, text: `Không tải được cues.json: ${error}.`, cls: "bad" };
      } else {
        const name = `${videoId}.cues.json`;
        const blob = new Blob([JSON.stringify(res.result.data, null, 1) + "\n"], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = name;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 10000); // thu hồi ngay có thể huỷ lượt tải
        downloadNote = { videoId, text: `Đã lưu ${name} vào thư mục tải về.`, cls: "ok" };
      }
      if (current) render(current);
    });
  });

  btnCloseFloating.addEventListener("click", () => {
    if (!tab) return;
    btnCloseFloating.disabled = true;
    chrome.tabs.sendMessage(tab.id, { type: "closeFloating" }, (res) => {
      btnCloseFloating.disabled = false;
      if (chrome.runtime.lastError || !res || !res.ok) return;
      render(res.result);
    });
  });

  card.reviewOpen.addEventListener("click", () => {
    if (!tab) return;
    chrome.tabs.sendMessage(tab.id, { type: "openReviewPanel" }, (res) => {
      if (chrome.runtime.lastError || !res || !res.ok) {
        review.text = "Không mở được bảng trên trang — hãy tải lại trang video rồi thử lại.";
        review.cls = "bad";
        if (current) render(current);
        return;
      }
      window.close();
    });
  });

  // ---------------------------------------------------------------- file .srt / cues.json (D40, D49, D50)

  const DRAFT_KEY = "srtDraft";
  const LANGS = ["en", "vi", "full"]; // "full" = dòng "Đầy đủ" (cues.json)
  const srtRows = {};
  for (const row of document.querySelectorAll(".srt-row")) {
    srtRows[row.dataset.lang] = {
      name: row.querySelector(".srt-name"),
      tag: row.querySelector(".tag"),
      drop: row.querySelector(".drop"),
      pick: row.querySelector(".pick"),
      info: row.querySelector(".srt-info"),
      meta: row.querySelector(".srt-meta"),
      input: row.querySelector('input[type="file"]'),
    };
  }
  // Bản nháp duy nhất, có thể của video khác (D49):
  //   {videoId, en?: {name, cues, skipped}, vi?: {…}}       — nháp .srt
  //   {videoId, full: {name, cues, skipped}}                — nháp cues.json (không kèm en/vi)
  let draft = null;
  const fileErrors = { en: null, vi: null, full: null }; // {name, message} — chỉ trong phiên popup này
  const hasFiles = (d) => !!(d && (d.en || d.vi || d.full));
  const clearFileErrors = () => LANGS.forEach((lang) => (fileErrors[lang] = null));
  let srtMessage = { text: "", cls: "" };
  let srtBusy = false;
  const voiceFile = createVoiceFileRow({
    store: self.VietsubVoiceFile.createVoiceStore({ storage: chrome.storage.local }),
    getVideoId: () => (current ? current.videoId : null),
    onChange: () => renderSrt(),
  });

  /** Bản nháp của video đang mở (nháp của video khác coi như không có). */
  function currentDraft() {
    return draft && current && draft.videoId === current.videoId && hasFiles(draft) ? draft : null;
  }

  function setRow(lang, { name, empty, tag, tagKind, info, infoTitle, infoCls, canDrop }) {
    const r = srtRows[lang];
    r.name.textContent = name;
    r.name.title = empty ? "" : name;
    r.name.classList.toggle("empty", !!empty);
    r.tag.hidden = !tag;
    r.tag.textContent = tag || "";
    r.tag.dataset.kind = tagKind || "";
    r.drop.hidden = !canDrop;
    r.pick.textContent = empty ? "Chọn file…" : "Đổi file…";
    r.info.hidden = !info && !tag;
    r.meta.textContent = info || "";
    r.info.title = infoTitle || info || "";
    r.info.className = `hint srt-info ${infoCls || ""}`.trim();
  }

  function renderSrt() {
    if (!current) return;
    $("srt-section").hidden = false;
    const d = currentDraft();
    const usingFile = (current.status === "on" || current.status === "off") && current.source === "file";
    const usedFiles = (usingFile && current.files) || {};
    const lockSrt = !!(d && d.full); // nháp có cues.json → khoá hai dòng .srt (D49)
    for (const lang of LANGS) {
      const err = fileErrors[lang];
      const track = d && d[lang];
      if (err) {
        setRow(lang, { name: err.name, tag: "lỗi", info: err.message, infoCls: "bad", canDrop: false });
      } else if (track && lang === "full") {
        const { cues, skipped } = track;
        const n = (x) => x.toLocaleString("vi-VN");
        setRow(lang, {
          name: track.name,
          tag: "chưa áp dụng",
          tagKind: "draft",
          info: `${n(cues.length)} cue` + (skipped ? ` · bỏ qua ${n(skipped)} cue hỏng` : ""),
          canDrop: true,
        });
      } else if (track) {
        const { cues, skipped } = track;
        const head = cues.slice(0, 2).map((c) => c.text);
        const meta = `${cues.length.toLocaleString("vi-VN")} cue · ${hms(cues[0].start)}–${hms(cues[cues.length - 1].end)}` +
          (skipped ? ` · bỏ qua ${skipped} khối hỏng` : "");
        // chữ cue đầu: chữ lỗi font nghĩa là file không phải UTF-8
        setRow(lang, {
          name: track.name,
          tag: "chưa áp dụng",
          tagKind: "draft",
          info: `${meta} · “${head[0]}”`,
          infoTitle: `${meta}\n${head.join("\n")}`,
          canDrop: true,
        });
      } else if (usedFiles[lang === "full" ? "cues" : lang]) {
        const name = usedFiles[lang === "full" ? "cues" : lang];
        setRow(lang, { name, tag: "đang dùng", tagKind: "used", info: "đang hiển thị trên video" });
      } else {
        setRow(lang, { name: "Chưa chọn", empty: true });
      }
      const locked = lang !== "full" && lockSrt;
      srtRows[lang].pick.disabled = srtBusy || locked;
      srtRows[lang].pick.title = locked ? SRT_LOCKED_TITLE : srtRows[lang].pickTitle;
      srtRows[lang].drop.disabled = srtBusy;
    }
    voiceFile.loadApplied();
    setRow("voice", voiceFile.view());
    srtRows.voice.pick.disabled = srtRows.voice.drop.disabled = srtBusy || voiceFile.isBusy();
    const hadDraft = !$("srt-apply").hidden;
    $("srt-apply").hidden = $("srt-discard").hidden = !d && !voiceFile.currentDraft();
    $("srt-remove").hidden = !!d || !usingFile;
    $("srt-apply").disabled = $("srt-discard").disabled = $("srt-remove").disabled = srtBusy;
    // lỗi (srtMessage) ưu tiên; không có lỗi mà nháp .srt sắp thay cues.json đang dùng → nhắc
    const msg = srtMessage.text
      ? srtMessage
      : d && !d.full && usedFiles.cues
        ? { text: REPLACE_CUES_WARNING, cls: "" }
        : { text: "", cls: "" };
    $("srt-msg").hidden = !msg.text;
    $("srt-msg").textContent = msg.text;
    $("srt-msg").className = `hint ${msg.cls}`.trim();
    $("srt-msg").title = msg.title || "";
    $("srt-foot").hidden = $("srt-apply").hidden && $("srt-remove").hidden && !msg.text;
    // thẻ video dài đẩy nút "Áp dụng" xuống dưới mép popup (cao tối đa 600px): vừa có nháp thì cuộn tới nút
    if (!hadDraft && !$("srt-apply").hidden) $("srt-foot").scrollIntoView({ block: "nearest" });
  }

  async function storedVideos() {
    try {
      const all = await chrome.storage.local.get(null);
      return Object.keys(all).filter((k) => k.startsWith("srt:")).map((k) => k.slice(4));
    } catch (_) {
      return [];
    }
  }

  /** Thông báo hết dung lượng: ngắn gọn (popup không cuộn), danh sách video đang lưu nằm trong `title`. */
  async function quotaMessage(prefix) {
    const others = (await storedVideos()).filter((id) => !current || id !== current.videoId);
    return {
      text:
        `${prefix}: hết dung lượng lưu trữ (~10 MB), phụ đề hiện tại giữ nguyên. ` +
        `Gỡ file của video khác${others.length ? ` (đang lưu ${others.length} video)` : ""} rồi thử lại.`,
      title: others.length ? `Video đang có phụ đề nạp tay:\n${others.join("\n")}` : "",
    };
  }

  /** Ghi bản nháp mới (null = xoá). Trả false nếu ghi lỗi (đã hiện thông báo). */
  async function saveDraft(next) {
    try {
      if (hasFiles(next)) await chrome.storage.local.set({ [DRAFT_KEY]: next });
      else await chrome.storage.local.remove(DRAFT_KEY);
    } catch (err) {
      const text = String((err && err.message) || err);
      if (/QUOTA/i.test(text)) srtMessage = { ...(await quotaMessage("Không lưu được file đã chọn")), cls: "bad" };
      else srtMessage = { text: `Không lưu được file đã chọn: ${text}`, cls: "bad" };
      renderSrt();
      return false;
    }
    draft = hasFiles(next) ? next : null;
    return true;
  }

  async function pickFile(lang, file) {
    if (!file || !current || !current.videoId) return;
    const base = currentDraft();
    if (lang !== "full" && base && base.full) return; // dòng .srt đang bị khoá (D49)
    let next;
    try {
      const text = await file.text();
      if (lang === "full") {
        // cues.json thay cả nháp .srt (D49)
        const { cues, skipped } = parseCuesJson(text, current.videoId);
        next = { videoId: current.videoId, full: { name: file.name, cues, skipped } };
      } else {
        const track = parseSrt(text);
        next = { ...(base || { videoId: current.videoId }), [lang]: { name: file.name, cues: track.cues, skipped: track.skipped } };
      }
    } catch (err) {
      // file lỗi không vào bản nháp; nháp hiện có giữ nguyên
      fileErrors[lang] = { name: file.name, message: (err && err.message) || "File không đọc được." };
      return renderSrt();
    }
    if (await saveDraft(next)) {
      if (lang === "full") clearFileErrors();
      else fileErrors[lang] = null;
      srtMessage = { text: "", cls: "" };
    }
    renderSrt();
  }

  for (const lang of LANGS) {
    const r = srtRows[lang];
    r.pickTitle = r.pick.title;
    r.pick.addEventListener("click", () => r.input.click());
    r.input.addEventListener("change", () => {
      pickFile(lang, r.input.files && r.input.files[0]);
      r.input.value = ""; // chọn lại cùng file vẫn có sự kiện change
    });
    r.drop.addEventListener("click", async () => {
      fileErrors[lang] = null;
      const d = currentDraft();
      if (d && d[lang]) {
        const next = { ...d };
        delete next[lang];
        await saveDraft(next);
      }
      renderSrt();
    });
  }

  srtRows.voice.pick.addEventListener("click", () => srtRows.voice.input.click());
  srtRows.voice.input.addEventListener("change", () => {
    srtMessage = { text: "", cls: "" }; // lỗi của lần áp dụng trước nói về file cũ
    voiceFile.pick(srtRows.voice.input.files && srtRows.voice.input.files[0]);
    srtRows.voice.input.value = "";
  });
  srtRows.voice.drop.addEventListener("click", () => {
    srtMessage = { text: "", cls: "" };
    voiceFile.drop();
  });

  $("srt-discard").addEventListener("click", async () => {
    clearFileErrors();
    srtMessage = { text: "", cls: "" };
    // nháp phụ đề của video khác không hiện ở đây nên không bị xoá theo
    await Promise.all([currentDraft() && saveDraft(null), voiceFile.discard()]);
    renderSrt();
  });

  /** Áp dụng nháp phụ đề `d`. Trả `null`, hoặc thông báo lỗi (bản nháp giữ nguyên để thử lại). */
  async function applySubs(d) {
    const key = `srt:${d.videoId}`;
    try {
      const applied = (await chrome.storage.local.get(key))[key] || null;
      const plan = planSrtApply(d, applied);
      // plan: {files, cues} (.srt) hoặc {kind: "cues", files, cues} (cues.json) — ghi đè, mỗi video một nguồn
      if (plan) await chrome.storage.local.set({ [key]: { v: 1, ...plan, savedAt: Date.now() } });
    } catch (err) {
      const text = String((err && err.message) || err);
      return /QUOTA/i.test(text) ? quotaMessage("Chưa áp dụng phụ đề") : { text: `Chưa áp dụng phụ đề: không lưu được: ${text}` };
    }
    // content script nghe storage.onChanged và tải lại phụ đề từ file
    clearFileErrors();
    await saveDraft(null);
    return null;
  }

  $("srt-apply").addEventListener("click", async () => {
    // lấy cả hai nháp trước khi chờ: video có thể đổi trong lúc đang lưu
    const subs = currentDraft();
    const voice = voiceFile.currentDraft();
    if (!(subs || voice) || srtBusy) return;
    srtBusy = true;
    srtMessage = { text: "", cls: "" };
    renderSrt();
    const failed = [];
    try {
      const subsError = subs && (await applySubs(subs));
      if (subsError) failed.push(subsError);
      const voiceError = voice && (await voiceFile.apply(voice));
      if (voiceError) failed.push({ text: `Chưa áp dụng file giọng: ${voiceError}` });
    } finally {
      srtBusy = false;
    }
    if (failed.length) srtMessage = { text: failed.map((f) => f.text).join("\n"), title: failed[0].title, cls: "bad" };
    renderSrt();
    poll();
  });

  $("srt-remove").addEventListener("click", () => {
    if (!current || !current.videoId) return;
    srtBusy = true;
    renderSrt();
    // content script nghe storage.onChanged và tải lại phụ đề theo server
    chrome.storage.local.remove(`srt:${current.videoId}`).finally(() => {
      srtBusy = false;
      poll();
    });
  });

  chrome.storage.local.get(DRAFT_KEY, (res) => {
    const d = res && res[DRAFT_KEY];
    draft = d && typeof d.videoId === "string" ? d : null;
    if (current) renderSrt();
  });
  voiceFile.restore();

  btnReload.addEventListener("click", () => {
    if (!tab) return;
    chrome.tabs.reload(tab.id);
    window.close();
  });

  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    const t = tabs && tabs[0];
    if (!t || !t.url || !videoIdFromUrl(t.url)) return renderNoVideo();
    tab = t;
    poll();
    setInterval(poll, POLL_MS);
  });

  // ---------------------------------------------------------------- server

  const urlInput = $("serverUrl");
  const serverBox = $("server");

  function setServer(text, cls, summary) {
    $("server-status").textContent = text;
    $("server-status").className = `hint ${cls || ""}`.trim();
    $("server-summary").textContent = summary || text;
    $("server-summary").className = `hint ${cls || ""}`.trim();
    $("server-dot").dataset.tone = cls === "ok" ? "on" : cls === "bad" ? "bad" : "idle";
    if (cls === "ok") serverBox.open = false; // đã kết nối → thu gọn
    else if (cls === "bad") serverBox.open = true; // đang kiểm tra → giữ nguyên
  }

  /**
   * Dòng "Thư mục xuất" (add-export-dir D55): `undefined` (chưa kết nối / server cũ) → ẩn;
   * `null` → "tắt"; chuỗi → đường dẫn (cắt bằng ellipsis, đầy đủ trong title).
   */
  function setExportDir(value) {
    const line = $("export-dir");
    line.hidden = value === undefined;
    line.textContent = value ? `Thư mục xuất: ${value}` : "Thư mục xuất: tắt";
    line.title = value
      ? `Dịch xong, server ghi en.srt, vi.srt, cues.json vào ${value}/<video_id>/`
      : "VIETSUB_EXPORT_DIR đang để trống trong server/.env";
  }

  function checkHealth() {
    setServer("Đang kiểm tra…");
    setExportDir(undefined);
    chrome.runtime.sendMessage({ type: "health" }, (res) => {
      if (chrome.runtime.lastError || !res) return setServer("Không liên lạc được với extension.", "bad");
      if (res.ok) {
        const text = `Đã kết nối — vietsub ${res.result.version || ""}`.trim();
        setExportDir(res.result.export_dir);
        return setServer(text, "ok");
      }
      if (res.error.kind === "unreachable") {
        return setServer(`Không kết nối được server tại ${res.error.serverUrl}.\n${SERVER_HINT}`, "bad", "Không kết nối được");
      }
      setServer(`Lỗi: ${res.error.message}`, "bad");
    });
  }

  chrome.storage.local.get("serverUrl", ({ serverUrl }) => {
    urlInput.value = serverUrl || DEFAULT_SERVER_URL;
    checkHealth();
  });

  function saveServer() {
    let url;
    try {
      url = normalizeServerUrl(urlInput.value);
    } catch (err) {
      return setServer(err.message, "bad");
    }
    urlInput.value = url;
    const done = () => checkHealth();
    if (url === DEFAULT_SERVER_URL) chrome.storage.local.remove("serverUrl", done);
    else chrome.storage.local.set({ serverUrl: url }, done);
  }

  $("saveServer").addEventListener("click", saveServer);
  urlInput.addEventListener("keydown", (e) => e.key === "Enter" && saveServer());
  $("resetServer").addEventListener("click", () => {
    urlInput.value = DEFAULT_SERVER_URL;
    saveServer();
  });
})();
