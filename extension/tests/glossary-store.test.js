// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const { LIMIT, normKey, storageKey, createGlossaryStore } = require("../glossary-store.js");

/** Giả `chrome.storage.local` trong bộ nhớ. */
function memoryStorage(initial) {
  const data = { ...(initial || {}) };
  return {
    data,
    writes: 0,
    async get(key) {
      return key in data ? { [key]: structuredClone(data[key]) } : {};
    },
    async set(obj) {
      this.writes += 1;
      for (const [k, v] of Object.entries(obj)) data[k] = structuredClone(v);
    },
    async remove(key) {
      delete data[key];
    },
  };
}

function clock(start = 1000) {
  let t = start;
  return () => (t += 1);
}

const LOSS = { term: "Loss", lemma: "Loss", reading: "lɒs", pos: "n", meaning: "Hàm mất mát",
  context: "We minimize the loss.", videoId: "abcdefghijk" };

test("normKey: chữ thường, gộp khoảng trắng", () => {
  assert.equal(normKey("  Gradient \t Descent "), "gradient descent");
  assert.equal(storageKey("en", "vi"), "glossary:en-vi");
});

test("upsert tạo mục đủ trường; get/list đọc lại", async () => {
  const storage = memoryStorage();
  const g = createGlossaryStore(storage, { now: clock() });
  const { entry, created, evicted } = await g.upsert("en", "vi", { ...LOSS, reading: "/lɒs/" });
  assert.equal(created, true);
  assert.deepEqual(evicted, []);
  assert.deepEqual(Object.keys(entry).sort(),
    ["addedAt", "context", "lemma", "meaning", "pos", "reading", "src", "term", "tgt", "updatedAt", "videoId"]);
  assert.equal(entry.reading, "lɒs");
  assert.equal((await g.get("en", "vi", "LOSS")).meaning, "Hàm mất mát");
  assert.ok(storage.data["glossary:en-vi"].loss);
});

test("Tra lại từ đã có: vẫn một mục, nghĩa và cách đọc mới, giữ addedAt", async () => {
  const g = createGlossaryStore(memoryStorage(), { now: clock() });
  const first = (await g.upsert("en", "vi", LOSS)).entry;
  const again = await g.upsert("en", "vi", { ...LOSS, term: "loss", reading: "lɒs.ɪz", meaning: "Tổn thất" });
  assert.equal(again.created, false);
  const all = await g.list("en", "vi");
  assert.equal(all.length, 1);
  assert.equal(all[0].meaning, "Tổn thất");
  assert.equal(all[0].reading, "lɒs.ɪz");
  assert.equal(all[0].term, "Loss"); // giữ cách viết lúc thêm
  assert.equal(all[0].addedAt, first.addedAt);
  assert.ok(all[0].updatedAt > first.updatedAt);
});

test("Lọc: 'gra' chỉ còn 'gradient descent'; list mới nhất trước", async () => {
  const g = createGlossaryStore(memoryStorage(), { now: clock() });
  for (const term of ["loss", "gradient descent", "bias"]) {
    await g.upsert("en", "vi", { ...LOSS, term, lemma: term });
  }
  assert.deepEqual((await g.list("en", "vi", "gra")).map((e) => e.term), ["gradient descent"]);
  assert.deepEqual((await g.list("en", "vi")).map((e) => e.term), ["bias", "gradient descent", "loss"]);
  assert.deepEqual((await g.list("en", "vi", "  GRA ")).map((e) => e.term), ["gradient descent"]);
});

test("Vượt giới hạn: vẫn LIMIT mục, có từ mới, mất mục cập nhật lâu nhất, ghi số mục đã gỡ", async () => {
  const map = {};
  for (let i = 0; i < LIMIT; i += 1) {
    const term = `word${i}`;
    // word0 là mục cập nhật lâu nhất dù được thêm sau cùng trong map
    map[term] = { ...LOSS, term, src: "en", tgt: "vi", addedAt: 10, updatedAt: i === 0 ? 1 : 100 + i };
  }
  const storage = memoryStorage({ "glossary:en-vi": map });
  const g = createGlossaryStore(storage, { now: () => 1e9 });
  const { evicted } = await g.upsert("en", "vi", { ...LOSS, term: "brand new" });
  const all = await g.list("en", "vi");
  assert.equal(all.length, LIMIT);
  assert.ok(all.some((e) => e.term === "brand new"));
  assert.ok(!all.some((e) => e.term === "word0"));
  assert.deepEqual(evicted.map((e) => e.term), ["word0"]);
  assert.deepEqual(await g.eviction("en", "vi"), { count: 1, at: 1e9 });
  await g.clearEviction("en", "vi");
  assert.equal(await g.eviction("en", "vi"), null);
});

test("remove gỡ mục; mục không có → false", async () => {
  const g = createGlossaryStore(memoryStorage(), { now: clock() });
  await g.upsert("en", "vi", LOSS);
  assert.equal(await g.remove("en", "vi", " loss "), true);
  assert.equal(await g.remove("en", "vi", "loss"), false);
  assert.deepEqual(await g.list("en", "vi"), []);
});

test("upsert từ chối mục thiếu từ hoặc thiếu nghĩa, không ghi gì", async () => {
  const storage = memoryStorage();
  const g = createGlossaryStore(storage, { now: clock() });
  await assert.rejects(g.upsert("en", "vi", { ...LOSS, term: "  " }));
  await assert.rejects(g.upsert("en", "vi", { ...LOSS, meaning: "" }));
  assert.equal(storage.writes, 0);
});

test("cặp ngôn ngữ lạ → lỗi, không ghi vào khoá lạ", async () => {
  const storage = memoryStorage();
  const g = createGlossaryStore(storage, { now: clock() });
  await assert.rejects(g.upsert("en", "fr", LOSS));
  assert.deepEqual(storage.data, {});
});
