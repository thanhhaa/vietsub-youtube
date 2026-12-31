// Chạy: cd extension && node --test
// add-voice-audio-file 4.1, 4.2 (D198, D199): phát giọng từ file theo video, và chọn bộ phát cho video đang mở.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { memoryStorage, fakeIndexedDB } = require("./fake-dom.js");
const F = require("../voice-file.js");
const V = require("../voice-sub.js");
const { createTrackController, createVoiceSwitch } = require("../voice-track.js");

const VIDEO = "abcdefghijk";
const OTHER = "ABCDEFGHIJK";
const STEP_MS = 10;
/** Cách nhau 1 giây (vẫn giảm tiếng gốc), rồi 10 giây (trả lại); file hết ở giây 33, video dài 60 giây. */
const SEGMENTS = [[1, 10, 14], [2, 15, 18], [4, 28, 33]];
const FILE = { blob: { name: "file 1" }, segments: SEGMENTS, duration: 33, savedAt: 1 };
const flush = async () => { for (let i = 0; i < 12; i += 1) await null; };
const fail = (name) => Object.assign(new Error(name), { name });
const close = (got, want, eps) => assert.ok(Math.abs(got - want) <= eps, `${got} ≠ ${want} (±${eps})`);

/** Phần tử media giả: thuộc tính đổi ngay, sự kiện tới sau `world.eventDelay`; tua mất `seekMs` rồi `warmUpMs` (giọng). */
class FakeMedia {
  constructor(world, seekMs) {
    Object.assign(this, { world, seekMs, paused: true, ended: false, seeking: false, duration: NaN, readyState: 4 });
    Object.assign(this, { muted: false, _t: 0, _rate: 1, _volume: 1, plays: 0, pauses: 0, seeks: [], listeners: new Map() });
  }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    this.listeners.get(type).add(fn);
  }
  removeEventListener(type, fn) { this.listeners.get(type)?.delete(fn); }
  listenerCount() { return [...this.listeners.values()].reduce((n, set) => n + set.size, 0); }
  emit(type, delay = this.world.eventDelay) {
    this.world.at(delay, () => { for (const fn of [...(this.listeners.get(type) || [])]) fn({ type }); });
  }
  get currentTime() { return this._t; }
  set currentTime(t) {
    this.seeks.push(t);
    this._t = t;
    if (t >= this.duration) this.ended = true;
    this.seeking = true;
    this.emit("seeking");
    const seek = (this.seek = {});
    this.world.at(this.seekMs, () => {
      if (this.seek !== seek) return;
      this.seeking = false;
      this.ended = this._t >= this.duration; // tua lùi từ cuối: `ended` chỉ hết khi tua xong
      this.warmUp = this.world.warmUpMs;
      this.emit("seeked", 0);
    });
  }
  get playbackRate() { return this._rate; }
  set playbackRate(v) { if (v !== this._rate) { this._rate = v; this.emit("ratechange"); } }
  get volume() { return this._volume; }
  set volume(v) { if (v !== this._volume) { this._volume = v; this.emit("volumechange"); } }
  play() {
    this.plays += 1;
    if (this.ended) { this.ended = false; this._t = 0; } // như trình duyệt: đã hết thì chạy lại từ đầu
    if (this.paused) { this.paused = false; this.emit("play"); }
    return new Promise((resolve, reject) => { this.pending = reject; this.world.at(10, resolve); });
  }
  pause() {
    this.pauses += 1;
    if (this.pending) this.pending(fail("AbortError"));
    if (!this.paused) { this.paused = true; this.emit("pause"); }
  }
  advance(ms) {
    if (this.paused || this.ended || this.seeking || this.readyState < 3) return;
    if (this.warmUp > 0) { this.warmUp -= ms; return; } // tua xong nhưng loa chưa ra tiếng
    this._t += (ms / 1000) * this._rate * (this.speed || 1);
    if (!(this._t >= this.duration)) return;
    this._t = this.duration;
    this.ended = true;
    this.world.at(this.world.eventDelay, () => { // `paused` đổi muộn hơn `ended`
      if (!this.ended) return;
      this.paused = true;
      this.emit("ended", 0);
    });
  }
}

class FakeVideo extends FakeMedia {
  constructor(world, t) {
    super(world, 50);
    Object.assign(this, { duration: 60, _t: t, _volume: 0.8, paused: false });
  }
  get currentTime() { return this.world.ad ? 3 : this._t; }
  set currentTime(t) { super.currentTime = t; }
  advance(ms) {
    if (!this.world.ad) super.advance(ms);
    this.since = (this.since || 0) + ms;
    if (this.since >= 250 && !this.paused) { this.since = 0; this.emit("timeupdate", 0); }
  }
}

