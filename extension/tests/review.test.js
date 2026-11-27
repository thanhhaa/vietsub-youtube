// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const R = require("../review.js");

const join = (parts) => parts.map((p) => p.text).join("");
const marked = (parts) => parts.filter((p) => p.mark).map((p) => p.text);

test("highlight: cụm lặp lại và khác hoa thường đều được tô", () => {
  const vi = "Các Parameters này và parameters kia, không phải parametersX.";
  const parts = R.highlight(vi, ["parameters"]);
  assert.equal(join(parts), vi);
  assert.deepEqual(marked(parts), ["Parameters", "parameters"]);
});

test("highlight: cụm nhiều từ, ranh giới từ tiếng Việt, cụm dài thắng", () => {
  const vi = "Thêm một linear layer, rồi layer khác; nhãn “منط” nữa.";
  const parts = R.highlight(vi, ["layer", "linear layer", "منط"]);
  assert.equal(join(parts), vi);
  assert.deepEqual(marked(parts), ["linear layer", "layer", "منط"]);
  assert.deepEqual(R.highlight("không có", []), [{ text: "không có", mark: false }]);
  assert.deepEqual(R.highlight("", ["x"]), []);
  assert.deepEqual(marked(R.highlight("a (b) c", ["(b)"])), ["(b)"]); // ký tự đặc biệt khớp nguyên văn
});

test("retranslatePayload: sắp theo id, không trùng", () => {
  assert.deepEqual(R.retranslatePayload(new Set([152, 7, 33])), { ids: [7, 33, 152] });
  assert.deepEqual(R.retranslatePayload([5, 5, "3", 1.5]), { ids: [3, 5] });
});

test("formatCost và chi phí ước tính", () => {
  assert.equal(R.formatCost(0.0123), "~$0.012");
  assert.equal(R.formatCost(0.0004), "<$0.001");
  assert.equal(R.formatCost(0), "$0");
  assert.equal(R.formatActualCost(0.00421), "$0.0042");
  const est = { retranslate_per_sentence_usd: 0.0005 };
  assert.equal(R.formatCost(R.estimateRetranslate(est, 5)), "~$0.003");
  assert.equal(R.estimateRetranslate(null, 5), 0);
});

test("formatTime", () => {
  assert.equal(R.formatTime(754.9), "12:34");
  assert.equal(R.formatTime(5), "00:05");
  assert.equal(R.formatTime(3723), "1:02:03");
});

const REPORT = {
  sentences: [
    { id: 152, start: 754, en: "We have different parameters.", vi: "Có các parameters.", issues: [
      { key: "english_word:152:parameters", type: "english_word", words: ["parameters"], ignored: false },
      { key: "speaker_label:152:sara beery:", type: "speaker_label", label: "SARA BEERY:", ignored: true },
    ] },
    { id: 212, start: 900, en: "Does that make sense?", vi: "Như vậy có منط?", issues: [
      { key: "foreign_script:212:منط", type: "foreign_script", words: ["منط"], ignored: false },
    ] },
    { id: 300, start: 1000, en: "x", vi: "y", issues: [
      { key: "length_ratio:300", type: "length_ratio", ratio: 0.4, ignored: true },
    ] },
  ],
};

test("countGroups: đếm theo câu, 'Đã bỏ qua' tách khỏi số mở", () => {
  const c = R.countGroups(REPORT);
  assert.equal(c.open, 2);
  assert.equal(c.sentences, 2);
  assert.equal(c.ignored, 2); // câu 152 (một vấn đề bỏ qua) và câu 300
  assert.deepEqual(c.byType, { english_word: 1, foreign_script: 1 });
  // câu có hai cụm tiếng Anh → tính 1
  const multi = {
    sentences: [{ id: 1, issues: [
      { key: "english_word:1:parameters", type: "english_word", words: ["parameters"], ignored: false },
      { key: "english_word:1:cost", type: "english_word", words: ["cost"], ignored: false },
    ] }],
  };
  assert.deepEqual(R.countGroups(multi), { open: 1, ignored: 0, byType: { english_word: 1 }, sentences: 1 });
  assert.deepEqual(R.countGroups({ sentences: [] }), { open: 0, ignored: 0, byType: {}, sentences: 0 });
  // báo cáo cũ còn trường glossary → bị bỏ qua, không tính
  assert.equal(R.countGroups({ ...REPORT, glossary: [{ term: "x", issues: [{ type: "gloss", ignored: false }] }] }).open, 2);
});

