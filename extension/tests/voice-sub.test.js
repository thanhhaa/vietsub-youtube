// Chạy: cd extension && node --test
// add-voice-sub 3.2 (D157, D158): phần thuần của voice sub với câu tự dựng.
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../cues.js");
const V = require("../voice-sub.js");
const { create: createShortcuts } = require("../shortcuts.js");

/** Câu 12 [100, 105) ba cue; câu 13 [105, 111) một cue; câu 14 [111, 113) chỉ có tiếng động; câu 15 [113, 118). */
const CUES = [
  { start: 100, end: 102, vi: "Câu mười hai,", sid: 12 },
  { start: 102, end: 103.5, vi: "phần hai,", sid: 12 },
  { start: 103.5, end: 105, vi: "phần ba.", sid: 12 },
  { start: 105, end: 111, vi: "Câu mười ba.", sid: 13 },
  { start: 111, end: 113, vi: "[TIẾNG KÉT]", sid: 14 },
  { start: 113, end: 118, vi: "Câu mười lăm.", sid: 15 },
];
const LIST = V.sentenceList(CUES);
const states = (map = {}, rest = "ready") => (sid) => map[sid] ?? rest;
const READY = states({ 14: "silent" });
const near = (got, want) => assert.ok(Math.abs(got - want) < 1e-9, `${got} ≠ ${want}`);

// ------------------------------------------------------------------ danh sách câu

test("sentenceList: câu ba cue là một mục, từ đầu cue thứ nhất tới cuối cue thứ ba", () => {
  assert.deepEqual(LIST, [
    { sid: 12, start: 100, end: 105 },
    { sid: 13, start: 105, end: 111 },
    { sid: 14, start: 111, end: 113 },
    { sid: 15, start: 113, end: 118 },
  ]);
});

test("sentenceList: có cue thiếu sid, hoặc không có cue → rỗng", () => {
  assert.deepEqual(V.sentenceList([...CUES, { start: 120, end: 121, vi: "x" }]), []);
  assert.deepEqual(V.sentenceList([{ start: 1, end: 2, sid: "3" }]), []);
  assert.deepEqual(V.sentenceList([null]), []);
  assert.deepEqual(V.sentenceList([]), []);
  assert.deepEqual(V.sentenceList(undefined), []);
});

// ------------------------------------------------------------------ tua video

test("seekIndex: nhấn S lúc đang đọc câu 12 → đọc lại câu 12 từ đầu", () => {
  const target = C.sentenceTarget(CUES, C.sentenceStarts(CUES), 103, "S");
  assert.equal(LIST[V.seekIndex(LIST, target, READY)].sid, 12);
  // trình duyệt có thể tua tới hơi sớm hơn đầu câu: vẫn là câu 13, không quay lại câu 12
  assert.equal(LIST[V.seekIndex(LIST, 104.98, READY)].sid, 13);
});

test("seekIndex: giây thứ 5 của câu 30 dài 9 giây → câu 31; trong 1 giây đầu → câu 30", () => {
  const list = [{ sid: 30, start: 200, end: 209 }, { sid: 31, start: 209, end: 212 }];
  const at = (t) => list[V.seekIndex(list, t, READY)].sid;
  assert.equal(at(205), 31);
  assert.equal(at(200), 30);
  assert.equal(at(201), 30);
  assert.equal(at(201.01), 31);
});

test("seekIndex: trước câu đầu → câu đầu; quá đầu câu cuối → hết câu; câu không có lời bị bỏ qua", () => {
  assert.equal(V.seekIndex(LIST, 0, READY), 0);
  assert.equal(V.seekIndex(LIST, 116, READY), LIST.length);
  assert.equal(LIST[V.seekIndex(LIST, 111.2, READY)].sid, 15);
  assert.equal(LIST[V.seekIndex(LIST, 108, READY)].sid, 15);
  assert.equal(V.seekIndex([], 5, READY), 0);
});

// ------------------------------------------------------------------ bắt kịp

test("câu 12 đọc 6 giây, câu 13 sau 5 giây → 1,2×, đọc xong đúng đầu câu 13 nên không dừng video", () => {
  const next = V.nextStart(LIST, 0, READY);
  assert.equal(next, 105);
  const k = V.catchUpRate(6, 100, next);
  near(k, 1.2);
  assert.ok(100 + 6 / k <= V.holdDeadline(next));
});

test("câu 12 đọc 9,1 giây → 1,3×, dừng video ở 1 giây sau đầu câu 13, chờ khoảng 1 giây rồi đọc ngay câu 13", () => {
  const next = V.nextStart(LIST, 0, READY);
  const k = V.catchUpRate(9.1, 100, next);
  assert.equal(k, 1.3);
  const hold = V.holdDeadline(next);
  assert.equal(hold, 106);
  near(100 + 9.1 / k - hold, 1);
  assert.deepEqual(V.nextStep(LIST, 1, hold, READY), { action: "play", index: 1, at: null });
});

test("catchUpRate: câu ngắn không bị đọc chậm lại; bắt đầu trễ thì tính theo chỗ còn lại; hết chỗ → 1,3×", () => {
  assert.equal(V.catchUpRate(2, 100, 105), 1);
  near(V.catchUpRate(4.8, 101, 105), 1.2);
  assert.equal(V.catchUpRate(1, 105, 105), 1.3);
  assert.equal(V.catchUpRate(1, 105.5, 105), 1.3);
});

test("câu cuối, hoặc chưa biết thời lượng → 1×; câu cuối không bao giờ dừng video", () => {
  const next = V.nextStart(LIST, 3, READY);
  assert.equal(next, null);
  assert.equal(V.catchUpRate(60, 113, next), 1);
  assert.equal(V.holdDeadline(next), Infinity);
  assert.equal(V.catchUpRate(NaN, 100, 105), 1);
  assert.equal(V.catchUpRate(Infinity, 100, 105), 1);
});

test("câu chỉ có tiếng động không phải câu kế tiếp: câu trước không bị tăng tốc hay dừng vì nó", () => {
  const next = V.nextStart(LIST, 1, READY);
  assert.equal(next, 113);
  assert.equal(V.catchUpRate(8, 105, next), 1);
  assert.equal(V.holdDeadline(next), 114);
  // chưa biết câu 14 không có lời thì vẫn tính là câu kế tiếp
  assert.equal(V.nextStart(LIST, 1, states()), 111);
});

// ------------------------------------------------------------------ câu tới lượt

test("nextStep: chưa tới đầu câu thì chờ, không đọc sớm; tới đầu câu thì đọc", () => {
  assert.deepEqual(V.nextStep(LIST, 0, 99.99, READY), { action: "wait", index: 0, at: 100 });
  assert.deepEqual(V.nextStep(LIST, 0, 100, READY), { action: "play", index: 0, at: null });
  assert.deepEqual(V.nextStep(LIST, 1, 103, READY), { action: "wait", index: 1, at: 105 });
});

test("nextStep: giọng câu 20 chưa về sau 1,5 giây → bỏ câu 20, câu 21 đọc đúng đầu câu", () => {
  const list = [{ sid: 20, start: 50, end: 54 }, { sid: 21, start: 54, end: 58 }];
  const waiting = states({ 20: "loading" });
  assert.deepEqual(V.nextStep(list, 0, 51.5, waiting), { action: "loading", index: 0, at: 51.5 });
  assert.deepEqual(V.nextStep(list, 0, 51.51, waiting), { action: "wait", index: 1, at: 54 });
  assert.deepEqual(V.nextStep(list, 0, 54, waiting), { action: "play", index: 1, at: null });
  // giọng về trong hạn thì vẫn đọc; về muộn hơn thì không
  assert.equal(V.nextStep(list, 0, 51.4, READY).action, "play");
  assert.deepEqual(V.nextStep(list, 0, 52, READY), { action: "wait", index: 1, at: 54 });
});

