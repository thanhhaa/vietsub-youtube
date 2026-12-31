// Chạy: cd extension && node --test
// File giọng Việt trong popup (add-voice-audio-file 3.3, 3.4): dòng "Giọng Việt" và phần tạo file ở thẻ video.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { FakeElement, memoryStorage, fakeIndexedDB } = require("./fake-dom.js");
const F = require("../voice-file.js");
const { describeError } = require("../voice-sub.js");
const { createVoiceFileRow, createTrackMaker, costText, hms } = require("../popup-voice.js");

const VID = "abc123def45"; // ID video của file mẫu
const OTHER = "xyz987uvw65";
const FIXTURE = fs.readFileSync(path.join(__dirname, "fixtures", "voice-track.ogg"));
const goodFile = (name = "a.vi.ogg") => new File([FIXTURE], name);
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

// ------------------------------------------------------------------ dòng "Giọng Việt" (3.3)

function setupRow(shared = {}) {
  const storage = shared.storage || memoryStorage();
  const db = shared.db || fakeIndexedDB();
  let t = 1000;
  const store = F.createVoiceStore({ storage, idb: db.idb, now: () => (t += 1) });
  const ctx = { storage, db, store, videoId: VID, changes: 0 };
  ctx.row = createVoiceFileRow({ store, getVideoId: () => ctx.videoId, onChange: () => (ctx.changes += 1) });
  return ctx;
}

const EMPTY = { name: "Chưa chọn", empty: true };
const row = (name, tag, tagKind) => ({ name, info: "3 câu · 00:00:06", canDrop: true, tag, tagKind });
const DRAFT = row("a.vi.ogg", "chưa áp dụng", "draft");
const USED = row("a.vi.ogg", "đang dùng", "used");

test("chọn file → chờ áp dụng, còn nguyên khi mở lại popup → áp dụng → đang dùng → gỡ", async () => {
  const ctx = setupRow();
  assert.deepEqual(ctx.row.view(), EMPTY);
  const picking = ctx.row.pick(goodFile());
  assert.deepEqual(ctx.row.view(), { name: "a.vi.ogg", info: "Đang đọc file…" });
  await picking;
  assert.deepEqual(ctx.row.view(), DRAFT);
  assert.deepEqual(ctx.storage.data, {});

  const again = setupRow(ctx);
  await again.row.restore();
  assert.deepEqual(again.row.view(), DRAFT);
  assert.equal(await again.row.apply(again.row.currentDraft()), null);
  assert.deepEqual(again.row.view(), USED);
  assert.equal(again.row.currentDraft(), null);

  const third = setupRow(ctx);
  await third.row.restore();
  await third.row.loadApplied();
  assert.deepEqual(third.row.view(), USED);
  await third.row.drop();
  assert.deepEqual(third.row.view(), EMPTY);
  assert.deepEqual([ctx.storage.data, ctx.db.data], [{}, {}]);
});

test("nút ×: bỏ lần lượt câu lỗi, file chờ áp dụng, rồi mới tới file đang dùng", async () => {
  const { row: r } = setupRow();
  await r.pick(goodFile());
  await r.apply(r.currentDraft());
  await r.pick(goodFile("b.vi.ogg"));
  await r.pick(new File(["nhạc"], "nhạc.ogg"));
  const names = [];
  for (let i = 0; i < 4; i++) {
    names.push(`${r.view().name} ${r.view().tag || ""}`.trim());
    await r.drop();
  }
  assert.deepEqual(names, ["nhạc.ogg lỗi", "b.vi.ogg chưa áp dụng", "a.vi.ogg đang dùng", "Chưa chọn"]);
});

