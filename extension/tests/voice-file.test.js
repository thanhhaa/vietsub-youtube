// Chạy: cd extension && node --test
// File giọng nạp tay (add-voice-audio-file 3.1, 3.2): đọc Ogg, kho lưu, chuyển mảnh.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { memoryStorage, fakeIndexedDB } = require("./fake-dom.js");
const F = require("../voice-file.js");

const VID = "abc123def45";
const OTHER = "xyz987uvw65";
const FIXTURE = fs.readFileSync(path.join(__dirname, "fixtures", "voice-track.ogg"));
const NAME = "Intro to LLMs [abc123def45].vi.ogg";
const asFile = (bytes, name = NAME) => new File([bytes], name);
const isOurError = (err) => err instanceof F.VoiceFileError;
const codeOf = async (promise) => {
  try {
    await promise;
  } catch (err) {
    assert.ok(isOurError(err), `lỗi lạ: ${err && err.stack}`);
    return err.code;
  }
  return "ok";
};
const readCode = (bytes, videoId = VID) => codeOf(F.readVoiceFile(asFile(bytes), videoId));

// ------------------------------------------------------------------ dựng file Ogg

/** Một luồng Ogg từ các gói; mỗi trang tối đa `maxLaces` đoạn. Trang cuối có granule và cờ kết thúc. */
function ogg(packets, { granule = 312 + 48000 * 10, eos = true, maxLaces = 255 } = {}) {
  const pages = [];
  packets.forEach((packet) => {
    const laces = [...Array(Math.floor(packet.length / 255)).fill(255), packet.length % 255];
    for (let i = 0; i < laces.length; i += maxLaces) {
      const part = laces.slice(i, i + maxLaces);
      pages.push({ part, body: packet.subarray(i * 255, i * 255 + part.reduce((a, b) => a + b, 0)), continued: i > 0 });
    }
  });
  return Buffer.concat(pages.map(({ part, body, continued }, i) => {
    const last = i === pages.length - 1;
    const head = Buffer.alloc(27);
    head.write("OggS");
    head[5] = (continued ? 1 : 0) | (i === 0 ? 2 : 0) | (last && eos ? 4 : 0);
    head.writeBigInt64LE(BigInt(last ? granule : 0), 6);
    head.writeUInt32LE(77, 14);
    head.writeUInt32LE(i, 18);
    head[26] = part.length;
    return Buffer.concat([head, Buffer.from(part), body]);
  }));
}

const u32 = (n) => {
  const b = Buffer.alloc(4);
  b.writeUInt32LE(n);
  return b;
};
const sized = (text) => Buffer.concat([u32(Buffer.byteLength(text)), Buffer.from(text)]);
const OPUS_HEAD = Buffer.from("4f707573486561640101380180bb0000000000", "hex"); // pre-skip 312
const opusTags = (...tags) => Buffer.concat([Buffer.from("OpusTags"), sized("Lavf"), u32(tags.length), ...tags.map(sized)]);
const AUDIO = Buffer.alloc(300, 7);
const SEGMENTS = [[1, 0.5, 2], [2, 2, 3.25]];
const tagText = (over) => JSON.stringify({ v: 1, video_id: VID, segments: SEGMENTS, ...over });
const voiceOgg = (over, options) => ogg([OPUS_HEAD, opusTags(`VIETSUB=${tagText(over)}`, "encoder=x"), AUDIO], options);

// ------------------------------------------------------------------ đọc file (3.1)

test("file mẫu do server tạo: đúng ID, ba câu và thời lượng", async () => {
  assert.deepEqual(await F.readVoiceFile(asFile(FIXTURE), VID), {
    videoId: VID,
    segments: [[1, 0.5, 1.97], [2, 2, 3.2], [4, 5, 6.2]],
    duration: (297912 - 312) / 48000,
  });
});

test("tag dài nằm trên nhiều trang được ghép đúng, kể cả khi vượt phần đầu file đọc lần đầu", async () => {
  const many = Array.from({ length: 6000 }, (_, i) => [i, i, i + 0.75]);
  const bytes = voiceOgg({ segments: many });
  assert.ok(bytes.indexOf(AUDIO) > 70 * 1024);
  assert.deepEqual((await F.readVoiceFile(asFile(bytes), VID)).segments, many);
  for (const maxLaces of [1, 2, 3]) {
    assert.deepEqual((await F.readVoiceFile(asFile(voiceOgg({}, { maxLaces })), VID)).segments, SEGMENTS);
  }
});