test("nextStep: câu lỗi và câu không có lời bị bỏ qua; hết câu → done", () => {
  assert.deepEqual(V.nextStep(LIST, 0, 100, states({ 12: "failed" })), { action: "wait", index: 1, at: 105 });
  assert.deepEqual(V.nextStep(LIST, 2, 111, READY), { action: "wait", index: 3, at: 113 });
  assert.deepEqual(V.nextStep(LIST, 4, 113, READY), { action: "done", index: 4, at: null });
  assert.deepEqual(V.nextStep(LIST, 0, 500, READY), { action: "done", index: 4, at: null });
});

// ------------------------------------------------------------------ cửa sổ tải

/** Video 60 phút, câu `sid` n bắt đầu ở giây 6n. */
const LONG = Array.from({ length: 600 }, (_, n) => ({ sid: n, start: n * 6, end: n * 6 + 6 }));

test("loadWindow: câu tại vị trí phát và câu bắt đầu trong 60 giây tới, theo thứ tự", () => {
  assert.deepEqual(V.loadWindow(LONG, 0), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  assert.deepEqual(V.loadWindow(LONG, 5.9), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0]);
  assert.deepEqual(V.loadWindow([], 0), []);
});

test("loadWindow: bật ở đầu video, tắt ở phút thứ 5 → không câu nào sau phút thứ 6 được hỏi", () => {
  const asked = new Set();
  for (let t = 0; t <= 300; t += 0.25) V.loadWindow(LONG, t).forEach((sid) => asked.add(sid));
  assert.equal(Math.max(...asked), 60); // bắt đầu ở giây 360
  assert.equal(asked.size, 61);
});

test("loadWindow: tua vào giữa câu → câu kế tiếp trước, câu đang chứa vị trí phát sau cùng, không tải câu đã qua", () => {
  const sids = V.loadWindow(LONG, 1203);
  assert.equal(sids[0], 201);
  assert.equal(sids.at(-1), 200);
  assert.equal(Math.min(...sids), 200);
  // trong khoảng lặng sau câu đã nói xong thì không tải lại câu đó
  assert.deepEqual(V.loadWindow([{ sid: 1, start: 0, end: 4 }, { sid: 2, start: 20, end: 22 }], 10), [2]);
});

// ================================================================== bộ điều khiển (4.1–4.3: D154, D157–D159, D161)

const STEP_MS = 10;
const VIDEO = "abcdefghijk";
const OTHER = "ABCDEFGHIJK";
const SERVER_HINT = "Khởi động server: chạy uv run vietsub serve";
const flush = async () => { for (let i = 0; i < 12; i += 1) await null; };
const fail = (name) => Object.assign(new Error(name), { name });

