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
  STAGE_LABELS,
  parseSrt,
  mergeTracks,
  splitTrack,
  planSrtApply,
  saveWithRetry,
} = require("../cues.js");
const fs = require("node:fs");
const path = require("node:path");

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
    bottomOffset: 4,
    bgOpacity: 75,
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


// ---------------------------------------------------------------- improve-extension-ux 2.1 (D43)

test("normalizeSettings: thiếu khoá vị trí/độ mờ → mặc định", () => {
  const s = normalizeSettings({ mode: "vi" });
  assert.equal(s.bottomOffset, 4);
  assert.equal(s.bgOpacity, 75);
  assert.equal(DEFAULT_SETTINGS.bottomOffset, 4);
  assert.equal(DEFAULT_SETTINGS.bgOpacity, 75);
});

test("normalizeSettings: kẹp bottomOffset 2–40 (số nguyên), giá trị không phải số → mặc định", () => {
  assert.equal(normalizeSettings({ bottomOffset: 99 }).bottomOffset, 40);
  assert.equal(normalizeSettings({ bottomOffset: -1 }).bottomOffset, 2);
  assert.equal(normalizeSettings({ bottomOffset: "abc" }).bottomOffset, 4);
  assert.equal(normalizeSettings({ bottomOffset: "30" }).bottomOffset, 4);
  assert.equal(normalizeSettings({ bottomOffset: NaN }).bottomOffset, 4);
  assert.equal(normalizeSettings({ bottomOffset: 12.6 }).bottomOffset, 13);
  assert.equal(normalizeSettings({ bottomOffset: 30 }).bottomOffset, 30);
});

test("normalizeSettings: bgOpacity kẹp 0–100, làm tròn bội 5", () => {
  assert.equal(normalizeSettings({ bgOpacity: 42 }).bgOpacity, 40);
  assert.equal(normalizeSettings({ bgOpacity: 43 }).bgOpacity, 45);
  assert.equal(normalizeSettings({ bgOpacity: 0 }).bgOpacity, 0);
  assert.equal(normalizeSettings({ bgOpacity: 140 }).bgOpacity, 100);
  assert.equal(normalizeSettings({ bgOpacity: -3 }).bgOpacity, 0);
  assert.equal(normalizeSettings({ bgOpacity: null }).bgOpacity, 75);
});

test("STAGE_LABELS dùng chung từ cues.js", () => {
  assert.equal(STAGE_LABELS.translation, "dịch");
  assert.equal(STAGE_LABELS.cues, "chia cue");
});

// ---------------------------------------------------------------- 2.2 parseSrt (D41)

const FIX = path.join(__dirname, "fixtures");
// pipeline_*.srt: 60 cue đầu của video 6FkRvTtUc-o (MIT OCW), sinh bằng server/vietsub/srt.py
// (`to_srt`, có xuống dòng theo `wrap`); pipeline_cues.json là cue gốc tương ứng.
const pipelineCues = JSON.parse(fs.readFileSync(path.join(FIX, "pipeline_cues.json"), "utf8"));

test("parseSrt: file do pipeline xuất ra — đủ cue, đúng thời gian và nội dung", () => {
  for (const lang of ["en", "vi"]) {
    const { cues, skipped } = parseSrt(fs.readFileSync(path.join(FIX, `pipeline_${lang}.srt`), "utf8"));
    assert.equal(skipped, 0);
    assert.equal(cues.length, pipelineCues.length);
    cues.forEach((c, i) => {
      assert.equal(c.start, pipelineCues[i].start);
      assert.equal(c.end, pipelineCues[i].end);
      assert.equal(c.text, pipelineCues[i][lang].replace(/\s+/g, " ").trim());
    });
  }
});

test("parseSrt: cue nhiều dòng có thẻ in nghiêng", () => {
  const { cues } = parseSrt("1\n00:00:01,000 --> 00:00:02,000\nXin chào\n<i>các bạn</i>\n");
  assert.deepEqual(cues, [{ start: 1, end: 2, text: "Xin chào các bạn" }]);
  const tags = parseSrt("00:00:01,000 --> 00:00:02,000\n{\\an8}<font color=\"#fff\"><b>A</b></font>  <u>b</u>\n");
  assert.equal(tags.cues[0].text, "A b");
});

test("parseSrt: file không phải .srt → ném lỗi tiếng Việt", () => {
  assert.throws(() => parseSrt("Đây là một ghi chú.\nKhông có thời gian nào.\n"), /không có cue .srt hợp lệ/);
  assert.throws(() => parseSrt(""), /File không đọc được/);
});

test("parseSrt: BOM + CRLF, timestamp dùng dấu chấm, phần đuôi vị trí kiểu VTT", () => {
  const text = "﻿1\r\n00:01:02.345 --> 00:01:04.000 align:start position:10%\r\nHello\r\n\r\n2\r\n00:01:05,000 --> 00:01:06,500\r\nworld\r\n";
  const { cues, skipped } = parseSrt(text);
  assert.equal(skipped, 0);
  assert.deepEqual(cues, [
    { start: 62.345, end: 64, text: "Hello" },
    { start: 65, end: 66.5, text: "world" },
  ]);
});

