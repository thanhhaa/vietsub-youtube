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

test("glossaryPayload: chuẩn hoá khoảng trắng, bỏ mục rỗng, loại trừ không trùng", () => {
  assert.deepEqual(R.glossaryPayload([{ en: " linear layer ", vi: " lớp  tuyến\ntính " }, { en: "", vi: "x" }], ["a", "a", " "]), {
    terms: [{ en: "linear layer", vi: "lớp tuyến tính" }],
    exclude: ["a"],
  });
});

test("formatCost và chi phí ước tính", () => {
  assert.equal(R.formatCost(0.0123), "~$0.012");
  assert.equal(R.formatCost(0.0004), "<$0.001");
  assert.equal(R.formatCost(0), "$0");
  assert.equal(R.formatActualCost(0.00421), "$0.0042");
  const est = { retranslate_per_sentence_usd: 0.0005, suggest_base_usd: 0.002, suggest_per_phrase_usd: 0.0001 };
  assert.equal(R.formatCost(R.estimateRetranslate(est, 5)), "~$0.003");
  assert.ok(Math.abs(R.estimateSuggest(est, 2) - 0.0022) < 1e-12);
  assert.equal(R.estimateSuggest(null, 2), 0);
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
  glossary: [
    { term: "sigmoid", vi: "hàm sigmoid", source: "override", issues: [
      { key: "gloss:sigmoid:self_term", type: "gloss", reason: "self_term", words: ["sigmoid"], ignored: false },
    ] },
  ],
};

test("countGroups: đếm theo mục, 'Đã bỏ qua' tách khỏi số mở, tổng = câu + glossary", () => {
  const c = R.countGroups(REPORT);
  assert.equal(c.open, 3);
  assert.equal(c.open, c.sentences + c.glossary);
  assert.equal(c.ignored, 2); // câu 152 (một vấn đề bỏ qua) và câu 300
  assert.equal(c.sentences, 2);
  assert.equal(c.glossary, 1);
  assert.deepEqual(c.byType, { english_word: 1, foreign_script: 1, gloss: 1 });
  // câu có hai cụm tiếng Anh + thuật ngữ có hai lý do → mỗi mục tính 1
  const multi = {
    sentences: [{ id: 1, issues: [
      { key: "english_word:1:parameters", type: "english_word", words: ["parameters"], ignored: false },
      { key: "english_word:1:cost", type: "english_word", words: ["cost"], ignored: false },
    ] }],
    glossary: [{ term: "sigmoid", issues: [
      { key: "gloss:sigmoid:starts_english", type: "gloss", reason: "starts_english", ignored: false },
      { key: "gloss:sigmoid:self_term", type: "gloss", reason: "self_term", ignored: true },
    ] }],
  };
  assert.deepEqual(R.countGroups(multi), { open: 2, ignored: 1, byType: { english_word: 1, gloss: 1 }, sentences: 1, glossary: 1 });
  assert.deepEqual(R.countGroups({ sentences: [], glossary: [] }), { open: 0, ignored: 0, byType: {}, sentences: 0, glossary: 0 });
});

test("visibleItems theo tab và chip", () => {
  assert.deepEqual(R.visibleItems(REPORT, "sentences").map((x) => x.row.id), [152, 212]);
  assert.deepEqual(R.visibleItems(REPORT, "sentences", "foreign_script").map((x) => x.row.id), [212]);
  assert.deepEqual(R.visibleItems(REPORT, "sentences")[0].issues.map((i) => i.type), ["english_word"]);
  assert.deepEqual(R.visibleItems(REPORT, "glossary").map((x) => x.row.term), ["sigmoid"]);
  const ignored = R.visibleItems(REPORT, "ignored");
  assert.deepEqual(ignored.map((x) => [x.kind, x.row.id, x.issues[0].type]), [
    ["sentence", 152, "speaker_label"],
    ["sentence", 300, "length_ratio"],
  ]);
});

test("describeIssue bằng tiếng Việt và badge", () => {
  assert.equal(R.describeIssue(REPORT.sentences[0].issues[0]), "Giữ tiếng Anh ngoài glossary: “parameters”");
  assert.equal(R.describeIssue(REPORT.sentences[0].issues[1]), "Mất nhãn người nói SARA BEERY:");
  assert.equal(R.describeIssue(REPORT.glossary[0].issues[0]), "nghĩa chứa chính thuật ngữ: “sigmoid”");
  assert.match(R.describeIssue({ type: "length_ratio", ratio: 0.4 }), /0\.40/);
  assert.equal(R.badgeText(0), "");
  assert.equal(R.badgeText(12), "12");
  assert.equal(R.badgeText(250), "99+");
  assert.deepEqual(R.sentenceMarks(REPORT.sentences[1]), ["منط"]);
});

test("termIssueCount: đếm câu còn báo thiếu thuật ngữ (D37), khác hoa thường, bỏ qua mục đã bỏ qua", () => {
  const mt = (id, term, ignored = false) => ({ key: `missing_term:${id}:${term.toLowerCase()}`, type: "missing_term", terms: [term], ignored });
  const report = {
    sentences: [
      { id: 4, issues: [mt(4, "Go")] },
      { id: 19, issues: [mt(19, "Go"), mt(19, "system")] },
      { id: 70, issues: [mt(70, "go", true)] }, // đã bỏ qua → không tính
      { id: 80, issues: [mt(80, "system")] },
      { id: 90, issues: [{ key: "english_word:90:go", type: "english_word", words: ["go"], ignored: false }] },
    ],
    glossary: [],
  };
  assert.equal(R.termIssueCount(report, "Go"), 2);
  assert.equal(R.termIssueCount(report, " GO "), 2);
  assert.equal(R.termIssueCount(report, "system"), 2);
  assert.equal(R.termIssueCount(report, "accuracy"), 0);
  assert.equal(R.termIssueCount(report, ""), 0);
  assert.equal(R.termIssueCount(null, "Go"), 0);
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


// ---------------------------------------------------------------- improve-extension-ux 8.1 (D44)

const CONFLICT_REPORT = {
  allowlist: ["data set", "input"],
  builtin_allow: ["video", "internet"],
  excluded: ["layer", "parameter"],
  conflicts: [],
};

test("allowConflict: Luôn cho phép một từ đang luôn dịch", () => {
  const r = R.allowConflict("layer", CONFLICT_REPORT);
  assert.equal(r.resolve, true);
  assert.equal(r.lines.length, 1);
  assert.match(r.lines[0], /“layer” đang được đánh dấu luôn dịch \(`layer: ~`\)/);
  assert.match(r.lines[0], /Accept sẽ gỡ/);
});

test("excludeConflicts: Luôn dịch một từ đang được cho phép", () => {
  const r = R.excludeConflicts(["Data Set"], CONFLICT_REPORT);
  assert.deepEqual(r.unallow, ["data set"]);
  assert.equal(r.lines.length, 1);
  assert.match(r.lines[0], /đang được cho phép/);
  assert.match(r.lines[0], /gỡ nó khỏi danh sách cho phép/);
});

test("allowConflict: dạng số nhiều nêu xung đột với “parameter”", () => {
  const r = R.allowConflict("parameters", CONFLICT_REPORT);
  assert.equal(r.resolve, true);
  assert.match(r.lines[0], /xung đột với “parameter”/);
  assert.match(r.lines[0], /`parameter: ~`/);
});

test("excludeConflicts: từ có sẵn của hệ thống vẫn không bị báo, không gửi unallow", () => {
  const r = R.excludeConflicts(["video"], CONFLICT_REPORT);
  assert.deepEqual(r.unallow, []);
  assert.deepEqual(r.lines, ["“video” thuộc danh sách có sẵn — vẫn không bị báo trong câu VI dù đã luôn dịch."]);
});

test("không có xung đột → thanh xác nhận như cũ", () => {
  assert.deepEqual(R.allowConflict("pixel", CONFLICT_REPORT), { lines: [], resolve: false });
  assert.deepEqual(R.excludeConflicts(["jailbreak"], CONFLICT_REPORT), { lines: [], unallow: [] });
  // báo cáo cũ (server chưa cập nhật) không có các trường mới
  assert.deepEqual(R.allowConflict("layer", { open: 1 }), { lines: [], resolve: false });
  assert.deepEqual(R.excludeConflicts(["data set"], null), { lines: [], unallow: [] });
});