class FakeAudio extends FakeMedia {
  set src(url) {
    this.url = url;
    this._rate = 1; // gán `src` đưa tốc độ về mặc định
    const { world } = this;
    world.at(20, () => {
      if (!this.url) return;
      if (!world.broken) this.duration = world.file.duration;
      this.emit(world.broken ? "error" : "loadedmetadata", 0);
    });
  }
  removeAttribute(name) { if (name === "src") this.url = null; }
  load() { this.emit("emptied"); }
  play() {
    if (this.world.playError) return Promise.reject(fail(this.world.playError));
    assert.ok(this.url && !this.world.revoked.includes(this.url), "phát file đã thu hồi");
    return super.play();
  }
}

/**
 * Trang giả: đồng hồ 10 ms, video, `receiveVoiceFile` và bộ phát. Mỗi bước đều kiểm: bộ phát không gọi play/pause của
 * video, tối đa một timer, không có hai giọng, và khi đã tắt thì không còn gì sót lại.
 */
function createWorld({ t = 8, seekMs = 20, eventDelay = 30, file = FILE, deps = {} } = {}) {
  const w = { now: 0, tasks: [], eventDelay, file, ad: false, duck: 20, notices: [], states: [], audios: [], made: [], revoked: [],
    timers: 0, received: [], receiveMs: 100, history: [], userPlays: 0, userPauses: 0 };
  w.at = (ms, fn) => {
    const task = { due: w.now + ms, fn };
    w.tasks.push(task);
    return task;
  };
  w.video = new FakeVideo(w, t);
  w.deps = {
    send: () => assert.fail("bộ phát file không được tự gửi message"),
    receive: (args) => {
      w.received.push(args);
      return new Promise((resolve, reject) => w.at(w.receiveMs, () => (w.receiveError ? reject(w.receiveError) : resolve(w.file))));
    },
    getVideo: () => w.video,
    isAd: () => w.ad,
    getDuck: () => w.duck,
    notify: (text) => w.notices.push(text),
    onChange: () => {
      const { state } = w.ctl.snapshot();
      if (w.states.at(-1) !== state) w.states.push(state);
    },
    createAudio: () => {
      const audio = new FakeAudio(w, seekMs);
      w.audios.push(audio);
      return audio;
    },
    makeUrl: (blob) => {
      assert.equal(blob, w.file.blob);
      w.made.push(`blob:${w.made.length}`);
      return w.made.at(-1);
    },
    revokeUrl: (url) => w.revoked.push(url),
    setTimer: (fn, ms) => {
      w.timers += 1;
      return w.at(ms, () => { w.timers -= 1; fn(); });
    },
    clearTimer: (task) => {
      const i = w.tasks.indexOf(task);
      assert.ok(i >= 0, "huỷ timer đã chạy");
      w.tasks.splice(i, 1);
      w.timers -= 1;
    },
    ...deps,
  };
  w.ctl = createTrackController(w.deps);
  w.check = () => {
    assert.ok(w.timers <= 1, `${w.timers} timer`);
    assert.ok(w.audios.filter((a) => !a.paused).length <= 1, "hai giọng cùng phát");
    assert.deepEqual([w.video.plays, w.video.pauses], [w.userPlays, w.userPauses], "bộ phát đã dừng hoặc phát video");
    assert.equal(w.ctl.isHolding(), false);
    if (w.ctl.snapshot().state !== "off") return;
    assert.equal(w.timers, 0, "còn timer sau khi tắt");
    assert.equal(w.video.listenerCount(), 0, "còn listener sau khi tắt");
    assert.equal(w.audios.reduce((n, a) => n + a.listenerCount(), 0), 0, "còn listener của giọng sau khi tắt");
    assert.ok(w.audios.every((a) => a.paused && !a.url), "còn giọng sau khi tắt");
    assert.deepEqual(w.revoked, w.made, "còn blob URL sau khi tắt");
  };
  w.run = async (seconds) => {
    for (let ms = 0; ms < Math.round(seconds * 1000); ms += STEP_MS) {
      w.now += STEP_MS;
      w.video.advance(STEP_MS);
      for (const a of w.audios) a.advance(STEP_MS);
      for (;;) {
        const task = w.tasks.filter((x) => x.due <= w.now).sort((a, b) => a.due - b.due)[0];
        if (!task) break;
        w.tasks.splice(w.tasks.indexOf(task), 1);
        task.fn();
        await flush();
        w.check();
      }
      w.check();
      w.history.push({ t: w.video._t, volume: w.video.volume, voice: w.playing() ? w.audio()._t : null });
    }
  };
  w.audio = () => w.audios.at(-1);
  w.playing = () => !!w.audio() && !w.audio().paused && !w.audio().ended;
  w.state = () => w.ctl.snapshot().state;
  w.drift = () => w.audio()._t - w.video._t;
  w.userPause = () => { w.userPauses += 1; w.video.pause(); };
  w.userPlay = () => { w.userPlays += 1; w.video.play().catch(() => {}); };
  w.runTo = async (to) => { while (w.video._t < to) await w.run(STEP_MS / 1000); };
  w.volumeAt = (from, to) => [...new Set(w.history.filter((h) => h.t > from && h.t < to).map((h) => +h.volume.toFixed(2)))];
  w.ctl.setVideo(VIDEO, w.file.savedAt);
  return w;
}