test("gói tag dài đúng bội số của 255 byte", async () => {
  const base = opusTags(`VIETSUB=${tagText()}`, "pad=").length;
  const tags = opusTags(`VIETSUB=${tagText()}`, `pad=${"x".repeat(510 - base)}`);
  assert.equal(tags.length, 510);
  for (const maxLaces of [255, 2]) {
    assert.deepEqual((await F.readVoiceFile(asFile(ogg([OPUS_HEAD, tags, AUDIO], { maxLaces })), VID)).segments, SEGMENTS);
  }
});

test("chỉ đọc phần đầu và phần cuối của file lớn", async () => {
  const pages = Buffer.concat([voiceOgg({}, { eos: false }), Buffer.alloc(17 * 1024 * 1024), ogg([AUDIO])]);
  let read = 0;
  const file = { size: pages.length, slice: (a, b) => ((read += b - a), new Blob([pages.subarray(a, b)])) };
  assert.equal((await F.readVoiceFile(file, VID)).duration, 10);
  assert.ok(read < 200 * 1024, `đã đọc ${read} byte`);
});

test("file cắt cụt ở bất kỳ chỗ nào → báo file hỏng", async () => {
  const cuts = new Set([0, 1, 3, 4, 26, 27, 46, 47, 222, 223, 224, 2503, 14812, 20526, FIXTURE.length - 1]);
  for (let n = 5; n < FIXTURE.length; n += 97) cuts.add(n);
  for (const n of cuts) assert.equal(await readCode(FIXTURE.subarray(0, n)), "corrupt", `cắt còn ${n} byte`);
  assert.equal(await readCode(voiceOgg({}, { eos: false })), "corrupt");
});

test("byte bị đổi ngẫu nhiên: luôn dừng và không ném lỗi lạ", async () => {
  const source = voiceOgg();
  let seed = 1;
  const random = (n) => ((seed = (seed * 48271) % 2147483647) % n);
  for (let i = 0; i < 3000; i++) {
    const bytes = Buffer.from(source);
    for (let k = 0; k <= random(3); k++) bytes[random(bytes.length)] = random(256);
    await readCode(bytes); // `codeOf` đòi lỗi là VoiceFileError
  }
});

test("file không do vietsub tạo: nhạc Opus, Vorbis, MP3, chữ, nhạc có ảnh bìa lớn", async () => {
  const music = [
    ogg([OPUS_HEAD, opusTags("title=Bài hát", "artist=vietsub"), AUDIO]),
    ogg([OPUS_HEAD, opusTags(), AUDIO]),
    ogg([Buffer.from("\x01vorbis................", "latin1"), Buffer.from("\x03vorbis", "latin1"), AUDIO]),
    Buffer.from("ID3\x04 đây là mp3"),
    Buffer.from("1\n00:00:01,000 --> 00:00:02,000\nHi"),
    ogg([OPUS_HEAD, opusTags(`METADATA_BLOCK_PICTURE=${"A".repeat(5 * 1024 * 1024)}`), AUDIO]),
  ];
  for (const bytes of music) assert.equal(await readCode(bytes), "not_vietsub");
});

test("file của video khác: báo ID video của file; v khác 1: báo phiên bản khác", async () => {
  await assert.rejects(F.readVoiceFile(asFile(voiceOgg({ video_id: OTHER })), VID), (err) => {
    assert.equal(err.code, "video_mismatch");
    assert.match(err.message, new RegExp(OTHER));
    return true;
  });
  for (const v of [2, 0, "1", null]) assert.equal(await readCode(voiceOgg({ v })), "version", String(v));
  const messages = new Set();
  for (const bytes of [voiceOgg({ v: 2 }), voiceOgg({ video_id: OTHER }), FIXTURE.subarray(0, 5000), Buffer.from("nhạc...")]) {
    await F.readVoiceFile(asFile(bytes), VID).catch((err) => messages.add(err.message));
  }
  assert.equal(messages.size, 4);
});