test("file bị từ chối: nêu lý do, không đụng tới nháp hay file đang dùng", async () => {
  const ctx = setupRow();
  ctx.videoId = OTHER;
  await ctx.row.pick(goodFile("nhầm.ogg"));
  const { tag, info, infoCls } = ctx.row.view();
  assert.deepEqual([tag, infoCls], ["lỗi", "bad"]);
  assert.match(info, new RegExp(`thuộc video ${VID}`));
  assert.deepEqual([ctx.storage.data, ctx.db.data || {}], [{}, {}]);

  ctx.videoId = VID;
  assert.deepEqual(ctx.row.view(), EMPTY); // lỗi của video kia không hiện ở đây
  await ctx.row.pick(goodFile());
  await ctx.row.apply(ctx.row.currentDraft());
  await ctx.row.pick(goodFile("b.vi.ogg"));
  const before = [ctx.storage.data[`voice:${VID}`], Object.keys(ctx.db.data)];
  await ctx.row.pick(new File(["không phải ogg"], "nhạc.ogg"));
  assert.match(ctx.row.view().info, /không phải file giọng do vietsub tạo/);
  assert.deepEqual([ctx.storage.data[`voice:${VID}`], Object.keys(ctx.db.data)], before);
  assert.equal(ctx.row.currentDraft().name, "b.vi.ogg");
});

test("chuyển video trong lúc đang đọc file: nháp thuộc video cũ, không hiện ở video mới", async () => {
  const ctx = setupRow();
  const picking = ctx.row.pick(goodFile());
  ctx.videoId = OTHER;
  assert.deepEqual(ctx.row.view(), EMPTY);
  await picking;
  assert.deepEqual(ctx.row.view(), EMPTY);
  assert.equal(ctx.row.currentDraft(), null);
  await ctx.row.discard(); // "Bỏ chọn" ở video này không xoá nháp của video kia
  ctx.videoId = VID;
  assert.deepEqual(ctx.row.view(), DRAFT);
  assert.equal((await ctx.store.getDraft()).videoId, VID);
});

test("chọn hai file liên tiếp: file sau thắng, kể cả khi file trước đọc chậm hơn", async () => {
  const ctx = setupRow();
  const slow = goodFile("chậm.ogg");
  const { slice } = slow;
  slow.slice = (...a) => ({ arrayBuffer: async () => (await settle(), slice.apply(slow, a).arrayBuffer()) });
  await Promise.all([ctx.row.pick(slow), ctx.row.pick(goodFile())]);
  assert.deepEqual(ctx.row.view(), DRAFT);
  assert.equal((await ctx.store.getDraft()).name, "a.vi.ogg");
});

test("bỏ chọn khi file đang được lưu: không còn nháp trong kho", async () => {
  const ctx = setupRow();
  const { saveDraft } = ctx.store;
  let discarding;
  ctx.store.saveDraft = (...args) => {
    const saving = saveDraft(...args);
    discarding = ctx.row.discard();
    return saving;
  };
  await ctx.row.pick(goodFile());
  await discarding;
  assert.deepEqual(ctx.row.view(), EMPTY);
  assert.equal(await ctx.store.getDraft(), null);
});

test("hết chỗ khi áp dụng: trả câu lỗi, giữ nháp và file đang dùng", async () => {
  const ctx = setupRow();
  await ctx.row.pick(goodFile());
  await ctx.row.apply(ctx.row.currentDraft());
  await ctx.row.pick(goodFile("b.vi.ogg"));
  ctx.db.failCommit = () => new DOMException("x", "QuotaExceededError");
  assert.match(await ctx.row.apply(ctx.row.currentDraft()), /không đủ chỗ/);
  assert.equal(ctx.row.view().tag, "chưa áp dụng");
  assert.equal(ctx.storage.data[`voice:${VID}`].name, "a.vi.ogg");
  await ctx.row.pick(goodFile("c.vi.ogg")); // lưu nháp cũng hết chỗ
  assert.match(ctx.row.view().info, /không đủ chỗ/);
  assert.equal(ctx.row.currentDraft().name, "b.vi.ogg");
});

// ------------------------------------------------------------------ tạo file ở thẻ video (3.4)

const QUOTE = { state: "none", missing_chars: 10000, cost_usd: 0.3, sentences: 227, job: null };
const ok = (result) => ({ ok: true, result });
const fail = (error) => ({ ok: false, error: { kind: "http", message: "lý do", ...error } });
const jobOf = (over) => ({ job_id: "j1", kind: "voice_track", status: "running", stage: "voice", progress: 0.4, message: null, code: null, ...over });
/** Phản hồi của `GET /jobs/{id}`: như server thật (`JobView`), không có `job_id`. */
const polled = (over) => {
  const { job_id: _, ...view } = jobOf(over);
  return view;
};