/** Bật từ giây 8 và chạy tới giây `to` của video. */
async function playingWorld(to = 11, options) {
  const w = createWorld(options);
  w.ctl.toggle();
  await w.runTo(to);
  assert.equal(w.state(), "on");
  return w;
}

// ------------------------------------------------------------------ bật, tắt, chuẩn bị

test("bật: đang chuẩn bị → đang bật, giọng khớp vị trí video, giữ cao độ; chỉ xin file, không có chi phí", async () => {
  const w = createWorld({ t: 11 });
  w.ctl.toggle();
  assert.equal(w.received.length, 1, "xin file ngay trong click");
  assert.equal(w.received[0].videoId, VIDEO);
  assert.equal(w.received[0].send, w.deps.send);
  await w.run(1);
  assert.deepEqual(w.states, ["preparing", "on"]);
  assert.ok(w.playing());
  assert.equal(w.audio().preservesPitch, true);
  close(w.drift(), 0, 0.1);
  assert.deepEqual(w.ctl.snapshot(), { state: "on", used: true, usage: null });
  assert.deepEqual(w.notices, []);
});

test("phát ổn định: lệch dưới 0,3 giây suốt file và không tua lại lần nào", async () => {
  const w = await playingWorld(9);
  const seeks = w.audio().seeks.length;
  await w.runTo(32.9);
  assert.equal(w.audio().seeks.length, seeks);
  for (const h of w.history.filter((x) => x.t > 9)) close(h.voice, h.t, 0.3);
});

test("tắt giữa câu: giọng dừng ngay, âm lượng trả lại, URL được thu hồi; bật lại thì xin file lần nữa", async () => {
  const w = await playingWorld(11);
  close(w.video.volume, 0.16, 0.001);
  w.ctl.toggle();
  assert.deepEqual([w.state(), w.playing(), w.video.volume, w.revoked.length], ["off", false, 0.8, 1]);
  await w.run(1);
  w.ctl.toggle();
  await w.run(0.5);
  assert.equal(w.received.length, 2);
  assert.ok(w.playing());
});

test("huỷ lúc đang chuẩn bị: tín hiệu huỷ được gửi, file về muộn bị bỏ, không tạo URL", async () => {
  for (const stop of [(w) => w.ctl.toggle(), (w) => w.ctl.setVideo(OTHER, 1), (w) => w.ctl.clearVideo(), (w) => w.ctl.setVideo(VIDEO, 2)]) {
    const w = createWorld();
    w.ctl.toggle();
    await w.run(0.05);
    stop(w);
    assert.equal(w.received[0].signal.aborted, true);
    await w.run(0.5);
    assert.deepEqual([w.state(), w.made, w.audios, w.notices], ["off", [], [], []]);
  }
});

test("tắt rồi bật lại trước khi file về: chỉ kết quả của lần bật sau được dùng", async () => {
  const w = createWorld();
  w.ctl.toggle();
  await w.run(0.05);
  w.ctl.toggle();
  w.ctl.toggle();
  await w.run(1);
  assert.deepEqual([w.state(), w.received.length, w.made.length], ["on", 2, 1]);
});

test("đổi video hoặc thay file lúc đang đọc: tắt, trả âm lượng; cùng file thì không làm gì", async () => {
  const w = await playingWorld(11);
  w.ctl.setVideo(VIDEO, 1);
  assert.equal(w.state(), "on");
  w.ctl.setVideo(VIDEO, 2);
  assert.deepEqual([w.state(), w.playing(), w.video.volume], ["off", false, 0.8]);
  await w.run(0.2);
  const w2 = await playingWorld(11);
  w2.ctl.setVideo(OTHER, 1);
  assert.deepEqual([w2.state(), w2.video.volume, w2.ctl.snapshot().used], ["off", 0.8, false]);
  await w2.run(0.2);
});

test("không lấy được file: tắt kèm lý do; lỗi lạ có câu chung", async () => {
  for (const [error, text] of [
    [new F.VoiceFileError("voice_file_missing", "File giọng không còn trên máy này."), "File giọng không còn trên máy này."],
    [new TypeError("x is undefined"), "Không đọc được file giọng: mở popup và nạp lại file."],
  ]) {
    const w = createWorld();
    w.receiveError = error;
    w.ctl.toggle();
    await w.run(0.3);
    assert.deepEqual([w.state(), w.notices], ["off", [`Voice sub đã tắt. ${text}`]]);
  }
});

test("file không giải mã được: tắt và báo một lần", async () => {
  const w = createWorld();
  w.broken = true;
  w.ctl.toggle();
  await w.run(0.3);
  assert.equal(w.state(), "off");
  assert.deepEqual(w.notices, ["Voice sub đã tắt. Trình duyệt không phát được file giọng: mở popup và nạp lại file."]);
});

