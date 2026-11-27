// Chạy: cd extension && node --test
// Tra từ trên overlay (task 7.2, 7.3, 7.3b; spec word-lookup; D111, D122): tách từ, hộp tra từ, phát âm.
const test = require("node:test");
const assert = require("node:assert/strict");
const { fakeDocument, memoryStorage } = require("./fake-dom.js");
const { tokenizeLine, phraseOf } = require("../cues.js");
const { createGlossaryStore } = require("../glossary-store.js");
const { createLookupBox } = require("../word-lookup.js");
const { createSpeaker, pickVoice } = require("../speak.js");

const SENTENCE = "We minimize the loss with gradient descent.";
const LOSS = { text: "loss", lemma: "Loss", reading: "lɒs", part_of_speech: "n", meaning: "Hàm mất mát", src: "en", tgt: "vi" };

// ------------------------------------------------------------------ tách từ (7.2)

test("tokenizeLine: ghép lại đúng chuỗi gốc, tách từ và dấu câu", () => {
  const toks = tokenizeLine(SENTENCE);
  assert.equal(toks.map((t) => t.text).join(""), SENTENCE);
  assert.deepEqual(toks.filter((t) => t.word).map((t) => t.text),
    ["We", "minimize", "the", "loss", "with", "gradient", "descent"]);
  assert.equal(toks.at(-1).text, ".");
});

test("tokenizeLine: giữ nguyên từ có dấu nháy, gạch nối, số, chữ có dấu", () => {
  const words = (s) => tokenizeLine(s).filter((t) => t.word).map((t) => t.text);
  assert.deepEqual(words("I don't use state-of-the-art GPT-4, it’s fine."),
    ["I", "don't", "use", "state-of-the-art", "GPT-4", "it’s", "fine"]);
  assert.deepEqual(words("café naïve 3.5"), ["café", "naïve", "3.5"]);
  assert.deepEqual(tokenizeLine(""), []);
  assert.deepEqual(tokenizeLine(undefined), []);
});

test("phraseOf: một từ, cụm kéo xuôi/ngược, bỏ dấu câu ở hai đầu", () => {
  const toks = tokenizeLine(SENTENCE);
  const idx = (w) => toks.findIndex((t) => t.text === w);
  assert.equal(phraseOf(toks, idx("loss"), idx("loss")), "loss");
  assert.equal(phraseOf(toks, idx("gradient"), idx("descent")), "gradient descent");
  assert.equal(phraseOf(toks, idx("descent"), idx("gradient")), "gradient descent");
  assert.equal(phraseOf(toks, idx("descent"), toks.length - 1), "descent");
  assert.equal(phraseOf(toks, -1, -1), "");
});

// ------------------------------------------------------------------ hộp tra từ (7.3)

function setup({ playing = true, saved, respond, speakResult } = {}) {
  const storage = memoryStorage();
  const store = createGlossaryStore(storage, { now: () => 1 });
  const sent = [];
  const video = { playing, pauses: 0, plays: 0 };
  const spoken = [];
  const box = createLookupBox({
    doc: fakeDocument,
    send: async (msg) => {
      sent.push(structuredClone(msg));
      if (respond) return respond(msg);
      if (msg.type === "lookupWord") {
        const saved = msg.save ? await store.upsert("en", "vi", { term: msg.text, lemma: LOSS.lemma, reading: LOSS.reading,
          pos: LOSS.part_of_speech, meaning: LOSS.meaning, context: msg.sentence }) : null;
        return { ok: true, result: { lookup: { ...LOSS, text: msg.text }, saved } };
      }
      if (msg.type === "saveLookup") {
        const saved = await store.upsert("en", "vi", { term: msg.lookup.text, lemma: msg.lookup.lemma, reading: msg.lookup.reading,
          pos: msg.lookup.part_of_speech, meaning: msg.lookup.meaning, context: msg.sentence });
        return { ok: true, result: { lookup: msg.lookup, saved } };
      }
      return { ok: false, error: { message: "?" } };
    },
    store,
    speaker: { speak: async (text, lang) => { spoken.push({ text, lang }); return speakResult || { ok: true }; } },
    getTarget: async () => "vi",
    video: {
      isPlaying: () => video.playing,
      pause: () => { video.pauses += 1; video.playing = false; },
      play: () => { video.plays += 1; video.playing = true; },
    },
  });
  const seed = saved ? store.upsert("en", "vi", saved) : Promise.resolve();
  const buttons = () => box.element.findAll((n) => n.tagName === "BUTTON").map((b) => b.textContent);
  const click = (label) => box.element.find((n) => n.tagName === "BUTTON" && n.textContent === label).dispatch("click");
  return { box, sent, video, spoken, storage, store, seed, buttons, click };
}

test("Bấm một từ: hộp có 3 nút, không gửi request, video dừng", async () => {
  const t = setup();
  await t.box.open({ text: "loss", sentence: SENTENCE, videoId: "abcdefghijk" });
  assert.equal(t.box.element.hidden, false);
  assert.deepEqual(t.buttons(), ["×", "Thêm vào glossary", "Dịch nghĩa", "Phát âm"]);
  assert.equal(t.sent.length, 0);
  assert.equal(t.video.pauses, 1);
});

