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
