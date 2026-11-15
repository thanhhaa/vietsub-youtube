# Proposal

## Why

Muốn mang phụ đề sang máy không chạy server, người dùng phải vào thư mục ẩn `~/.vietsub/cache` (Finder mặc định không hiện), tìm thư mục theo ID video rồi chọn đúng `cues.json`/`.srt` giữa nhiều file trung gian. Server đã có sẵn kết quả, nên chỉ cần ghi thêm một bản ra thư mục dễ thấy, hoặc cho tải trực tiếp từ popup.

## What Changes

- Server có thêm thư mục xuất, cấu hình bằng `VIETSUB_EXPORT_DIR` trong `server/.env`. Mặc định là `~/Documents/Vietsub`; để trống thì tắt.
- Mỗi lần ghi kết quả của một video, server ghi thêm `en.srt`, `vi.srt`, `cues.json` vào `<thư mục xuất>/<video_id>/`. Việc này xảy ra khi:
  - job dịch xong;
  - dịch lại câu từ bảng Kiểm tra xong;
  - áp lại glossary (reglossary, ghi glossary từ bảng Kiểm tra).
- Không ghi được vào thư mục xuất thì kết quả trong cache và job vẫn bình thường; server chỉ ghi cảnh báo vào log.
- Lệnh `vietsub export` xuất các video đã dịch từ trước: theo danh sách ID, hoặc `--all` cho mọi video có `cues.json` trong cache.
- `GET /health` trả thêm đường dẫn thư mục xuất đang dùng (hoặc `null` khi tắt). Khu Kết nối của popup hiện đường dẫn này.
- Thẻ video trong popup có nút "Tải cues.json" khi phụ đề lấy từ server local. Bấm thì `cues.json` của video được lưu vào thư mục Downloads, tên `<video_id>.cues.json`, dùng được ngay ở dòng "Đầy đủ" trên máy khác.

## Capabilities

### New Capabilities

- `subtitle-export`: lấy phụ đề đã dịch ra khỏi cache để mang đi nơi khác, gồm thư mục xuất của server, lệnh xuất video cũ và nút tải `cues.json` trong popup.

### Modified Capabilities

(không có)

## Impact

- `server/vietsub/config.py`: thêm `export_dir: Path | None`. `server/.env.example` và `server/README.md` thêm biến `VIETSUB_EXPORT_DIR`.
- `server/vietsub/pipeline.py`: `write_outputs` ghi thêm bản xuất. Có ba nơi gọi hàm này: pipeline, reglossary, dịch lại trong `review_actions.py`.
- `server/vietsub/cli.py`: lệnh con `export`.
- `server/vietsub/api.py`: `/health` thêm `export_dir`.
- `server/tests/`: fixture `settings` trỏ `export_dir` vào `tmp_path`, để test không ghi ra `~/Documents`. Thêm test cho xuất, lệnh `export` và `/health`.
- `extension/popup.html`, `extension/popup.js`: dòng thư mục xuất trong khu Kết nối, nút "Tải cues.json" trên thẻ video.
- `extension/README.md`: hướng dẫn lấy file từ thư mục xuất hoặc nút tải.
- Không thêm phụ thuộc Python. Không thêm quyền extension. Không đổi định dạng `cues.json`/`.srt` hay cấu trúc cache.

## Out of scope

- Extension tự đọc thư mục trên máy và tự nạp phụ đề khi mở video. Việc này cần thử nghiệm File System Access API trong extension trước; để một change sau.
- Đồng bộ thư mục xuất sang máy khác. Người dùng tự đặt thư mục xuất trong Google Drive, OneDrive… hoặc tự copy.
- Đặt thư mục xuất từ popup. Popup chỉ hiển thị; đổi thì sửa `server/.env`.
- Nút tải `.srt`, hoặc tải khi phụ đề lấy từ file nạp tay.
- Xoá bản xuất khi xoá cache, hoặc dọn thư mục xuất.
