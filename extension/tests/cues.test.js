// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const {
  findCueIndex,
  captionWindow,
  glossaryLines,
  normalizeSettings,
  videoIdFromUrl,
  DEFAULT_SETTINGS,
  STAGE_LABELS,
  parseSrt,
  parseCuesJson,
  mergeTracks,
  sentenceStarts,
  sentenceTarget,
  splitTrack,
  planSrtApply,
  saveWithRetry,
  staleNotice,
  voiceStatusText,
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

// ---------------------------------------------------------------- glossaryLines (D113)

const entry = (term, meaning = "nghĩa") => ({ term, meaning, reading: "", pos: "n" });
const terms = (en, entries) => glossaryLines({ en }, entries).map((e) => e.term);

test("glossaryLines: scenario \"Số nhiều\" — 'weight' khớp 'weights'", () => {
  assert.deepEqual(terms("We update the weights.", [entry("weight")]), ["weight"]);
  assert.deepEqual(terms("Two classes.", [entry("class")]), ["class"]); // đuôi es
});

test("glossaryLines: scenario \"Từ nằm trong từ khác\" — 'loss' không khớp 'lossless'", () => {
  assert.deepEqual(terms("That was a lossless compression.", [entry("loss")]), []);
  assert.deepEqual(terms("Use the floss.", [entry("loss")]), []);
  assert.deepEqual(terms("Đây là lossy", [entry("loss")]), []);
});

test("glossaryLines: scenario \"Cụm nhiều từ\" — khoảng trắng linh hoạt, không phân biệt hoa thường", () => {
  assert.deepEqual(terms("Gradient  descent converges slowly.", [entry("gradient descent")]), ["gradient descent"]);
  assert.deepEqual(terms("GRADIENT\tDESCENT!", [entry("Gradient Descent")]), ["Gradient Descent"]);
});

test("glossaryLines: theo vị trí trong câu, không trùng, mục dài trước khi cùng vị trí", () => {
  const list = [entry("loss"), entry("gradient"), entry("gradient descent"), entry("LOSS")];
  assert.deepEqual(terms("Gradient descent lowers the loss.", list), ["gradient descent", "gradient", "loss"]);
});

test("glossaryLines: ký tự đặc biệt của regex trong từ được hiểu theo nghĩa đen", () => {
  assert.deepEqual(terms("We use C++ and k-means.", [entry("C++"), entry("k-means"), entry("a.b")]), ["C++", "k-means"]);
  assert.deepEqual(terms("axb", [entry("a.b")]), []);
});

test("glossaryLines: cue rỗng, không có mục hoặc mục hỏng → rỗng", () => {
  assert.deepEqual(glossaryLines(null, [entry("loss")]), []);
  assert.deepEqual(glossaryLines({ en: "loss" }, []), []);
  assert.deepEqual(glossaryLines({ en: "loss" }, [null, { term: 3 }, { term: "  " }]), []);
  assert.deepEqual(glossaryLines({ vi: "loss" }, [entry("loss")]), []);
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
    viFirst: false,
    voiceDuck: 20,
  });
});

