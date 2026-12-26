# Proposal

## Why

Làm mới một video khi key OpenAI hết hạn đã xoá trắng `translation.json`: pipeline ghi file rỗng trước khi gọi mô hình. Phụ đề đang hiện
vẫn còn, nhưng lần làm mới sau sẽ dịch lại từ đầu, và dịch lại một câu trong bảng Kiểm tra sẽ làm trống các câu khác. Ngoài ra hai lỗi
thường gặp có thông báo khó hiểu: YouTube tạm chặn mạng thì được khuyên nâng cấp `yt-dlp`, key hết hạn thì hiện nguyên văn lỗi 401.

## What Changes

- Khi dịch lại một video đã có bản dịch, bản cũ được giữ nguyên cho tới khi bản mới dịch xong đủ mọi câu. Phần mới dịch dở được lưu riêng để
  lần chạy sau làm tiếp.
- Khi câu nguồn đổi, bản dịch cũ được giữ lại thành `translation.old.json` thay vì bị ghi đè.
- Dịch lại từng câu bị từ chối khi bản dịch của video chưa đủ câu, để không làm hỏng phụ đề đang dùng.
- Lỗi YouTube 429 hoặc đòi xác nhận không phải bot: thông báo nói YouTube đang tạm chặn mạng, nên chờ hoặc đổi mạng.
- Lỗi OpenAI ở job dịch: thông báo tiếng Việt cho key sai hoặc hết hạn, hết credit, giới hạn tốc độ và lỗi mạng, kèm chỗ cần sửa.

## Capabilities

### New Capabilities

Không có.

### Modified Capabilities
- `translation-jobs`: giữ bản dịch cũ khi dịch lại thất bại; thông báo lỗi OpenAI.
- `transcript-source`: thông báo khi YouTube tạm chặn.
- `translation-review`: không dịch lại từng câu khi bản dịch chưa đủ.

## Ngoài phạm vi

- Dùng cookie hay đăng nhập YouTube; tự thử lại khi bị chặn.
- Giữ phần sửa tay sau khi dịch lại thành công; khôi phục từ `translation.old.json` bằng nút hay lệnh.
- Đổi thông báo của tra từ và Voice sub.

## Impact

- **Server:** `pipeline.py`, `fetch.py`, `llm.py`, `jobs.py`, `review_actions.py`, `cli.py` (chi phí ước tính không tính bản dịch lại dở). Không đổi API, không đổi khoá cache.
- **Cache:** thêm file tạm `translation.next.json` và file lưu `translation.old.json` trong thư mục của video.
- **Extension:** không đổi; nút và popup hiện thông báo của server.