test("Đang phát rồi tra từ: đóng hộp thì phát tiếp", async () => {
  const t = setup({ playing: true });
  await t.box.open({ text: "loss", sentence: SENTENCE });
  t.box.close();
  assert.equal(t.video.plays, 1);
  assert.equal(t.box.element.hidden, true);
});

test("Đang dừng rồi tra từ: đóng hộp vẫn dừng", async () => {
  const t = setup({ playing: false });
  await t.box.open({ text: "loss", sentence: SENTENCE });
  await t.click("×");
  assert.equal(t.video.pauses, 0);
  assert.equal(t.video.plays, 0);
});

test("Chọn từ khác khi hộp đang mở: không dừng/phát lại, vẫn nhớ trạng thái phát ban đầu", async () => {
  const t = setup({ playing: true });
  await t.box.open({ text: "loss", sentence: SENTENCE });
  await t.box.open({ text: "descent", sentence: SENTENCE });
  assert.equal(t.video.pauses, 1);
  t.box.close();
  assert.equal(t.video.plays, 1);
});

test("Dịch nghĩa không lưu: một request save=false, hộp hiện IPA và nghĩa, sổ từ trống", async () => {
  const t = setup();
  await t.box.open({ text: "loss", sentence: SENTENCE, videoId: "abcdefghijk" });
  await t.click("Dịch nghĩa");
  assert.deepEqual(t.sent, [{ type: "lookupWord", text: "loss", sentence: SENTENCE, videoId: "abcdefghijk", save: false }]);
  assert.match(t.box.element.textContent, /Loss \/lɒs\/ \(n\): Hàm mất mát/);
  assert.deepEqual(t.buttons(), ["×", "Thêm vào glossary", "Phát âm"]);
  assert.deepEqual(t.storage.data, {});
});

test("Thêm sau khi dịch nghĩa: dùng lại kết quả (saveLookup), không tra lần hai", async () => {
  const t = setup();
  await t.box.open({ text: "gradient descent", sentence: SENTENCE });
  await t.click("Dịch nghĩa");
  await t.click("Thêm vào glossary");
  assert.deepEqual(t.sent.map((m) => m.type), ["lookupWord", "saveLookup"]);
  assert.equal((await t.store.get("en", "vi", "gradient descent")).meaning, "Hàm mất mát");
  assert.match(t.box.element.textContent, /Đã thêm vào glossary/);
  assert.deepEqual(t.buttons(), ["×", "Tra lại", "Phát âm"]);
});

test("Thêm thẳng không dịch trước: đúng một request save=true", async () => {
  const t = setup();
  await t.box.open({ text: "overfitting", sentence: "Dropout reduces overfitting." });
  await t.click("Thêm vào glossary");
  assert.equal(t.sent.length, 1);
  assert.equal(t.sent[0].save, true);
  assert.ok(await t.store.get("en", "vi", "overfitting"));
});

test("Từ đã có trong glossary: hiện ngay mục đã lưu, Tra lại + Phát âm, không request", async () => {
  const t = setup({ saved: { term: "loss", lemma: "Loss", reading: "lɒs", pos: "n", meaning: "Hàm mất mát" } });
  await t.seed;
  await t.box.open({ text: "Loss", sentence: "Another video's Loss." });
  assert.equal(t.sent.length, 0);
  assert.match(t.box.element.textContent, /Đã có trong glossary/);
  assert.match(t.box.element.textContent, /Hàm mất mát/);
  assert.deepEqual(t.buttons(), ["×", "Tra lại", "Phát âm"]);
  await t.click("Tra lại");
  assert.equal(t.sent.length, 1);
  assert.equal(t.sent[0].save, true);
});

test("Tra lỗi khi thêm: hiện lỗi, sổ từ không đổi", async () => {
  const t = setup({ respond: () => ({ ok: false, error: { code: "no_key", message: 'Chưa có key OpenAI. Mở popup Vietsub, tab "Dịch vụ AI".' } }) });
  await t.box.open({ text: "loss", sentence: SENTENCE });
  await t.click("Thêm vào glossary");
  assert.match(t.box.element.textContent, /Chưa có key OpenAI/);
  assert.deepEqual(t.storage.data, {});
});

test("Phản hồi chứa thẻ HTML: hiện dạng chữ, không tạo phần tử img", async () => {
  const evil = "<img src=x onerror=alert(1)>";
  const t = setup({ respond: () => ({ ok: true, result: { lookup: { ...LOSS, meaning: evil }, saved: null } }) });
  await t.box.open({ text: "loss", sentence: SENTENCE });
  await t.click("Dịch nghĩa");
  assert.ok(t.box.element.textContent.includes(evil));
  assert.equal(t.box.element.findAll((n) => n.tagName === "IMG").length, 0);
});