test("visibleItems theo tab và chip", () => {
  assert.deepEqual(R.visibleItems(REPORT, "sentences").map((x) => x.row.id), [152, 212]);
  assert.deepEqual(R.visibleItems(REPORT, "sentences", "foreign_script").map((x) => x.row.id), [212]);
  assert.deepEqual(R.visibleItems(REPORT, "sentences")[0].issues.map((i) => i.type), ["english_word"]);
  const ignored = R.visibleItems(REPORT, "ignored");
  assert.deepEqual(ignored.map((x) => [x.kind, x.row.id, x.issues[0].type]), [
    ["sentence", 152, "speaker_label"],
    ["sentence", 300, "length_ratio"],
  ]);
});

test("selectAllInfo: chọn tất cả câu đang hiện theo bộ lọc (D129)", () => {
  assert.deepEqual(R.selectAllInfo(REPORT, "sentences", null, new Set()), { ids: [152, 212], remaining: 2 });
  assert.deepEqual(R.selectAllInfo(REPORT, "sentences", "foreign_script", new Set()), { ids: [212], remaining: 1 });
  assert.deepEqual(R.selectAllInfo(REPORT, "sentences", null, new Set([152])), { ids: [152, 212], remaining: 1 });
  assert.deepEqual(R.selectAllInfo(REPORT, "sentences", null, [152, 212, 999]), { ids: [152, 212], remaining: 0 });
  assert.deepEqual(R.selectAllInfo(REPORT, "ignored", null, new Set()), { ids: [], remaining: 0 });
  assert.deepEqual(R.selectAllInfo(null, "sentences", null, new Set()), { ids: [], remaining: 0 });
});

test("describeIssue bằng tiếng Việt và badge", () => {
  assert.equal(R.describeIssue(REPORT.sentences[0].issues[0]), "Còn từ tiếng Anh: “parameters”");
  assert.equal(R.describeIssue(REPORT.sentences[0].issues[1]), "Mất nhãn người nói SARA BEERY:");
  assert.deepEqual(R.SENTENCE_TYPES, ["english_word", "foreign_script", "speaker_label", "length_ratio"]);
  assert.match(R.describeIssue({ type: "length_ratio", ratio: 0.4 }), /0\.40/);
  assert.equal(R.badgeText(0), "");
  assert.equal(R.badgeText(12), "12");
  assert.equal(R.badgeText(250), "99+");
  assert.deepEqual(R.sentenceMarks(REPORT.sentences[1]), ["منط"]);
});


// ---------------------------------------------------------------- improve-extension-ux 2.4 (D44)

test("sameWord: bảng ca dùng chung với server (_forms)", () => {
  const fs = require("node:fs");
  const path = require("node:path");
  const file = path.join(__dirname, "..", "..", "server", "tests", "fixtures", "word_forms_cases.json");
  const { cases } = JSON.parse(fs.readFileSync(file, "utf8"));
  assert.ok(cases.length >= 8);
  for (const [a, b, match] of cases) {
    assert.equal(R.sameWord(a, b), match, `${a} / ${b}`);
    assert.equal(R.sameWord(b, a), match, `${b} / ${a}`);
  }
});

test("wordForms: dạng gốc như _forms", () => {
  assert.deepEqual([...R.wordForms("Classes")].sort(), ["class", "classe", "classes"]);
  assert.deepEqual([...R.wordForms("model's")], ["model"]);
  assert.deepEqual([...R.wordForms("as")], ["as"]);
});

test("conflictFor: trả các từ khớp trong danh sách", () => {
  assert.deepEqual(R.conflictFor("parameters", ["layer", "parameter", "data set"]), ["parameter"]);
  assert.deepEqual(R.conflictFor("Data Set", ["data set", "data sets", "dataset"]), ["data set", "data sets"]);
  assert.deepEqual(R.conflictFor("pixel", ["layer"]), []);
  assert.deepEqual(R.conflictFor("", ["a"]), []);
  assert.deepEqual(R.conflictFor("layer", undefined), []);
});


test("Không còn hàm glossary cũ (task 8.2)", () => {
  for (const name of ["glossaryPayload", "estimateSuggest", "termIssueCount", "allowConflict", "excludeConflicts"]) {
    assert.equal(R[name], undefined, name);
  }
});
