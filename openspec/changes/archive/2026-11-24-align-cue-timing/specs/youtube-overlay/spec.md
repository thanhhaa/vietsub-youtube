# Spec Delta

## ADDED Requirements

### Requirement: Báo phụ đề cũ trong popup
Khi video đang dùng phụ đề từ server local và server trả `stale_from` khác `null`, thẻ trạng thái video trong popup SHALL hiện một dòng báo phụ đề được tạo bằng phiên bản cũ, nêu tên bước (theo nhãn bước của tiến độ job) và cho biết có thể tốn phí. Kèm theo là nút "Làm mới". Phụ đề cũ vẫn hiển thị trên video cho đến khi bản mới sẵn sàng.

#### Scenario: Video có phụ đề cũ
- **WHEN** tab đang mở là video có phụ đề từ server với `stale_from` là `sentences`, và người dùng mở popup
- **THEN** thẻ trạng thái có dòng báo phụ đề cũ, có nhãn bước "Ghép câu" và lưu ý có thể tốn phí, cùng nút "Làm mới"
- **AND** phụ đề cũ vẫn hiện trên video

#### Scenario: Phụ đề không cũ
- **WHEN** tab đang mở là video có phụ đề từ server với `stale_from` là `null`
- **THEN** thẻ trạng thái không có dòng báo phụ đề cũ và không có nút "Làm mới"

#### Scenario: Phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `.srt` hoặc `cues.json`
- **THEN** thẻ trạng thái không có dòng báo phụ đề cũ, kể cả khi phụ đề trên server của video đó đã cũ

### Requirement: Làm mới phụ đề cũ
Bấm "Làm mới" SHALL gửi yêu cầu tạo phụ đề cho video mà không chỉ định bước làm lại, để server tự chạy lại các bước đã cũ. Trong lúc job chạy, thẻ và nút Vietsub hiện tiến độ như một job dịch thường. Khi job xong, phụ đề mới SHALL được tải và hiển thị mà không cần tải lại trang.

#### Scenario: Làm mới thành công
- **WHEN** người dùng bấm "Làm mới" trên video có `stale_from` là `sentences`
- **THEN** thẻ hiện trạng thái đang xử lý kèm bước và %
- **AND** khi job xong, phụ đề trên video được thay bằng bản mới và dòng báo phụ đề cũ biến mất

#### Scenario: Làm mới thất bại
- **WHEN** job làm mới lỗi (ví dụ API key hết hạn)
- **THEN** thẻ hiện lỗi kèm thông điệp của server
- **AND** phụ đề cũ vẫn hiển thị trên video