/** Phần tử media giả: thuộc tính đổi ngay còn sự kiện tới sau `delay` ms, như trình duyệt. */
class FakeMedia {
  constructor(world) {
    Object.assign(this, { world, paused: true, ended: false, seeking: false, duration: NaN, readyState: 4 });
    Object.assign(this, { muted: false, _t: 0, _rate: 1, _volume: 1, listeners: new Map(), pending: null });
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
  get playbackRate() { return this._rate; }
  set playbackRate(v) { if (v !== this._rate) { this._rate = v; this.emit("ratechange"); } }
  get volume() { return this._volume; }
  set volume(v) {
    assert.ok(v >= 0 && v <= 1, `âm lượng ${v}`);
    if (v !== this._volume) { this._volume = v; this.emit("volumechange"); }
  }
  play() {
    if (this.ended) { this.ended = false; this._t = 0; }
    if (this.paused) { this.paused = false; this.emit("play"); }
    return new Promise((resolve, reject) => {
      const pending = { reject };
      this.pending = pending;
      this.world.at(this.world.playDelay, () => {
        if (this.pending !== pending) return;
        this.pending = null;
        resolve();
      });
    });
  }
  pause() {
    if (this.pending) this.pending.reject(fail("AbortError"));
    this.pending = null;
    if (!this.paused) { this.paused = true; this.emit("pause"); }
  }
  advance(ms) {
    if (this.paused || this.ended || this.seeking || this.stalled) return;
    this._t += (ms / 1000) * this._rate;
    if (!(this._t >= this.duration)) return;
    this._t = this.duration;
    this.ended = true;
    this.emit("timeupdate");
    // trình duyệt đổi `paused` muộn hơn `ended`, sau sự kiện `timeupdate`
    this.world.at(this.world.eventDelay, () => {
      if (!this.ended) return;
      this.paused = true;
      this.emit("pause", 0);
      this.emit("ended", 0);
    });
  }
}

class FakeVideo extends FakeMedia {
  constructor(world, t) {
    super(world);
    Object.assign(this, { duration: 10000, _t: t, _muted: false, paused: false });
  }
  get muted() { return this._muted; }
  set muted(v) { if (v !== this._muted) { this._muted = v; this.emit("volumechange"); } }
  get currentTime() { return this.world.ad ? this.world.adTime : this._t; }
  set currentTime(t) {
    this._t = t;
    this.ended = false;
    this.seeking = true;
    this.emit("seeking");
    this.world.at(50, () => { this.seeking = false; this.emit("timeupdate", 0); this.emit("seeked", 0); });
  }
  advance(ms) {
    if (!this.world.ad) super.advance(ms);
    this.sinceUpdate = (this.sinceUpdate || 0) + ms;
    if (this.sinceUpdate >= 250 && !this.paused) { this.sinceUpdate = 0; this.emit("timeupdate", 0); }
  }
}

class FakeAudio extends FakeMedia {
  get currentTime() { return this._t; }
  set currentTime(t) { this._t = t; this.ended = false; }
  /** URL giả: `blob:<sid>:<thời lượng>:<số>`; thời lượng `hỏng` → sự kiện `error`. */
  set src(url) {
    this.url = url;
    this._rate = 1; // gán `src` đưa tốc độ về mặc định
    const [, sid, duration] = url.split(":");
    this.sid = Number(sid);
    this.world.at(20, () => {
      if (duration !== "hỏng") this.duration = Number(duration);
      this.emit(duration === "hỏng" ? "error" : "loadedmetadata", 0);
    });
  }
  removeAttribute(name) { if (name === "src") this.url = null; }
  load() { this.emit("emptied"); }
  play() {
    const { world } = this;
    if (world.blockPlay) return Promise.reject(fail("NotAllowedError"));
    assert.ok(world.revoked.every((u) => u !== this.url) && this.url, "phát giọng đã thu hồi");
    const fresh = this._t === 0 || this.ended;
    const result = super.play();
    if (world.stuck?.has(this.sid)) this.stalled = true;
    if (world.stuck?.has(this.sid)) this.pending = null;
    if (fresh) world.spoken.push({ sid: this.sid, at: world.video._t, rate: this._rate, volume: this.volume });
    world.checkOneVoice();
    return result;
  }
}

/**
 * Một trang giả: đồng hồ 10 ms, video, server và bộ điều khiển. `lengths`: sid → thời lượng giọng (giây), `null` (không có
 * lời), `"hỏng"` (không giải mã được) hoặc `{error}`. Mỗi bước đều kiểm: không có hai giọng cùng phát, tối đa 3 request,
 * video chỉ dừng khi người dùng dừng hoặc `isHolding()`, và khi đã tắt thì không còn gì sót lại.
 */
function createWorld({ cues = CUES, t = 98, lengths = {}, latency = 100, volume = 0.8, duck = 20, eventDelay = 30, deps = {} } = {}) {
  const w = {
    now: 0, tasks: [], eventDelay, playDelay: 10, spoken: [], requests: [], inflight: 0, notices: [], states: [],
    audios: [], made: [], revoked: [], timers: 0, ad: false, adTime: 3, duck, lengths, latency, chars: 0, history: [],
  };
  w.at = (ms, fn) => {
    const task = { due: w.now + ms, fn };
    w.tasks.push(task);
    return task;
  };
  w.video = new FakeVideo(w, t);
  w.video._volume = volume;
  w.checkOneVoice = () => {
    const on = w.audios.filter((a) => !a.paused && !a.ended);
    assert.ok(on.length <= 1, `hai giọng cùng phát: ${on.map((a) => a.sid)}`);
  };
  w.ctl = V.createController({
    send: (msg) => {
      assert.deepEqual(Object.keys(msg).sort(), ["sid", "type", "videoId"]);
      assert.equal(msg.type, "getVoice");
      w.requests.push(msg.sid);
      w.inflight += 1;
      assert.ok(w.inflight <= 3, "quá 3 request cùng lúc");
      const wait = typeof w.latency === "function" ? w.latency(msg.sid) : w.latency;
      return new Promise((resolve) => w.at(wait, () => {
        w.inflight -= 1;
        const length = msg.sid in w.lengths ? w.lengths[msg.sid] : 2;
        if (length && length.error) return resolve({ ok: false, error: length.error });
        w.chars += length === null ? 0 : 100;
        const usage = { chars: w.chars, cost_usd: w.chars * 30e-6 };
        const audio = length === null ? null : `${msg.sid}:${length}`;
        return resolve({ ok: true, result: { sid: msg.sid, mime: "audio/ogg", audio, cached: false, usage } });
      }));
    },
    getVideo: () => w.video,
    isAd: () => w.ad,
    getDuck: () => w.duck,
    notify: (text) => w.notices.push(text),
    onChange: () => {
      const { state } = w.ctl.snapshot();
      if (w.states.at(-1) !== state) w.states.push(state);
    },
    serverHint: SERVER_HINT,
    createAudio: () => {
      const audio = new FakeAudio(w);
      w.audios.push(audio);
      return audio;
    },
    makeUrl: (base64, mime) => {
      assert.equal(mime, "audio/ogg");
      const url = `blob:${base64}:${w.made.length}`; // mỗi lần tạo một URL khác nhau
      w.made.push(url);
      return url;
    },
    revokeUrl: (url) => w.revoked.push(url),
    setTimer: (fn, ms) => {
      w.timers += 1;
      const task = w.at(ms, () => { w.timers -= 1; fn(); });
      task.isTimer = true;
      return task;
    },
    clearTimer: (task) => {
      const i = w.tasks.indexOf(task);
      assert.ok(i >= 0, "huỷ timer đã chạy");
      w.tasks.splice(i, 1);
      w.timers -= 1;
    },
    ...deps,
  });
  w.check = () => {
    w.checkOneVoice();
    assert.ok(w.timers <= 1, `${w.timers} timer`);
    if (w.video.paused && !w.video.ended && !w.userPaused) assert.ok(w.ctl.isHolding(), "video dừng mà không phải đang chờ giọng");
    if (w.ctl.snapshot().state === "off") {
      assert.equal(w.timers, 0, "còn timer sau khi tắt");
      assert.equal(w.video.listenerCount(), 0, "còn listener sau khi tắt");
      assert.equal(w.audios.reduce((n, a) => n + a.listenerCount(), 0), 0, "còn listener của giọng sau khi tắt");
      assert.ok(w.audios.every((a) => a.paused), "còn giọng sau khi tắt");
      assert.deepEqual([...w.revoked].sort(), [...w.made].sort(), "còn blob URL sau khi tắt");
    }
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
      w.history.push({ t: w.video._t, volume: w.video.volume, paused: w.video.paused, voice: w.voice()?.sid ?? null });
    }
  };
  /** Chạy tới khi `done()` đúng. */
  w.until = async (done, limit = 60) => {
    for (let s = 0; s < limit; s += 0.01) {
      if (done()) return;
      await w.run(0.01);
    }
    assert.fail(`quá ${limit} giây: ${done}`);
  };
  w.voice = () => w.audios.find((a) => !a.paused && !a.ended) || null;
  w.speaking = (sid) => w.until(() => w.voice()?.sid === sid);
  w.sids = () => w.spoken.map((s) => s.sid);
  w.state = () => w.ctl.snapshot().state;
  w.userPause = () => { w.userPaused = true; w.video.pause(); };
  w.userPlay = () => { w.userPaused = false; w.video.play().catch(() => {}); };
  w.volumeAt = (from, to) => [...new Set(w.history.filter((h) => h.t > from && h.t < to).map((h) => +h.volume.toFixed(3)))];
  w.ctl.setVideo(VIDEO, cues);
  return w;
}

/** Bật voice sub và chạy tới lúc giọng câu `sid` đang phát. */
async function speakingWorld(sid, options) {
  const w = createWorld(options);
  w.ctl.toggle();
  if (sid !== undefined) {
    await w.speaking(sid);
    await w.run(0.5);
  }
  return w;
}

const close = (got, want, eps = 0.03) => assert.ok(Math.abs(got - want) <= eps, `${got} ≠ ${want} (±${eps})`);
/** Tiếng gốc ở mức giảm `want`, lệch tối đa `DUCK_MARK` (0,0001) để phân biệt với giá trị YouTube đặt. */
const ducked = (w, want) => close(w.video.volume, want, 0.000101);
/** Câu `sid` 0, 1, 2… dài `each` giây, liền nhau từ giây `start`. */
const makeCues = (n, each = 5, start = 0) =>
  Array.from({ length: n }, (_, i) => ({ start: start + i * each, end: start + (i + 1) * each, vi: `Câu ${i}.`, sid: i }));

// ------------------------------------------------------------------ bật, tắt, đổi video

test("bật: đang chuẩn bị rồi đang bật, đọc từ câu gần nhất; bấm lần nữa: giọng dừng ngay, không gửi thêm request", async () => {
  const w = createWorld({ cues: makeCues(60, 5, 100) });
  assert.deepEqual(w.ctl.snapshot(), { state: "off", used: false, usage: null });
  w.ctl.tick(); // chưa bật thì không làm gì
  await w.run(1);
  assert.deepEqual([w.requests, w.audios, w.video.volume], [[], [], 0.8]);
  w.ctl.toggle();
  assert.equal(w.state(), "preparing");
  await w.speaking(0);
  await w.run(0.5);
  assert.deepEqual(w.states, ["preparing", "on"]);
  ducked(w, 0.16);
  const sent = w.requests.length;
  const chars = w.ctl.snapshot().usage.chars;
  w.ctl.toggle();
  assert.equal(w.state(), "off");
  assert.equal(w.voice(), null);
  assert.equal(w.video.volume, 0.8);
  await w.run(20);
  assert.equal(w.requests.length, sent);
  assert.deepEqual(w.sids(), [0]);
  assert.equal(w.ctl.snapshot().used, true);
  assert.ok(w.ctl.snapshot().usage.chars >= chars);
  assert.deepEqual(w.notices, []);
});

