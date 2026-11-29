# Tasks

## 1. Server: số thứ tự câu trong cue

- [x] 1.1 Thêm `sid: int | None = None` vào `Cue` (`models.py`), không ghi khi `None`; `build_cues` gán `sid = sentence.id` (D131). Xác minh: test `build_cues` với câu được chia ba cue có cùng `sid`, câu không có bản dịch bị bỏ không làm lệch `sid`; `Cue` không `sid` serialize không có khoá `sid`; `uv run pytest` xanh, không test byte-stable nào đổi
- [x] 1.2 Hàm `assign_sentence_ids(cues, sentences)` (`resegment.py`) theo D132 và gọi trong `GET /subs` khi có cue thiếu `sid`; `sentences.json` thiếu/hỏng thì trả như cũ. Xác minh: test API với cache cũ (cues không `sid`) trả `sid` đúng nhóm câu, `cues.json` trên đĩa không đổi byte, `stale_from` vẫn `null`; test cache thiếu `sentences.json` trả 200 không `sid`
- [x] 1.3 Cập nhật bảng endpoint trong docstring `api.py` và mô tả `cues.json` trong tài liệu server (nếu có) nhắc `sid`. Xác minh: `rg -n "sid" server/vietsub/api.py server/README.md` thấy mô tả

## 2. Extension: nhóm câu và câu đích (`cues.js`)

- [x] 2.1 `sentenceStarts(cues)`: theo `sid` khi mọi cue có `sid`, ngược lại theo dấu kết thúc câu + khoảng lặng ≥ 2 s (D133, D134). Xác minh: `cues.test.js` — câu nhiều cue theo `sid`; `.srt` "We minimize the loss" / "with gradient descent."; dấu đóng ngoặc sau dấu chấm; cue chỉ có VI; khoảng lặng 3 s không dấu chấm; lát cắt `mergeTracks` cùng chữ EN không bị tách; fixture `pipeline_en.srt`/`pipeline_vi.srt`
- [x] 2.2 `sentenceTarget(cues, starts, t, key)` theo D133 (S/A/D, câu đầu, câu cuối, trước cue đầu, khoảng lặng, dung sai 0,05 s). Xác minh: `cues.test.js` phủ mọi scenario của yêu cầu "Tua theo câu bằng A/S/D", gồm nhấn A ba lần liên tiếp với `t` mỗi lần = đích trước đó − 0,01
- [x] 2.4 A kiểu nút "Previous" (D137): quá đầu câu hiện tại hơn 3 giây thì về đầu câu hiện tại, không thì về câu trước. Xác minh: `cues.test.js` — scenario "Lùi một câu" (giây 2), "Đã vào câu quá 3 giây" (giây 8 → đầu câu 12, rồi → câu 11), đúng 3 giây vẫn về câu trước, khoảng lặng, "Câu dài chia nhiều cue"; `shortcuts.test.js` cập nhật; README mục "Phím tắt" ghi hành vi mới
- [x] 2.3 `parseCuesJson` giữ `sid` khi toàn bộ hợp lệ, bỏ hết khi không (D135). Xác minh: `cues.test.js` — file có `sid` giữ nguyên; thiếu một `sid` / `sid` = 0 / `sid` giảm → không cue nào có `sid`; các test cũ của `parseCuesJson` vẫn xanh

## 3. Extension: bộ nghe phím

- [x] 3.1 Tạo `extension/shortcuts.js` (`VietsubShortcuts.create`) theo D136, thêm vào `content_scripts.js` trong `manifest.json` trước `content.js`. Xác minh: test mới `shortcuts.test.js` với sự kiện và video giả — A/S/D tua đúng `currentTime` và gọi `play()`; không xử lý khi có Ctrl/⌘/Alt/Shift, `isComposing`, `keyCode 229`, `isActive() = false`, `isBlocked() = true`, phím khác (J, ←); `repeat` chặn nhưng không tua; sự kiện đã xử lý có `preventDefault` + `stopImmediatePropagation`, sự kiện bỏ qua thì không; `manifest.test.js` xanh
- [x] 3.2 Nối vào `content.js`: `getCues` = `state.cues`, `isActive` = `subsVisible()` và không quảng cáo, `isBlocked` = hộp tra từ mở hoặc `composedPath` có ô nhập / `isContentEditable` / bảng Kiểm tra / hộp tra từ; gắn `keydown` capture trên `window`. Xác minh: `cd extension && node --test` xanh; đọc lại diff không đổi hành vi Esc của hộp tra từ và bảng Kiểm tra
- [x] 3.3 Ghi mục "Phím tắt" trong `extension/README.md`: A/S/D, khi nào có tác dụng, không đổi phím YouTube. Xác minh: README có mục mới, không ghi cứng thư mục repo (`manifest.test.js` xanh)

## 4. Thử trên Chrome thật

- [x] 4.1 Người dùng thử trên Chrome thật với một video dịch trước change (cache cũ) và một video dịch lại sau change: A/S/D tua đúng câu (câu dài nhiều cue là một bước), video đang dừng thì phát, ở toàn màn hình và khi hộp nổi mở; J, ←, Space hoạt động như YouTube; gõ "das" trong ô bình luận và ô tìm kiếm không tua; hộp tra từ mở thì S không tua; popup không báo phụ đề cũ. Chỉ đánh dấu khi có kết quả thử tay
- [x] 4.2 Thử với phụ đề nạp tay: `.srt` của pipeline và `cues.json` mới xuất (có `sid`) — S về đầu câu, không về đầu cue. Chỉ đánh dấu khi có kết quả thử tay

## Workflow follow-up

- Archive change sau khi nhóm 4 được xác nhận.