test("trình duyệt chặn phát: tắt với câu giống Voice sub từ server; bị ngắt (AbortError) thì phát lại", async () => {
  const w = createWorld({ t: 11 });
  w.playError = "NotAllowedError";
  w.ctl.toggle();
  await w.run(0.3);
  assert.deepEqual([w.state(), w.video.volume, w.notices], ["off", 0.8, [`Voice sub đã tắt. ${V.PLAY_BLOCKED}`]]);
  const w2 = createWorld({ t: 11 });
  w2.playError = "AbortError";
  w2.ctl.toggle();
  await w2.run(0.3);
  w2.playError = null;
  await w2.run(0.5);
  assert.ok(w2.playing());
  assert.deepEqual(w2.notices, []);
});

test("nút bấm khi chưa có video: không làm gì; phần tử video chưa có: chờ tick", async () => {
  const w = createWorld({ t: 11 });
  w.ctl.clearVideo();
  w.ctl.toggle();
  assert.equal(w.state(), "off");
  w.ctl.setVideo(VIDEO, 1);
  const { video } = w;
  w.deps.getVideo = () => null;
  w.ctl = createTrackController({ ...w.deps, getVideo: () => (w.hidden ? null : video) });
  w.hidden = true;
  w.ctl.setVideo(VIDEO, 1);
  w.ctl.toggle();
  await w.run(0.5);
  assert.deepEqual([w.state(), w.playing()], ["on", false]);
  w.hidden = false;
  w.ctl.tick();
  await w.run(0.2);
  assert.ok(w.playing());
});

// ------------------------------------------------------------------ theo video

test("dừng và phát lại: giọng dừng cùng video, đọc tiếp đúng chỗ; đang dừng thì giữ mức giảm", async () => {
  const w = await playingWorld(12);
  w.userPause();
  await w.run(3);
  assert.equal(w.playing(), false);
  close(w.video.volume, 0.16, 0.001);
  w.userPlay();
  await w.run(0.5);
  assert.ok(w.playing());
  close(w.drift(), 0, 0.1);
});

test("bật lúc video đang dừng giữa câu: chưa phát, chưa giảm tiếng gốc, tới khi video phát", async () => {
  const w = createWorld({ t: 11 });
  w.userPause();
  w.ctl.toggle();
  await w.run(1);
  assert.deepEqual([w.state(), w.playing(), w.video.volume], ["on", false, 0.8]);
  w.userPlay();
  await w.run(0.3);
  assert.ok(w.playing());
  close(w.video.volume, 0.16, 0.001);
});

test("tua tới giữa câu, tiến hoặc lùi: giọng đọc tiếp từ đúng vị trí đó", async () => {
  const w = await playingWorld(11);
  for (const to of [30, 16.5, 12]) {
    w.video.currentTime = to;
    await w.run(0.04);
    assert.equal(w.playing(), false, "đang tua thì giọng dừng");
    await w.run(0.5);
    assert.ok(w.playing());
    close(w.video._t, to + 0.45, 0.1);
    close(w.drift(), 0, 0.1);
  }
});

test("đổi tốc độ: giọng theo ngay, kể cả lúc bật; dừng rồi phát ở 1,5× vẫn đúng chỗ", async () => {
  const w = createWorld({ t: 10 });
  w.video.playbackRate = 1.25;
  w.ctl.toggle();
  await w.run(0.5);
  assert.equal(w.audio().playbackRate, 1.25);
  w.video.playbackRate = 1.5;
  await w.run(0.05);
  assert.equal(w.audio().playbackRate, 1.5);
  w.userPause();
  await w.run(1);
  w.userPlay();
  await w.run(1);
  assert.equal(w.audio().playbackRate, 1.5);
  close(w.drift(), 0, 0.15);
});

test("lệch quá 0,25 giây thì đặt lại một lần; lệch ít hơn thì để yên", async () => {
  for (const [shift, corrected] of [[0.2, 0], [-0.2, 0], [0.4, 1], [-0.4, 1]]) {
    const w = await playingWorld(11);
    const seeks = w.audio().seeks.length;
    w.audio()._t = w.video._t + shift;
    await w.run(2);
    assert.equal(w.audio().seeks.length - seeks, corrected, `lệch ${shift}`);
    close(w.drift(), corrected ? 0 : shift, 0.1);
  }
});

test("giọng chạy chậm hơn video: luôn được kéo về, chỉ tua khi vượt ngưỡng", async () => {
  const w = await playingWorld(9);
  w.audio().speed = 0.98;
  const seeks = w.audio().seeks.length;
  await w.runTo(32);
  const n = w.audio().seeks.length - seeks;
  assert.ok(n >= 1 && n <= 3, `${n} lần tua`);
  for (const h of w.history.filter((x) => x.t > 9)) close(h.voice, h.t, 0.3);
});

