// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const {
  findCueIndex,
  buildGlossaryMap,
  termLines,
  normalizeSettings,
  videoIdFromUrl,
  DEFAULT_SETTINGS,
} = require("../cues.js");

const cues = [
  { id: 1, start: 1.0, end: 3.0 },
  { id: 2, start: 3.0, end: 5.5 }, // nối liền cue 1
  { id: 3, start: 7.0, end: 9.0 }, // khoảng lặng 5.5–7.0
  { id: 4, start: 600.0, end: 603.2 },
];

test("findCueIndex: thời điểm nằm trong cue", () => {
  assert.equal(findCueIndex(cues, 1.0), 0);
  assert.equal(findCueIndex(cues, 2.999), 0);
  assert.equal(findCueIndex(cues, 8.0), 2);
  assert.equal(findCueIndex(cues, 601.5), 3);
});

test("findCueIndex: ranh giới hai cue liền nhau thuộc cue sau (end loại trừ)", () => {
  assert.equal(findCueIndex(cues, 3.0), 1);
});

test("findCueIndex: khoảng lặng, trước cue đầu, sau cue cuối → -1", () => {
  assert.equal(findCueIndex(cues, 6.0), -1);
  assert.equal(findCueIndex(cues, 5.5), -1);
  assert.equal(findCueIndex(cues, 0.5), -1);
  assert.equal(findCueIndex(cues, 603.2), -1);
  assert.equal(findCueIndex(cues, 4000), -1);
});

test("findCueIndex: tua tới 10:00 (600 s) tìm đúng cue, không phụ thuộc cue trước đó", () => {
  assert.equal(findCueIndex(cues, 600), 3);
});

test("findCueIndex: đầu vào rỗng/sai → -1", () => {
  assert.equal(findCueIndex([], 1), -1);
  assert.equal(findCueIndex(null, 1), -1);
  assert.equal(findCueIndex(cues, NaN), -1);
});

test("findCueIndex: khớp tìm tuyến tính trên 5000 cue ngẫu nhiên", () => {
  const many = [];
  let t = 0;
  for (let i = 0; i < 5000; i++) {
    t += Math.random() * 2; // có khoảng lặng ngẫu nhiên
    const len = 0.5 + Math.random() * 4;
    many.push({ start: t, end: t + len });
    t += len;
  }
  const linear = (x) => many.findIndex((c) => c.start <= x && x < c.end);
  for (let k = 0; k < 2000; k++) {
    const x = Math.random() * (t + 5) - 2;
    assert.equal(findCueIndex(many, x), linear(x), `t=${x}`);
  }
});

test("termLines: theo thứ tự terms của cue, tra glossary không phân biệt hoa thường", () => {
  const map = buildGlossaryMap([
    { en: "loss", vi: "hàm mất mát" },
    { en: "gradient descent", vi: "phương pháp giảm dần độ dốc" },
  ]);
  assert.deepEqual(termLines({ terms: ["loss", "Gradient Descent"] }, map), [
    { en: "loss", vi: "hàm mất mát" },
    { en: "gradient descent", vi: "phương pháp giảm dần độ dốc" },
  ]);
});

test("termLines: cue không có thuật ngữ → rỗng; thuật ngữ thiếu trong glossary hoặc trùng bị bỏ", () => {
  const map = buildGlossaryMap([{ en: "loss", vi: "hàm mất mát" }]);
  assert.deepEqual(termLines({ terms: [] }, map), []);
  assert.deepEqual(termLines({}, map), []);
  assert.deepEqual(termLines({ terms: ["unknown", "loss", "LOSS"] }, map), [{ en: "loss", vi: "hàm mất mát" }]);
});

test("normalizeSettings: thiếu/sai → mặc định, hợp lệ → giữ", () => {
  assert.deepEqual(normalizeSettings(undefined), DEFAULT_SETTINGS);
  assert.deepEqual(normalizeSettings({ mode: "fr", fontScale: 13, showTerms: "yes" }), DEFAULT_SETTINGS);
  assert.deepEqual(normalizeSettings({ mode: "vi", fontScale: 150, showTerms: false, hideNative: false }), {
    mode: "vi",
    fontScale: 150,
    showTerms: false,
    hideNative: false,
  });
});

test("videoIdFromUrl: trang xem video có/không tham số khác; trang khác → null", () => {
  assert.equal(videoIdFromUrl("https://www.youtube.com/watch?v=6FkRvTtUc-o"), "6FkRvTtUc-o");
  assert.equal(videoIdFromUrl("https://www.youtube.com/watch?v=6FkRvTtUc-o&t=30s&list=PL1"), "6FkRvTtUc-o");
  assert.equal(videoIdFromUrl("https://www.youtube.com/"), null);
  assert.equal(videoIdFromUrl("https://www.youtube.com/results?search_query=x"), null);
  assert.equal(videoIdFromUrl("https://www.youtube.com/shorts/6FkRvTtUc-o"), null);
  assert.equal(videoIdFromUrl("https://www.youtube.com/watch?v=bad"), null);
  assert.equal(videoIdFromUrl("not a url"), null);
});
