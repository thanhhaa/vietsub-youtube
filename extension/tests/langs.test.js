// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const L = require("../langs.js");

test("langs: chỉ có tiếng Việt làm ngôn ngữ đích, nguồn en đọc bằng IPA, giọng en-GB", () => {
  assert.deepEqual(Object.keys(L.TARGET_LANGS), ["vi"]);
  assert.equal(L.TARGET_LANGS.vi.label, "Tiếng Việt");
  assert.equal(L.TARGET_LANGS.vi.promptName, "tiếng Việt");
  assert.deepEqual({ ...L.READING_SYSTEMS }, { en: "IPA" });
  assert.equal(L.TTS_LANGS.en, "en-GB");
  assert.equal(L.SOURCE_LANG, "en");
});

test("pairKey: cặp hỗ trợ → 'en-vi'; ngôn ngữ lạ → lỗi", () => {
  assert.equal(L.pairKey("en", "vi"), "en-vi");
  assert.throws(() => L.pairKey("en", "fr"), /đích/);
  assert.throws(() => L.pairKey("ja", "vi"), /nguồn/);
});

test("normalizeTarget: giá trị lạ → mặc định vi", () => {
  assert.equal(L.normalizeTarget("vi"), "vi");
  assert.equal(L.normalizeTarget("zz"), "vi");
  assert.equal(L.normalizeTarget(undefined), "vi");
});