test("tắt lúc request còn đang bay: kết quả cũ bị bỏ nhưng lượng dùng vẫn tính; bật lại thì chờ đủ chỗ mới gửi", async () => {
  const w = createWorld({ cues: makeCues(10, 5, 100), latency: 1000 });
  w.ctl.toggle();
  assert.equal(w.requests.length, 3);
  w.ctl.toggle();
  w.ctl.toggle(); // ba request cũ chưa về: chưa gửi thêm (send giả báo lỗi nếu quá 3)
  assert.equal(w.requests.length, 3);
  await w.run(1.5);
  assert.equal(w.state(), "preparing");
  assert.equal(w.audios.length, 0);
  assert.equal(w.ctl.snapshot().usage.chars, 300);
  assert.equal(w.requests.length, 6);
  await w.speaking(0);
});

test("lượng dùng về không theo thứ tự: số ký tự không giảm", async () => {
  const w = createWorld({ cues: makeCues(3, 5, 100), deps: {
    send: async ({ sid }) => ({ ok: true, result: { sid, audio: null, usage: { chars: [300, 100, 200][sid], cost_usd: sid } } }),
  } });
  w.ctl.toggle();
  await w.run(0.5);
  assert.deepEqual(w.ctl.snapshot().usage, { chars: 300, cost_usd: 0 });
});

test("sang video khác: giọng dừng ngay, âm lượng trả lại, video mới đang tắt và không có request nào", async () => {
  for (const leave of ["setVideo", "clearVideo"]) {
    const w = await speakingWorld(12);
    const sent = w.requests.length;
    if (leave === "setVideo") w.ctl.setVideo(OTHER, makeCues(20, 5, 100));
    else w.ctl.clearVideo();
    assert.equal(w.voice(), null);
    assert.equal(w.video.volume, 0.8);
    assert.deepEqual(w.ctl.snapshot(), { state: "off", used: false, usage: null });
    await w.run(10);
    assert.equal(w.requests.length, sent);
    assert.equal(w.ctl.snapshot().usage, null); // kết quả của video cũ không tính vào video mới
  }
});

test("cue thiếu sid: không bật, báo cần làm mới phụ đề; đang bật mà nhận cue thiếu sid thì tắt kèm thông báo", async () => {
  const old = [{ start: 100, end: 102, vi: "x" }];
  const w = createWorld({ cues: old });
  w.ctl.toggle();
  assert.equal(w.state(), "off");
  assert.match(w.notices[0], /làm mới phụ đề/);
  assert.equal(w.ctl.snapshot().used, false);
  const on = await speakingWorld(12);
  on.ctl.setVideo(VIDEO, old);
  assert.equal(on.state(), "off");
  assert.match(on.notices[0], /Voice sub đã tắt.*làm mới phụ đề/);
  await on.run(1);
});

test("dịch lại lúc đang nghe: vẫn bật, bỏ giọng cũ, tính lại từ vị trí phát; cùng mảng cue thì không làm gì", async () => {
  const w = await speakingWorld(12);
  w.ctl.setVideo(VIDEO, CUES);
  assert.equal(w.voice().sid, 12);
  await w.until(() => w.video._t >= 102);
  const next = CUES.map((c) => ({ ...c, sid: c.sid + 100 }));
  w.lengths = { 114: null };
  w.ctl.setVideo(VIDEO, next);
  assert.equal(w.state(), "on");
  assert.equal(w.voice(), null);
  await w.run(14);
  assert.deepEqual(w.sids(), [12, 113, 115]);
});

test("nút bấm khi chưa có video: không làm gì; phần tử video chưa có: chờ tick", async () => {
  const w = createWorld();
  w.ctl.clearVideo();
  w.ctl.toggle();
  assert.equal(w.state(), "off");
  let video = null;
  const late = createWorld({ deps: { getVideo: () => video } });
  late.ctl.toggle();
  assert.deepEqual([late.state(), late.requests.length], ["preparing", 0]);
  video = late.video;
  late.ctl.tick();
  await late.speaking(12);
});

test("không có câu nào trong 60 giây tới: chuyển sang đang bật ngay", () => {
  const w = createWorld({ t: 10 });
  w.ctl.toggle();
  assert.equal(w.state(), "on");
  assert.equal(w.requests.length, 0);
});

// ------------------------------------------------------------------ Đọc theo câu khớp thời gian video

test("câu gồm nhiều cue: cả câu đọc một lần từ đầu cue thứ nhất; mỗi câu một lần, đúng thứ tự, không sớm", async () => {
  const w = await speakingWorld(undefined, { lengths: { 12: 4, 14: null } });
  await w.run(25);
  assert.deepEqual(w.sids(), [12, 13, 15]);
  for (const [i, start] of [100, 105, 113].entries()) {
    assert.ok(w.spoken[i].at >= start, `câu đọc sớm: ${w.spoken[i].at}`);
    close(w.spoken[i].at, start);
  }
});

test("dừng và phát lại: giọng dừng cùng video rồi đọc tiếp phần còn lại", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 4 } });
  const audio = w.voice();
  w.userPause();
  await w.run(3);
  assert.equal(w.voice(), null);
  const at = audio.currentTime;
  assert.ok(at > 0.4 && at < 0.7, `${at}`);
  w.userPlay();
  await w.run(1);
  assert.equal(w.voice(), audio);
  close(audio.currentTime, at + 1, 0.06);
  assert.deepEqual(w.sids(), [12]);
  assert.equal(w.ctl.isHolding(), false);
});

test("sự kiện tới muộn sau khi trạng thái đã đổi tiếp: dừng rồi phát thật nhanh không làm giọng kẹt", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 4 }, eventDelay: 200 });
  w.userPause();
  w.userPlay();
  w.userPause();
  w.userPlay();
  await w.run(1);
  assert.equal(w.voice().sid, 12);
  assert.equal(w.video.paused, false);
  await w.run(8);
  assert.deepEqual(w.sids(), [12, 13]);
});

test("đang dừng video mà bật: tải giọng nhưng chưa đọc, tới khi phát mới đọc", async () => {
  const w = createWorld({ t: 100.2 });
  w.userPause();
  w.ctl.toggle();
  await w.run(2);
  assert.equal(w.state(), "on");
  assert.deepEqual(w.sids(), []);
  assert.equal(w.video.volume, 0.8);
  w.userPlay();
  await w.run(0.5);
  assert.deepEqual(w.sids(), [12]);
});

test("đổi tốc độ phát: giọng theo 1,5× cộng phần bắt kịp, giữ cao độ; đổi giữa câu áp ngay", async () => {
  const w = createWorld({ lengths: { 12: 3, 13: 7.2 } });
  w.video.playbackRate = 1.5;
  w.ctl.toggle();
  await w.speaking(12);
  close(w.voice().playbackRate, 1.5, 1e-9);
  assert.equal(w.voice().preservesPitch, true);
  await w.speaking(13);
  close(w.voice().playbackRate, 1.5 * 1.2, 0.02); // 7,2 giây trong 6 giây tới câu 14 (chưa biết là không có lời)
  const k = w.voice().playbackRate / 1.5;
  w.video.playbackRate = 1;
  await w.run(0.1);
  close(w.voice().playbackRate, k, 1e-9);
});