test("tag sai dạng → file hỏng", async () => {
  const bad = [
    { segments: [] }, { segments: null }, { segments: {} }, { segments: [[1, 0]] }, { segments: [[1, 0, 1, 2]] },
    { segments: [["1", 0, 1]] }, { segments: [[-1, 0, 1]] }, { segments: [[1.5, 0, 1]] },
    { segments: [[1, "0", 1]] }, { segments: [[1, null, 1]] }, { segments: [[1, -1, 1]] }, { segments: [[1, 2, 1]] },
    { segments: [[1, 0, 2], [2, 1.99, 3]] }, { segments: [[1, 5, 6], [2, 0, 1]] },
    { video_id: "ngắn" }, { video_id: 5 }, { video_id: undefined },
  ];
  for (const over of bad) assert.equal(await readCode(voiceOgg(over)), "corrupt", JSON.stringify(over));
  for (const text of ["", "{", "null", "[1]", "5", '{"v":1,"video_id":"abc123def45","segments":[[1,0,1e999]]}']) {
    assert.equal(await readCode(ogg([OPUS_HEAD, opusTags(`VIETSUB=${text}`), AUDIO])), "corrupt", text);
  }
  const lying = Buffer.concat([Buffer.from("OpusTags"), sized("Lavf"), u32(0xffffffff), sized("a=b")]);
  assert.equal(await readCode(ogg([OPUS_HEAD, lying, AUDIO])), "corrupt");
  for (const granule of [0, 312, -1]) assert.equal(await readCode(voiceOgg({}, { granule })), "corrupt");
});

test("hai câu sát nhau và tên tag viết thường vẫn được nhận", async () => {
  const bytes = ogg([OPUS_HEAD, opusTags(`vietsub=${tagText()}`), AUDIO]);
  assert.deepEqual((await F.readVoiceFile(asFile(bytes), VID)).segments, SEGMENTS);
});

test("không đọc được file trên đĩa → mã riêng", async () => {
  const gone = { size: 100, slice: () => ({ arrayBuffer: async () => { throw new DOMException("mất", "NotReadableError"); } }) };
  assert.equal(await codeOf(F.readVoiceFile(gone, VID)), "unreadable");
});

// ------------------------------------------------------------------ kho lưu (3.2)

const META = `voice:${VID}`;
const quotaError = () => new DOMException("Not enough space", "QuotaExceededError");

function setup(initial) {
  const storage = memoryStorage(initial);
  const db = fakeIndexedDB();
  let t = 1000;
  const store = F.createVoiceStore({ storage, idb: db.idb, now: () => (t += 1) });
  return { storage, db, store };
}

async function addDraft(store, bytes = FIXTURE, name = NAME) {
  const file = asFile(bytes, name);
  return store.saveDraft(file, await F.readVoiceFile(file));
}

const contentOf = async (record) => Buffer.from(await record.blob.arrayBuffer());

test("nháp → áp dụng: file vào kho, storage chỉ giữ tên, số câu, thời lượng, thời điểm; nháp được xoá", async () => {
  const { store, storage, db } = setup();
  assert.equal(await store.getDraft(), null);
  const draft = await addDraft(store);
  assert.deepEqual(draft, { videoId: VID, name: NAME, sentences: 3, duration: 6.2, savedAt: 1001 });
  assert.deepEqual(await store.getDraft(), draft); // popup đóng rồi mở lại
  assert.deepEqual(storage.data, {}); // chưa áp dụng thì chưa có hiệu lực
  assert.equal(await store.getFile(VID), undefined);

  const meta = await store.applyDraft(draft);
  assert.deepEqual(storage.data, { [META]: { name: NAME, sentences: 3, duration: 6.2, savedAt: 1002 } });
  assert.deepEqual(await store.getApplied(VID), meta);
  const record = await store.getFile(VID);
  assert.equal(record.savedAt, meta.savedAt);
  assert.equal(record.blob.type, "audio/ogg");
  assert.ok((await contentOf(record)).equals(FIXTURE));
  assert.equal(await store.getDraft(), null);
  assert.equal(db.open, 0); // mọi kết nối đã đóng
});

test("file vào kho xong rồi mới ghi storage; gỡ thì xoá storage trước", async () => {
  const { store, storage, db } = setup();
  const seen = [];
  const { set, remove } = storage;
  storage.set = async (obj) => (seen.push(["set", !!db.data[`video:${VID}`]]), set(obj));
  storage.remove = async (name) => (seen.push(["remove", !!db.data[`video:${VID}`]]), remove(name));
  await store.applyDraft(await addDraft(store));
  await store.remove(VID);
  assert.deepEqual(seen, [["set", true], ["remove", true]]);
  assert.deepEqual([storage.data, db.data], [{}, {}]);
});