/** `replies[type]`: danh sách phản hồi lần lượt; phản hồi cuối được dùng lại. */
function setupMaker(replies, extra = {}) {
  const names = ["start", "box", "text", "create", "cancel", "progress", "bar"];
  const els = Object.fromEntries(names.map((n) => [n, new FakeElement("div")]));
  const calls = [];
  const timers = [];
  const send = async (msg) => {
    calls.push(msg);
    const list = replies[msg.type];
    return list.length > 1 ? list.shift() : list[0];
  };
  const maker = createTrackMaker({
    els, send, setTimer: (fn, ms) => timers.push({ fn, ms }), clearTimer: (id) => id && (timers[id - 1] = null), ...extra,
  });
  return {
    els, calls, timers, maker, replies,
    types: () => calls.map((c) => c.type),
    /** Chạy timer đang chờ. */
    tick: async () => {
      const due = timers.filter(Boolean);
      timers.fill(null);
      assert.equal(due.length, 1, "phải có đúng một timer đang chờ");
      assert.equal(due[0].ms, 1000);
      await due[0].fn();
    },
    pending: () => timers.filter(Boolean).length,
    /** Những phần đang hiện. */
    shown: () => names.filter((n) => n !== "bar" && !els[n].hidden && (n === "start" || n === "box" || !els.box.hidden)),
  };
}

test("chưa có file: chỉ có nút, hỏi server đúng một lần dù popup vẽ lại mỗi giây", async () => {
  const { maker, calls, shown, pending } = setupMaker({ getVoiceTrack: [ok(QUOTE)] });
  assert.deepEqual(shown(), []);
  for (let i = 0; i < 5; i++) await maker.setVideo(VID);
  assert.deepEqual(calls, [{ type: "getVoiceTrack", videoId: VID }]);
  assert.deepEqual(shown(), ["start"]);
  assert.equal(pending(), 0);
});

test("bấm nút → hiện ký tự và chi phí, chưa tạo gì; Huỷ → về nút", async () => {
  const { maker, els, shown, types } = setupMaker({ getVoiceTrack: [ok(QUOTE)] });
  await maker.setVideo(VID);
  await els.start.dispatch("click");
  assert.equal(els.text.textContent, "10.000 ký tự · ≈ $0.30");
  assert.deepEqual(shown(), ["box", "text", "create", "cancel"]);
  await els.cancel.dispatch("click");
  assert.deepEqual(shown(), ["start"]);
  assert.ok(!types().includes("createVoiceTrack"));
});

test("chi phí: không tốn thêm phí khi mọi câu đã có giọng, số rất nhỏ", () => {
  assert.match(costText({ missing_chars: 0, cost_usd: 0 }), /không tốn thêm phí/);
  assert.equal(costText({ missing_chars: 40, cost_usd: 0.0012 }), "40 ký tự · < $0.01");
  assert.equal(hms(3723.4), "01:02:03");
});

test("file đã cũ: có nút tạo lại; đã có file còn khớp: nêu tải ở dashboard, không có nút", async () => {
  const stale = setupMaker({ getVoiceTrack: [ok({ ...QUOTE, state: "stale", missing_chars: 80, cost_usd: 0.0024 })] });
  await stale.maker.setVideo(VID);
  assert.deepEqual(stale.shown(), ["start"]);
  const ready = setupMaker({ getVoiceTrack: [ok({ ...QUOTE, state: "ready", missing_chars: 0 })] });
  await ready.maker.setVideo(VID);
  assert.deepEqual(ready.shown(), ["box", "text"]);
  assert.match(ready.els.text.textContent, /Đã có file giọng, tải ở dashboard/);
});

test("Tạo: bấm hai lần chỉ gửi một yêu cầu, kèm số ký tự đã xác nhận → tiến độ → xong", async () => {
  const { maker, els, calls, shown, tick, pending } = setupMaker({
    getVoiceTrack: [ok(QUOTE)],
    createVoiceTrack: [ok({ job_id: "j1", status: "queued" })],
    getJob: [ok(polled()), ok(polled({ stage: "track", progress: 0.95 })), ok(polled({ status: "done", progress: 1 }))],
  });
  await maker.setVideo(VID);
  await els.start.dispatch("click");
  await Promise.all([els.create.dispatch("click"), els.create.dispatch("click")]);
  await els.create.dispatch("click");
  assert.deepEqual(calls.filter((c) => c.type === "createVoiceTrack"), [{ type: "createVoiceTrack", videoId: VID, confirmedChars: 10000 }]);
  assert.deepEqual(shown(), ["box", "text", "progress"]);
  assert.match(els.text.textContent, /đang chờ/);
  await tick();
  assert.match(els.text.textContent, /giọng từng câu: 40%/);
  assert.equal(els.bar.style.width, "40%");
  await tick();
  assert.match(els.text.textContent, /ghép file giọng: 95%/);
  await tick();
  assert.match(els.text.textContent, /Đã có file giọng/);
  assert.equal(pending(), 0);
  assert.deepEqual(calls.filter((c) => c.type === "getJob").map((c) => c.jobId), ["j1", "j1", "j1"]);
});

