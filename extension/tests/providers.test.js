// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const { PROVIDERS, PROVIDER_IDS, isProvider } = require("../providers.js");

test("providers: đúng 5 dịch vụ, chỉ id/nhãn/loại key/ghi chú, không có URL", () => {
  assert.deepEqual([...PROVIDER_IDS], ["openai", "deepgram", "revai", "assemblyai", "google"]);
  assert.deepEqual(PROVIDERS.map((p) => p.label), ["OpenAI", "Deepgram", "Rev.ai", "AssemblyAI", "Google Cloud"]);
  assert.equal(PROVIDERS.find((p) => p.id === "revai").keyKind, "Access token");
  assert.equal(PROVIDERS.find((p) => p.id === "google").note, "Voice sub");
  for (const p of PROVIDERS) {
    assert.deepEqual(Object.keys(p).sort(), ["id", "keyKind", "label", "note"]);
    assert.ok(!/https?:/.test(JSON.stringify(p)));
  }
  assert.ok(isProvider("openai") && !isProvider("gemini") && !isProvider("whisper"));
});
