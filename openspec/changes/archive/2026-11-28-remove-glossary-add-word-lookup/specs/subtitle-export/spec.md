# Spec Delta

## ADDED Requirements

### Requirement: Bản xuất luôn theo bản dịch mới nhất
Mỗi khi kết quả của một video được ghi vào cache, server SHALL ghi đè ba file trong thư mục xuất của video đó: khi job dịch xong và khi dịch lại câu từ bảng Kiểm tra xong. File được ghi nguyên tử, nên chương trình đồng bộ thư mục không bao giờ thấy file ghi dở. Server MUST NOT xoá hay sửa file nào khác trong thư mục xuất.

#### Scenario: Job dịch xong
- **WHEN** job dịch video `abc123def45` hoàn tất
- **THEN** `en.srt`, `vi.srt` và `cues.json` trong `<thư mục xuất>/abc123def45/` giống bản trong cache
- **AND** `cues.json` không có trường `glossary` và cue không có trường `terms`

#### Scenario: Dịch lại câu
- **WHEN** job dịch lại câu 152 của video `abc123def45` hoàn tất
- **THEN** `vi.srt` và `cues.json` trong thư mục xuất của video có bản dịch mới của câu 152

#### Scenario: File khác trong thư mục
- **WHEN** người dùng tự để `ghi-chu.txt` trong `<thư mục xuất>/abc123def45/` rồi video đó được dịch lại
- **THEN** `ghi-chu.txt` vẫn còn nguyên

## MODIFIED Requirements

### Requirement: Tải cues.json từ popup
Khi video đang mở có phụ đề lấy từ server local, thẻ video trong popup SHALL có nút "Tải cues.json". Bấm nút thì `cues.json` của video được lưu vào thư mục tải về của trình duyệt với tên `<video_id>.cues.json`, nội dung giống `cues.json` server đang có cho video đó. Nút MUST NOT hiện khi video chưa có phụ đề hoặc đang dùng phụ đề nạp tay.

#### Scenario: Tải rồi nạp ở máy khác
- **WHEN** người dùng mở popup trên video `abc123def45` có phụ đề từ server local và bấm "Tải cues.json"
- **THEN** thư mục Downloads có `abc123def45.cues.json`
- **AND** nạp file đó ở dòng "Đầy đủ" của popup trên một máy không chạy server thì video hiển thị phụ đề EN/VI

#### Scenario: Video dùng phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `.srt` hoặc `cues.json`
- **THEN** thẻ video không có nút "Tải cues.json"

#### Scenario: Tải thất bại
- **WHEN** người dùng bấm "Tải cues.json" nhưng server vừa tắt
- **THEN** thẻ video báo không tải được kèm lý do, và không có file nào được lưu

## REMOVED Requirements

### Requirement: Bản xuất luôn theo kết quả mới nhất
**Reason**: Không còn thao tác áp lại glossary để kích hoạt ghi bản xuất.
**Migration**: Thay bằng requirement "Bản xuất luôn theo bản dịch mới nhất"; các lần ghi khi job dịch và dịch lại xong giữ nguyên.