test("quảng cáo: giọng dừng, âm lượng bình thường, không tải; hết quảng cáo thì đọc theo vị trí video", async () => {
  const w = await speakingWorld(12, { cues: [...CUES, ...makeCues(40, 5, 170).map((c) => ({ ...c, sid: c.sid + 50 }))] });
  await w.run(1);
  const sent = w.requests.length;
  w.ad = true;
  w.ctl.tick();
  assert.equal(w.voice(), null);
  assert.equal(w.video.volume, 0.8);
  w.adTime = 168; // thời gian của quảng cáo không được dùng để chọn hay tải câu
  await w.run(10);
  assert.deepEqual([w.requests.length, w.sids(), w.video.volume], [sent, [12], 0.8]);
  w.ad = false;
  w.ctl.tick();
  await w.speaking(13);
  close(w.spoken.at(-1).at, 105);
});

test("bật lúc đang quảng cáo: chưa gửi request nào cho tới khi hết quảng cáo", async () => {
  const w = createWorld();
  w.ad = true;
  w.ctl.toggle();
  await w.run(5);
  assert.deepEqual([w.state(), w.requests], ["preparing", []]);
  w.ad = false;
  await w.speaking(12);
});

test("video hết giữa câu: giọng đọc nốt rồi trả âm lượng, video không bị phát lại", async () => {
  const w = createWorld({ t: 112, lengths: { 14: null, 15: 8 } });
  w.video.duration = 118;
  w.ctl.toggle();
  await w.until(() => w.video.ended);
  await w.run(1);
  assert.equal(w.voice().sid, 15);
  ducked(w, 0.16);
  await w.run(4);
  assert.equal(w.voice(), null);
  assert.equal(w.video.volume, 0.8);
  assert.deepEqual([w.video.ended, w.sids()], [true, [15]]);
});

test("video hết lúc câu trước còn đọc dở: đọc nốt câu đó, không dừng chờ, không phát lại video, trả âm lượng", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  w.video.duration = 106;
  await w.until(() => w.video.ended);
  await w.until(() => !w.voice());
  await w.run(2);
  assert.deepEqual([w.video.ended, w.video.currentTime, w.ctl.isHolding(), w.sids()], [true, 106, false, [12]]);
  assert.equal(w.video.volume, 0.8);
});

test("giọng bị dừng từ bên ngoài (vd. phím media): đọc tiếp, không kẹt", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 4 } });
  const audio = w.voice();
  audio.pause();
  await w.run(0.3);
  assert.equal(w.voice(), audio);
  audio.pause();
  w.ctl.tick();
  audio.pause(); // dừng khi `play()` chưa xong → AbortError
  await w.run(0.3);
  assert.deepEqual([w.voice(), w.state(), w.sids()], [audio, "on", [12]]);
});

test("YouTube thay phần tử video: gỡ khỏi phần tử cũ, trả âm lượng, đọc tiếp theo phần tử mới", async () => {
  const w = await speakingWorld(12);
  const old = w.video;
  w.video = new FakeVideo(w, 104);
  w.video._volume = 0.5;
  w.ctl.tick();
  assert.deepEqual([old.volume, old.listenerCount(), w.voice()], [0.8, 0, null]);
  await w.speaking(13);
  ducked(w, 0.1);
});

test("phần tử video bị thay lúc đang chờ: phần tử mới được phát, phần tử cũ thì không", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  await w.until(() => w.ctl.isHolding());
  const old = w.video;
  w.video = new FakeVideo(w, 106);
  w.video.paused = true;
  w.ctl.tick();
  assert.deepEqual([old.paused, w.video.paused, w.ctl.isHolding()], [true, false, false]);
  await w.run(1);
});

test("cùng phần tử video nhưng đổi nguồn (vị trí nhảy không có seeking): chọn lại câu", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 4 } });
  w.video._t = 104.5;
  w.video.emit("loadedmetadata");
  await w.run(0.1);
  assert.equal(w.voice(), null);
  await w.speaking(13);
});

// ------------------------------------------------------------------ Tua video

test("nhấn S lúc đang đọc câu 12: giọng dừng rồi đọc lại từ đầu, không cần request mới", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 4 } });
  await w.run(1);
  const audio = w.voice();
  w.video.currentTime = 100;
  await w.run(0.04); // sự kiện `seeking` đã tới, video còn đang tua
  assert.equal(w.voice(), null);
  await w.run(0.2);
  assert.equal(w.voice(), audio);
  assert.ok(audio.currentTime < 0.3);
  assert.deepEqual(w.sids(), [12, 12]);
  assert.equal(w.requests.filter((sid) => sid === 12).length, 1);
});

test("nhấn S khi giọng câu 12 trễ sang câu 13, hoặc video đang chờ: đọc lại câu 12", async () => {
  const late = (w) => w.until(() => w.video.currentTime >= 105.4);
  const holding = (w) => w.until(() => w.ctl.isHolding());
  for (const reach of [late, holding]) {
    const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
    await reach(w);
    const keys = createShortcuts({ getVideo: () => w.video, getCues: () => CUES, isActive: () => true, isBlocked: () => false,
      getSpeakingStart: () => w.ctl.speakingStart(), cues: C });
    assert.equal(keys.onKeyDown({ code: "KeyS", preventDefault() {}, stopImmediatePropagation() {} }), true);
    await w.run(0.3);
    assert.deepEqual([w.sids(), w.voice().sid, w.video.paused], [[12, 12], 12, false]);
    assert.ok(w.video.currentTime < 100.5);
  }
});

test("speakingStart: null khi không có giọng đang đọc", async () => {
  const w = createWorld();
  assert.equal(w.ctl.speakingStart(), null);
  w.ctl.toggle();
  assert.equal(w.ctl.speakingStart(), null);
  await w.speaking(12);
  assert.equal(w.ctl.speakingStart(), 100);
  w.ctl.toggle();
  assert.equal(w.ctl.speakingStart(), null);
});

test("nhấn S sau khoảng lặng dài: giọng câu vừa đọc vẫn còn, không hỏi lại server", async () => {
  const cues = [{ start: 100, end: 105, vi: "a", sid: 12 }, { start: 200, end: 205, vi: "b", sid: 13 }];
  const w = await speakingWorld(12, { cues });
  await w.run(50);
  w.video.currentTime = 100;
  await w.speaking(12);
  assert.equal(w.requests.filter((sid) => sid === 12).length, 1);
});

test("tua vào giây thứ 5 của câu 30 dài 9 giây: không đọc câu 30, tiếng gốc bình thường tới khi câu 31 được đọc", async () => {
  const cues = [{ start: 100, end: 105, vi: "a", sid: 12 }, { start: 200, end: 209, vi: "b", sid: 30 }, { start: 209, end: 214, vi: "c", sid: 31 }];
  const w = await speakingWorld(12, { cues });
  w.video.currentTime = 205;
  await w.speaking(31);
  assert.deepEqual(w.sids(), [12, 31]);
  close(w.spoken.at(-1).at, 209);
  assert.deepEqual(w.volumeAt(205.1, 208.95), [0.8]);
});

test("tua lúc video đang chờ: bỏ chờ, video phát tiếp từ điểm mới", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  await w.until(() => w.ctl.isHolding());
  w.video.currentTime = 100;
  await w.run(0.5);
  assert.deepEqual([w.video.paused, w.ctl.isHolding(), w.voice().sid], [false, false, 12]);
});

// ------------------------------------------------------------------ Bắt kịp khi câu đọc dài hơn chỗ của nó

test("tăng tốc là đủ: câu 6 giây trong 5 giây → 1,2×, video không dừng", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 6 } });
  close(w.voice().playbackRate, 1.2, 0.02);
  await w.speaking(13);
  close(w.spoken[1].at, 105, 0.1);
  assert.ok(w.history.every((h) => !h.paused));
});