test("mỗi lần tua mất 0,4 giây: bù phần trễ rồi thôi, không tua liên tục", async () => {
  const w = await playingWorld(13, { seekMs: 400 });
  const seeks = w.audio().seeks.length;
  assert.ok(seeks <= 3, `${seeks} lần tua`);
  close(w.drift(), 0, 0.25);
  await w.runTo(25);
  assert.equal(w.audio().seeks.length, seeks);
});

test("tua xong mà giọng lên tiếng chậm 0,6 giây: chờ rồi bù một lần, không tua dồn dập", async () => {
  const w = createWorld({ t: 11 });
  w.warmUpMs = 600;
  w.ctl.toggle();
  await w.runTo(17);
  const seeks = w.audio().seeks.length;
  assert.ok(seeks <= 3, `${seeks} lần tua`);
  close(w.drift(), 0, 0.25);
});

test("giọng đang đệm: không đặt lại vị trí liên tục", async () => {
  const w = await playingWorld(11);
  const seeks = w.audio().seeks.length;
  w.audio().readyState = 2;
  await w.run(1);
  assert.equal(w.audio().seeks.length, seeks);
  w.audio().readyState = 4;
  await w.run(1);
  assert.equal(w.audio().seeks.length, seeks + 1);
  close(w.drift(), 0, 0.1);
});

test("video đệm (không `paused`): giọng dừng, có dữ liệu thì đọc tiếp đúng chỗ; `stalled` mà video vẫn chạy thì không dừng", async () => {
  const w = await playingWorld(11);
  w.video.readyState = 2;
  w.video.emit("waiting", 0);
  await w.run(1);
  assert.equal(w.playing(), false);
  w.video.readyState = 4;
  w.video.emit("playing", 0);
  await w.run(0.3);
  assert.ok(w.playing());
  close(w.drift(), 0, 0.1);
  w.video.emit("stalled", 0);
  await w.run(0.1);
  assert.ok(w.playing());
});

test("quảng cáo: giọng dừng, tiếng gốc bình thường; hết quảng cáo đọc tiếp đúng vị trí", async () => {
  const w = await playingWorld(12);
  w.ad = true;
  w.ctl.tick();
  assert.deepEqual([w.playing(), w.video.volume, w.ctl.speakingStart()], [false, 0.8, null]);
  await w.run(5);
  assert.deepEqual([w.playing(), w.video.volume], [false, 0.8]);
  w.ad = false;
  w.ctl.tick();
  await w.run(0.3);
  assert.ok(w.playing());
  close(w.video._t, 12.3, 0.1);
  close(w.drift(), 0, 0.1);
  close(w.video.volume, 0.16, 0.001);
});

test("YouTube thay phần tử video: gỡ khỏi phần tử cũ, trả âm lượng, đọc tiếp theo phần tử mới", async () => {
  const w = await playingWorld(11);
  const old = w.video;
  w.video = new FakeVideo(w, 16);
  w.ctl.tick();
  assert.deepEqual([old.listenerCount(), old.volume], [0, 0.8]);
  await w.run(0.5);
  assert.ok(w.playing());
  close(w.drift(), 0, 0.1);
});

test("đổi nguồn trong cùng phần tử (không có `seeking`): dừng rồi đọc theo vị trí mới", async () => {
  const w = await playingWorld(11);
  w.video._t = 29;
  w.video.emit("loadedmetadata", 0);
  await w.run(0.3);
  close(w.drift(), 0, 0.1);
  w.video.readyState = 0;
  w.ctl.tick();
  assert.deepEqual([w.playing(), w.video.volume], [false, 0.8]);
});

test("giọng bị dừng từ bên ngoài (vd. phím media): đọc tiếp cùng video", async () => {
  const w = await playingWorld(11);
  w.audio().pause();
  await w.run(0.5);
  assert.ok(w.playing());
});

test("tra từ: giọng dừng ngay, video đứng yên khi hộp mở; đóng hộp thì đọc tiếp", async () => {
  const w = await playingWorld(11);
  w.ctl.pauseForLookup();
  w.userPause();
  assert.equal(w.playing(), false);
  await w.run(2);
  assert.equal(w.playing(), false);
  w.userPlay();
  await w.run(0.3);
  close(w.drift(), 0, 0.1);
  assert.ok(w.playing());
});

test("giọng hết trước video: không lỗi, không chạy lại từ đầu; tua lùi thì phát tiếp", async () => {
  const w = await playingWorld(32);
  await w.runTo(40);
  assert.deepEqual([w.state(), w.playing(), w.video.volume, w.notices], ["on", false, 0.8, []]);
  assert.ok(w.history.every((h) => h.t < 33.2 || h.voice === null));
  assert.equal(w.audio()._t, 33);
  w.video.currentTime = 30;
  await w.run(0.5);
  assert.ok(w.playing());
  close(w.drift(), 0, 0.1);
});

