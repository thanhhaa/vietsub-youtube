// Chạy: cd extension && node --test
// add-sentence-shortcuts 3.1 (D136): bộ nghe phím A/S/D với sự kiện và video giả.
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../cues.js");
const { create, isTypingTarget } = require("../shortcuts.js");

// 3 câu: câu 1 [10, 14) một cue; câu 2 [20, 26) ba cue; câu 3 [30, 33) một cue.
const CUES = [
  { start: 10, end: 14, en: "One.", vi: "Một.", sid: 1 },
  { start: 20, end: 22, en: "Two a", vi: "Hai a", sid: 2 },
  { start: 22, end: 24, en: "two b", vi: "hai b", sid: 2 },
  { start: 24, end: 26, en: "two c.", vi: "hai c.", sid: 2 },
  { start: 30, end: 33, en: "Three.", vi: "Ba.", sid: 3 },
];

function fakeVideo(t, paused = true) {
  return {
    currentTime: t,
    paused,
    plays: 0,
    play() {
      this.plays += 1;
      this.paused = false;
      return Promise.resolve();
    },
  };
}

function key(code, extra = {}) {
  return {
    code,
    key: code.replace(/^Key/, "").toLowerCase(),
    keyCode: 0,
    ctrlKey: false,
    metaKey: false,
    altKey: false,
    shiftKey: false,
    isComposing: false,
    repeat: false,
    prevented: false,
    stopped: false,
    preventDefault() {
      this.prevented = true;
    },
    stopImmediatePropagation() {
      this.stopped = true;
    },
    composedPath: () => [],
    ...extra,
  };
}

function setup({ t = 23, active = true, blocked = false, cues = CUES, video, speaking } = {}) {
  const v = video === undefined ? fakeVideo(t) : video;
  const flags = { active, blocked };
  const sc = create({
    getVideo: () => v,
    getCues: () => cues,
    isActive: () => flags.active,
    isBlocked: () => flags.blocked,
    ...(speaking === undefined ? {} : { getSpeakingStart: () => speaking }),
    cues: C,
  });
  return { sc, v, flags };
}

const untouched = (e) => !e.prevented && !e.stopped;
const swallowed = (e) => e.prevented && e.stopped;

test("A/S/D tua đúng đầu câu, gọi play(), chặn sự kiện", () => {
  for (const [code, t, want] of [["KeyS", 25, 20], ["KeyA", 22, 10], ["KeyA", 25, 20], ["KeyD", 25, 30]]) {
    const { sc, v } = setup({ t }); // câu 2 bắt đầu ở 20 s; A quá 3 s → đầu câu 2 (D137)
    const e = key(code);
    assert.equal(sc.onKeyDown(e), true, code);
    assert.equal(v.currentTime, want, code);
    assert.equal(v.plays, 1, code);
    assert.ok(swallowed(e), code);
  }
});

test("Scenario \"Đang dừng rồi nghe lại\": video đang dừng → phát từ đầu câu", () => {
  const { sc, v } = setup({ t: 23 });
  assert.equal(v.paused, true);
  sc.onKeyDown(key("KeyS"));
  assert.equal(v.currentTime, 20);
  assert.equal(v.paused, false);
});

test("play() bị từ chối không ném lỗi ra ngoài", async () => {
  const v = fakeVideo(23);
  v.play = () => Promise.reject(new Error("NotAllowedError"));
  const { sc } = setup({ video: v });
  assert.equal(sc.onKeyDown(key("KeyS")), true);
  await new Promise((r) => setImmediate(r));
  assert.equal(v.currentTime, 20);
});

test("Có Ctrl/⌘/Alt/Shift → không xử lý, không đụng sự kiện", () => {
  for (const mod of ["ctrlKey", "metaKey", "altKey", "shiftKey"]) {
    const { sc, v } = setup();
    const e = key("KeyA", { [mod]: true });
    assert.equal(sc.onKeyDown(e), false, mod);
    assert.equal(v.currentTime, 23, mod);
    assert.equal(v.plays, 0, mod);
    assert.ok(untouched(e), mod);
  }
});

test("Bộ gõ đang ghép chữ (isComposing, keyCode 229) → bỏ qua", () => {
  for (const extra of [{ isComposing: true }, { keyCode: 229 }]) {
    const { sc, v } = setup();
    const e = key("KeyS", extra);
    assert.equal(sc.onKeyDown(e), false);
    assert.equal(v.currentTime, 23);
    assert.ok(untouched(e));
  }
});

test("isActive() = false (Vietsub tắt / quảng cáo) hoặc isBlocked() = true → bỏ qua", () => {
  for (const opts of [{ active: false }, { blocked: true }]) {
    const { sc, v } = setup(opts);
    const e = key("KeyD");
    assert.equal(sc.onKeyDown(e), false, JSON.stringify(opts));
    assert.equal(v.currentTime, 23);
    assert.equal(v.plays, 0);
    assert.ok(untouched(e));
  }
});