test("parseSrt: khối hỏng bị bỏ và đếm, kết quả sắp theo start", () => {
  const text = [
    "1\n00:00:09,000 --> 00:00:10,000\nsau",
    "2\n00:00:01,000 --> 00:00:02,000\ntrước",
    "3\nkhông có dòng thời gian",
    "4\n00:00:05,000 --> 00:00:04,000\nend <= start",
    "5\n00:00:06,000 --> 00:00:07,000\n<i></i>",
    "",
    "",
  ].join("\n\n");
  const { cues, skipped } = parseSrt(text);
  assert.deepEqual(cues.map((c) => c.text), ["trước", "sau"]);
  assert.equal(skipped, 3);
});

// ---------------------------------------------------------------- 2.3 mergeTracks (D41)

const strip = (cues) => cues.map(({ start, end, en, vi }) => ({ start, end, en, vi }));

function assertTimeline(cues) {
  for (let i = 0; i < cues.length; i += 1) {
    assert.ok(cues[i].end > cues[i].start, `cue ${i} có end > start`);
    if (i) assert.ok(cues[i].start >= cues[i - 1].end, `cue ${i} không chồng cue trước`);
    assert.deepEqual(cues[i].terms, []);
  }
}

test("mergeTracks: hai file cùng thời gian → đúng các cue gốc", () => {
  const en = parseSrt(fs.readFileSync(path.join(FIX, "pipeline_en.srt"), "utf8")).cues;
  const vi = parseSrt(fs.readFileSync(path.join(FIX, "pipeline_vi.srt"), "utf8")).cues;
  const merged = mergeTracks(en, vi);
  const norm = (t) => t.replace(/\s+/g, " ").trim();
  assert.deepEqual(strip(merged), pipelineCues.map((c) => ({ ...c, en: norm(c.en), vi: norm(c.vi) })));
  assertTimeline(merged);
});

test("mergeTracks: hai file lệch ranh giới", () => {
  const merged = mergeTracks(
    [{ start: 1, end: 4, text: "Hello world" }],
    [{ start: 2, end: 5, text: "Xin chào thế giới" }],
  );
  const at = (t) => merged[findCueIndex(merged, t)];
  assert.deepEqual([at(1.5).en, at(1.5).vi], ["Hello world", ""]);
  assert.deepEqual([at(3).en, at(3).vi], ["Hello world", "Xin chào thế giới"]);
  assert.deepEqual([at(4.5).en, at(4.5).vi], ["", "Xin chào thế giới"]);
  assert.equal(findCueIndex(merged, 5), -1);
  assertTimeline(merged);
});

test("mergeTracks: chỉ EN hoặc chỉ VI", () => {
  const track = [{ start: 1, end: 2, text: "a" }, { start: 3, end: 4, text: "b" }];
  assert.deepEqual(strip(mergeTracks(track, null)), [
    { start: 1, end: 2, en: "a", vi: "" },
    { start: 3, end: 4, en: "b", vi: "" },
  ]);
  assert.deepEqual(strip(mergeTracks([], track)), [
    { start: 1, end: 2, en: "", vi: "a" },
    { start: 3, end: 4, en: "", vi: "b" },
  ]);
  assert.deepEqual(mergeTracks([], []), []);
});

test("mergeTracks: cue chồng nhau trong cùng track được nối bằng khoảng trắng", () => {
  const merged = mergeTracks(
    [{ start: 0, end: 4, text: "one" }, { start: 2, end: 6, text: "two" }],
    [{ start: 0, end: 6, text: "một hai" }],
  );
  assert.deepEqual(strip(merged), [
    { start: 0, end: 2, en: "one", vi: "một hai" },
    { start: 2, end: 4, en: "one two", vi: "một hai" },
    { start: 4, end: 6, en: "two", vi: "một hai" },
  ]);
  assertTimeline(merged);
});

test("mergeTracks: dữ liệu ngẫu nhiên luôn sắp theo start, không chồng thời gian, đúng chữ tại mọi thời điểm", () => {
  let seed = 7;
  const rand = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
  const track = (prefix) => Array.from({ length: 40 }, (_, i) => {
    const start = Math.round(rand() * 2000) / 10;
    return { start, end: start + 0.5 + Math.round(rand() * 50) / 10, text: `${prefix}${i}` };
  });
  const en = track("e");
  const vi = track("v");
  const merged = mergeTracks(en, vi);
  assertTimeline(merged);
  const expect = (tr, t) => tr.filter((c) => c.start <= t && t < c.end).sort((a, b) => a.start - b.start || a.end - b.end).map((c) => c.text).join(" ");
  for (let t = 0; t < 260; t += 0.37) {
    const idx = findCueIndex(merged, t);
    const got = idx < 0 ? ["", ""] : [merged[idx].en, merged[idx].vi];
    assert.deepEqual(got, [expect(en, t), expect(vi, t)], `t=${t}`);
  }
});

