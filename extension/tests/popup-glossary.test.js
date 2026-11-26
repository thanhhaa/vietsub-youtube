// Chạy: cd extension && node --test
// Tab "Glossary" (task 6.4) và thanh tab (task 6.1) với DOM giả.
const test = require("node:test");
const assert = require("node:assert/strict");
const { FakeElement, fakeDocument, memoryStorage } = require("./fake-dom.js");
const { createGlossaryStore, LIMIT } = require("../glossary-store.js");
const { createGlossaryTab, entryLabel } = require("../popup-glossary.js");
const { createTabs, normalizeTab } = require("../popup-tabs.js");

function setupGlossary(initial) {
  const storage = memoryStorage(initial);
  let t = 1000;
  const store = createGlossaryStore(storage, { now: () => (t += 1) });
  const els = {
    filter: fakeDocument.createElement("input"),
    list: fakeDocument.createElement("ul"),
    empty: fakeDocument.createElement("p"),
    notice: fakeDocument.createElement("p"),
    count: fakeDocument.createElement("p"),
  };
  const tab = createGlossaryTab({ doc: fakeDocument, els, store });
  const terms = () => els.list.children.map((li) => li.dataset.term);
  return { storage, store, els, tab, terms };
}

const add = (store, term, extra = {}) =>
  store.upsert("en", "vi", { term, lemma: term, reading: "r", pos: "n", meaning: `nghĩa ${term}`, ...extra });

test("entryLabel: dạng <Từ> /<IPA>/ (<từ loại>): <Nghĩa>", () => {
  assert.deepEqual(entryLabel({ term: "habits", lemma: "Habit", reading: "ˈhæb.ɪt", pos: "n", meaning: "Thói quen" }),
    { head: "Habit", rest: " /ˈhæb.ɪt/ (n): Thói quen" });
  assert.deepEqual(entryLabel({ term: "AI", lemma: "", reading: "", pos: "", meaning: "Trí tuệ nhân tạo" }),
    { head: "AI", rest: ": Trí tuệ nhân tạo" });
});

test("Glossary trống: hướng dẫn cách thêm từ", async () => {
  const { tab, els } = setupGlossary();
  await tab.render();
  assert.equal(els.list.children.length, 0);
  assert.equal(els.empty.hidden, false);
  assert.match(els.empty.textContent, /Thêm vào glossary/);
});

test("Lọc 'gra' chỉ còn 'gradient descent'; danh sách mới nhất trước", async () => {
  const { tab, els, store, terms } = setupGlossary();
  for (const w of ["loss", "gradient descent", "bias"]) await add(store, w);
  await tab.render();
  assert.deepEqual(terms(), ["bias", "gradient descent", "loss"]);
  assert.equal(els.count.textContent, "3 mục");
  els.filter.value = "gra";
  await els.filter.dispatch("input");
  assert.deepEqual(terms(), ["gradient descent"]);
  els.filter.value = "zzz";
  await tab.render();
  assert.deepEqual(terms(), []);
  assert.match(els.empty.textContent, /Không có mục nào khớp/);
});

test("Xoá một mục: glossary không còn mục đó", async () => {
  const { tab, els, store, terms } = setupGlossary();
  for (const w of ["loss", "bias"]) await add(store, w);
  await tab.render();
  const li = els.list.children.find((x) => x.dataset.term === "loss");
  await li.find((n) => n.tagName === "BUTTON").dispatch("click");
  assert.deepEqual(terms(), ["bias"]);
  assert.equal(await store.get("en", "vi", "loss"), null);
});

test("Vượt giới hạn: tab báo đã gỡ mục cũ, bấm để ẩn", async () => {
  const map = {};
  for (let i = 0; i < LIMIT; i += 1) map[`w${i}`] = { term: `w${i}`, meaning: "m", src: "en", tgt: "vi", updatedAt: i + 1 };
  const { tab, els, store } = setupGlossary({ "glossary:en-vi": map });
  await add(store, "new word");
  await tab.render();
  assert.equal(els.notice.hidden, false);
  assert.match(els.notice.textContent, /gỡ 1 mục/);
  await els.notice.dispatch("click");
  assert.equal(els.notice.hidden, true);
});

test("Nghĩa có thẻ HTML hiện dạng chữ (chỉ textContent)", async () => {
  const { tab, els, store } = setupGlossary();
  await add(store, "x", { meaning: "<img src=x onerror=alert(1)>" });
  await tab.render();
  const spans = els.list.findAll((n) => n.tagName === "SPAN");
  assert.ok(spans.some((s) => s.textContent.includes("<img src=x onerror=alert(1)>")));
  assert.ok(!els.list.findAll((n) => n.tagName === "IMG").length);
});

test("Thanh tab: mặc định Phụ đề, nhớ tab qua popupTab, đổi tab không đụng panel khác", async () => {
  const names = ["subs", "glossary", "ai"];
  const buttons = Object.fromEntries(names.map((n) => [n, new FakeElement("button")]));
  const panels = Object.fromEntries(names.map((n) => [n, new FakeElement("main")]));
  const storage = memoryStorage();
  const changes = [];
  const tabs = createTabs({ buttons, panels, storage, onChange: (t) => changes.push(t) });
  assert.equal(await tabs.restore(), "subs");
  assert.deepEqual(names.map((n) => panels[n].hidden), [false, true, true]);
  panels.subs.children.push("file đang chọn");
  await buttons.ai.dispatch("click");
  assert.deepEqual(names.map((n) => panels[n].hidden), [true, true, false]);
  assert.equal(buttons.ai.attributes["aria-selected"], "true");
  assert.equal(storage.data.popupTab, "ai");
  assert.deepEqual(panels.subs.children, ["file đang chọn"]); // state tab Phụ đề còn nguyên
  // mở lại popup → vẫn tab Dịch vụ AI
  const again = createTabs({ buttons, panels, storage });
  assert.equal(await again.restore(), "ai");
  assert.deepEqual(changes, ["subs", "ai"]);
  assert.equal(normalizeTab("lạ"), "subs");
});
