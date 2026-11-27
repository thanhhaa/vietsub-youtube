// Chạy: cd extension && node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const { noticeFor } = require("../floating.js").VietsubFloating;

const view = (over) => ({ status: "on", videoId: "vidCX_dMCu0", message: "", ...over });

test("noticeFor: video có phụ đề, không quảng cáo → vẽ chữ (null)", () => {
  assert.equal(noticeFor(view(), false), null);
  assert.equal(noticeFor(view({ status: "checking" }), false), null);
});

test("noticeFor: quảng cáo đứng đầu, kể cả khi Vietsub đang tắt hoặc chưa có phụ đề", () => {
  const ad = "Đang chiếu quảng cáo — phụ đề tạm ẩn";
  assert.equal(noticeFor(view(), true), ad);
  assert.equal(noticeFor(view({ status: "off" }), true), ad);
  assert.equal(noticeFor(view({ status: "no_subs" }), true), ad);
});

test("noticeFor: Vietsub tắt → báo đang tắt", () => {
  assert.equal(noticeFor(view({ status: "off" }), false), "Phụ đề Vietsub đang tắt");
});

test("noticeFor: không còn trang xem video → không có video", () => {
  assert.equal(noticeFor(view({ status: "checking", videoId: null }), false), "Không có video đang phát");
});

test("noticeFor: chưa có phụ đề, đang dịch, lỗi, mất server", () => {
  assert.equal(noticeFor(view({ status: "no_subs" }), false), "Video này chưa có phụ đề Vietsub");
  assert.equal(noticeFor(view({ status: "processing" }), false), "Video này chưa có phụ đề Vietsub");
  assert.equal(noticeFor(view({ status: "error", message: "job thất bại" }), false), "Lỗi: job thất bại");
  assert.equal(noticeFor(view({ status: "unreachable" }), false), "Không kết nối được server vietsub");
});

// --- remove-glossary-add-word-lookup 8.1: khung thuật ngữ từ glossary của người dùng -------------------------------

const { termRows, entryLabel } = require("../glossary-store.js");
const GD = { term: "gradient descent", lemma: "gradient descent", reading: "ˈɡreɪ.di.ənt dɪˈsent", pos: "n", meaning: "Phương pháp hạ dốc" };

test("termRows: sổ từ có 'gradient descent' → dòng 'Gradient descent /…/ (n): …'", () => {
  const rows = termRows({ en: "We minimize the loss with gradient descent." }, [GD]);
  assert.deepEqual(rows, [{ head: "Gradient descent", rest: " /ˈɡreɪ.di.ənt dɪˈsent/ (n): Phương pháp hạ dốc" }]);
});

test("termRows: câu không có từ nào của sổ từ → không có dòng (khung ẩn)", () => {
  assert.deepEqual(termRows({ en: "Nothing to see here." }, [GD]), []);
  assert.deepEqual(termRows({ en: "gradient descent" }, []), []);
});

test("entryLabel: viết hoa chữ cái đầu, giữ nguyên từ viết hoa sẵn", () => {
  assert.equal(entryLabel({ term: "loss", meaning: "x" }).head, "Loss");
  assert.equal(entryLabel({ term: "AlexNet", meaning: "x" }).head, "AlexNet");
  assert.equal(entryLabel({ term: "iPhone", lemma: "", meaning: "x" }).head, "iPhone");
});