test("gỡ file giọng không đụng tới phụ đề nạp tay hay file giọng của video khác", async () => {
  const subs = { v: 1, files: {}, cues: [] };
  const { store, storage } = setup({ [`srt:${VID}`]: subs });
  await store.applyDraft(await addDraft(store, voiceOgg({ video_id: OTHER })));
  await store.applyDraft(await addDraft(store));
  await store.remove(VID);
  assert.deepEqual(Object.keys(storage.data).sort(), [`srt:${VID}`, `voice:${OTHER}`]);
  assert.ok(await store.getFile(OTHER));
});

test("hết chỗ khi áp dụng: file cũ, thông tin cũ và bản nháp còn nguyên", async () => {
  const { store, storage, db } = setup();
  const old = await store.applyDraft(await addDraft(store));
  const draft = await addDraft(store, voiceOgg(), "mới.vi.ogg");
  db.failCommit = (slots) => (slots.includes(`video:${VID}`) ? quotaError() : null);
  await assert.rejects(store.applyDraft(draft), (err) => /không đủ chỗ/.test(F.saveErrorText(err)));
  assert.deepEqual(storage.data[META], old);
  assert.ok((await contentOf(await store.getFile(VID))).equals(FIXTURE));
  assert.deepEqual(await store.getDraft(), draft);
  db.failCommit = () => null; // có chỗ lại → thử lại được
  assert.equal((await store.applyDraft(draft)).name, "mới.vi.ogg");
});

test("hết chỗ khi lưu nháp: nháp cũ còn nguyên", async () => {
  const { store, db } = setup();
  const draft = await addDraft(store);
  db.failCommit = quotaError;
  await assert.rejects(addDraft(store, voiceOgg()), { name: "QuotaExceededError" });
  assert.deepEqual(await store.getDraft(), draft);
});

test("không ghi được storage: trả file cũ về chỗ, hoặc bỏ file mới khi trước đó chưa có", async () => {
  const { store, storage } = setup();
  const { set } = storage;
  const fail = async () => { throw new Error("storage hỏng"); };
  storage.set = fail;
  await assert.rejects(store.applyDraft(await addDraft(store)), /storage hỏng/);
  assert.equal(await store.getFile(VID), undefined);
  assert.ok(await store.getDraft());

  storage.set = set;
  const old = await store.applyDraft(await store.getDraft());
  const draft = await addDraft(store, voiceOgg());
  storage.set = fail;
  await assert.rejects(store.applyDraft(draft), /storage hỏng/);
  const record = await store.getFile(VID);
  assert.equal(record.savedAt, old.savedAt);
  assert.ok((await contentOf(record)).equals(FIXTURE));
});

test("bản nháp đã bị popup khác thay → không áp dụng nhầm file", async () => {
  const { store, storage } = setup();
  const draft = await addDraft(store);
  await addDraft(store, voiceOgg({ video_id: OTHER }));
  await assert.rejects(store.applyDraft(draft), { code: "draft_missing" });
  assert.deepEqual(storage.data, {});
});

// ------------------------------------------------------------------ chuyển mảnh (3.2, D197)

/** Kho có sẵn một file `bytes`, và `send` đi qua đúng phía service worker. */
function channel(bytes, chunkBytes) {
  const ctx = setup();
  const calls = [];
  const handler = F.createChunkHandler(ctx.store, chunkBytes ? { chunkBytes } : {});
  const send = async (msg) => {
    calls.push(msg);
    return JSON.parse(JSON.stringify(await handler.handle(msg))); // message của Chrome chỉ mang JSON
  };
  const put = async (content) => {
    const info = { videoId: VID, segments: SEGMENTS, duration: 10 };
    return ctx.store.applyDraft(await ctx.store.saveDraft(asFile(content), info));
  };
  return { ...ctx, handler, send, calls, put };
}

const pattern = (n) => Buffer.from(Uint8Array.from({ length: n }, (_, i) => (i * 31 + (i >> 8)) & 255));

