# Proposal

## Why

Trên máy không chạy server, cách duy nhất để xem phụ đề Vietsub là nạp cặp `en.srt`/`vi.srt`. File `.srt` không mang thông tin thuật ngữ, nên khung thuật ngữ — một quy ước nội dung cốt lõi của dự án — luôn tắt. Pipeline đã xuất sẵn `cues.json` chứa đủ `glossary` và `cues[].terms`; cho extension nạp file này là cách rẻ nhất để có khung thuật ngữ khi không có server, không phải viết lại bộ so khớp thuật ngữ bằng JS.

## What Changes

- Mục chọn file trong popup có thêm dòng thứ ba "Đầy đủ" để chọn `cues.json`, ngăn cách với hai dòng `.srt` bằng chữ "hoặc".
- Extension đọc và kiểm tra `cues.json` do pipeline xuất ra: lấy `cues` (thời gian, EN, VI, `terms`) và `glossary` (`en`, `vi`); bỏ qua `meta` và mọi trường khác. File của video khác video đang mở bị từ chối.
- Mỗi video chỉ dùng một nguồn nạp tay: cặp `.srt` **hoặc** `cues.json`. Áp dụng nguồn này thay hoàn toàn nguồn kia; popup báo trước khi việc áp dụng sẽ làm mất khung thuật ngữ.
- Khung thuật ngữ hiển thị với phụ đề nạp từ `cues.json` (vẫn tắt với phụ đề nạp từ `.srt`). Bảng Kiểm tra bản dịch vẫn không có với mọi phụ đề nạp tay.
- Thẻ trạng thái popup hiện nguồn "File cues.json" kèm tên file khi video dùng nguồn này.
- Nút "Gỡ .srt" đổi tên thành "Gỡ file" vì áp dụng cho cả hai loại nguồn.

## Capabilities

### New Capabilities

(không có)

### Modified Capabilities

- `subtitle-file-import`: thêm việc nạp `cues.json` (chọn, đọc, kiểm tra video ID, giữ nháp khi popup đóng, loại trừ với `.srt`); khung thuật ngữ hiển thị với nguồn `cues.json`; nút gỡ đổi tên.
- `youtube-overlay`: thẻ trạng thái popup có thêm nguồn "File cues.json".

## Impact

- `extension/cues.js`: hàm thuần mới đọc/kiểm tra `cues.json`; `planSrtApply` không tách track từ bản `cues.json` đang lưu.
- `extension/popup.html`, `extension/popup.js`: dòng chọn `cues.json`, bản nháp, thông báo thay nguồn, nhãn nguồn, nút "Gỡ file".
- `extension/api.js`: `createFileSource` trả `glossary` đã lưu thay cho `[]` cố định.
- `extension/tests/`: test cho hàm đọc `cues.json`, `planSrtApply`, `createFileSource`.
- `extension/README.md`: hướng dẫn mang `cues.json` sang máy khác.
- Không đổi server, không đổi định dạng `cues.json`, không thêm quyền extension. Dữ liệu `srt:<id>` cũ (nạp từ `.srt`) vẫn đọc được như trước.

## Out of scope

- Nạp file glossary riêng (YAML/JSON) kèm `.srt`, hoặc tự dò thuật ngữ trong câu EN phía extension.
- Trộn nguồn: thay một ngôn ngữ của `cues.json` bằng `.srt` mà vẫn giữ thuật ngữ.
- Bảng Kiểm tra bản dịch, sửa glossary hay mọi thao tác ghi khi dùng phụ đề nạp tay.
- Xuất/tải `cues.json` từ extension hay đồng bộ giữa các máy (việc copy file do người dùng tự làm).
- Nạp `cues.json` cho video khác video đang mở (kể cả kiểu "cứ áp dụng dù lệch ID").
