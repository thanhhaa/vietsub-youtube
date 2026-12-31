/*
 * File giọng Việt trong popup (add-voice-audio-file D192, D200), hai phần độc lập:
 *
 * - `createVoiceFileRow(deps)`: dòng "Giọng Việt" của khối FILE PHỤ ĐỀ: chọn, giữ nháp, áp dụng, gỡ. Không chịu quy tắc
 *   loại trừ giữa `.srt` và `cues.json`. popup.js vẽ dòng này từ `view()` bằng cùng hàm với ba dòng phụ đề.
 * - `createTrackMaker(deps)`: phần tạo file ở thẻ video: nút → chi phí → xác nhận → tiến độ → kết quả.
 *
 * Người dùng có thể chuyển video trong lúc popup đang chờ, nên mọi kết quả trả về muộn đều được đối chiếu lại với video.
 * Script thường: popup nạp trước popup.js, unit test nạp bằng `require`.
 */
(function (root) {
  "use strict";

  const F = root.VietsubVoiceFile || (typeof require === "function" ? require("./voice-file.js") : null);
  const POLL_MS = 1000;

  const num = (n) => n.toLocaleString("vi-VN");

  /** 3723.4 → "01:02:03". */
  function hms(seconds) {
    const t = Math.max(0, Math.floor(seconds));
    return [Math.floor(t / 3600), Math.floor((t % 3600) / 60), t % 60].map((x) => String(x).padStart(2, "0")).join(":");
  }

  // ------------------------------------------------------------------ dòng "Giọng Việt"

  /**
   * @param {{store: ReturnType<typeof F.createVoiceStore>, getVideoId: () => string|null, onChange: () => void}} deps
   */
  function createVoiceFileRow({ store, getVideoId, onChange }) {
    let draft = null; // {videoId, name, sentences, duration, savedAt}, có thể của video khác
    let error = null; // {videoId, name, message}, chỉ trong phiên popup này
    let reading = null; // {videoId, name, saving}: lượt đọc file mới nhất chưa xong
    let removing = false;
    const applied = new Map(); // ID video → file đang dùng, hoặc null

    const currentDraft = () => (draft && draft.videoId === getVideoId() ? draft : null);
    const here = (x) => !!x && x.videoId === getVideoId();

    /** Đọc file đang dùng của video đang mở, một lần cho mỗi video. */
    async function loadApplied() {
      const videoId = getVideoId();
      if (!videoId || applied.has(videoId)) return;
      applied.set(videoId, null);
      const meta = await store.getApplied(videoId).catch(() => null);
      if (!meta || applied.get(videoId)) return; // vừa áp dụng xong trong lúc chờ → giữ bản mới
      applied.set(videoId, meta);
      onChange();
    }

    /** Lúc mở popup: lấy lại bản nháp của lần mở trước. */
    async function restore() {
      const saved = await store.getDraft().catch(() => null);
      if (!saved || draft || reading) return;
      draft = saved;
      onChange();
    }

    /** File bị từ chối không đụng tới bản nháp hay file đang dùng. */
    async function pick(file) {
      const videoId = getVideoId();
      if (!file || !videoId) return;
      const turn = { videoId, name: file.name, saving: false };
      reading = turn;
      error = null;
      onChange();
      let saved = null;
      let failure = null;
      try {
        const info = await F.readVoiceFile(file, videoId);
        if (reading !== turn) return; // đã chọn file khác hoặc bỏ chọn
        turn.saving = true;
        saved = await store.saveDraft(file, info);
      } catch (err) {
        failure = { videoId, name: file.name, message: F.saveErrorText(err) };
      }
      if (reading !== turn) return;
      reading = null;
      if (saved) draft = saved;
      else error = failure;
      onChange();
    }

    /** Bỏ bản nháp của video đang mở, kể cả file đang đọc dở. */
    async function discard() {
      const stored = !!currentDraft() || (here(reading) && reading.saving); // nháp của video khác thì không đụng tới
      if (here(reading)) reading = null;
      if (here(error)) error = null;
      if (currentDraft()) draft = null;
      onChange();
      if (!stored) return;
      await store.clearDraft().catch(() => {}); // sót nháp thì hiện lại ở lần mở popup sau
    }

    /** Nút ×: bỏ đúng thứ dòng này đang hiện, lần lượt là lỗi, file chờ áp dụng, file đang dùng. */
    async function drop() {
      const videoId = getVideoId();
      if (here(error)) {
        error = null;
        return onChange();
      }
      if (currentDraft()) return discard();
      if (removing || !applied.get(videoId)) return;
      const { name } = applied.get(videoId);
      removing = true;
      onChange();
      try {
        await store.remove(videoId);
        applied.set(videoId, null);
      } catch (err) {
        error = { videoId, name, message: `Chưa gỡ được file: ${(err && err.message) || err}` };
      } finally {
        removing = false;
        onChange();
      }
    }

    /** Áp dụng bản nháp `target` (lấy từ `currentDraft()` lúc bấm). Trả câu lỗi, hoặc `null`; lỗi thì bản nháp còn nguyên. */
    async function apply(target) {
      try {
        const meta = await store.applyDraft(target);
        applied.set(target.videoId, meta);
      } catch (err) {
        return F.saveErrorText(err);
      }
      if (draft === target) draft = null;
      if (error && error.videoId === target.videoId) error = null;
      return null;
    }

    /** Nội dung dòng, theo tham số của `setRow` trong popup.js. */
    function view() {
      const used = applied.get(getVideoId());
      const describe = (x) => ({ name: x.name, info: `${num(x.sentences)} câu · ${hms(x.duration)}`, canDrop: true });
      if (here(reading)) return { name: reading.name, info: "Đang đọc file…" };
      if (here(error)) return { name: error.name, tag: "lỗi", info: error.message, infoCls: "bad", canDrop: true };
      if (currentDraft()) return { ...describe(currentDraft()), tag: "chưa áp dụng", tagKind: "draft" };
      if (used) return { ...describe(used), tag: "đang dùng", tagKind: "used" };
      return { name: "Chưa chọn", empty: true };
    }

    return { restore, loadApplied, pick, drop, discard, apply, currentDraft, view, isBusy: () => removing };
  }

  // ------------------------------------------------------------------ tạo file ở thẻ video

  /** "10.000 ký tự · ≈ $0.30"; không còn gì phải tạo thì nêu không tốn thêm phí. */
  function costText({ missing_chars: chars, cost_usd: cost }) {
    if (!chars) return "Mọi câu đã có giọng: không tốn thêm phí.";
    return `${num(chars)} ký tự · ${cost > 0 && cost < 0.01 ? "< $0.01" : `≈ $${Number(cost).toFixed(2)}`}`;
  }

  function progressText(job) {
    const pct = `${Math.round((job.progress || 0) * 100)}%`;
    if (job.status === "queued") return "Tạo file giọng: đang chờ…";
    return job.stage === "track" ? `Đang ghép file giọng: ${pct}` : `Đang tạo giọng từng câu: ${pct}`;
  }

  /**
   * Trạng thái `phase`:
   * - `hidden`: không có phụ đề từ server local, hoặc server cũ không có endpoint này;
   * - `idle`: có nút "Tạo file giọng Việt", kèm câu lỗi của lần trước nếu có;
   * - `asking`: đang hỏi giá; `confirm`: hiện giá, chờ "Tạo" hoặc "Huỷ"; `sending`: đã bấm "Tạo";
   * - `running`: đang tạo trên server; `ready`: đã có file.
   *
   * Server chỉ được hỏi khi mở video, khi bấm nút, và mỗi giây trong lúc `running`.
   *
   * @param {{els: {start: HTMLButtonElement, box: Element, text: Element, create: HTMLButtonElement, cancel: HTMLButtonElement,
   *          progress: Element, bar: HTMLElement},
   *          send: (msg: object) => Promise<{ok: boolean, result?: any, error?: any}>,
   *          describeError?: (error: object) => {fatal: boolean, text: string},
   *          setTimer?: Function, clearTimer?: Function}} deps
   *   `describeError` là bảng câu lỗi của Voice sub; thiếu thì dùng câu lỗi của server.
   */
  function createTrackMaker(deps) {
    const { els, send, describeError } = deps;
    const setTimer = deps.setTimer || ((fn, ms) => root.setTimeout(fn, ms));
    const clearTimer = deps.clearTimer || ((id) => root.clearTimeout(id));

    let videoId = null;
    let session = 0; // tăng khi đổi video → bỏ mọi phản hồi của video cũ
    let phase = "hidden";
    let quote = null;
    let job = null;
    let note = null; // {text, cls} hiện trên dòng chính
    let timer = null;

    function render() {
      const main = phase === "confirm" || phase === "sending" ? costText(quote)
        : phase === "running" ? progressText(job)
          : phase === "ready" ? "Đã có file giọng, tải ở dashboard." : "";
      els.start.hidden = phase !== "idle" && phase !== "asking";
      els.start.disabled = phase === "asking";
      els.text.textContent = [note && note.text, main].filter(Boolean).join("\n");
      els.text.className = `hint ${(note && note.cls) || ""}`.trim();
      els.create.hidden = els.cancel.hidden = phase !== "confirm" && phase !== "sending";
      els.create.disabled = els.cancel.disabled = phase === "sending";
      els.progress.hidden = phase !== "running";
      if (phase === "running") els.bar.style.width = `${Math.round((job.progress || 0) * 100)}%`;
      els.box.hidden = phase === "hidden" || !els.text.textContent;
    }

    function go(next, nextNote = null) {
      phase = next;
      note = nextNote;
      render();
    }

    /** Lỗi người dùng phải sửa dùng câu của Voice sub; lỗi khác dùng câu của server, có nêu số thứ tự câu bị lỗi. */
    function errorNote({ code, message }) {
      const known = code && describeError ? describeError({ code }) : null;
      return { text: known && known.fatal ? known.text : message || "Không tạo được file giọng, xem log của server.", cls: "bad" };
    }

    function watch(started) {
      job = started;
      go("running");
      clearTimer(timer);
      timer = setTimer(checkJob, POLL_MS);
    }

    async function checkJob() {
      const mine = session;
      const res = await send({ type: "getJob", jobId: job.job_id });
      if (mine !== session) return;
      if (res.ok && res.result.status === "done") return go("ready");
      if (res.ok && res.result.status === "error") return go("idle", errorNote(res.result));
      if (res.ok) return watch({ ...job, ...res.result }); // `GET /jobs/{id}` không trả lại `job_id`
      if (res.error.status === 404) return ask(false); // server vừa khởi động lại nên không còn job này
      watch(job); // mất kết nối tạm thời: job vẫn chạy trên server
      note = { text: `Chưa hỏi được tiến độ: ${res.error.message}`, cls: "bad" };
      render();
    }

    /**
     * Hỏi tình trạng file. `wantQuote`: người dùng đang chờ xem giá, nên có giá thì hiện luôn và lỗi thì phải nêu; lần hỏi lúc
     * mở popup thì chỉ cần nút.
     */
    async function ask(wantQuote, withNote = null) {
      const mine = session;
      if (wantQuote) go("asking", withNote);
      const res = await send({ type: "getVoiceTrack", videoId });
      if (mine !== session) return;
      if (!res.ok) {
        if (res.error.status === 404) return go("hidden"); // server cũ, hoặc video không còn phụ đề
        return go("idle", wantQuote ? errorNote(res.error) : null);
      }
      const view = res.result || {};
      if (view.job) return watch(view.job);
      if (view.state === "ready") return go("ready");
      quote = view;
      // lần tạo trước lỗi lúc popup đang đóng: nêu lý do cạnh nút (D201)
      go(wantQuote ? "confirm" : "idle", wantQuote || !view.last_error ? withNote : errorNote(view.last_error));
    }

    async function create() {
      if (phase !== "confirm") return; // bấm hai lần liên tiếp chỉ gửi một yêu cầu
      const mine = session;
      go("sending");
      const res = await send({ type: "createVoiceTrack", videoId, confirmedChars: quote.missing_chars });
      if (mine !== session) return;
      if (res.ok) return watch({ ...res.result, stage: null, progress: 0 });
      if (res.error.code === "chars_changed") return ask(true, { text: "Bản dịch vừa đổi, chi phí mới:", cls: "" });
      if (res.error.status === 404) return go("hidden");
      go("idle", errorNote(res.error));
    }

    els.start.addEventListener("click", () => (phase === "idle" ? ask(true) : undefined));
    els.create.addEventListener("click", create);
    els.cancel.addEventListener("click", () => (phase === "confirm" ? go("idle") : undefined));
    render();

    return {
      /** Video đang mở dùng phụ đề từ server local, hoặc `null`. popup.js gọi mỗi giây; chỉ có việc khi video đổi. */
      setVideo(next) {
        if (next === videoId) return undefined;
        videoId = next;
        session += 1;
        clearTimer(timer);
        quote = job = null;
        go("hidden");
        return next ? ask(false) : undefined;
      },
    };
  }

  const api = { createVoiceFileRow, createTrackMaker, costText, hms };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubPopupVoice = api;
})(typeof self !== "undefined" ? self : globalThis);