test("giọng hết sớm hơn video một chút: không phát lại từ đầu; bật ở sau cuối file: đứng yên", async () => {
  const w = await playingWorld(32);
  w.audio()._t = w.video._t + 0.2;
  const { plays } = w.audio();
  await w.runTo(36);
  assert.deepEqual([w.audio()._t, w.audio().plays], [33, plays]);
  const w2 = createWorld({ t: 40 });
  w2.ctl.toggle();
  await w2.run(2);
  assert.deepEqual([w2.state(), w2.playing(), w2.video.volume, w2.audio().plays], ["on", false, 0.8, 0]);
});

test("giọng trễ hơn video chưa tới ngưỡng ở cuối file: vẫn đọc hết phần đuôi", async () => {
  const w = await playingWorld(32);
  w.audio()._t = w.video._t - 0.2;
  await w.runTo(34);
  assert.equal(w.audio().ended, true);
});

test("video hết giữa câu cuối: đọc nốt câu đó rồi trả âm lượng, video không bị phát lại", async () => {
  const w = createWorld({ t: 30 });
  w.video.duration = 31;
  w.ctl.toggle();
  await w.run(1.5);
  assert.equal(w.video.ended, true);
  assert.ok(w.playing());
  close(w.video.volume, 0.16, 0.001);
  await w.run(3);
  assert.deepEqual([w.playing(), w.video.volume, w.audio()._t], [false, 0.8, 33]);
});

// ------------------------------------------------------------------ âm lượng, phím S

test("tiếng gốc: giảm trong câu và khoảng lặng 1 giây; trả lại trước câu đầu, trong khoảng lặng 10 giây và sau câu cuối", async () => {
  const w = await playingWorld(36);
  assert.deepEqual(w.volumeAt(8, 9.9), [0.8]);
  assert.deepEqual(w.volumeAt(10.05, 17.95), [0.16]);
  assert.deepEqual(w.volumeAt(18.05, 27.9), [0.8]);
  assert.deepEqual(w.volumeAt(28.05, 32.95), [0.16]);
  assert.deepEqual(w.volumeAt(33.05, 36), [0.8]);
});

test("mốc giảm đúng ở 2×, dù `timeupdate` thưa", async () => {
  const w = createWorld({ t: 9 });
  w.video.playbackRate = 2;
  w.ctl.toggle();
  await w.runTo(20);
  assert.deepEqual(w.volumeAt(10.1, 17.9), [0.16]);
  assert.deepEqual(w.volumeAt(18.1, 20), [0.8]);
});

test("âm lượng và nút tắt tiếng của YouTube: giọng theo ngay; mức giảm đổi trong popup áp ngay; tắt thì về mức mới", async () => {
  const w = await playingWorld(11);
  assert.equal(w.audio().volume, 0.8);
  w.video.volume = 0.5;
  w.video.muted = true;
  await w.run(0.1);
  assert.deepEqual([w.audio().volume, w.audio().muted], [0.5, true]);
  close(w.video.volume, 0.1, 0.001);
  w.video.muted = false;
  w.duck = 50;
  w.ctl.settingsChanged();
  assert.equal(w.audio().muted, false);
  close(w.video.volume, 0.25, 0.001);
  await w.runTo(20);
  assert.equal(w.video.volume, 0.5);
  w.video.volume = 0.7; // đổi trong khoảng lặng
  await w.run(0.1);
  assert.equal(w.audio().volume, 0.7);
  w.ctl.toggle();
  assert.equal(w.video.volume, 0.7);
});

test("speakingStart: mốc đầu đoạn đang đọc trong file; null ở khoảng lặng và khi tắt; tua về đó thì nghe lại từ đầu câu", async () => {
  const w = await playingWorld(12);
  assert.equal(w.ctl.speakingStart(), 10);
  w.video.currentTime = w.ctl.speakingStart() - 0.02; // trình duyệt tua sớm hơn một chút: vẫn là câu này
  await w.run(0.05);
  assert.equal(w.ctl.speakingStart(), 10);
  await w.run(0.2);
  close(w.drift(), 0, 0.1);
  await w.runTo(14.5);
  assert.equal(w.ctl.speakingStart(), null);
  w.ctl.toggle();
  assert.equal(w.ctl.speakingStart(), null);
});