test("Phát âm: gọi speaker với en-GB, không gửi request, video vẫn dừng", async () => {
  const t = setup();
  await t.box.open({ text: "descent", sentence: SENTENCE });
  await t.click("Phát âm");
  assert.deepEqual(t.spoken, [{ text: "descent", lang: "en-GB" }]);
  assert.equal(t.sent.length, 0);
  assert.equal(t.video.playing, false);
});

test("Phát âm lỗi (không có giọng): hộp báo lỗi", async () => {
  const t = setup({ speakResult: { ok: false, message: "Máy chưa có giọng đọc tiếng Anh." } });
  await t.box.open({ text: "descent", sentence: SENTENCE });
  await t.click("Phát âm");
  assert.match(t.box.element.textContent, /chưa có giọng đọc tiếng Anh/);
});

// ------------------------------------------------------------------ phát âm (7.3b)

function fakeSynth(voices, { late = false } = {}) {
  const calls = [];
  const listeners = {};
  let list = late ? [] : voices;
  return {
    calls,
    speaking: false,
    pending: false,
    getVoices: () => list,
    addEventListener: (type, fn) => { listeners[type] = fn; },
    removeEventListener: () => {},
    speak: (u) => calls.push({ type: "speak", text: u.text, lang: u.lang, rate: u.rate, voice: u.voice }),
    cancel: () => calls.push({ type: "cancel" }),
    fire() { list = voices; listeners.voiceschanged && listeners.voiceschanged(); },
  };
}
class FakeUtterance {
  constructor(text) { this.text = text; }
}
const GB = { name: "Daniel", lang: "en-GB", localService: true };
const US = { name: "Samantha", lang: "en-US", localService: true };
const FR = { name: "Thomas", lang: "fr-FR", localService: true };
const GOOGLE_UK = { name: "Google UK English Female", lang: "en-GB", localService: false };

test("Phát âm một từ: speak đúng một lần với en-GB, tốc độ 0.9", async () => {
  const synth = fakeSynth([US, GB, FR]);
  const res = await createSpeaker({ synth, Utterance: FakeUtterance }).speak("descent", "en-GB");
  assert.deepEqual(res, { ok: true });
  assert.equal(synth.calls.length, 1);
  assert.deepEqual(synth.calls[0], { type: "speak", text: "descent", lang: "en-GB", rate: 0.9, voice: GB });
});

test("Máy chỉ có en-US: dùng giọng đó", async () => {
  const synth = fakeSynth([FR, US]);
  await createSpeaker({ synth, Utterance: FakeUtterance }).speak("descent", "en-GB");
  assert.equal(synth.calls[0].voice, US);
  assert.equal(pickVoice([{ lang: "en_AU" }], "en-GB").lang, "en_AU");
});

test("Không có giọng tiếng Anh: báo lỗi, không speak", async () => {
  const synth = fakeSynth([FR]);
  const res = await createSpeaker({ synth, Utterance: FakeUtterance, waitMs: 10 }).speak("descent", "en-GB");
  assert.equal(res.ok, false);
  assert.match(res.message, /giọng đọc tiếng Anh/);
  assert.equal(synth.calls.length, 0);
});

test("getVoices rỗng lúc đầu: chờ voiceschanged rồi đọc", async () => {
  const synth = fakeSynth([GB], { late: true });
  const p = createSpeaker({ synth, Utterance: FakeUtterance }).speak("loss", "en-GB");
  synth.fire();
  assert.deepEqual(await p, { ok: true });
  assert.equal(synth.calls[0].voice, GB);
});

test("Bấm lại khi đang đọc: cancel rồi đọc lại", async () => {
  const synth = fakeSynth([GB]);
  synth.speaking = true;
  await createSpeaker({ synth, Utterance: FakeUtterance }).speak("loss", "en-GB");
  assert.deepEqual(synth.calls.map((c) => c.type), ["cancel", "speak"]);
});

test("Phát âm không gọi fetch", async () => {
  const original = globalThis.fetch;
  let fetched = 0;
  globalThis.fetch = async () => { fetched += 1; };
  try {
    await createSpeaker({ synth: fakeSynth([GB]), Utterance: FakeUtterance }).speak("loss", "en-GB");
  } finally {
    globalThis.fetch = original;
  }
  assert.equal(fetched, 0);
});

test("Không dùng giọng online (Google UK English): chọn giọng trên máy, không có thì báo lỗi", async () => {
  // danh sách giống Chrome trên macOS: giọng online đứng trước vẫn không được chọn
  assert.equal(pickVoice([GOOGLE_UK, US, GB], "en-GB"), GB);
  assert.equal(pickVoice([GOOGLE_UK, US], "en-GB"), US);
  const synth = fakeSynth([GOOGLE_UK, FR]);
  const res = await createSpeaker({ synth, Utterance: FakeUtterance, waitMs: 10 }).speak("loss", "en-GB");
  assert.equal(res.ok, false);
  assert.equal(synth.calls.length, 0);
});