test("normalizeSettings: viFirst (song ngữ, tiếng Việt ở trên) mặc định false, chỉ nhận boolean", () => {
  assert.equal(DEFAULT_SETTINGS.viFirst, false);
  assert.equal(normalizeSettings({ viFirst: true }).viFirst, true);
  assert.equal(normalizeSettings({ viFirst: "yes" }).viFirst, false);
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

// ---------------------------------------------------------------- add-voice-sub 3.3 (D159)
test("normalizeSettings: voiceDuck mặc định 20, kẹp 0–100, làm tròn bội 5", () => {
  assert.equal(DEFAULT_SETTINGS.voiceDuck, 20);
  assert.equal(normalizeSettings({ mode: "vi" }).voiceDuck, 20);
  for (const bad of [null, "50", NaN, Infinity, true, {}]) assert.equal(normalizeSettings({ voiceDuck: bad }).voiceDuck, 20, String(bad));
  for (const [raw, want] of [[0, 0], [100, 100], [140, 100], [-3, 0], [42, 40], [43, 45], [35, 35]]) {
    assert.equal(normalizeSettings({ voiceDuck: raw }).voiceDuck, want, String(raw));
  }
});

test("STAGE_LABELS dùng chung từ cues.js", () => {
  assert.equal(STAGE_LABELS.translation, "dịch");
  assert.equal(STAGE_LABELS.cues, "chia cue");
  assert.equal(STAGE_LABELS.summary, "tóm tắt chủ đề"); // D128: bước riêng trước "dịch"
  assert.match(staleNotice("summary"), /"Tóm tắt chủ đề"/);
});

// ---------------------------------------------------------------- 2.2 parseSrt (D41)

const FIX = path.join(__dirname, "fixtures");
// synthetic_*: dữ liệu tự viết, không lấy từ video nào. synthetic_{en,vi}.srt sinh từ 60 cue của synthetic_cues.json
// bằng server/vietsub/srt.py (`to_srt`, có xuống dòng theo `wrap`); synthetic_cues_full.json theo dạng cues.json cũ.
const syntheticCues = JSON.parse(fs.readFileSync(path.join(FIX, "synthetic_cues.json"), "utf8"));

test("parseSrt: file do to_srt của pipeline sinh ra — đủ cue, đúng thời gian và nội dung", () => {
  for (const lang of ["en", "vi"]) {
    const { cues, skipped } = parseSrt(fs.readFileSync(path.join(FIX, `synthetic_${lang}.srt`), "utf8"));
    assert.equal(skipped, 0);
    assert.equal(cues.length, syntheticCues.length);
    cues.forEach((c, i) => {
      assert.equal(c.start, syntheticCues[i].start);
      assert.equal(c.end, syntheticCues[i].end);
      assert.equal(c.text, syntheticCues[i][lang].replace(/\s+/g, " ").trim());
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
    assert.ok(!("terms" in cues[i]));
  }
}

test("mergeTracks: hai file cùng thời gian → đúng các cue gốc", () => {
  const en = parseSrt(fs.readFileSync(path.join(FIX, "synthetic_en.srt"), "utf8")).cues;
  const vi = parseSrt(fs.readFileSync(path.join(FIX, "synthetic_vi.srt"), "utf8")).cues;
  const merged = mergeTracks(en, vi);
  const norm = (t) => t.replace(/\s+/g, " ").trim();
  assert.deepEqual(strip(merged), syntheticCues.map((c) => ({ ...c, en: norm(c.en), vi: norm(c.vi) })));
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

// ---------------------------------------------------------------- parseCuesJson (D47)

const FULL_TEXT = fs.readFileSync(path.join(FIX, "synthetic_cues_full.json"), "utf8");
const FULL = JSON.parse(FULL_TEXT);
const VID = FULL.video_id;
const cuesJson = (over) => JSON.stringify({ video_id: VID, cues: [], meta: {}, ...over });
const cue = (start, end, en = "Hi", vi = "Chào", extra = {}) => ({ id: 1, start, end, en, vi, terms: [], ...extra });

test("parseCuesJson: scenario \"File do pipeline xuất ra\" — đủ cue, bỏ trường thừa", () => {
  const out = parseCuesJson(FULL_TEXT, VID);
  assert.equal(out.skipped, 0);
  assert.equal(out.cues.length, FULL.cues.length);
  out.cues.forEach((c, i) => {
    const src = FULL.cues[i];
    assert.deepEqual(c, { start: src.start, end: src.end, en: src.en, vi: src.vi });
  });
  assert.deepEqual(Object.keys(out).sort(), ["cues", "skipped"]);
});

test("parseCuesJson: scenario \"File cũ có glossary\" — đọc được, cue không có terms, không trả glossary", () => {
  assert.ok(FULL.glossary.length > 0 && FULL.cues.some((c) => c.terms && c.terms.length)); // fixture là file cũ
  const out = parseCuesJson(FULL_TEXT, VID);
  assert.ok(out.cues.every((c) => !("terms" in c)));
  assert.ok(!("glossary" in out));
});

test("parseCuesJson: scenario \"Có cue hỏng\" — 100 cue, 2 cue end < start → 98 cue, skipped 2", () => {
  const list = Array.from({ length: 100 }, (_, i) => cue(i, i + 1));
  list[10] = cue(10, 9);
  list[50] = cue(50, 49.5);
  const out = parseCuesJson(cuesJson({ cues: list }), VID);
  assert.equal(out.cues.length, 98);
  assert.equal(out.skipped, 2);
});

test("parseCuesJson: cue sai kiểu, rỗng, chồng thời gian bị bỏ và đếm; kết quả sắp theo start", () => {
  const out = parseCuesJson(
    cuesJson({
      cues: [
        cue(5, 6, "Late", "Muộn"),
        cue(0, 2),
        cue(1, 3, "Overlap", "Chồng"), // chồng cue 0–2
        cue(2, 3, "", "  Chỉ VI  "),
        cue(3, 4, "   ", ""), // cả hai rỗng
        cue("4", 5), // start không phải số
        cue(4, Infinity),
        { start: 4, end: 5, vi: "Thiếu en" },
        null,
      ],
    }),
    VID,
  );
  assert.deepEqual(
    out.cues.map((c) => [c.start, c.en, c.vi]),
    [
      [0, "Hi", "Chào"],
      [2, "", "Chỉ VI"],
      [5, "Late", "Muộn"],
    ],
  );
  assert.equal(out.skipped, 6);
});

test("parseCuesJson: terms/glossary kiểu gì cũng bị bỏ qua", () => {
  const list = [
    { start: 0, end: 1, en: "a", vi: "b" },
    cue(1, 2, "a", "b", { terms: "loss" }),
    cue(2, 3, "a", "b", { terms: ["loss", 3, null] }),
  ];
  const out = parseCuesJson(cuesJson({ cues: list, glossary: { a: 1 } }), VID);
  assert.equal(out.cues.length, 3);
  assert.ok(out.cues.every((c) => !("terms" in c)));
});

test("parseCuesJson: có BOM → đọc được", () => {
  assert.equal(parseCuesJson("﻿" + FULL_TEXT, VID).cues.length, FULL.cues.length);
});

test("parseCuesJson: scenario \"File không phải cues.json\" → lỗi tiếng Việt", () => {
  assert.throws(() => parseCuesJson("1\n00:00:01,000 --> 00:00:02,000\nHi", VID), /không phải JSON/);
  assert.throws(() => parseCuesJson("", VID), /không phải JSON/);
  assert.throws(() => parseCuesJson("[1, 2]", VID), /không phải cues\.json/);
  assert.throws(() => parseCuesJson('"text"', VID), /không phải cues\.json/);
  assert.throws(() => parseCuesJson(JSON.stringify({ video_id: VID, glossary: [] }), VID), /không phải cues\.json/);
  assert.throws(() => parseCuesJson(JSON.stringify({ cues: [cue(0, 1)] }), VID), /không phải cues\.json/);
  assert.throws(() => parseCuesJson(cuesJson({ cues: [] }), VID), /không có cue hợp lệ/);
  assert.throws(() => parseCuesJson(cuesJson({ cues: [cue(2, 1), "x"] }), VID), /không có cue hợp lệ/);
});

test("parseCuesJson: scenario \"File của video khác\" → lỗi nêu ID của file", () => {
  assert.throws(
    () => parseCuesJson(cuesJson({ video_id: "xyz987uvw65", cues: [cue(0, 1)] }), "abc123def45"),
    (err) => err.message.includes("xyz987uvw65") && /không phải video đang mở/.test(err.message),
  );
});

// ---------------------------------------------------------------- planSrtApply với cues.json (D49)

const FULL_DRAFT = () => {
  const { cues, skipped } = parseCuesJson(FULL_TEXT, VID);
  return { videoId: VID, full: { name: "cues.json", cues, skipped } };
};

test("planSrtApply: scenario \"Thay .srt bằng cues.json\" — nháp full thay hoàn toàn .srt đang dùng", () => {
  const applied = planSrtApply({ en: { name: "en.srt", cues: EN3 }, vi: { name: "vi.srt", cues: VI_SHIFT } }, null);
  const draft = FULL_DRAFT();
  const plan = planSrtApply(draft, applied);
  assert.equal(plan.kind, "cues");
  assert.deepEqual(plan.files, { cues: "cues.json" });
  assert.deepEqual(plan.cues, draft.full.cues);
  assert.ok(!("glossary" in plan));
  assert.ok(!plan.cues.some((c) => ["One", "Two", "Three"].includes(c.en)));
});

test("planSrtApply: scenario \"Thay cues.json bằng .srt\" — nháp chỉ VI → chỉ còn track VI", () => {
  const applied = { v: 1, ...planSrtApply(FULL_DRAFT(), null), savedAt: 1 };
  const VI2 = [{ start: 1, end: 6, text: "Bản mới" }];
  const plan = planSrtApply({ videoId: VID, vi: { name: "vi-v2.srt", cues: VI2 } }, applied);
  assert.deepEqual(plan.files, { vi: "vi-v2.srt" });
  assert.ok(!("kind" in plan) && !("glossary" in plan));
  assert.deepEqual(splitTrack(plan.cues, "en"), []);
  assert.deepEqual(splitTrack(plan.cues, "vi"), VI2);
});

test("planSrtApply: nháp full cũ còn glossary → kế hoạch không mang glossary", () => {
  const cues = [{ start: 0, end: 1, en: "a", vi: "b" }];
  const plan = planSrtApply({ full: { name: "c.json", cues, glossary: [{ en: "a", vi: "b" }] } }, null);
  assert.deepEqual(plan, { kind: "cues", files: { cues: "c.json" }, cues });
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

// ---------------------------------------------------------------- captionWindow (add-floating-caption D59)

/** 1500 cue: cue i = [2.5i, 2.5i + 2), khoảng lặng [2.5i + 2, 2.5i + 2.5). */
const WIN = Array.from({ length: 1500 }, (_, i) => ({ start: 2.5 * i, end: 2.5 * i + 2 }));
const N = WIN.length;

test("captionWindow: đang trong câu 12 → chỉ câu 12, đang nói", () => {
  assert.deepEqual(captionWindow(WIN, 2.5 * 12 + 1), { items: [12], current: 12 });
  assert.deepEqual(captionWindow(WIN, 2.5 * 12), { items: [12], current: 12 }); // đúng mốc start
  assert.deepEqual(captionWindow(WIN, 2.5 * 13), { items: [13], current: 13 }); // sang câu kế
});

test("captionWindow: khoảng lặng sau câu 12 giữ câu 12, không đang nói", () => {
  assert.deepEqual(captionWindow(WIN, 2.5 * 12 + 2), { items: [12], current: -1 }); // đúng mốc end
  assert.deepEqual(captionWindow(WIN, 2.5 * 12 + 2.3), { items: [12], current: -1 });
});

test("captionWindow: câu đầu, câu cuối, sau câu cuối", () => {
  assert.deepEqual(captionWindow(WIN, 0.5), { items: [0], current: 0 });
  const last = 2.5 * (N - 1);
  assert.deepEqual(captionWindow(WIN, last + 1), { items: [N - 1], current: N - 1 });
  assert.deepEqual(captionWindow(WIN, last + 100), { items: [N - 1], current: -1 });
});

test("captionWindow: trước câu đầu không có câu nào", () => {
  const late = [{ start: 5, end: 7 }, { start: 8, end: 9 }];
  assert.deepEqual(captionWindow(late, 1), { items: [], current: -1 });
});

test("captionWindow: tua thẳng tới câu 400; tua vào khoảng lặng 399–400", () => {
  assert.deepEqual(captionWindow(WIN, 2.5 * 400 + 0.1), { items: [400], current: 400 });
  assert.deepEqual(captionWindow(WIN, 2.5 * 399 + 2.2), { items: [399], current: -1 });
});

test("captionWindow: dữ liệu rỗng / thời điểm không hợp lệ", () => {
  assert.deepEqual(captionWindow([], 3), { items: [], current: -1 });
  assert.deepEqual(captionWindow(null, 3), { items: [], current: -1 });
  assert.deepEqual(captionWindow(WIN, NaN), { items: [], current: -1 });
});

// --- align-cue-timing 6.2: dòng báo phụ đề cũ --------------------------------------------------

test("staleNotice: nhãn bước viết hoa chữ đầu, có lưu ý tốn phí; null khi không cũ", () => {
  const text = staleNotice("sentences");
  assert.match(text, /phiên bản cũ/);
  assert.match(text, /"Ghép câu"/);
  assert.match(text, /tốn phí/);
  assert.match(staleNotice("translation"), /"Dịch"/);
  assert.ok(!("glossary" in STAGE_LABELS) && !("overrides" in STAGE_LABELS));
  assert.match(staleNotice("source"), /"Lấy transcript"/);
  assert.equal(staleNotice(null), null);
  assert.equal(staleNotice(""), null);
});

// ---------------------------------------------------------------- add-voice-sub 4.5 dòng Voice sub trong thẻ

const voiceOf = (state, usage = null, used = true) => ({ available: true, state, used, usage });

test("voiceStatusText: trạng thái, số ký tự kiểu Việt và chi phí hai chữ số thập phân", () => {
  const usage = { chars: 12345, cost_usd: 0.37035 };
  assert.equal(voiceStatusText(voiceOf("on", usage)), "Đang bật · 12.345 ký tự · ≈ $0.37");
  assert.equal(voiceStatusText(voiceOf("preparing", usage)), "Đang chuẩn bị · 12.345 ký tự · ≈ $0.37");
  assert.equal(voiceStatusText(voiceOf("off", usage)), "Đã tắt · 12.345 ký tự · ≈ $0.37");
  assert.equal(voiceStatusText(voiceOf("on", { chars: 1234567, cost_usd: 37.03701 })), "Đang bật · 1.234.567 ký tự · ≈ $37.04");
});

test("voiceStatusText: chi phí lớn hơn 0 mà dưới 1 cent hiện \"< $0.01\", chưa tốn gì hiện $0.00", () => {
  assert.equal(voiceStatusText(voiceOf("on", { chars: 90, cost_usd: 0.0027 })), "Đang bật · 90 ký tự · < $0.01");
  assert.equal(voiceStatusText(voiceOf("on", { chars: 334, cost_usd: 0.01 })), "Đang bật · 334 ký tự · ≈ $0.01");
  assert.equal(voiceStatusText(voiceOf("on", { chars: 0, cost_usd: 0 })), "Đang bật · 0 ký tự · ≈ $0.00");
});

test("voiceStatusText: chưa biết lượng dùng thì chỉ trạng thái; chưa dùng hoặc content script cũ → null", () => {
  assert.equal(voiceStatusText(voiceOf("preparing")), "Đang chuẩn bị");
  assert.equal(voiceStatusText(voiceOf("off", null, false)), null);
  assert.equal(voiceStatusText(undefined), null);
});

// ---------------------------------------------------------------- add-sentence-shortcuts 2.1 sentenceStarts (D133, D134)

const c4 = (start, end, en, vi = "", extra = {}) => ({ start, end, en, vi, ...extra });

test("sentenceStarts: theo sid khi mọi cue có sid — câu nhiều cue là một nhóm", () => {
  const list = [1, 1, 1, 2, 3, 3].map((sid, i) => c4(i, i + 1, "no stop", "", { sid }));
  assert.deepEqual(sentenceStarts(list), [0, 3, 4]);
  // sid thắng dấu câu: câu pipeline cắt vì quá dài vẫn theo sid
  const long = [c4(0, 1, "Dr.", "", { sid: 1 }), c4(1, 2, "Smith said hi.", "", { sid: 1 }), c4(2, 3, "Ok", "", { sid: 2 })];
  assert.deepEqual(sentenceStarts(long), [0, 2]);
});

test("sentenceStarts: thiếu sid ở một cue → suy theo dấu câu", () => {
  const list = [c4(0, 1, "One.", "", { sid: 1 }), c4(1, 2, "Two", "", { sid: 1 }), c4(2, 3, "three.")];
  assert.deepEqual(sentenceStarts(list), [0, 1]);
});

test("sentenceStarts: .srt \"We minimize the loss\" / \"with gradient descent.\" là một câu", () => {
  const list = [c4(1, 2, "We minimize the loss"), c4(2, 3, "with gradient descent."), c4(3, 4, "Next one.")];
  assert.deepEqual(sentenceStarts(list), [0, 2]);
});

test("sentenceStarts: dấu đóng ngoặc/ngoặc kép sau dấu kết thúc câu; ? ! …", () => {
  const ends = ['He said "stop."', "(see above.)", "[laughs.]", "Really?”", "Wow!’", "and then…", "Right? '"];
  for (const en of ends) {
    assert.deepEqual(sentenceStarts([c4(0, 1, en), c4(1, 2, "next")]), [0, 1], en);
  }
  for (const en of ["so the", "e.g", "value (x)", "3.5"]) {
    assert.deepEqual(sentenceStarts([c4(0, 1, en), c4(1, 2, "next")]), [0], en);
  }
});

test("sentenceStarts: cue chỉ có VI xét chữ VI", () => {
  const list = [c4(0, 1, "", "Xin chào."), c4(1, 2, "", "Tôi là"), c4(2, 3, "", "Sara.")];
  assert.deepEqual(sentenceStarts(list), [0, 1]);
});

test("sentenceStarts: khoảng lặng ≥ 2 s không có dấu chấm vẫn hết câu; 1,9 s thì không", () => {
  assert.deepEqual(sentenceStarts([c4(7, 10, "so the idea is"), c4(13, 15, "that we")]), [0, 1]);
  assert.deepEqual(sentenceStarts([c4(7, 10, "so the idea is"), c4(12, 15, "that we")]), [0, 1]);
  assert.deepEqual(sentenceStarts([c4(7, 10, "so the idea is"), c4(11.9, 15, "that we")]), [0]);
});

test("sentenceStarts: lát cắt mergeTracks cùng chữ EN không bị tách", () => {
  const merged = mergeTracks(
    [{ start: 0, end: 4, text: "Hello world." }, { start: 4, end: 6, text: "Bye." }],
    [{ start: 0, end: 2, text: "Xin chào" }, { start: 2, end: 4, text: "thế giới." }, { start: 4, end: 6, text: "Tạm biệt." }],
  );
  assert.deepEqual(merged.map((c) => c.en), ["Hello world.", "Hello world.", "Bye."]);
  assert.deepEqual(sentenceStarts(merged), [0, 2]);
});

test("sentenceStarts: fixture synthetic_en.srt + synthetic_vi.srt", () => {
  const en = parseSrt(fs.readFileSync(path.join(FIX, "synthetic_en.srt"), "utf8")).cues;
  const vi = parseSrt(fs.readFileSync(path.join(FIX, "synthetic_vi.srt"), "utf8")).cues;
  const merged = mergeTracks(en, vi);
  const starts = sentenceStarts(merged);
  // [DOOR CREAKING]… (0–6 s) rồi lặng tới 13,2 s → câu mới; "My grandfather … about 40" + "winters … radio." là một câu
  assert.deepEqual(starts.slice(0, 5), [0, 1, 2, 3, 5]);
  assert.equal(merged[3].en.endsWith("about 40"), true);
  for (let i = 1; i < merged.length; i += 1) {
    const prev = merged[i - 1].en.replace(/[\s"'”’)\]]+$/, "");
    const expected = /[.?!…]$/.test(prev) || merged[i].start - merged[i - 1].end >= 2;
    assert.equal(starts.includes(i), expected, `cue ${i}: ${merged[i - 1].en}`);
  }
});

test("sentenceStarts: rỗng / sai kiểu → []", () => {
  assert.deepEqual(sentenceStarts([]), []);
  assert.deepEqual(sentenceStarts(null), []);
});

// ---------------------------------------------------------------- 2.2 sentenceTarget (D133)

// 20 câu, câu k bắt đầu ở 5 + 10(k-1) s; câu 12 gồm ba cue 2 s, các câu khác một cue 3 s; lặng tới câu sau.
const SENT = [];
for (let k = 1; k <= 20; k += 1) {
  const s0 = 5 + 10 * (k - 1);
  const n = k === 12 ? 3 : 1;
  for (let j = 0; j < n; j += 1) {
    SENT.push(c4(s0 + 2 * j, s0 + 2 * j + (n === 1 ? 3 : 2), `part ${j} of ${k}`, "", { sid: k }));
  }
}
const SSTARTS = sentenceStarts(SENT);
const startOf = (k) => 5 + 10 * (k - 1);

test("sentenceTarget: scenario \"Nghe lại câu đang nói\" — giây thứ 4 của câu 12 (cue thứ ba) → đầu câu 12", () => {
  assert.equal(SSTARTS.length, 20);
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(12) + 4, "S"), startOf(12));
});

test("sentenceTarget: scenario \"Lùi một câu\" (giây 2) / \"Sang câu sau\"", () => {
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(12) + 2, "A"), startOf(11));
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(12) + 1, "D"), startOf(13));
});

test("sentenceTarget: scenario \"Câu dài chia nhiều cue\" — ở cue thứ ba, A → đầu câu 12 rồi → đầu câu 11", () => {
  const first = sentenceTarget(SENT, SSTARTS, startOf(12) + 5, "A");
  assert.equal(first, startOf(12));
  assert.equal(sentenceTarget(SENT, SSTARTS, first - 0.01, "A"), startOf(11));
  assert.equal(sentenceTarget(SENT, SSTARTS, first + 0.2, "A"), startOf(11));
});

test("sentenceTarget: scenario \"Đã vào câu quá 3 giây\" (D137) — ngưỡng 3 s tính từ đầu câu, không phải đầu cue", () => {
  // câu dài 12 s gồm 5 cue, từ 1:24 tới 1:36
  const long = [
    c4(77.081, 84.202, "But the road up there looks … long.", "", { sid: 14 }),
    c4(84.382, 86.802, "All these grey clouds", "", { sid: 15 }),
    c4(86.802, 89.442, "heavy raindrops", "", { sid: 15 }),
    c4(89.442, 92.062, "slowly drift off eastward", "", { sid: 15 }),
    c4(92.062, 94.202, "leaving puddles", "", { sid: 15 }),
    c4(94.202, 96.322, "until the valley turns green again.", "", { sid: 15 }),
  ];
  const st = sentenceStarts(long);
  assert.equal(sentenceTarget(long, st, 92.5, "A"), 84.382); // 1:32 → 1:24, không còn về 1:17
  assert.equal(sentenceTarget(long, st, 84.372, "A"), 77.081); // ngay sau khi tua → câu trước
  assert.equal(sentenceTarget(long, st, 84.382 + 3, "A"), 77.081); // đúng 3 s: chưa "quá" → câu trước
  assert.equal(sentenceTarget(long, st, 84.382 + 3.01, "A"), 84.382);
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(1) + 8, "A"), startOf(1)); // câu đầu
});

test("sentenceTarget: scenario \"Nhấn A liên tiếp\" — t mỗi lần = đích trước − 0,01 → 11, 10, 9", () => {
  let t = startOf(12) + 2;
  const got = [];
  for (let i = 0; i < 3; i += 1) {
    const target = sentenceTarget(SENT, SSTARTS, t, "A");
    got.push(target);
    t = target - 0.01;
  }
  assert.deepEqual(got, [startOf(11), startOf(10), startOf(9)]);
});

test("sentenceTarget: dung sai 0,05 s — tua tới hơi sớm vẫn coi là câu đích", () => {
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(13) - 0.01, "S"), startOf(13));
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(13) - 0.01, "D"), startOf(14));
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(13) - 0.2, "S"), startOf(12));
});