test("thao tác ngẫu nhiên (hạt giống cố định): luôn về đúng chỗ, âm lượng luôn trả đúng", async () => {
  for (let seed = 1; seed <= 15; seed += 1) {
    let x = seed;
    const random = () => (x = (x * 48271) % 2147483647) / 2147483647;
    const pick = (list) => list[Math.floor(random() * list.length)];
    const w = createWorld({ eventDelay: pick([10, 40, 150]), seekMs: pick([10, 100, 300]) });
    let volume = 0.8;
    const actions = {
      pause: () => w.userPause(),
      play: () => w.userPlay(),
      seek: () => { w.video.currentTime = random() * 60; },
      volume: () => { volume = pick([0, 0.06, 0.3, 0.9]); w.video.volume = volume; },
      rate: () => { w.video.playbackRate = pick([0.75, 1, 1.5, 2]); },
      ad: () => { w.ad = !w.ad; w.ctl.tick(); },
      buffer: () => { w.video.readyState = w.video.readyState === 4 ? 2 : 4; w.video.emit(w.video.readyState === 4 ? "playing" : "waiting"); },
      lookup: () => { w.ctl.pauseForLookup(); w.userPause(); },
      toggle: () => w.ctl.toggle(),
    };
    for (let i = 0; i < 40; i += 1) {
      actions[pick(Object.keys(actions))]();
      await w.run(pick([0.02, 0.3, 1, 3]));
    }
    Object.assign(w, { ad: false });
    w.video.readyState = 4;
    w.video.playbackRate = 1;
    if (w.video.paused) w.userPlay();
    if (w.state() === "off") w.ctl.toggle();
    w.video.currentTime = 10;
    await w.run(3.5);
    assert.ok(w.playing(), `hạt giống ${seed}: giọng không chạy`);
    close(w.drift(), 0, 0.3);
    w.ctl.toggle();
    assert.equal(w.video.volume, volume, `hạt giống ${seed}`);
    await w.run(0.5);
  }
});

test("file mẫu đi trọn đường: kho → service worker → bộ phát, với phần mặc định của trình duyệt cho URL", async () => {
  const id = "abc123def45";
  const storage = memoryStorage();
  const store = F.createVoiceStore({ storage, idb: fakeIndexedDB().idb });
  const bytes = fs.readFileSync(path.join(__dirname, "fixtures", "voice-track.ogg"));
  const picked = Object.assign(new Blob([bytes]), { name: "vi.ogg" });
  await store.applyDraft(await store.saveDraft(picked, await F.readVoiceFile(picked, id)));
  const handler = F.createChunkHandler(store);
  const blobs = [];
  const { createObjectURL, revokeObjectURL } = URL;
  URL.createObjectURL = (blob) => { blobs.push(blob); return "blob:x"; };
  URL.revokeObjectURL = (url) => assert.equal(url, "blob:x");
  try {
    const sent = [];
    const w = createWorld({ t: 2.5, file: { duration: 6.2 }, deps: {
      receive: undefined, makeUrl: undefined, revokeUrl: undefined,
      send: (msg) => { sent.push(msg.type); return handler.handle(msg); },
    } });
    w.check = () => {}; // URL không đi qua bản giả của world
    w.ctl.setVideo(id, storage.data[`voice:${id}`].savedAt);
    w.ctl.toggle();
    while (!w.audio()) await new Promise(setImmediate);
    await w.run(0.2);
    assert.equal(w.state(), "on");
    assert.equal(w.ctl.speakingStart(), 2);
    assert.deepEqual(sent, ["getVoiceFileChunk"]);
    assert.deepEqual(Buffer.from(await blobs[0].arrayBuffer()), bytes);
    w.ctl.toggle();
  } finally {
    Object.assign(URL, { createObjectURL, revokeObjectURL });
  }
});

// ================================================================== chọn bộ phát (D199)

/** Bộ điều khiển giả: ghi lại lời gọi, giữ trạng thái bật/tắt như thật. */
function fakeController(name, log) {
  const c = { state: "off", key: null };
  const stop = () => { if (c.state !== "off") log.push(`${name} tắt`); c.state = "off"; };
  return Object.assign(c, {
    setVideo(id, value) { if (c.key && c.key[0] === id && c.key[1] === value) return; stop(); c.key = [id, value]; },
    clearVideo() { stop(); c.key = null; },
    toggle() { log.push(`${name} toggle`); if (c.key) c.state = c.state === "off" ? "on" : "off"; },
    tick: () => log.push(`${name} tick`),
    settingsChanged: () => log.push(`${name} settings`),
    pauseForLookup: () => log.push(`${name} lookup`),
    isHolding: () => name === "server",
    speakingStart: () => (name === "server" ? 1 : 2),
    snapshot: () => ({ state: c.state, used: false, usage: null }),
  });
}

function createSwitch(stored = {}) {
  const log = [];
  const s = { log, stored, waiting: [], changes: 0 };
  s.server = fakeController("server", log);
  s.file = fakeController("file", log);
  s.voice = createVoiceSwitch({ server: s.server, file: s.file, onChange: () => { s.changes += 1; },
    readFile: (id) => new Promise((resolve) => s.waiting.push(() => resolve(s.stored[id]))) });
  s.answer = async () => { s.waiting.splice(0).forEach((fn) => fn()); await flush(); };
  return s;
}

const CUES = [{ start: 0, end: 1, sid: 1 }];

