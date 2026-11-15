# Spec Delta

## MODIFIED Requirements

### Requirement: Thẻ trạng thái video trong popup
Khi tab đang mở là trang xem video YouTube, popup SHALL hiện ở đầu một thẻ trạng thái của video đó. Thẻ gồm ID video, trạng thái (giống trạng thái nút Vietsub, kèm bước và % khi đang xử lý), nguồn phụ đề và số cue khi đã có phụ đề. Nguồn phụ đề là "Server local", "File .srt" kèm tên file đã nạp, hoặc "File cues.json" kèm tên file đã nạp. Thẻ tự cập nhật khi trạng thái đổi lúc popup đang mở.

#### Scenario: Video đã dịch từ server
- **WHEN** tab đang mở là video đã dịch có 1.234 cue lấy từ server local và người dùng mở popup
- **THEN** thẻ hiện ID video, trạng thái "Đang bật", nguồn "Server local" và "1.234 cue"

#### Scenario: Video đang dịch
- **WHEN** video đang có job ở bước dịch, tiến độ 42%, và người dùng mở popup
- **THEN** thẻ hiện trạng thái đang xử lý với bước "dịch" và 42%
- **AND** khi job chuyển sang bước kế tiếp trong lúc popup còn mở, thẻ hiện bước mới mà không phải mở lại popup

#### Scenario: Video dùng phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `en.srt` và `vi.srt`
- **THEN** thẻ hiện nguồn "File .srt" kèm hai tên file và không hiện số mục cần xem hay nút "Kiểm tra"

#### Scenario: Video dùng cues.json nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `cues.json` có 1.234 cue
- **THEN** thẻ hiện nguồn "File cues.json" kèm tên file, "1.234 cue", và không hiện số mục cần xem hay nút "Kiểm tra"

#### Scenario: Server không chạy
- **WHEN** server local không chạy và video chưa có phụ đề nạp tay
- **THEN** thẻ hiện trạng thái không kết nối được server, khu Kết nối của popup tự mở kèm hướng dẫn khởi động server, và mục chọn file `.srt` vẫn hiện bên dưới thẻ

#### Scenario: Trang không phải video
- **WHEN** tab đang mở không phải trang xem video YouTube
- **THEN** popup thay thẻ bằng dòng nhắc mở một video YouTube và vẫn hiện các tuỳ chọn hiển thị
