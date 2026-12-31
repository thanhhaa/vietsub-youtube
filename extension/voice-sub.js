/*
 * Voice sub: đọc bản dịch tiếng Việt theo câu, khớp thời gian video (add-voice-sub D157, D158).
 *
 * Phần thuần: chọn câu, tốc độ bắt kịp, hạn dừng video, cửa sổ cần tải. Mọi mốc và khoảng thời gian tính bằng giây theo
 * thời gian video, nên đúng ở mọi tốc độ phát.
 *
 * `stateOf(sid)` là trạng thái giọng của câu: `"ready"` đã có giọng, `"silent"` không có lời (server trả `audio: null`),
 * `"failed"` tạo giọng lỗi; giá trị khác là chưa có.
 *
 * Bộ điều khiển (`createController`): tải, phát, dừng chờ, giảm tiếng gốc và báo lỗi. Video, `Audio`, timer và message
 * nhận qua tham số để test bằng Node.
 */
(function (root) {
  "use strict";

  const C = root.VietsubCues || (typeof require === "function" ? require("./cues.js") : null);

  /** Câu dài hơn chỗ của nó được đọc nhanh tối đa chừng này lần so với tốc độ phát của video. */
  const MAX_CATCH_UP = 1.3;
  /** Đã qua đầu câu kế tiếp chừng này giây mà chưa đọc xong thì dừng video chờ. */
  const HOLD_AFTER = 1;
  /** Sau khi tua: điểm mới cách đầu câu không quá chừng này giây thì đọc câu đó từ đầu. */
  const SEEK_RESTART = 1;
  /** Câu trễ hơn chừng này giây so với đầu câu thì bỏ qua. */
  const MAX_LATE = 1.5;
  /** Chỉ tạo giọng cho câu bắt đầu trong chừng này giây tới. */
  const LOAD_AHEAD = 60;
  /** Trình duyệt có thể tua tới hơi sớm hơn `start` của câu (như `SEEK_TOLERANCE` ở cues.js). */
  const SEEK_TOLERANCE = 0.05;

  const isSilent = (stateOf, s) => stateOf(s.sid) === "silent";

  /**
   * Các câu của phụ đề, theo thứ tự thời gian. Có cue thiếu `sid` → `[]`: không biết câu nào để hỏi server, phải làm mới
   * phụ đề (D153).
   * @returns {{sid: number, start: number, end: number}[]}
   */
  function sentenceList(cues) {
    if (!Array.isArray(cues) || !cues.every((c) => c && Number.isInteger(c.sid))) return [];
    const starts = C.sentenceStarts(cues);
    return starts.map((first, i) => {
      const last = (i + 1 < starts.length ? starts[i + 1] : cues.length) - 1;
      return { sid: cues[first].sid, start: cues[first].start, end: cues[last].end };
    });
  }

  /**
   * Chỉ số câu có lời đầu tiên sẽ đọc khi vị trí phát nhảy tới `t` (bật voice sub, tua, hết quảng cáo): câu chứa `t` nếu
   * `t` cách đầu câu không quá 1 giây, không thì câu kế tiếp. Bằng `sentences.length` khi không còn câu nào.
   */
  function seekIndex(sentences, t, stateOf) {
    let i = C.lastStartedIndex(sentences, t + SEEK_TOLERANCE);
    if (i === -1 || t - sentences[i].start > SEEK_RESTART) i += 1;
    while (i < sentences.length && isSilent(stateOf, sentences[i])) i += 1;
    return i;
  }

  /** Đầu câu có lời kế tiếp sau câu `index`, hoặc `null` khi không còn câu nào. */
  function nextStart(sentences, index, stateOf) {
    const next = sentences.slice(index + 1).find((s) => !isSilent(stateOf, s));
    return next ? next.start : null;
  }

  /**
   * `k` của D157: tốc độ đọc so với tốc độ phát của video, 1–1,3. `duration` là thời lượng file giọng, `t` thời điểm video
   * lúc bắt đầu đọc, `next` từ `nextStart`. Không có câu kế tiếp hoặc chưa biết thời lượng → 1.
   */
  function catchUpRate(duration, t, next) {
    if (next === null || !Number.isFinite(duration)) return 1;
    const room = next - t;
    if (room <= 0) return MAX_CATCH_UP;
    return Math.min(MAX_CATCH_UP, Math.max(1, duration / room));
  }

  /** Thời điểm video phải dừng chờ nếu câu đang đọc chưa xong; không có câu kế tiếp → `Infinity` (không dừng). */
  function holdDeadline(next) {
    return next === null ? Infinity : next + HOLD_AFTER;
  }

  /**
   * Việc kế tiếp khi không có câu nào đang đọc, xét từ câu `from`. Câu không có lời, câu lỗi và câu đã trễ quá 1,5 giây
   * bị bỏ qua.
   * - `play`: đọc câu `index` ngay.
   * - `wait`: chưa tới đầu câu `index`; xét lại lúc `at` (đầu câu).
   * - `loading`: tới lượt câu `index` nhưng chưa có giọng; xét lại khi giọng về, hoặc sau `at` thì câu bị bỏ qua.
   * - `done`: không còn câu nào.
   * @returns {{action: "play"|"wait"|"loading"|"done", index: number, at: number|null}}
   */
  function nextStep(sentences, from, t, stateOf) {
    for (let index = from; index < sentences.length; index += 1) {
      const { sid, start } = sentences[index];
      const state = stateOf(sid);
      if (state === "silent" || state === "failed" || t - start > MAX_LATE) continue;
      if (t < start) return { action: "wait", index, at: start };
      if (state === "ready") return { action: "play", index, at: null };
      return { action: "loading", index, at: start + MAX_LATE };
    }
    return { action: "done", index: sentences.length, at: null };
  }

  /**
   * `sid` các câu cần có giọng khi video ở `t`, theo thứ tự nên tải: câu còn kịp đọc và câu bắt đầu trong 60 giây tới,
   * rồi tới câu đang chứa `t` mà đã quá trễ để đọc (người dùng có thể nhấn S để nghe lại câu này).
   */
  function loadWindow(sentences, t) {
    const due = [];
    const missed = [];
    for (const s of sentences) {
      if (s.start > t + LOAD_AHEAD) break;
      if (t - s.start <= MAX_LATE) due.push(s.sid);
      else if (t < s.end) missed.push(s.sid);
    }
    return [...due, ...missed];
  }

  // ------------------------------------------------------------------ bộ điều khiển (D154, D157–D159, D161)

  /** Số request tạo giọng cùng lúc. */
  const MAX_REQUESTS = 3;
  /** Giữa hai câu cách nhau không quá chừng này giây thì tiếng gốc vẫn ở mức giảm. */
  const DUCK_GAP = 1.5;
  /** Dừng video chờ quá thời lượng còn lại của giọng chừng này giây thì bỏ giọng, cho video chạy. */
  const HOLD_GRACE = 2;
  /** Câu đã qua chừng này giây thì thu hồi giọng ở extension (server vẫn còn cache). */
  const KEEP_BEHIND = 30;
  /** Chừng này câu lỗi liên tiếp thì tắt. */
  const MAX_FAILURES = 3;
  /** Timer ngắn nhất (ms), để không quay vòng khi video đứng lại ngay trước một mốc. */
  const MIN_TIMER_MS = 20;
  /**
   * Mức giảm mình đặt luôn cao hơn chừng này (không nghe được), để phân biệt với giá trị YouTube đặt. Vd. mức 0%: người
   * dùng hạ âm lượng YouTube về 0 thì `video.volume` cũng là 0, và YouTube không bật `muted` (đo trên player thật).
   */
  const DUCK_MARK = 0.0001;
  /** Sai số khi so âm lượng với giá trị mình vừa đặt; nhỏ hơn `DUCK_MARK`. */
  const VOLUME_EPSILON = 0.00001;

  const VIDEO_EVENTS = ["timeupdate", "play", "pause", "seeking", "seeked", "ratechange", "volumechange", "ended",
    "emptied", "loadedmetadata"];
  /** Sự kiện báo vị trí phát đã nhảy. `emptied`, `loadedmetadata`: YouTube đổi nguồn trong cùng phần tử video. */
  const JUMP_EVENTS = new Set(["seeking", "emptied", "loadedmetadata"]);

  const NEED_REFRESH = "Phụ đề này được tạo bằng bản cũ nên chưa đọc theo câu được: làm mới phụ đề rồi bật lại Voice sub.";

  /** Lỗi người dùng phải sửa: tắt ngay. Chữ cố định, không chép thông báo từ ngoài vào nên không thể lộ key. */
  const FATAL = Object.freeze({
    no_key: 'Chưa có key Google Cloud: nhập ở tab "Dịch vụ AI" trong popup, hoặc đặt GOOGLE_TTS_API_KEY trong server/.env rồi khởi động lại server.',
    invalid_key: 'Key Google Cloud sai hoặc đã bị thu hồi: nhập lại ở tab "Dịch vụ AI" trong popup, hoặc sửa GOOGLE_TTS_API_KEY trong server/.env rồi khởi động lại server.',
    api_disabled: "Dự án Google Cloud của key chưa bật Cloud Text-to-Speech API: vào APIs & Services → Library, bật API này, chờ vài phút rồi thử lại.",
    no_credit: "Dự án Google Cloud của key chưa bật thanh toán hoặc đã hết hạn mức: kiểm tra mục Billing trên Google Cloud rồi thử lại.",
    extension_id_missing: 'Server chưa đặt VIETSUB_EXTENSION_ID trong server/.env. Mở popup, tab "Dịch vụ AI" để xem dòng cần thêm, rồi khởi động lại server.',
    forbidden_origin: 'Server từ chối extension này (VIETSUB_EXTENSION_ID trong server/.env khác ID của extension). Mở popup, tab "Dịch vụ AI" để xem dòng cần sửa, rồi khởi động lại server.',
  });
  const EXTENSION_GONE = "Không liên lạc được với extension: tải lại trang rồi bật lại.";
  const PLAY_BLOCKED = "Trình duyệt chặn phát giọng đọc: bấm vào trang một lần rồi bật lại Voice sub.";

  /** Lỗi tạm thời: chỉ hiện khi đã lỗi ba câu liên tiếp. */
  const TRANSIENT = Object.freeze({
    rate_limit: "Google Cloud đang giới hạn tốc độ, thử lại sau ít phút.",
    timeout: "Google Cloud không trả lời kịp hoặc lỗi mạng, kiểm tra kết nối rồi thử lại.",
    bad_response: "Google Cloud trả lỗi hoặc kết quả không đúng dạng, thử lại sau ít phút.",
    decode: "Trình duyệt không phát được file giọng, tải lại trang rồi thử lại.",
  });

  const has = (map, key) => typeof key === "string" && Object.prototype.hasOwnProperty.call(map, key);

  /** Lỗi của `getVoice` → `{fatal, text}`. */
  function describeError(error, serverHint) {
    const e = error || {};
    // quá giờ mà server vẫn nhận kết nối: lỗi tạm thời (mã `timeout`), không phải server không chạy
    if (e.kind === "unreachable" && e.code !== "timeout") return { fatal: true, text: `Không kết nối được server vietsub.\n${serverHint || ""}`.trim() };
    if (e.kind === "extension") return { fatal: true, text: EXTENSION_GONE };
    if (has(FATAL, e.code)) return { fatal: true, text: FATAL[e.code] };
    if (has(TRANSIENT, e.code)) return { fatal: false, text: TRANSIENT[e.code] };
    if (e.status === 404) return { fatal: false, text: "Server không còn câu này, phụ đề có thể đã được dịch lại: tải lại trang." };
    const status = Number.isInteger(e.status) ? ` (HTTP ${e.status})` : "";
    return { fatal: false, text: `Server vietsub báo lỗi${status}, xem log của server rồi thử lại.` };
  }

  function base64Url(base64, mime) {
    const bytes = Uint8Array.from(root.atob(base64), (c) => c.charCodeAt(0));
    return root.URL.createObjectURL(new root.Blob([bytes], { type: mime }));
  }

  /**
   * Bộ điều khiển Voice sub của một trang. Mọi việc nằm trong `tick()`, gọi lại được bất cứ lúc nào: sự kiện của video tới
   * bất đồng bộ nên `tick()` chỉ xét trạng thái thật của video và giọng, không suy từ tên sự kiện.
   *
   * @param {{send: (msg: object) => Promise<{ok: boolean, result?: any, error?: any}>, getVideo: () => HTMLVideoElement|null,
   *          isAd: () => boolean, getDuck: () => number, notify: (text: string) => void, onChange: () => void,
   *          serverHint: string, createAudio?: () => HTMLAudioElement, makeUrl?: (base64: string, mime: string) => string,
   *          revokeUrl?: (url: string) => void, setTimer?: Function, clearTimer?: Function}} deps
   */
  function createController(deps) {
    const createAudio = deps.createAudio || (() => new root.Audio());
    const makeUrl = deps.makeUrl || base64Url;
    const revokeUrl = deps.revokeUrl || ((url) => root.URL.revokeObjectURL(url));
    const setTimer = deps.setTimer || ((fn, ms) => root.setTimeout(fn, ms));
    const clearTimer = deps.clearTimer || ((id) => root.clearTimeout(id));

    let videoId = null;
    let cues = null;
    let used = false;
    let usage = null;

    let mode = "off";
    let session = 0; // tăng mỗi lần bật, tắt, đổi video, đổi cue → bỏ giọng của phiên cũ
    let requests = 0; // đang chờ trả lời, kể cả của phiên cũ
    let sentences = [];
    const voices = new Map(); // sid → {state: "loading"|"ready"|"silent"|"failed", audio?, url?, unlisten?}
    const failedRun = new Set(); // sid các câu lỗi liên tiếp

    let video = null; // phần tử đang gắn listener
    let jumped = true; // vị trí phát vừa nhảy → chọn lại câu
    let index = 0; // câu kế tiếp cần xét
    let current = null; // {index, sid, audio, k, playing, askedAt, noHold}
    let lastSid = null;
    let holding = false; // video đang dừng vì mình
    let resumeNew = false; // phần tử video bị thay lúc đang chờ → cho phần tử mới phát
    let timer = null;
    let base = 1; // âm lượng YouTube đặt
    let ducked = null; // giá trị mình đã đặt cho `video.volume`, null khi không giảm

    const stateOf = (sid) => (voices.has(sid) ? voices.get(sid).state : undefined);

    function setMode(next) {
      if (mode === next) return;
      mode = next;
      deps.onChange();
    }

    // ---------------------------------------------------------------- timer

    function cancelTimer() {
      if (timer !== null) clearTimer(timer);
      timer = null;
    }

    function startTimer(fn, ms) {
      cancelTimer();
      timer = setTimer(() => {
        timer = null;
        fn();
      }, Math.max(MIN_TIMER_MS, Math.ceil(ms)));
    }

    // ---------------------------------------------------------------- âm lượng (D159)

    function setDuck(on) {
      if (!video || (!on && ducked === null)) return;
      if (ducked === null || Math.abs(video.volume - ducked) > VOLUME_EPSILON) base = video.volume; // YouTube vừa đổi
      const level = Math.min(100, Math.max(0, deps.getDuck())) / 100;
      const want = on ? Math.min(base, base * level + DUCK_MARK) : base;
      if (video.volume !== want) video.volume = want;
      ducked = on ? want : null;
    }

    /** Giảm tiếng gốc, đặt âm lượng và tốc độ của giọng đang đọc theo video. */
    function syncVoice() {
      setDuck(true);
      const { audio, k } = current;
      if (audio.volume !== base) audio.volume = base;
      if (audio.muted !== video.muted) audio.muted = video.muted;
      const rate = video.playbackRate * k;
      if (audio.playbackRate === rate) return;
      audio.playbackRate = rate;
      if (holding) startHoldTimer();
    }

    // ---------------------------------------------------------------- phát, dừng, chờ

    function dropVoice() {
      if (!current) return;
      const { audio, sid } = current;
      current = null;
      lastSid = sid;
      if (!audio.paused) audio.pause();
    }

    /** Câu đang đọc đã xong hoặc bị bỏ: xét từ câu kế tiếp. */
    function finishVoice() {
      index = current.index + 1;
      dropVoice();
      endHold(true);
    }

    function playVideo() {
      const p = video.play();
      if (p && typeof p.catch === "function") p.catch(() => {});
    }

    /** Bỏ cờ chờ trước khi phát, để sự kiện `play` của mình không bị coi là của người dùng (D158). */
    function endHold(resume) {
      if (!holding) return;
      holding = false;
      cancelTimer();
      if (resume && video.paused && !video.ended) playVideo(); // đã hết mà gọi `play()` thì video chạy lại từ đầu
    }

    function startHoldTimer() {
      const { audio } = current;
      const left = Math.max(0, audio.duration - audio.currentTime) / audio.playbackRate;
      startTimer(() => {
        if (holding) finishVoice();
        tick();
      }, (left + HOLD_GRACE) * 1000);
    }

    function hold() {
      holding = true;
      video.pause();
      startHoldTimer();
    }

    /** Đường thoát duy nhất (D159): dừng giọng, trả âm lượng, bỏ chờ. */
    function release(resume = true) {
      dropVoice();
      setDuck(false);
      endHold(resume);
      cancelTimer();
    }

    function playVoice(t) {
      const c = current;
      const { audio } = c;
      const asked = {};
      c.asked = asked;
      c.askedAt = t;
      c.playing = false;
      const mine = () => current === c && c.asked === asked;
      Promise.resolve(audio.play()).then(() => {
        if (!mine()) return;
        c.playing = true;
        tick();
      }, (err) => {
        const name = err && err.name;
        if (!mine() || name === "AbortError") return;
        if (name === "NotAllowedError") turnOff(PLAY_BLOCKED);
        else failVoice(c.sid, TRANSIENT.decode);
      });
    }

    function pauseVoice() {
      current.playing = false;
      current.asked = null;
      if (!current.audio.paused) current.audio.pause();
    }

    function startVoice(i, t) {
      const { sid } = sentences[i];
      const { audio } = voices.get(sid);
      const k = catchUpRate(audio.duration, t, nextStart(sentences, i, stateOf));
      current = { index: i, sid, audio, k, playing: false, asked: null, askedAt: t, noHold: false };
      if (audio.currentTime !== 0) audio.currentTime = 0;
      syncVoice();
      playVoice(t);
    }

    function continueVoice(t) {
      syncVoice();
      const { audio } = current;
      // video đã hết thì `paused` cũng là true, nhưng giọng vẫn đọc nốt
      if (video.paused && !holding && !video.ended) return pauseVoice();
      if (audio.paused) return playVoice(t);
      if (video.paused || video.ended) return undefined; // vừa hết thì `ended` đã đổi còn `paused` thì chưa
      if (!current.playing) {
        if (t - current.askedAt > MAX_LATE) finishVoice(); // giọng không chạy: không để nó chặn các câu sau
        return undefined;
      }
      if (!current.noHold && t >= currentDeadline()) hold();
      return undefined;
    }

    const currentDeadline = () => holdDeadline(nextStart(sentences, current.index, stateOf));

    // ---------------------------------------------------------------- tải giọng (D154)

    function discard(sid) {
      const entry = voices.get(sid);
      voices.delete(sid);
      if (!entry || !entry.audio) return;
      const { audio } = entry;
      entry.unlisten();
      if (!audio.paused) audio.pause();
      audio.removeAttribute("src"); // trả bộ giải mã cho trình duyệt
      audio.load();
      revokeUrl(entry.url);
    }

    /** Thu hồi giọng ở xa vị trí phát; giữ câu vừa đọc để nhấn S là có ngay. */
    function evict(t) {
      for (const s of sentences) {
        const near = s.end >= t - KEEP_BEHIND && s.start <= t + 2 * LOAD_AHEAD;
        const entry = near ? null : voices.get(s.sid);
        if (entry && entry.audio && s.sid !== lastSid && !(current && current.sid === s.sid)) discard(s.sid);
      }
    }

    function load(t) {
      evict(t);
      const sids = loadWindow(sentences, t);
      for (const sid of sids) {
        if (requests >= MAX_REQUESTS) break;
        if (!voices.has(sid)) request(sid);
      }
      if (mode === "preparing" && sids.every((sid) => stateOf(sid) === "failed")) setMode("on");
    }

    async function request(sid) {
      const mine = session;
      const forVideo = videoId;
      voices.set(sid, { state: "loading" });
      requests += 1;
      let res;
      try {
        res = await deps.send({ type: "getVoice", videoId: forVideo, sid });
      } catch (_) {
        res = await null; // `send` ném ngay thì phần xử lý lỗi vẫn chạy sau `tick()` đang dở
      }
      requests -= 1;
      const result = (res && res.ok && res.result) || null;
      if (result && forVideo === videoId) updateUsage(result.usage);
      if (mine !== session) tick(); // vừa có chỗ trống cho phiên hiện tại
      else if (!res) voiceError(sid, { kind: "extension" });
      else if (!result) voiceError(sid, res.error);
      else if (result.audio === null) voiceUsable(sid, { state: "silent" });
      else decode(sid, result);
    }

    /** Phản hồi có thể về không theo thứ tự: tổng số ký tự của một video không bao giờ giảm. */
    function updateUsage(next) {
      if (!next || !Number.isFinite(next.chars) || (usage && next.chars <= usage.chars)) return;
      usage = { chars: next.chars, cost_usd: next.cost_usd };
      deps.onChange();
    }

    function decode(sid, result) {
      let url;
      try {
        url = makeUrl(result.audio, result.mime);
      } catch (_) {
        failVoice(sid, TRANSIENT.decode);
        return;
      }
      const audio = createAudio();
      const entry = { state: "loading", audio, url };
      const listeners = {
        // cần thời lượng để tính tốc độ bắt kịp, nên có `loadedmetadata` mới là có giọng
        loadedmetadata: () => {
          if (Number.isFinite(audio.duration)) voiceUsable(sid, Object.assign(entry, { state: "ready" }));
          else failVoice(sid, TRANSIENT.decode);
        },
        error: () => failVoice(sid, TRANSIENT.decode),
        ended: () => tick(),
      };
      for (const [type, fn] of Object.entries(listeners)) audio.addEventListener(type, fn);
      entry.unlisten = () => {
        for (const [type, fn] of Object.entries(listeners)) audio.removeEventListener(type, fn);
      };
      voices.set(sid, entry);
      audio.preload = "auto";
      audio.preservesPitch = true;
      audio.src = url;
      tick(); // chỗ tải vừa trống
    }

    function voiceUsable(sid, entry) {
      voices.set(sid, entry);
      failedRun.clear();
      setMode("on");
      tick();
    }

    function voiceError(sid, error) {
      const { fatal, text } = describeError(error, deps.serverHint);
      if (fatal) turnOff(text);
      else failVoice(sid, text);
    }

    /** Lỗi tạm thời: bỏ câu này, ba câu liên tiếp thì tắt (D161). */
    function failVoice(sid, text) {
      if (current && current.sid === sid) finishVoice();
      discard(sid);
      voices.set(sid, { state: "failed" });
      failedRun.add(sid);
      if (failedRun.size >= MAX_FAILURES) turnOff(`Ba câu liên tiếp không tạo được giọng. ${text}`);
      else tick();
    }

    // ---------------------------------------------------------------- vòng xét

    function onVideoEvent(event) {
      if (JUMP_EVENTS.has(event.type)) jump();
      tick();
    }

    /** Vị trí phát nhảy, hoặc đang quảng cáo: dừng hết, chọn lại câu khi video sẵn sàng. */
    function jump() {
      release();
      jumped = true;
      for (const [sid, entry] of voices) if (entry.state === "failed") voices.delete(sid); // tua lại thì được thử lại
    }

    function detach() {
      if (!video) return;
      for (const type of VIDEO_EVENTS) video.removeEventListener(type, onVideoEvent);
      video = null;
    }

    /** YouTube có thể thay phần tử video: gắn lại vào phần tử hiện tại. */
    function attach() {
      const next = deps.getVideo() || null;
      if (next === video) return;
      if (video) {
        resumeNew = resumeNew || holding;
        release(false);
        detach();
      }
      jumped = true;
      video = next;
      if (!video) return;
      for (const type of VIDEO_EVENTS) video.addEventListener(type, onVideoEvent);
      if (resumeNew && video.paused) playVideo();
      resumeNew = false;
    }

    function tick() {
      if (mode === "off") return;
      attach();
      if (!video) return;
      // lúc quảng cáo `currentTime` là của quảng cáo
      if (deps.isAd() || video.seeking || video.readyState === 0) {
        jump();
        return;
      }
      const t = video.currentTime;
      if (jumped) {
        jumped = false;
        index = seekIndex(sentences, t, stateOf);
      }
      if (current && current.audio.ended) finishVoice();
      if (holding && !video.paused) { // người dùng bấm phát lúc đang chờ
        endHold(false);
        current.noHold = true;
      }
      load(t);
      if (current) continueVoice(t);
      let step = null;
      if (!current) {
        step = nextStep(sentences, index, t, stateOf);
        index = step.index;
        if (step.action === "play" && !video.paused && !video.ended) startVoice(index, t);
        else setDuck(ducked !== null && keepDuck(step, t));
      }
      schedule(step, t);
    }

    /** Giữa hai câu: giữ mức giảm khi câu kế tiếp đã có giọng và sắp tới. */
    function keepDuck(step, t) {
      if (video.ended || (step.action !== "wait" && step.action !== "play")) return false;
      const next = sentences[step.index];
      return stateOf(next.sid) === "ready" && next.start - t <= DUCK_GAP;
    }

    /** Một timer duy nhất, tới mốc kế tiếp; lúc đang chờ thì đó là hạn chờ. */
    function schedule(step, t) {
      if (holding) return;
      cancelTimer();
      if (video.paused || video.ended) return;
      let at;
      if (!current) at = step.at;
      else if (!current.playing) at = current.askedAt + MAX_LATE;
      else at = current.noHold ? Infinity : currentDeadline();
      if (at !== null && Number.isFinite(at)) startTimer(tick, ((at - t) / video.playbackRate) * 1000);
    }

    // ---------------------------------------------------------------- bật, tắt

    function resetVoices() {
      session += 1;
      release();
      for (const sid of [...voices.keys()]) discard(sid);
      failedRun.clear();
      lastSid = null;
      jumped = true;
    }

    function turnOn() {
      if (!videoId) return;
      const list = sentenceList(cues);
      if (!list.length) {
        deps.notify(NEED_REFRESH);
        return;
      }
      resetVoices();
      sentences = list;
      used = true;
      setMode("preparing");
      tick();
    }

    function turnOff(reason) {
      if (mode === "off") return;
      resetVoices();
      detach();
      resumeNew = false;
      sentences = [];
      setMode("off");
      if (reason) deps.notify(`Voice sub đã tắt. ${reason}`);
    }

    function forget() {
      turnOff();
      videoId = null;
      cues = null;
      const changed = used || usage;
      used = false;
      usage = null;
      if (changed) deps.onChange();
    }

    return {
      setVideo(id, nextCues) {
        if (id !== videoId) forget();
        const same = nextCues === cues;
        videoId = id;
        cues = nextCues;
        if (mode === "off" || same) return;
        const list = sentenceList(cues);
        if (!list.length) {
          turnOff(NEED_REFRESH);
          return;
        }
        resetVoices();
        sentences = list;
        tick();
      },
      clearVideo: forget,
      toggle() {
        if (mode === "off") turnOn();
        else turnOff();
      },
      tick,
      settingsChanged: tick,
      isHolding: () => holding,
      /** Đầu câu giọng đang đọc (có thể trễ hơn câu video đang ở), hoặc `null`: phím S nghe lại đúng câu này. */
      speakingStart: () => (current ? sentences[current.index].start : null),
      pauseForLookup() {
        if (!current) return;
        if (holding) {
          endHold(false);
          current.noHold = true;
        }
        pauseVoice();
      },
      snapshot: () => ({ state: mode, used, usage: usage && { ...usage } }),
    };
  }

  const api = {
    createController,
    describeError, // popup dùng chung câu lỗi khi tạo file giọng (add-voice-audio-file D194)
    MAX_CATCH_UP, HOLD_AFTER, SEEK_RESTART, MAX_LATE, LOAD_AHEAD,
    sentenceList, seekIndex, nextStart, catchUpRate, holdDeadline, nextStep, loadWindow,
  };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubVoiceSub = api;
})(typeof self !== "undefined" ? self : globalThis);