test("có file giọng thì dùng file dù phụ đề đến từ đâu hoặc không có; không có file thì đọc từ server", async () => {
  const s = createSwitch({ [VIDEO]: { savedAt: 7 } });
  s.voice.openVideo(VIDEO);
  assert.equal(s.voice.hasFile(), false);
  await s.answer();
  assert.equal(s.voice.hasFile(), true);
  assert.deepEqual([s.file.key, s.server.key], [[VIDEO, 7], null]);
  s.voice.setSubs(CUES); // phụ đề từ server về sau
  assert.equal(s.server.key, null);
  const none = createSwitch();
  none.voice.openVideo(VIDEO);
  await none.answer();
  none.voice.setSubs(CUES);
  assert.deepEqual([none.server.key, none.file.key, none.voice.hasFile()], [[VIDEO, CUES], null, false]);
  none.voice.setSubs(null);
  assert.equal(none.server.key, null);
});

test("mọi lời gọi đi tới đúng bộ đang chọn", async () => {
  const s = createSwitch({ [VIDEO]: { savedAt: 7 } });
  const callAll = () => {
    s.log.length = 0;
    for (const fn of ["toggle", "tick", "settingsChanged", "pauseForLookup"]) s.voice[fn]();
    return [[...s.log], s.voice.isHolding(), s.voice.speakingStart(), s.voice.snapshot()];
  };
  s.voice.setSubs(CUES);
  s.voice.openVideo(VIDEO);
  s.voice.setSubs(CUES);
  const expected = (name, holding, start, fromFile) => [
    ["toggle", "tick", "settings", "lookup"].map((x) => `${name} ${x}`), holding, start, { fromFile, state: "on", used: false, usage: null }];
  assert.deepEqual(callAll(), expected("server", true, 1, false));
  await s.answer();
  assert.deepEqual(callAll(), expected("file", false, 2, true));
});

test("áp dụng, thay, gỡ file lúc đang bật: bộ đang chạy tắt, bộ mới chờ người dùng bấm", async () => {
  const s = createSwitch();
  s.voice.openVideo(VIDEO);
  await s.answer();
  s.voice.setSubs(CUES);
  s.voice.toggle();
  const before = s.changes;
  s.voice.fileChanged({ savedAt: 1 });
  assert.ok(s.changes > before, "nút phải được vẽ lại");
  assert.deepEqual([s.server.state, s.file.state, s.server.key], ["off", "off", null]);
  s.voice.toggle();
  s.voice.fileChanged({ savedAt: 2 });
  assert.deepEqual([s.file.state, s.file.key], ["off", [VIDEO, 2]]);
  s.voice.toggle();
  s.voice.fileChanged(undefined);
  assert.deepEqual([s.file.state, s.file.key, s.server.state, s.server.key], ["off", null, "off", [VIDEO, CUES]]);
});

test("phụ đề được thay lúc đang phát từ file: giọng không bị ngắt", async () => {
  const s = createSwitch({ [VIDEO]: { savedAt: 7 } });
  s.voice.openVideo(VIDEO);
  await s.answer();
  s.voice.toggle();
  s.voice.setSubs(null);
  s.voice.setSubs(CUES);
  assert.equal(s.file.state, "on");
});

test("đọc storage về muộn: bỏ kết quả của video trước, và không đè lên thay đổi mới hơn", async () => {
  const s = createSwitch({ [VIDEO]: { savedAt: 7 } });
  s.voice.openVideo(VIDEO);
  s.voice.openVideo(OTHER);
  await s.answer();
  assert.equal(s.voice.hasFile(), false);
  s.voice.openVideo(VIDEO);
  s.voice.fileChanged(undefined); // vừa gỡ
  await s.answer();
  assert.equal(s.voice.hasFile(), false);
  s.voice.openVideo(VIDEO);
  s.voice.closeVideo();
  await s.answer();
  assert.deepEqual([s.voice.hasFile(), s.file.key], [false, null]);
});

test("đọc storage lỗi (extension vừa tải lại): coi như không có file", async () => {
  const s = createSwitch();
  const voice = createVoiceSwitch({ server: s.server, file: s.file, readFile: () => { throw new Error("context invalidated"); }, onChange() {} });
  await voice.openVideo(VIDEO);
  assert.equal(voice.hasFile(), false);
});

test("phát từ file không gửi getVoice nào; gỡ file rồi bấm thì đọc từ server", async () => {
  const w = createWorld({ t: 0.5 });
  const sent = [];
  const send = async (msg) => { sent.push(msg.type); return { ok: false, error: { kind: "http" } }; };
  const voice = createVoiceSwitch({ file: w.ctl, onChange() {}, readFile: async () => ({ savedAt: 1 }),
    server: V.createController({ ...w.deps, send, serverHint: "" }) });
  await voice.openVideo(VIDEO);
  voice.setSubs([{ start: 20, end: 22, sid: 1 }]);
  voice.toggle();
  await w.run(5);
  assert.equal(voice.snapshot().state, "on");
  assert.deepEqual(sent, []);
  voice.fileChanged(undefined);
  await w.run(0.5);
  assert.deepEqual([voice.snapshot().state, sent], ["off", []]);
  voice.toggle();
  assert.deepEqual(sent, ["getVoice"]);
});