test("phải dừng video: 9,1 giây trong 5 giây → 1,3×, dừng ở 106, khoảng 1 giây sau tự phát và đọc ngay câu 13", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  close(w.voice().playbackRate, 1.3, 1e-9);
  await w.until(() => w.ctl.isHolding());
  close(w.video._t, 106, 0.05);
  assert.equal(w.video.paused, true);
  const from = w.now;
  await w.until(() => !w.ctl.isHolding());
  close((w.now - from) / 1000, 1, 0.15);
  assert.equal(w.video.paused, false);
  assert.equal(w.voice().sid, 13);
  close(w.spoken[1].at, 106, 0.05);
  await w.run(1);
  assert.equal(w.voice().sid, 13);
});

test("người dùng bấm phát lúc đang chờ: video chạy ngay, không dừng lại vì câu đó", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 }, eventDelay: 80 });
  await w.until(() => w.ctl.isHolding());
  await w.run(0.2);
  w.userPlay();
  await w.until(() => w.voice()?.sid !== 12);
  assert.ok(w.video._t > 106.5);
  const holds = w.history.filter((h, i) => h.paused && !w.history[i - 1]?.paused).length;
  assert.equal(holds, 1);
});

test("người dùng dừng video sau khi đã bấm phát lúc chờ: giọng dừng, không tự phát lại", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  await w.until(() => w.ctl.isHolding());
  w.userPlay();
  await w.run(0.2);
  w.userPause();
  await w.run(5);
  assert.deepEqual([w.video.paused, w.voice(), w.ctl.isHolding()], [true, null, false]);
});

test("tra từ lúc đang chờ: giọng dừng, video đứng yên khi hộp mở; đóng hộp thì đọc tiếp phần còn lại, không chờ lại", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  await w.until(() => w.ctl.isHolding());
  const audio = w.voice();
  await w.run(0.2);
  w.userPaused = true; // từ đây là hộp tra từ giữ video
  w.ctl.pauseForLookup();
  const at = audio.currentTime;
  assert.deepEqual([w.ctl.isHolding(), w.voice()], [false, null]);
  await w.run(10);
  assert.deepEqual([w.video.paused, audio.currentTime], [true, at]);
  w.userPlay();
  await w.run(0.3);
  assert.equal(w.voice(), audio);
  assert.ok(audio.currentTime > at);
  assert.equal(w.video.paused, false);
  await w.run(1.5);
  // đọc xong câu 12 thì câu 13 đã trễ quá 1,5 giây nên bị bỏ qua (D157), video không dừng lại lần nữa
  assert.deepEqual([w.voice(), w.sids(), w.video.paused, w.video.volume], [null, [12], false, 0.8]);
});

test("tra từ lúc đang đọc bình thường: đọc tiếp khi đóng hộp và vẫn được dừng chờ như thường", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  w.ctl.pauseForLookup();
  w.userPause();
  assert.equal(w.voice(), null);
  await w.run(2);
  w.userPlay();
  await w.until(() => w.ctl.isHolding());
  assert.deepEqual(w.sids(), [12]);
  await w.speaking(13);
});

test("giọng không chạy tiếp lúc đang chờ: quá thời lượng còn lại cộng 2 giây thì bỏ câu, video phát", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  await w.until(() => w.ctl.isHolding());
  const from = w.now;
  w.voice().stalled = true;
  await w.until(() => !w.ctl.isHolding());
  close((w.now - from) / 1000, 3, 0.15);
  assert.equal(w.video.paused, false);
  assert.equal(w.voice().sid, 13);
});

test("đổi tốc độ lúc đang chờ: hạn chờ tính lại, giọng vẫn đọc hết", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  const audio = w.voice();
  await w.until(() => w.ctl.isHolding());
  w.video.playbackRate = 0.25;
  await w.until(() => !w.ctl.isHolding());
  assert.equal(audio.currentTime, 9.1);
});

test("giọng không bắt đầu được (play không xong): không dừng video, bỏ câu và đọc câu sau", async () => {
  const w = createWorld({ lengths: { 12: 9.1 } });
  w.stuck = new Set([12]);
  w.ctl.toggle();
  await w.speaking(13);
  assert.ok(w.history.every((h) => !h.paused));
  close(w.spoken.at(-1).at, 105);
});

test("câu kế tiếp hoá ra không có lời lúc đang đọc: câu trước không dừng video vì nó", async () => {
  const w = await speakingWorld(13, { t: 104, lengths: { 13: 8, 14: null }, latency: (sid) => (sid === 14 ? 4000 : 100) });
  close(w.voice().playbackRate, 1.3, 0.05); // lúc bắt đầu chưa biết câu 14 không có lời
  await w.run(10);
  assert.ok(w.history.every((h) => !h.paused));
});

test("câu rất ngắn dồn dập: vẫn đọc lần lượt, chờ khi cần, video luôn chạy lại", async () => {
  const w = await speakingWorld(undefined, { cues: makeCues(12, 0.6, 100), lengths: Object.fromEntries(makeCues(12).map((c) => [c.sid, 1.5])) });
  await w.run(25);
  const sids = w.sids();
  assert.deepEqual(sids, [...sids].sort((a, b) => a - b));
  assert.equal(new Set(sids).size, sids.length);
  assert.ok(sids.length >= 10, `${sids}`);
  assert.equal(w.video.paused, false);
});

// ------------------------------------------------------------------ Giảm tiếng gốc (D159)

test("mức mặc định: âm lượng 80% → tiếng gốc 16%, giọng 80%; đọc xong trở lại 80%", async () => {
  const w = await speakingWorld(12);
  ducked(w, 0.16);
  assert.equal(w.voice().volume, 0.8);
  assert.equal(w.spoken[0].volume, 0.8);
  assert.deepEqual(w.volumeAt(98, 99.98), [0.8]); // không giảm trước câu đầu tiên
  await w.until(() => !w.voice());
  await w.run(0.05);
  assert.equal(w.video.volume, 0.8);
});

test("giữa hai câu: cách ≤ 1,5 giây và đã có giọng thì giữ mức giảm; xa hơn hoặc chưa có giọng thì trả lại", async () => {
  const cues = makeCues(3, 5, 100);
  const kept = await speakingWorld(1, { cues, lengths: { 0: 4 } });
  assert.deepEqual(kept.volumeAt(100.05, 105), [0.16]);
  const far = await speakingWorld(1, { cues, lengths: { 0: 3 } });
  assert.deepEqual(far.volumeAt(103.1, 104.95), [0.8]);
  const missing = createWorld({ cues, lengths: { 0: 4 }, latency: (sid) => (sid === 1 ? 60000 : 100) });
  missing.ctl.toggle();
  await missing.until(() => missing.video._t > 106);
  assert.deepEqual(missing.volumeAt(104.1, 106), [0.8]);
});

test("kéo âm lượng YouTube từ 80% xuống 50% lúc đang đọc: giọng 50%, tiếng gốc 10%, đọc xong về 50%", async () => {
  const w = await speakingWorld(12);
  for (const v of [0.7, 0.6, 0.5]) {
    w.video.volume = v;
    await w.run(0.05);
  }
  ducked(w, 0.1);
  assert.equal(w.voice().volume, 0.5);
  await w.until(() => !w.voice());
  await w.run(0.05);
  assert.equal(w.video.volume, 0.5);
});

test("đổi âm lượng rồi tắt ngay, trước khi sự kiện tới: giữ giá trị của YouTube", async () => {
  const w = await speakingWorld(12);
  w.video.volume = 0.5;
  w.ctl.toggle();
  assert.equal(w.video.volume, 0.5);
  await w.run(0.2);
  assert.equal(w.video.volume, 0.5);
});