test("mở lại popup khi đang tạo: hiện ngay tiến độ hiện tại", async () => {
  const { maker, els, tick, calls } = setupMaker({ getVoiceTrack: [ok({ ...QUOTE, job: jobOf() })], getJob: [ok(polled({ progress: 0.5 }))] });
  await maker.setVideo(VID);
  assert.match(els.text.textContent, /40%/);
  await tick();
  assert.deepEqual(calls.at(-1), { type: "getJob", jobId: "j1" });
  assert.match(els.text.textContent, /50%/);
});

test("server cũ hoặc chưa có phụ đề (404), phụ đề nạp tay → không hiện gì", async () => {
  const { maker, els, shown, replies } = setupMaker({ getVoiceTrack: [fail({ status: 404, message: "Not Found" })] });
  await maker.setVideo(VID);
  assert.deepEqual(shown(), []);
  replies.getVoiceTrack = [ok(QUOTE)];
  await maker.setVideo(OTHER);
  assert.deepEqual(shown(), ["start"]);
  await els.start.dispatch("click");
  maker.setVideo(null);
  assert.deepEqual(shown(), []);
});

test("bản dịch đổi sau khi xem giá: hiện giá mới để xác nhận lại, không tự tạo", async () => {
  const { maker, els, shown, calls } = setupMaker({
    getVoiceTrack: [ok({ ...QUOTE, missing_chars: 2000, cost_usd: 0.06 }), ok({ ...QUOTE, missing_chars: 2000, cost_usd: 0.06 }),
      ok({ ...QUOTE, missing_chars: 5000, cost_usd: 0.15 })],
    createVoiceTrack: [fail({ status: 409, code: "chars_changed" }), ok({ job_id: "j2", status: "queued" })],
  });
  await maker.setVideo(VID);
  await els.start.dispatch("click");
  await els.create.dispatch("click");
  assert.match(els.text.textContent, /Bản dịch vừa đổi[^]*5\.000 ký tự · ≈ \$0\.15/);
  assert.deepEqual(shown(), ["box", "text", "create", "cancel"]);
  assert.equal(calls.filter((c) => c.type === "createVoiceTrack").length, 1);
  await els.create.dispatch("click");
  assert.equal(calls.at(-1).confirmedChars, 5000);
});

test("video đang có việc khác: nêu lý do của server và có nút để thử lại", async () => {
  const message = "Video đang có việc khác chưa xong (dịch lại câu). Hãy thử lại khi việc đó xong.";
  const { maker, els, shown, pending } = setupMaker({
    getVoiceTrack: [ok(QUOTE)], createVoiceTrack: [fail({ status: 409, code: "busy", message })],
  });
  await maker.setVideo(VID);
  await els.start.dispatch("click");
  await els.create.dispatch("click");
  assert.equal(els.text.textContent, message);
  assert.equal(els.text.className, "hint bad");
  assert.deepEqual([shown(), pending()], [["start", "box", "text"], 0]);
});

