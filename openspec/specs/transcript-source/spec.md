# transcript-source Specification

## Purpose

Cung cấp transcript tiếng Anh có timestamp chính xác cho một video YouTube, làm đầu vào duy nhất cho bước dịch, theo thứ tự ưu tiên nguồn rõ ràng.

## Requirements

### Requirement: Ưu tiên phụ đề do tác giả upload
Hệ thống SHALL dùng phụ đề tiếng Anh do tác giả video upload (mọi biến thể `en`, ví dụ `en`, `en-US`, `en-GB`) làm nguồn transcript khi phụ đề đó tồn tại.

#### Scenario: Video có phụ đề tiếng Anh do tác giả upload
- **WHEN** một video có phụ đề tiếng Anh do tác giả upload được yêu cầu xử lý
- **THEN** transcript được tạo từ phụ đề đó
- **AND** không có lần gọi transcription API nào
- **AND** metadata kết quả ghi nguồn là `manual_subs`

#### Scenario: Có nhiều biến thể tiếng Anh
- **WHEN** video có cả phụ đề `en-US` và `en-GB` do tác giả upload
- **THEN** hệ thống chọn đúng một biến thể theo thứ tự ưu tiên cấu hình và ghi biến thể đã chọn vào metadata

### Requirement: Transcription khi không có phụ đề tác giả
Khi video không có phụ đề tiếng Anh do tác giả upload, hệ thống SHALL tải audio và tạo transcript bằng dịch vụ transcription, với timestamp tính theo thời gian của toàn video.

#### Scenario: Video không có phụ đề tác giả
- **WHEN** một video không có phụ đề tiếng Anh do tác giả upload được yêu cầu xử lý
- **THEN** transcript được tạo bằng dịch vụ transcription
- **AND** metadata kết quả ghi nguồn là `transcribed`

#### Scenario: Audio dài vượt giới hạn kích thước của dịch vụ
- **WHEN** audio của video vượt giới hạn kích thước một request của dịch vụ transcription
- **THEN** audio được chia thành nhiều đoạn, mỗi đoạn nằm dưới giới hạn
- **AND** timestamp của mỗi đoạn được cộng offset để transcript ghép lại liên tục và tăng dần theo thời gian video

### Requirement: Không dùng phụ đề tự động mặc định
Hệ thống MUST NOT dùng phụ đề tự sinh của YouTube làm nguồn transcript, trừ khi người dùng bật rõ ràng tuỳ chọn cho phép.

#### Scenario: Chỉ có phụ đề tự sinh, tuỳ chọn tắt
- **WHEN** video chỉ có phụ đề tự sinh và tuỳ chọn cho phép phụ đề tự sinh đang tắt
- **THEN** hệ thống dùng nhánh transcription thay vì phụ đề tự sinh

#### Scenario: Chỉ có phụ đề tự sinh, tuỳ chọn bật
- **WHEN** video chỉ có phụ đề tự sinh và tuỳ chọn cho phép phụ đề tự sinh đang bật
- **THEN** transcript được tạo từ phụ đề tự sinh và metadata ghi nguồn là `auto_captions`

### Requirement: Gợi ý ngữ cảnh cho transcription
Khi gọi dịch vụ transcription, hệ thống SHALL gửi kèm gợi ý ngữ cảnh gồm tiêu đề video, để tăng độ chính xác khi nhận dạng thuật ngữ.

#### Scenario: Gửi tiêu đề làm gợi ý
- **WHEN** hệ thống gọi dịch vụ transcription cho một đoạn audio
- **THEN** request chứa tiêu đề video trong phần gợi ý ngữ cảnh

### Requirement: Báo lỗi nguồn rõ ràng
Khi không lấy được transcript từ bất kỳ nguồn nào, hệ thống SHALL kết thúc với lỗi có thông điệp nêu nguyên nhân.

#### Scenario: Video không tồn tại hoặc riêng tư
- **WHEN** ID video không tồn tại hoặc video ở chế độ riêng tư
- **THEN** quá trình kết thúc với lỗi nêu rằng không truy cập được video
- **AND** không có lần gọi dịch vụ trả phí nào