test("sentenceTarget: scenario \"Khoảng lặng sau câu\" — S về đầu câu vừa nói", () => {
  const t = startOf(12) + 6.5; // câu 12 kết thúc ở +6, câu 13 bắt đầu ở +10
  assert.equal(sentenceTarget(SENT, SSTARTS, t, "S"), startOf(12));
  assert.equal(sentenceTarget(SENT, SSTARTS, t, "D"), startOf(13));
  assert.equal(sentenceTarget(SENT, SSTARTS, t, "A"), startOf(12)); // đã quá đầu câu 12 hơn 3 s (D137)
});

test("sentenceTarget: scenario \"Câu đầu và câu cuối\"", () => {
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(1) + 1, "A"), startOf(1));
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(20) + 1, "D"), null);
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(20) + 100, "D"), null); // sau cue cuối
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(20) + 100, "S"), startOf(20));
});

test("sentenceTarget: scenario \"Trước câu đầu tiên\" — D tới câu đầu, A/S không làm gì", () => {
  assert.equal(sentenceTarget(SENT, SSTARTS, 1, "D"), startOf(1));
  assert.equal(sentenceTarget(SENT, SSTARTS, 1, "A"), null);
  assert.equal(sentenceTarget(SENT, SSTARTS, 1, "S"), null);
});

