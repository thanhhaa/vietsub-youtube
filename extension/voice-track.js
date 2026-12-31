/*
 * Voice sub phát từ file giọng nạp tay (add-voice-audio-file D198, D199).
 *
 * - `createTrackController`: một phần tử `Audio` chạy theo video. Cùng giao diện với `createController` của voice-sub.js,
 *   nhưng không gửi request nào tới server và không bao giờ dừng hay phát video.
 * - `createVoiceSwitch`: chọn một trong hai bộ điều khiển cho video đang mở; content.js chỉ gọi qua đây.
 *
 * Mốc trong file trùng trục thời gian của video, nên vị trí cần phát luôn là `video.currentTime`. Video, `Audio`, timer và
 * message nhận qua tham số để test bằng Node.
 */
(function (root) {
  "use strict";

  const inNode = typeof require === "function";
  const C = root.VietsubCues || (inNode ? require("./cues.js") : null);
  const F = root.VietsubVoiceFile || (inNode ? require("./voice-file.js") : null);
  const S = root.VietsubVoiceSub || (inNode ? require("./voice-sub.js") : null);
  const { DUCK_GAP, createDucker } = root.VietsubVoiceDuck || (inNode ? require("./voice-duck.js") : {});

  /** Đang phát mà giọng lệch video quá chừng này giây thì đặt lại vị trí. */
  const MAX_DRIFT = 0.25;
  /** Giọng đang dừng thì chỉnh lại từ mức lệch này, vì lúc đó tua không nghe thấy. */
  const START_DRIFT = 0.05;
  /** Vừa đặt lại vị trí thì chờ video chạy thêm chừng này giây mới xét lệch tiếp, để không tua liên tục. */
  const SETTLE = 1;
  /** Phần tua trước tối đa để bù thời gian trình duyệt cần cho một lần tua. */
  const MAX_LEAD = 1;
  /** Trình duyệt có thể tua tới hơi sớm hơn đầu câu (như `SEEK_TOLERANCE` ở cues.js). */
  const SEEK_TOLERANCE = 0.05;
  /** Timer ngắn nhất (ms), để không quay vòng khi video đứng lại ngay trước một mốc. */
  const MIN_TIMER_MS = 20;
  /** `readyState` từ mức này là có dữ liệu để phát tiếp; thấp hơn là đang đệm dù `paused` vẫn là false. */
  const HAVE_FUTURE_DATA = 3;

  const VIDEO_EVENTS = ["timeupdate", "play", "playing", "pause", "waiting", "stalled", "seeking", "seeked", "ratechange",
    "volumechange", "ended", "emptied", "loadedmetadata"];
  /** Sự kiện báo vị trí phát đã nhảy. `emptied`, `loadedmetadata`: YouTube đổi nguồn trong cùng phần tử video. */
  const JUMP_EVENTS = new Set(["seeking", "emptied", "loadedmetadata"]);

  const UNREADABLE = "Không đọc được file giọng: mở popup và nạp lại file.";
  const UNPLAYABLE = "Trình duyệt không phát được file giọng: mở popup và nạp lại file.";

  /**
   * Mọi việc nằm trong `tick()`, gọi lại được bất cứ lúc nào: chỉ xét trạng thái thật của video và giọng, không suy từ
   * tên sự kiện (như voice-sub.js).
   *
   * @param {{send: (msg: object) => Promise<object>, getVideo: () => HTMLVideoElement|null, isAd: () => boolean,
   *          getDuck: () => number, notify: (text: string) => void, onChange: () => void, receive?: Function,
   *          createAudio?: () => HTMLAudioElement, makeUrl?: (blob: Blob) => string, revokeUrl?: (url: string) => void,
   *          setTimer?: Function, clearTimer?: Function}} deps
   */
  function createTrackController(deps) {
    const receive = deps.receive || F.receiveVoiceFile;
    const createAudio = deps.createAudio || (() => new root.Audio());
    const makeUrl = deps.makeUrl || ((blob) => root.URL.createObjectURL(blob));
    const revokeUrl = deps.revokeUrl || ((url) => root.URL.revokeObjectURL(url));
    const setTimer = deps.setTimer || ((fn, ms) => root.setTimeout(fn, ms));
    const clearTimer = deps.clearTimer || ((id) => root.clearTimeout(id));
    const duck = createDucker(deps.getDuck);

    let videoId = null;
    let version = null; // `savedAt` của file: đổi là file khác
    let used = false;

    let mode = "off";
    let abort = null; // huỷ việc lấy file của lần bật này
    let track = null; // {audio, url, unlisten, segments: {start, end}[], duration}

    let video = null; // phần tử đang gắn listener
    let starting = null; // lần gọi `play()` chưa xong
    let resyncedAt = null; // vị trí video lúc vừa đặt lại giọng, null khi đã ổn định
    let lead = 0; // tua trước chừng này giây để bù độ trễ của mỗi lần tua
    let timer = null;

    function setMode(next) {
      if (mode === next) return;
      mode = next;
      deps.onChange();
    }

    // ---------------------------------------------------------------- câu trong file

    /** Đoạn có giọng gần nhất đã bắt đầu ở `t`; `speaking`: `t` nằm trong đoạn đó. */
    function segmentAt(t) {
      const index = C.lastStartedIndex(track.segments, t + SEEK_TOLERANCE);
      const segment = index >= 0 ? track.segments[index] : null;
      return { segment, next: track.segments[index + 1] || null, speaking: !!segment && t < segment.end };
    }

    /** Tiếng gốc cần giảm: trong một đoạn có giọng, hoặc ở khoảng lặng ngắn giữa hai đoạn. */
    const wantsDuck = ({ segment, next, speaking }) =>
      speaking || (!!segment && !!next && next.start - segment.end <= DUCK_GAP);

    // ---------------------------------------------------------------- phát, dừng, khớp vị trí

    function cancelTimer() {
      if (timer !== null) clearTimer(timer);
      timer = null;
    }

    /** `timeupdate` chỉ có khoảng 4 lần mỗi giây, nên hẹn giờ tới đúng mốc đầu hoặc cuối đoạn kế tiếp. */
    function schedule({ segment, next, speaking }, t) {
      const at = speaking ? segment.end : next && next.start;
      if (at === null) return;
      timer = setTimer(() => {
        timer = null;
        tick();
      }, Math.max(MIN_TIMER_MS, Math.ceil(((at - t) / video.playbackRate) * 1000)));
    }

    function pauseAudio() {
      starting = null;
      if (!track.audio.paused) track.audio.pause();
    }

    /** Dừng giọng và trả âm lượng: tua, quảng cáo, đổi phần tử video, tắt. */
    function release() {
      pauseAudio();
      duck.set(video, false);
      cancelTimer();
      resyncedAt = null;
    }

    function moveTo(t) {
      track.audio.currentTime = Math.min(track.duration, t + lead);
      resyncedAt = t;
    }

    function startAudio(t) {
      const { audio } = track;
      if (Math.abs(audio.currentTime - t - lead) > START_DRIFT) moveTo(t);
      if (audio.ended) return; // đang tua lùi từ cuối file: gọi `play()` lúc này thì file chạy lại từ đầu, chờ `seeked`
      const asked = (starting = {});
      Promise.resolve(audio.play()).then(() => {
        if (starting !== asked) return;
        starting = null;
        tick();
      }, (err) => {
        if (starting !== asked) return;
        starting = null;
        const name = err && err.name;
        if (name === "AbortError") return; // bị dừng từ bên ngoài: `tick()` sau sẽ phát lại
        turnOff(name === "NotAllowedError" ? S.PLAY_BLOCKED : UNPLAYABLE);
      });
    }

    /** Giọng đang phát: lệch quá mức thì đặt lại. Đang tua hoặc đang đệm thì vị trí chưa nói lên điều gì. */
    function correct(t) {
      const { audio } = track;
      if (starting || audio.seeking || audio.readyState < HAVE_FUTURE_DATA) return;
      if (resyncedAt !== null && t >= resyncedAt && t - resyncedAt < SETTLE) return;
      const drift = audio.currentTime - t;
      if (Math.abs(drift) <= MAX_DRIFT) {
        resyncedAt = null;
        return;
      }
      // vừa đặt lại mà vẫn lệch là do bản thân việc tua mất thời gian: bù phần đó, không thì cứ mỗi giây lại tua một lần
      if (resyncedAt !== null) lead = Math.min(MAX_LEAD, Math.max(0, lead - drift));
      moveTo(t);
    }

    /** Giọng có được phát ở `t` không. File thường hết trước video. */
    function canPlay(t) {
      const { audio, duration } = track;
      if (video.paused || video.readyState < HAVE_FUTURE_DATA) return false;
      if (audio.ended) return t < duration - MAX_DRIFT; // giọng hết sớm hơn video một chút: không phát lại
      if (t < duration) return true;
      return !audio.paused && t - audio.currentTime <= MAX_DRIFT; // để giọng đọc nốt phần đuôi
    }

    /** Video đã hết mà câu cuối còn dở: đọc nốt câu đó như voice-sub.js, lấy giọng làm mốc thời gian. */
    function finishAfterVideo() {
      const { audio } = track;
      const t = audio.currentTime;
      const place = segmentAt(t);
      const reading = !audio.paused && !audio.ended && place.speaking;
      duck.set(video, reading);
      if (!reading) return pauseAudio();
      duck.applyTo(audio, video);
      return schedule(place, t);
    }

    function tick() {
      if (mode !== "on") return;
      attach();
      if (!video) return;
      // lúc quảng cáo `currentTime` là của quảng cáo
      if (deps.isAd() || video.seeking || video.readyState === 0) {
        release();
        return;
      }
      cancelTimer();
      if (video.ended) {
        finishAfterVideo();
        return;
      }
      const { audio } = track;
      const t = video.currentTime;
      const place = segmentAt(t);
      const playing = canPlay(t);
      // video dừng giữa câu thì giữ mức giảm; chưa đọc gì thì không giảm
      duck.set(video, wantsDuck(place) && (playing || duck.isOn()));
      duck.applyTo(audio, video);
      if (!playing) {
        pauseAudio();
        return;
      }
      if (audio.playbackRate !== video.playbackRate) audio.playbackRate = video.playbackRate;
      if (audio.paused) startAudio(t);
      else correct(t);
      schedule(place, t);
    }

    function onVideoEvent(event) {
      if (JUMP_EVENTS.has(event.type)) release();
      tick();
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
      release();
      detach();
      video = next;
      if (video) for (const type of VIDEO_EVENTS) video.addEventListener(type, onVideoEvent);
    }

    // ---------------------------------------------------------------- bật, tắt

    function open({ blob, segments, duration }) {
      const url = makeUrl(blob);
      const audio = createAudio();
      const listeners = {
        loadedmetadata: () => {
          setMode("on");
          tick();
        },
        seeked: () => tick(),
        ended: () => tick(),
        error: () => turnOff(UNPLAYABLE),
      };
      for (const [type, fn] of Object.entries(listeners)) audio.addEventListener(type, fn);
      track = {
        audio,
        url,
        duration,
        segments: segments.map(([, start, end]) => ({ start, end })),
        unlisten: () => {
          for (const [type, fn] of Object.entries(listeners)) audio.removeEventListener(type, fn);
        },
      };
      audio.preload = "auto";
      audio.preservesPitch = true;
      audio.src = url;
    }

    async function load(signal) {
      try {
        const file = await receive({ send: deps.send, videoId, signal });
        if (!signal.aborted) open(file);
      } catch (err) {
        // lỗi có mã là của voice-file.js, câu lỗi viết sẵn cho người dùng
        if (!signal.aborted) turnOff(err && err.code ? err.message : UNREADABLE);
      }
    }

    function turnOn() {
      if (!videoId) return;
      used = true;
      abort = new root.AbortController();
      setMode("preparing");
      load(abort.signal);
    }

    function turnOff(reason) {
      if (mode === "off") return;
      abort.abort();
      abort = null;
      if (track) {
        const { audio, url, unlisten } = track;
        release();
        unlisten();
        track = null;
        audio.removeAttribute("src"); // trả bộ giải mã cho trình duyệt
        audio.load();
        revokeUrl(url);
      }
      detach();
      lead = 0;
      setMode("off");
      if (reason) deps.notify(`Voice sub đã tắt. ${reason}`);
    }

    function forget() {
      turnOff();
      videoId = null;
      version = null;
      if (!used) return;
      used = false;
      deps.onChange();
    }

    return {
      /** `savedAt` của file đang dùng; khác lần trước thì tắt, người dùng tự bật lại với file mới. */
      setVideo(id, savedAt) {
        if (id === videoId && savedAt === version) return;
        forget();
        videoId = id;
        version = savedAt;
      },
      clearVideo: forget,
      toggle() {
        if (mode === "off") turnOn();
        else turnOff();
      },
      tick,
      settingsChanged: tick,
      isHolding: () => false,
      /** Đầu đoạn đang đọc trong file (câu có thể trễ hơn phụ đề), hoặc `null`: phím S nghe lại đúng câu này. */
      speakingStart() {
        if (mode !== "on" || !video || deps.isAd()) return null;
        const { segment, speaking } = segmentAt(video.currentTime);
        return speaking ? segment.start : null;
      },
      /** Hộp tra từ dừng video ngay sau lời gọi này; đóng hộp thì video phát và giọng đọc tiếp. */
      pauseForLookup() {
        if (track) pauseAudio();
      },
      snapshot: () => ({ state: mode, used, usage: null }), // phát từ file không tốn phí
    };
  }

  /**
   * Chọn bộ điều khiển cho video đang mở (D199): có file giọng đã áp dụng thì luôn phát từ file, không thì đọc từ server
   * khi phụ đề đến từ server local. Đổi bộ thì bộ đang chạy tắt; bộ mới chỉ bật khi người dùng bấm nút.
   *
   * @param {{server: object, file: object, readFile: (videoId: string) => Promise<{savedAt: number}|null|undefined>,
   *          onChange: () => void}} deps `readFile` đọc `chrome.storage.local["voice:<id>"]`
   */
  function createVoiceSwitch({ server, file, readFile, onChange }) {
    let videoId = null;
    let cues = null; // phụ đề từ server local, null khi không có
    let meta = null; // `voice:<id>`
    let reads = 0; // lần đọc storage gần nhất; đổi video hoặc file vừa đổi thì kết quả cũ bị bỏ
    let current = server;

    function select() {
      current = meta ? file : server;
      if (meta) {
        server.clearVideo();
        file.setVideo(videoId, meta.savedAt);
      } else {
        file.clearVideo();
        if (cues) server.setVideo(videoId, cues);
        else server.clearVideo();
      }
      onChange();
    }

    function reset(id) {
      reads += 1;
      videoId = id;
      cues = null;
      meta = null;
      select();
    }

    function setFile(next) {
      reads += 1;
      meta = next || null;
      select();
    }

    return {
      async openVideo(id) {
        reset(id);
        const mine = reads;
        let got = null;
        try {
          got = await readFile(id);
        } catch (_) {
          // extension vừa được tải lại: coi như không có file
        }
        if (mine === reads && got) setFile(got);
      },
      closeVideo: () => reset(null),
      /** Gọi mỗi khi phụ đề được thay; `null` khi phụ đề không đến từ server local. */
      setSubs(next) {
        cues = next;
        select();
      },
      /** `voice:<id>` của video đang mở vừa đổi: áp dụng, thay hoặc gỡ (`undefined`). */
      fileChanged: setFile,
      hasFile: () => !!meta,

      toggle: () => current.toggle(),
      tick: () => current.tick(),
      settingsChanged: () => current.settingsChanged(),
      isHolding: () => current.isHolding(),
      speakingStart: () => current.speakingStart(),
      pauseForLookup: () => current.pauseForLookup(),
      snapshot: () => ({ fromFile: !!meta, ...current.snapshot() }),
    };
  }

  const api = { createTrackController, createVoiceSwitch };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubVoiceTrack = api;
})(typeof self !== "undefined" ? self : globalThis);