for (const [label, size, chunks] of [["nhỏ hơn một mảnh", 999, 1], ["đúng bằng một mảnh", 1000, 1], ["dư một byte", 1001, 2],
  ["bội số của mảnh", 3000, 3], ["không chia hết", 3456, 4]]) {
  test(`ghép mảnh đúng từng byte: ${label}`, async () => {
    const bytes = pattern(size);
    const { send, calls, put, db } = channel(bytes, 1000);
    const meta = await put(bytes);
    db.modes.length = 0;
    const got = await F.receiveVoiceFile({ send, videoId: VID });
    assert.ok(Buffer.from(await got.blob.arrayBuffer()).equals(bytes));
    assert.equal(got.blob.type, "audio/ogg");
    assert.deepEqual([got.segments, got.duration, got.savedAt], [SEGMENTS, 10, meta.savedAt]);
    assert.deepEqual(calls.map((c) => c.offset), Array.from({ length: chunks }, (_, i) => i * 1000));
    assert.deepEqual(new Set(db.modes), new Set(["readonly"]));
  });
}

test("mảnh thật 4 MB: file 9 MB đi qua ba message, không tràn stack", async () => {
  const bytes = pattern(9 * 1024 * 1024 + 5);
  const { send, calls, put } = channel(bytes);
  await put(bytes);
  const got = await F.receiveVoiceFile({ send, videoId: VID });
  assert.ok(Buffer.from(await got.blob.arrayBuffer()).equals(bytes));
  assert.equal(calls.length, 3);
});

test("chưa có file, vị trí sai, ID sai → lỗi có mã; message khác thì bỏ qua", async () => {
  const { send, put, handler, db, store } = channel();
  const code = async (msg) => (await send({ type: "getVoiceFileChunk", videoId: VID, offset: 0, ...msg })).error.code;
  assert.equal(await code({}), "voice_file_missing");
  assert.equal(await codeOf(F.receiveVoiceFile({ send, videoId: VID })), "voice_file_missing");
  await put(pattern(10));
  for (const offset of [-1, 10, 1.5, "0", undefined, NaN]) assert.equal(await code({ offset }), "invalid", String(offset));
  assert.equal(await code({ videoId: "../x" }), "invalid");
  for (const msg of [null, {}, { type: "getSubs" }]) assert.equal(handler.handle(msg), null);
  // Chrome dọn mất nội dung file
  (await store.getFile(VID)).blob.slice = () => ({ arrayBuffer: async () => { throw new DOMException("mất", "NotFoundError"); } });
  assert.equal(await code({}), "voice_file_unreadable");
  assert.equal(db.open, 0);
});

test("file bị thay hoặc gỡ giữa chừng → không ghép lẫn hai file", async () => {
  const { send, put, store } = channel(null, 1000);
  const during = (action) => async (msg) => {
    if (msg.offset === 1000) await action();
    return send(msg);
  };
  await put(pattern(3000));
  // cùng kích thước, chỉ khác thời điểm lưu
  assert.equal(await codeOf(F.receiveVoiceFile({ send: during(() => put(pattern(3000).reverse())), videoId: VID })), "voice_file_changed");
  assert.equal(await codeOf(F.receiveVoiceFile({ send: during(() => store.remove(VID)), videoId: VID })), "voice_file_missing");
});

test("huỷ giữa chừng: không xin thêm mảnh nào", async () => {
  const { send, put, calls } = channel(null, 1000);
  await put(pattern(5000));
  const abort = new AbortController();
  const slow = async (msg) => {
    const res = await send(msg);
    if (msg.offset === 1000) abort.abort();
    return res;
  };
  assert.equal(await codeOf(F.receiveVoiceFile({ send: slow, videoId: VID, signal: abort.signal })), "aborted");
  assert.equal(calls.length, 2);
});

test("mất liên lạc với extension hoặc mảnh rỗng → lỗi, không lặp mãi", async () => {
  const gone = async () => ({ ok: false, error: { kind: "extension", message: "x" } });
  assert.equal(await codeOf(F.receiveVoiceFile({ send: gone, videoId: VID })), "extension");
  const empty = async ({ offset }) => ({ ok: true, result: { offset, size: 10, savedAt: 1, data: "", segments: SEGMENTS, duration: 1 } });
  assert.equal(await codeOf(F.receiveVoiceFile({ send: empty, videoId: VID })), "voice_file_unreadable");
});