test("sentenceTarget: scenario \"Nạp en.srt và vi.srt\" và \"Khoảng lặng dài không có dấu chấm\"", () => {
  const srt = mergeTracks(
    [{ start: 1, end: 2.5, text: "We minimize the loss" }, { start: 2.5, end: 4, text: "with gradient descent." }],
    null,
  );
  assert.equal(sentenceTarget(srt, sentenceStarts(srt), 3, "S"), 1);
  const gap = [c4(7, 10, "so the idea is"), c4(13, 15, "that we")];
  assert.equal(sentenceTarget(gap, sentenceStarts(gap), 14, "S"), 13);
});

test("sentenceTarget: phím lạ, dữ liệu rỗng, t không hợp lệ → null", () => {
  assert.equal(sentenceTarget(SENT, SSTARTS, startOf(12), "J"), null);
  assert.equal(sentenceTarget([], [], 3, "D"), null);
  assert.equal(sentenceTarget(SENT, SSTARTS, NaN, "S"), null);
});

// ---------------------------------------------------------------- 2.3 parseCuesJson giữ sid (D135)

test("parseCuesJson: scenario \"File có số thứ tự câu\" — giữ sid", () => {
  const list = [cue(0, 1, "A", "a", { sid: 1 }), cue(1, 2, "B", "b", { sid: 1 }), cue(2, 3, "C", "c", { sid: 2 })];
  const out = parseCuesJson(cuesJson({ cues: list }), VID);
  assert.deepEqual(out.cues.map((c) => c.sid), [1, 1, 2]);
  assert.deepEqual(sentenceStarts(out.cues), [0, 2]);
});

