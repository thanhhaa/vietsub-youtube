# Proposal

## Why

Đã có 12 video được vietsub. Muốn biết đã dịch những video nào, video nào còn nhiều mục cần kiểm tra, video nào dở dang hay có kết quả cũ, đã tốn bao nhiêu tiền, người dùng hiện phải mở thư mục ẩn `~/.vietsub/cache/` rồi đọc từng `meta.json`. Server đã có đủ thông tin này trong cache. Chỉ cần thêm một trang tổng hợp chỉ đọc, mở bằng trình duyệt.

## What Changes

- Server có thêm `GET /videos`. Endpoint trả JSON gồm danh sách mọi video trong cache và số liệu tổng. Mỗi video có:
  - ID video và link YouTube;
  - tiêu đề;
  - thời lượng;
  - thời điểm cập nhật kết quả lần cuối;
  - trạng thái: xong, đang dịch hoặc dở dang;
  - nguồn transcript;
  - chi phí USD;
  - số mục kiểm tra còn mở;
  - bước sớm nhất có kết quả cũ (`stale_from`).
- Server có thêm `GET /dashboard`, trả một trang HTML tĩnh, mở tại `http://127.0.0.1:8765/dashboard`. Trang gồm:
  - dòng tổng: số video, tổng thời lượng, tổng chi phí;
  - ô tìm kiếm theo tiêu đề hoặc ID;
  - bảng video, mặc định xếp theo thời điểm cập nhật mới nhất trước;
  - dấu hiệu nổi bật cho video dở dang, video có kết quả cũ và video còn mục kiểm tra.
- Server có thêm `GET /videos/{video_id}/files/{name}` (`name` là `en.srt`, `vi.srt` hoặc `cues.json`) để tải file phụ đề của video. Trang có cột "Tải về" với ba link tương ứng (D84).
- Trạng thái video hiện bằng chấm tròn màu trước tiêu đề, thay cho cột trạng thái riêng (D84).
- Trang và endpoint chỉ đọc, không ghi gì vào cache.

## Capabilities

### New Capabilities

- `video-dashboard`: liệt kê các video đã có trong cache của server, kèm trạng thái và số liệu tổng, qua `GET /videos` và trang `GET /dashboard`.

### Modified Capabilities

(không có)

## Impact

- `server/vietsub/library.py` (mới): quét `cache_dir` và dựng danh sách video bằng model pydantic.
- `server/vietsub/api.py`: thêm `GET /videos`, `GET /videos/{video_id}/files/{name}` và `GET /dashboard`, cập nhật bảng endpoint trong docstring.
- `server/vietsub/export.py`: hàm đọc nội dung file xuất thành hàm công khai để endpoint tải file dùng lại.
- `server/vietsub/static/dashboard.html` (mới): HTML, CSS và JS thuần trong một file, không framework, không tải tài nguyên ngoài.
- `server/tests/`: test cho `library.py` và hai endpoint.
- `server/README.md`: thêm dòng hướng dẫn mở dashboard.
- Không thêm phụ thuộc Python. Không đổi cấu trúc cache, định dạng `cues.json` hay extension.

## Out of scope

- Mọi thao tác sửa đổi từ dashboard: dịch lại, làm mới kết quả cũ, xoá video khỏi cache, mở bảng Kiểm tra. Muốn làm những việc này thì vẫn dùng extension hoặc CLI như hiện nay.
- Nút mở dashboard trong popup extension.
- Thống kê theo thời gian (biểu đồ chi phí theo ngày/tháng).
- Tự làm mới trang khi có job xong. Người dùng tải lại trang để xem dữ liệu mới.
- Đọc thư mục xuất `~/Documents/Vietsub`. Dashboard chỉ đọc cache của server.
- Truy cập dashboard từ máy khác: server vẫn chỉ nghe trên loopback.
