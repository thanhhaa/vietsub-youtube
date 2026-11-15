# Tasks

Thứ tự theo phụ thuộc: hàm thuần trong `cues.js` → nguồn đọc `file` → popup → tài liệu → nghiệm thu.

Task có bước kiểm tra thủ công trong Chrome chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test extension: `cd extension && node --test tests/`

## 1. Hàm thuần trong `cues.js` (D47, D49)

- [x] 1.1 Tạo fixture `extension/tests/fixtures/pipeline_cues_full.json`:
  - cắt từ `cues.json` thật trong cache (khoảng 30 cue đầu cùng các mục glossary mà các cue đó nhắc tới);
  - giữ nguyên định dạng `VideoResult`, gồm cả `meta` rút gọn.

  Xác minh: file parse được bằng `JSON.parse`, có `video_id`, `glossary`, `cues[].terms` và ít nhất một cue có `terms` không rỗng.
- [x] 1.2 Viết `parseCuesJson(text, videoId)` theo D47 và export trong `api` của `cues.js`.

  Xác minh: `cues.test.js` có các ca:
  - fixture 1.1 → đúng số cue và số thuật ngữ, cue giữ `start`/`end`/`en`/`vi`/`terms`, không còn `meta`, `id`, `aliases`, `source` (scenario "File do pipeline xuất ra");
  - 2 cue `end < start` → `skipped === 2` (scenario "Có cue hỏng");
  - cue chồng thời gian với cue trước → bị bỏ, tính vào `skipped`;
  - `terms` thiếu, sai kiểu hoặc có phần tử không phải chuỗi → lọc thành mảng chuỗi;
  - mục glossary thiếu `en`/`vi` → bị bỏ; trùng `en` khác hoa thường → giữ mục đầu;
  - có BOM → đọc được;
  - không phải JSON, gốc không phải object, không có `cues`, hoặc không còn cue hợp lệ → ném lỗi tiếng Việt (scenario "File không phải cues.json");
  - `video_id` khác → lỗi nêu ID của file (scenario "File của video khác").
- [x] 1.3 Sửa `planSrtApply` theo D49:
  - `draft.full` → `{kind: "cues", files: {cues}, cues, glossary}`;
  - nháp `.srt` không tách track từ `applied.kind === "cues"`.

  Xác minh: `cues.test.js` có ca nháp `full` thay `.srt` đang dùng (scenario "Thay .srt bằng cues.json"), ca nháp chỉ `vi` trên `cues.json` đang dùng → kết quả chỉ có track VI, không có `kind`, không có `glossary` (scenario "Thay cues.json bằng .srt"), và các ca `planSrtApply` cũ vẫn qua.

## 2. Nguồn đọc `file` trả glossary (D48)

- [x] 2.1 `createFileSource` trả `glossary` đã lưu khi là mảng, ngược lại `[]`.

  Xác minh: `api.test.js` có ca giá trị `kind: "cues"` → `getSubs` trả `glossary` và `files.cues`, và ca giá trị cũ không có `glossary` → `glossary: []`. Toàn bộ `node --test tests/` qua.

## 3. Popup: dòng "Đầy đủ", bản nháp loại trừ, nhãn (D49, D50)

- [ ] 3.1 `popup.html`:
  - thêm dòng phân cách "hoặc" và `.srt-row` `data-lang="full"` (nhãn "Đầy đủ", input `accept=".json,application/json"`);
  - đổi nhãn nút `srt-remove` thành "Gỡ file".

  Xác minh: mở `popup.html` trên video, thấy ba dòng đúng bố cục đã chốt; CSS không vỡ ở chiều rộng popup hiện tại.
- [x] 3.2 `popup.js`:
  - `pickFile` cho `full` gọi `parseCuesJson(text, current.videoId)`, ghi nháp `{videoId, full}` (bỏ `en`/`vi`);
  - lỗi thì hiện ở dòng "Đầy đủ", nháp giữ nguyên;
  - `currentDraft()` tính cả `full`;
  - nút "×" của dòng `full` bỏ `full` khỏi nháp.

  Xác minh: thủ công trong Chrome (hoặc Chromium chạy `--load-extension` qua Playwright, popup thật trỏ vào tab video):
  - chọn `cues.json` thật → dòng hiện "n cue · m thuật ngữ", tag "chưa áp dụng";
  - đóng rồi mở lại popup → vẫn còn (scenario "Popup đóng khi đã chọn cues.json");
  - chọn file `.txt` và `cues.json` của video khác → báo lỗi đúng, phụ đề không đổi.
- [ ] 3.3 `renderSrt`:
  - nháp có `full` thì vô hiệu hoá "Chọn file…" của hai dòng `.srt`;
  - nguồn đang dùng có `files.cues` thì dòng "Đầy đủ" hiện tag "đang dùng";
  - nháp `.srt` trên `cues.json` đang dùng thì `srt-msg` hiện cảnh báo mất khung thuật ngữ.

  Xác minh: thủ công:
  - chọn `en.srt` rồi chọn `cues.json` → `en.srt` biến mất khỏi nháp, hai dòng `.srt` bị khoá (scenario "Bản nháp có cues.json");
  - trên video đang dùng `cues.json`, chọn `vi-v2.srt` → thấy cảnh báo.
- [ ] 3.4 "Áp dụng" ghi `{v: 1, ...plan, savedAt}`. `sourceText` hiện "File cues.json (<tên>)" khi có `files.cues`. Đổi `NEED_VIDEO` và lời nhắc `setDetail` thành "file phụ đề".

  Xác minh: thủ công:
  - áp dụng `cues.json` khi server tắt → phụ đề EN/VI và khung thuật ngữ hiện ngay, thẻ trạng thái ghi "File cues.json (…) · n cue", không có nút "Kiểm tra" (scenario "Nạp cues.json", "Khung thuật ngữ với cues.json", "Video dùng cues.json nạp tay");
  - tắt tuỳ chọn khung thuật ngữ → khung ẩn ngay;
  - tải lại trang, rồi mở lại trình duyệt → vẫn hiện (scenario "Mở lại video đã nạp cues.json khi không có server");
  - áp dụng `vi-v2.srt` → chỉ còn VI, không khung thuật ngữ;
  - "Gỡ file" → phụ đề biến mất (scenario "Gỡ cues.json").

## 4. Tài liệu

- [x] 4.1 `extension/README.md`:
  - mục nạp tay thêm cách mang `~/.vietsub/cache/<video_id>/cues.json` sang máy khác;
  - nêu khác biệt với `.srt` (có khung thuật ngữ, một video chỉ một nguồn);
  - đổi tên nút thành "Gỡ file".

  Xác minh: đọc lại README, đường dẫn và tên nút khớp code; `rg -n 'Gỡ \.srt' extension` không còn kết quả.

## 5. Nghiệm thu

- [x] 5.1 Chạy toàn bộ test extension và server để chắc không hồi quy.

  Xác minh: `cd extension && node --test tests/` và `cd server && uv run pytest` đều qua.
- [ ] 5.2 Kiểm tra trên Chrome thật với một video đã dịch, server tắt:
  - nạp `cues.json` → phụ đề và khung thuật ngữ khớp với khi xem từ server ở cùng thời điểm (so 3 cue có thuật ngữ);
  - nạp `.srt` cho video khác vẫn hoạt động như trước.

  Xác minh: thử tay đạt.

## Workflow follow-up

- Archive change sau khi hoàn tất các task thủ công.