test("job lỗi: lỗi phải sửa dùng câu của Voice sub, lỗi khác dùng câu của server; tạo lại hỏi giá mới", async () => {
  const cases = [
    [{ code: "no_credit", message: "billing" }, { describeError }, describeError({ code: "no_credit" }).text],
    [{ code: "timeout", message: "Câu 12: hết giờ" }, { describeError }, "Câu 12: hết giờ"],
    [{ code: null, message: "Không tìm thấy `ffmpeg`" }, { describeError }, "Không tìm thấy `ffmpeg`"],
    [{ code: "no_credit", message: "billing" }, {}, "billing"],
  ];
  assert.match(cases[0][2], /hết hạn mức/);
  for (const [error, extra, text] of cases) {
    const { maker, els, shown, tick, pending } = setupMaker({
      getVoiceTrack: [ok({ ...QUOTE, job: jobOf() }), ok({ ...QUOTE, missing_chars: 6000, cost_usd: 0.18 })],
      getJob: [ok(polled({ status: "error", ...error }))],
    }, extra);
    await maker.setVideo(VID);
    await tick();
    assert.equal(els.text.textContent, text);
    assert.deepEqual([shown(), pending()], [["start", "box", "text"], 0]);
    await els.start.dispatch("click");
    assert.equal(els.text.textContent, "6.000 ký tự · ≈ $0.18"); // chỉ phần còn thiếu
  }
});

test("job lỗi lúc popup đang đóng: mở lại thấy lý do cạnh nút; bấm nút thì hỏi giá, Huỷ hay đã có file thì không nêu nữa", async () => {
  const last_error = { code: "no_credit", message: "billing" };
  const { maker, els, shown } = setupMaker({
    getVoiceTrack: [ok({ ...QUOTE, job: null, last_error }), ok({ ...QUOTE, missing_chars: 6000, cost_usd: 0.18, last_error }),
      ok({ ...QUOTE, state: "ready", last_error })],
  }, { describeError });
  await maker.setVideo(VID);
  assert.equal(els.text.textContent, describeError({ code: "no_credit" }).text);
  assert.deepEqual(shown(), ["start", "box", "text"]);
  await els.start.dispatch("click");
  assert.equal(els.text.textContent, "6.000 ký tự · ≈ $0.18");
  await els.cancel.dispatch("click");
  assert.deepEqual(shown(), ["start"]);
  await maker.setVideo("xyz987uvw65");
  assert.equal(els.text.textContent, "Đã có file giọng, tải ở dashboard.");
});

test("mất kết nối khi đang tạo: vẫn hỏi tiếp; server khởi động lại (404): xem lại tình trạng", async () => {
  const { maker, els, tick, shown } = setupMaker({
    getVoiceTrack: [ok({ ...QUOTE, job: jobOf() }), ok({ ...QUOTE, missing_chars: 500 })],
    getJob: [fail({ kind: "unreachable", message: "Không kết nối được" }), ok(polled({ progress: 0.6 })), fail({ status: 404 })],
  });
  await maker.setVideo(VID);
  await tick();
  assert.match(els.text.textContent, /Không kết nối được[^]*40%/);
  await tick();
  assert.equal(els.text.textContent, "Đang tạo giọng từng câu: 60%");
  await tick();
  assert.deepEqual(shown(), ["start"]);
});

test("không hỏi được lúc mở popup: chỉ có nút, bấm vào mới nêu lỗi", async () => {
  const { maker, els, shown } = setupMaker({ getVoiceTrack: [fail({ kind: "unreachable", message: "Không kết nối được" })] });
  await maker.setVideo(VID);
  assert.deepEqual(shown(), ["start"]);
  await els.start.dispatch("click");
  assert.equal(els.text.textContent, "Không kết nối được");
});

test("chuyển video khi đang chờ trả lời: bỏ phản hồi của video cũ và dừng hỏi tiến độ", async () => {
  const waiting = [];
  const { maker, els, shown, pending } = setupMaker({}, { send: (msg) => new Promise((resolve) => waiting.push({ msg, resolve })) });
  maker.setVideo(VID);
  maker.setVideo(OTHER);
  waiting[1].resolve(ok(QUOTE));
  waiting[0].resolve(ok({ ...QUOTE, job: jobOf() }));
  await settle();
  assert.deepEqual([shown(), pending()], [["start"], 0]);
  els.start.dispatch("click");
  waiting[2].resolve(ok(QUOTE));
  await settle();
  els.create.dispatch("click");
  assert.equal(waiting[3].msg.videoId, OTHER);
  maker.setVideo(VID); // yêu cầu tạo của video kia vẫn chạy trên server
  waiting[3].resolve(ok({ job_id: "j9", status: "queued" }));
  waiting[4].resolve(ok(QUOTE));
  await settle();
  assert.deepEqual([shown(), pending()], [["start"], 0]);
});