test("Phím khác (J, K, L, ←, →, Space, F) → bỏ qua, không đụng sự kiện", () => {
  for (const code of ["KeyJ", "KeyK", "KeyL", "ArrowLeft", "ArrowRight", "Space", "KeyF", "KeyW"]) {
    const { sc, v } = setup();
    const e = key(code);
    assert.equal(sc.onKeyDown(e), false, code);
    assert.equal(v.currentTime, 23, code);
    assert.ok(untouched(e), code);
  }
});

test("Theo e.code, không theo e.key: Caps Lock (key \"A\") vẫn là A; key \"a\" ở vị trí khác không phải A", () => {
  const { sc, v } = setup({ t: 22 });
  assert.equal(sc.onKeyDown(key("KeyA", { key: "A" })), true);
  assert.equal(v.currentTime, 10);
  const other = setup({ t: 25 });
  assert.equal(other.sc.onKeyDown(key("KeyQ", { key: "a" })), false);
  assert.equal(other.v.currentTime, 25);
});

test("Giữ phím (repeat) → chặn sự kiện nhưng không tua", () => {
  const { sc, v } = setup({ t: 25 });
  const e = key("KeyA", { repeat: true });
  assert.equal(sc.onKeyDown(e), true);
  assert.ok(swallowed(e));
  assert.equal(v.currentTime, 25);
  assert.equal(v.plays, 0);
});

test("Không có đích (D ở câu cuối, A/S trước cue đầu, không có video/cue) → không đụng sự kiện", () => {
  const cases = [
    [{ t: 31 }, "KeyD"],
    [{ t: 2 }, "KeyA"],
    [{ t: 2 }, "KeyS"],
    [{ t: 23, cues: [] }, "KeyS"],
    [{ video: null }, "KeyS"],
  ];
  for (const [opts, code] of cases) {
    const { sc } = setup(opts);
    const e = key(code);
    assert.equal(sc.onKeyDown(e), false, JSON.stringify([opts, code]));
    assert.ok(untouched(e));
  }
  const before = setup({ t: 2 });
  assert.equal(before.sc.onKeyDown(key("KeyD")), true);
  assert.equal(before.v.currentTime, 10);
});

test("Nhấn A liên tiếp với video tua sớm 0,01 s → lùi từng câu", () => {
  const { sc, v } = setup({ t: 31 });
  const got = [];
  for (let i = 0; i < 3; i += 1) {
    sc.onKeyDown(key("KeyA"));
    got.push(v.currentTime);
    v.currentTime -= 0.01; // trình duyệt tua tới hơi sớm hơn start
  }
  assert.deepEqual(got, [20, 10, 10]);
});

test("Nhóm câu tính lại khi mảng cue đổi (phụ đề tải lại)", () => {
  let cues = CUES;
  const v = fakeVideo(25);
  const sc = create({ getVideo: () => v, getCues: () => cues, isActive: () => true, isBlocked: () => false, cues: C });
  sc.onKeyDown(key("KeyS"));
  assert.equal(v.currentTime, 20);
  cues = CUES.map((c, i) => ({ ...c, sid: i + 1 })); // mỗi cue một câu
  v.currentTime = 25;
  sc.onKeyDown(key("KeyS"));
  assert.equal(v.currentTime, 24);
});

// ---------------------------------------------------------------- isTypingTarget

const node = (tagName, extra = {}) => ({ nodeType: 1, tagName, isContentEditable: false, ...extra });
const withPath = (...path) => ({ composedPath: () => path });
const DOC = { nodeType: 9 };
const WIN = {};

test("isTypingTarget: input/textarea/select, contenteditable (ô bình luận YouTube) → true", () => {
  for (const n of [node("INPUT"), node("textarea"), node("SELECT"), node("DIV", { isContentEditable: true })]) {
    assert.equal(isTypingTarget(withPath(n, node("BODY"), DOC, WIN)), true, n.tagName);
  }
});

test("isTypingTarget: phần tử trong bảng Kiểm tra / hộp tra từ → true; phần tử thường → false", () => {
  const host = node("DIV");
  const lookup = node("DIV");
  assert.equal(isTypingTarget(withPath(node("BUTTON"), host, node("BODY"), DOC, WIN), [lookup, host]), true);
  assert.equal(isTypingTarget(withPath(node("SPAN"), lookup, DOC), [lookup, null]), true);
  assert.equal(isTypingTarget(withPath(node("VIDEO"), node("DIV"), node("BODY"), DOC, WIN), [lookup, null]), false);
  assert.equal(isTypingTarget(withPath(node("BODY"), DOC, WIN)), false);
});

test("Voice sub đang đọc câu 2 mà video đã sang câu 3: S về câu 2; A, D theo vị trí video; không đọc thì S như cũ", () => {
  for (const [code, speaking, want] of [["KeyS", 20, 20], ["KeyA", 20, 20], ["KeyS", null, 30]]) {
    const { sc, v } = setup({ t: 30.8, speaking });
    assert.equal(sc.onKeyDown(key(code)), true);
    assert.equal(v.currentTime, want, `${code} ${speaking}`);
  }
  const { sc, v } = setup({ t: 25, speaking: 10 });
  sc.onKeyDown(key("KeyD"));
  assert.equal(v.currentTime, 30);
});