test("parseCuesJson: scenario \"sid không hợp lệ\" — thiếu / 0 / giảm / không nguyên → không cue nào có sid", () => {
  const cases = [
    [{ sid: 1 }, {}, { sid: 2 }],
    [{ sid: 0 }, { sid: 1 }, { sid: 2 }],
    [{ sid: 2 }, { sid: 1 }, { sid: 3 }],
    [{ sid: 1 }, { sid: 1.5 }, { sid: 2 }],
    [{ sid: 1 }, { sid: "2" }, { sid: 3 }],
  ];
  for (const extras of cases) {
    const list = extras.map((x, i) => cue(i, i + 1, "A", "a", x));
    const out = parseCuesJson(cuesJson({ cues: list }), VID);
    assert.equal(out.cues.length, 3, JSON.stringify(extras));
    assert.ok(out.cues.every((c) => !("sid" in c)), JSON.stringify(extras));
  }
});

test("parseCuesJson: sid xét theo thứ tự thời gian, cue hỏng bị bỏ không ảnh hưởng", () => {
  const list = [cue(2, 3, "C", "c", { sid: 2 }), cue(0, 1, "A", "a", { sid: 1 }), cue(5, 4, "x", "x", { sid: 9 })];
  const out = parseCuesJson(cuesJson({ cues: list }), VID);
  assert.deepEqual(out.cues.map((c) => [c.start, c.sid]), [[0, 1], [2, 2]]);
  assert.equal(out.skipped, 1);
});