// ---------------------------------------------------------------- 5.1 splitTrack / planSrtApply (D40)

const EN3 = [
  { start: 1, end: 2, text: "One" },
  { start: 2, end: 4, text: "Two" },
  { start: 5, end: 6, text: "Three" },
];
const VI_SHIFT = [
  { start: 1.5, end: 3, text: "Một" },
  { start: 3, end: 5.5, text: "Hai" },
];

test("splitTrack: tách lại đúng track gốc từ cue đã ghép (cả khi lệch ranh giới)", () => {
  const merged = mergeTracks(EN3, VI_SHIFT);
  assert.deepEqual(splitTrack(merged, "en"), EN3);
  assert.deepEqual(splitTrack(merged, "vi"), VI_SHIFT);
});

test("splitTrack: ngôn ngữ không có chữ → mảng rỗng; đầu vào rỗng → mảng rỗng", () => {
  assert.deepEqual(splitTrack(mergeTracks(EN3, null), "vi"), []);
  assert.deepEqual(splitTrack(null, "en"), []);
});

test("planSrtApply: nháp rỗng → null", () => {
  assert.equal(planSrtApply(null, null), null);
  assert.equal(planSrtApply({ videoId: "abc123def45" }, null), null);
});

test("planSrtApply: chưa có bản đang lưu → chỉ dùng bản nháp", () => {
  const plan = planSrtApply({ videoId: "abc123def45", vi: { name: "vi.srt", cues: VI_SHIFT } }, null);
  assert.deepEqual(plan.files, { vi: "vi.srt" });
  assert.deepEqual(plan.cues, mergeTracks(null, VI_SHIFT).map(({ start, end, en, vi }) => ({ start, end, en, vi })));
  assert.ok(plan.cues.every((c) => c.en === "" && !("terms" in c)));
});

test("planSrtApply: scenario \"Đổi riêng một file\" — VI mới, EN giữ từ bản đang lưu", () => {
  const applied = planSrtApply({ en: { name: "en.srt", cues: EN3 }, vi: { name: "vi.srt", cues: VI_SHIFT } }, null);
  const VI2 = [{ start: 1, end: 6, text: "Bản mới" }];
  const plan = planSrtApply({ videoId: "abc123def45", vi: { name: "vi-v2.srt", cues: VI2 } }, applied);
  assert.deepEqual(plan.files, { en: "en.srt", vi: "vi-v2.srt" });
  assert.deepEqual(splitTrack(plan.cues, "en"), EN3);
  assert.deepEqual(splitTrack(plan.cues, "vi"), VI2);
});

test("planSrtApply: nháp có cả hai → bỏ qua bản đang lưu", () => {
  const applied = { files: { en: "old.srt" }, cues: [{ start: 0, end: 1, en: "Old", vi: "" }] };
  const plan = planSrtApply({ en: { name: "en.srt", cues: EN3 }, vi: { name: "vi.srt", cues: VI_SHIFT } }, applied);
  assert.deepEqual(plan.files, { en: "en.srt", vi: "vi.srt" });
  assert.ok(!plan.cues.some((c) => c.en === "Old"));
});

// ---------------------------------------------------------------- saveWithRetry (D39, sửa 2026-11-15)

test("saveWithRetry: ghi được ngay → true, không chờ", async () => {
  const calls = [];
  const waits = [];
  const ok = await saveWithRetry(async (v) => calls.push(v), { bottomOffset: 25 }, { wait: async (ms) => waits.push(ms) });
  assert.equal(ok, true);
  assert.deepEqual(calls, [{ bottomOffset: 25 }]);
  assert.deepEqual(waits, []);
});

test("saveWithRetry: vượt hạn mức hai lần rồi ghi được → true, chờ 5 giây giữa các lần", async () => {
  let n = 0;
  const waits = [];
  const set = async () => {
    n += 1;
    if (n <= 2) throw new Error("This request exceeds the MAX_WRITE_OPERATIONS_PER_MINUTE quota.");
  };
  const ok = await saveWithRetry(set, { bgOpacity: 0 }, { wait: async (ms) => waits.push(ms) });
  assert.equal(ok, true);
  assert.equal(n, 3);
  assert.deepEqual(waits, [5000, 5000]);
});

test("saveWithRetry: lỗi mãi → false sau 1 + retries lần thử", async () => {
  let n = 0;
  const ok = await saveWithRetry(async () => { n += 1; throw new Error("quota"); }, {}, { retries: 12, wait: async () => {} });
  assert.equal(ok, false);
  assert.equal(n, 13);
});