for (const [name, duck, volume] of [["về đúng mức đang giảm (16%)", 20, 0.16], ["về 0 khi mức tiếng gốc là 0%", 0, 0]]) {
  test(`YouTube đổi âm lượng ${name}: giọng theo giá trị mới, tắt thì giữ giá trị mới`, async () => {
    const w = await speakingWorld(12, { duck });
    w.video.volume = volume;
    await w.run(0.05);
    assert.equal(w.voice().volume, volume);
    ducked(w, volume * duck / 100);
    w.ctl.toggle();
    assert.equal(w.video.volume, volume);
  });
}

test("tắt tiếng lúc đang đọc: giọng cũng im, bật lại thì nghe được cả hai", async () => {
  const w = await speakingWorld(12);
  w.video.muted = true;
  await w.run(0.05);
  assert.equal(w.voice().muted, true);
  w.video.muted = false;
  await w.run(0.05);
  assert.equal(w.voice().muted, false);
  ducked(w, 0.16);
});

test("kéo mức tiếng gốc về 0% lúc đang đọc: im ngay; đọc xong vẫn trở lại 80%", async () => {
  const w = await speakingWorld(12);
  w.duck = 0;
  w.ctl.settingsChanged();
  ducked(w, 0);
  assert.equal(w.voice().volume, 0.8);
  w.duck = 100;
  w.ctl.settingsChanged();
  assert.equal(w.video.volume, 0.8);
  w.duck = 0;
  w.ctl.settingsChanged();
  await w.until(() => !w.voice());
  await w.run(0.05);
  assert.equal(w.video.volume, 0.8);
});

// ------------------------------------------------------------------ Chỉ tạo giọng quanh chỗ đang nghe

test("bỏ dở video 60 phút ở phút thứ 5: không câu nào sau phút thứ 6 được gửi, giọng cũ được thu hồi", async () => {
  const w = await speakingWorld(undefined, { cues: makeCues(600, 6), t: 0 });
  await w.run(150);
  const live = w.made.length - w.revoked.length;
  assert.ok(live <= 20, `${live} giọng còn giữ`);
  await w.run(150);
  w.ctl.toggle();
  await w.run(5);
  assert.ok(Math.max(...w.requests) <= 60); // câu 60 bắt đầu ở giây 360
  assert.equal(new Set(w.requests).size, w.requests.length);
  assert.deepEqual(w.sids(), Array.from({ length: 50 }, (_, i) => i));
});

test("câu chưa tạo kịp: bỏ câu 20, tiếng gốc bình thường, video không dừng, câu 21 đọc đúng lúc", async () => {
  const cues = makeCues(4, 5, 100).map((c) => ({ ...c, sid: c.sid + 19 }));
  const w = createWorld({ cues, latency: (sid) => (sid === 20 ? 9000 : 100) }); // câu 20 về ở giây 107
  w.ctl.toggle();
  await w.speaking(21);
  assert.deepEqual(w.sids(), [19, 21]);
  close(w.spoken.at(-1).at, 110);
  assert.deepEqual(w.volumeAt(105, 109.9), [0.8]);
  assert.ok(w.history.every((h) => !h.paused));
});

test("giọng về trong 1,5 giây đầu câu thì vẫn đọc", async () => {
  const w = createWorld({ latency: (sid) => (sid === 12 ? 3000 : 100) });
  w.ctl.toggle();
  await w.speaking(12);
  close(w.spoken[0].at, 101, 0.06);
});

// ------------------------------------------------------------------ Báo lỗi voice sub

const FATAL_CASES = [
  ["no_key", { kind: "http", status: 400, code: "no_key" }, [/Google Cloud/, /tab "Dịch vụ AI"/, /GOOGLE_TTS_API_KEY/, /server\/\.env/]],
  ["invalid_key", { kind: "http", status: 502, code: "invalid_key" }, [/sai hoặc đã bị thu hồi/, /tab "Dịch vụ AI"/, /GOOGLE_TTS_API_KEY/]],
  ["api_disabled", { kind: "http", status: 502, code: "api_disabled" }, [/chưa bật Cloud Text-to-Speech API/]],
  ["no_credit", { kind: "http", status: 502, code: "no_credit" }, [/thanh toán/, /Billing/]],
  ["extension_id_missing", { kind: "http", status: 403, code: "extension_id_missing" }, [/VIETSUB_EXTENSION_ID/, /tab "Dịch vụ AI"/]],
  ["forbidden_origin", { kind: "http", status: 403, code: "forbidden_origin" }, [/VIETSUB_EXTENSION_ID/, /từ chối/]],
  ["server không chạy", { kind: "unreachable" }, [/Không kết nối được server/, /uv run vietsub serve/]],
  ["mất extension", { kind: "extension" }, [/tải lại trang/]],
];

for (const [name, error, patterns] of FATAL_CASES) {
  test(`${name}: tắt ngay với một thông báo đúng cách sửa, không lộ chữ của lỗi gốc`, async () => {
    const w = createWorld({ lengths: Object.fromEntries(CUES.map((c) => [c.sid, { error: { ...error, message: "test-google-SECRET123" } }])) });
    w.ctl.toggle();
    await w.run(5);
    assert.equal(w.state(), "off");
    assert.equal(w.notices.length, 1);
    for (const re of [/^Voice sub đã tắt\. /, ...patterns]) assert.match(w.notices[0], re);
    assert.doesNotMatch(w.notices[0], /SECRET|vietsub-youtube|undefined/);
    assert.equal(w.requests.length, 3); // các request đã gửi cùng lúc, không gửi thêm
    assert.equal(w.video.volume, 0.8);
  });
}

test("server tắt giữa chừng lúc đang đọc hoặc đang chờ: tắt, trả âm lượng, video vẫn phát", async () => {
  for (const holding of [false, true]) {
    const cues = [...CUES, { start: 163, end: 168, vi: "x", sid: 60 }, { start: 165.5, end: 168, vi: "x", sid: 61 }];
    const w = createWorld({ cues, lengths: { 12: 9.1, 60: { error: { kind: "unreachable" } }, 61: { error: { kind: "unreachable" } } },
      latency: (sid) => (sid === 61 ? 1200 : 100), t: 99 });
    if (!holding) w.latency = 100;
    else w.lengths[60] = 2; // câu 61 hỏi ở giây 105,5, lỗi về lúc video đang chờ ở giây 106
    w.ctl.toggle();
    await w.speaking(12);
    if (holding) await w.until(() => w.ctl.isHolding());
    await w.until(() => w.state() === "off");
    assert.match(w.notices[0], /uv run vietsub serve/);
    assert.deepEqual([w.video.paused, w.video.volume, w.voice()], [false, 0.8, null]);
    assert.deepEqual(w.sids(), [12]);
    await w.run(1);
  }
});

test("lỗi tạm thời một câu: bỏ câu 20, vẫn bật, câu 21 được đọc; phát tiếp không tự thử lại, tua thì thử lại", async () => {
  const cues = makeCues(4, 5, 100).map((c) => ({ ...c, sid: c.sid + 19 }));
  const w = createWorld({ cues, lengths: { 20: { error: { kind: "http", status: 504, code: "timeout" } } } });
  w.ctl.toggle();
  await w.speaking(21);
  assert.deepEqual([w.sids(), w.state(), w.notices], [[19, 21], "on", []]);
  assert.equal(w.requests.filter((s) => s === 20).length, 1);
  w.lengths = {};
  w.video.currentTime = 105;
  await w.speaking(20);
  assert.equal(w.requests.filter((s) => s === 20).length, 2);
});

const TRANSIENT_CASES = [
  ["rate_limit", { error: { kind: "http", status: 429, code: "rate_limit" } }, /giới hạn tốc độ/],
  ["timeout", { error: { kind: "http", status: 504, code: "timeout" } }, /không trả lời kịp/],
  ["extension chờ quá 45 giây", { error: { kind: "unreachable", code: "timeout" } }, /không trả lời kịp/],
  ["bad_response", { error: { kind: "http", status: 502, code: "bad_response" } }, /không đúng dạng/],
  ["404", { error: { kind: "http", status: 404 } }, /tải lại trang/],
  ["500", { error: { kind: "http", status: 500 } }, /HTTP 500/],
  ["file giọng hỏng", "hỏng", /không phát được file giọng/],
  ["thời lượng vô hạn", "Infinity", /không phát được file giọng/],
];

for (const [name, length, pattern] of TRANSIENT_CASES) {
  test(`${name}: hai câu lỗi vẫn bật, câu lỗi thứ ba liên tiếp thì tắt kèm lý do`, async () => {
    const cues = makeCues(6, 5, 100);
    const two = createWorld({ cues, lengths: { 0: length, 1: length, 3: length, 4: length } });
    two.ctl.toggle();
    await two.run(20);
    assert.deepEqual([two.state(), two.notices, two.sids()], ["on", [], [2]]);
    const three = createWorld({ cues, lengths: { 1: length, 2: length, 3: length }, latency: (sid) => 100 + sid * 400 });
    three.ctl.toggle();
    await three.until(() => three.state() === "off");
    assert.equal(three.notices.length, 1);
    assert.match(three.notices[0], /^Voice sub đã tắt\. Ba câu liên tiếp/);
    assert.match(three.notices[0], pattern);
    await three.run(3);
    assert.equal(three.video.volume, 0.8);
  });
}

test("câu duy nhất trong tầm bị lỗi: không kẹt ở đang chuẩn bị", async () => {
  const w = createWorld({ cues: makeCues(1, 5, 100), lengths: { 0: "hỏng" } });
  w.ctl.toggle();
  await w.run(1);
  assert.equal(w.state(), "on");
});

test("giọng hỏng giữa câu lúc video đang chờ: bỏ câu, video phát tiếp", async () => {
  const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
  await w.until(() => w.ctl.isHolding());
  w.voice().emit("error");
  await w.run(0.2);
  assert.deepEqual([w.video.paused, w.voice().sid, w.state()], [false, 13, "on"]);
});

test("trình duyệt chặn phát giọng: tắt kèm thông báo", async () => {
  const w = createWorld();
  w.blockPlay = true;
  w.ctl.toggle();
  await w.run(4);
  assert.equal(w.state(), "off");
  assert.match(w.notices[0], /Trình duyệt chặn/);
  assert.equal(w.video.volume, 0.8);
});

test("send ném lỗi: coi như mất liên lạc với extension", async () => {
  for (const send of [() => { throw new Error("x"); }, () => Promise.reject(new Error("x"))]) {
    const w = createWorld({ deps: { send } });
    w.ctl.toggle();
    await w.run(0.1);
    assert.equal(w.state(), "off");
    assert.match(w.notices[0], /Không liên lạc được với extension/);
  }
});

test("tắt, đổi video, đổi cue lúc video đang chờ: bỏ chờ và video phát lại", async () => {
  const exits = {
    toggle: (w) => w.ctl.toggle(),
    setVideo: (w) => w.ctl.setVideo(OTHER, CUES),
    clearVideo: (w) => w.ctl.clearVideo(),
    cues: (w) => w.ctl.setVideo(VIDEO, [...CUES]),
    ad: (w) => { w.ad = true; w.ctl.tick(); },
  };
  for (const [name, exit] of Object.entries(exits)) {
    const w = await speakingWorld(12, { lengths: { 12: 9.1 } });
    await w.until(() => w.ctl.isHolding());
    exit(w);
    assert.deepEqual([w.video.paused, w.ctl.isHolding(), w.voice(), w.video.volume], [false, false, null, 0.8], name);
    await w.run(0.5);
  }
});

test("thao tác ngẫu nhiên (hạt giống cố định): không có hai giọng, không kẹt, âm lượng luôn trả đúng", async () => {
  for (let seed = 1; seed <= 25; seed += 1) {
    let x = seed;
    const random = () => (x = (x * 48271) % 2147483647) / 2147483647;
    const pick = (list) => list[Math.floor(random() * list.length)];
    const cues = makeCues(80, 3);
    const w = createWorld({ cues, t: 0, eventDelay: pick([10, 40, 150]), latency: () => 50 + random() * 2500,
      lengths: Object.fromEntries(cues.map((c) => [c.sid, pick([1, 2, 3.5, 5, 7, null, "hỏng"])])) });
    let volume = 0.8;
    const actions = {
      pause: () => w.userPause(),
      play: () => w.userPlay(),
      seek: () => { w.video.currentTime = random() * 150; },
      volume: () => { volume = pick([0, 0.06, 0.3, 0.55, 0.9]); w.video.volume = volume; },
      rate: () => { w.video.playbackRate = pick([0.75, 1, 1.5, 2]); },
      duck: () => { w.duck = pick([0, 20, 100]); w.ctl.settingsChanged(); },
      ad: () => { w.ad = !w.ad; w.ctl.tick(); },
      lookup: () => { if (!w.video.paused || w.ctl.isHolding()) { w.ctl.pauseForLookup(); w.userPause(); } },
      cues: () => w.ctl.setVideo(VIDEO, [...cues]),
      toggle: () => w.ctl.toggle(),
    };
    for (let i = 0; i < 60; i += 1) {
      if (w.state() === "off") w.ctl.toggle();
      actions[pick(Object.keys(actions))]();
      await w.run(pick([0.02, 0.3, 1, 4]));
    }
    w.ad = false;
    w.userPlay();
    if (w.state() === "off") w.ctl.toggle();
    w.lengths = {};
    w.video.currentTime = 160;
    const before = w.spoken.length;
    await w.run(20);
    assert.ok(w.spoken.length > before, `hạt giống ${seed}: không còn câu nào được đọc`);
    w.ctl.toggle();
    assert.equal(w.video.volume, volume, `hạt giống ${seed}`);
    await w.run(3);
  }
});

test("mặc định của trình duyệt: base64 thành blob URL đúng kiểu, thu hồi khi tắt", async () => {
  const made = [];
  const revoked = [];
  const { createObjectURL, revokeObjectURL } = URL;
  URL.createObjectURL = (blob) => { made.push(blob); return "blob:12:2"; };
  URL.revokeObjectURL = (url) => revoked.push(url);
  try {
    const w = createWorld({ cues: CUES.slice(0, 3), deps: {
      makeUrl: undefined, revokeUrl: undefined,
      send: async () => ({ ok: true, result: { mime: "audio/ogg", audio: btoa("OggS\u00ff"), usage: { chars: 5, cost_usd: 0 } } }),
    } });
    w.check = w.checkOneVoice; // URL không đi qua bản giả của world
    w.ctl.toggle();
    await w.speaking(12);
    w.ctl.toggle();
    assert.equal(made[0].type, "audio/ogg");
    assert.deepEqual([...new Uint8Array(await made[0].arrayBuffer())], [79, 103, 103, 83, 255]);
    assert.deepEqual(revoked, ["blob:12:2"]);
  } finally {
    Object.assign(URL, { createObjectURL, revokeObjectURL });
  }
});
