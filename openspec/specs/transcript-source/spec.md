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
Khi gọi dịch vụ transcription, hệ thống SHALL gửi kèm gợi ý ngữ cảnh gồm tiêu đề video, để tăng độ chính xác khi nhận dạng thuật ngữ. Gợi ý ngữ cảnh SHALL mở đầu bằng một câu mẫu tiếng Anh có dấu câu và chữ hoa đầu câu, để dịch vụ giữ dấu câu trong transcript. Tổng độ dài gợi ý MUST nằm trong giới hạn của dịch vụ.

#### Scenario: Gửi tiêu đề làm gợi ý
- **WHEN** hệ thống gọi dịch vụ transcription cho một đoạn audio
- **THEN** request chứa tiêu đề video trong phần gợi ý ngữ cảnh

#### Scenario: Gợi ý có câu mẫu có dấu câu
- **WHEN** hệ thống gọi dịch vụ transcription cho đoạn audio đầu tiên của một video
- **THEN** phần gợi ý ngữ cảnh bắt đầu bằng một câu mẫu có dấu phẩy, dấu chấm và chữ hoa đầu câu, tiếp theo là tiêu đề video

#### Scenario: Đoạn sau mang đuôi transcript không dấu câu
- **WHEN** hệ thống gọi dịch vụ transcription cho đoạn audio thứ hai, và transcript của đoạn trước là chữ thường không dấu câu
- **THEN** phần gợi ý ngữ cảnh vẫn bắt đầu bằng câu mẫu có dấu câu, sau đó mới đến tiêu đề và đuôi transcript đoạn trước
- **AND** tổng độ dài gợi ý không vượt giới hạn cấu hình cho gợi ý

### Requirement: Báo lỗi nguồn rõ ràng
Khi không lấy được transcript từ bất kỳ nguồn nào, hệ thống SHALL kết thúc với lỗi có thông điệp nêu nguyên nhân.

#### Scenario: Video không tồn tại hoặc riêng tư
- **WHEN** ID video không tồn tại hoặc video ở chế độ riêng tư
- **THEN** quá trình kết thúc với lỗi nêu rằng không truy cập được video
- **AND** không có lần gọi dịch vụ trả phí nào

### Requirement: Thời gian từng từ trong transcript
Khi transcript được tạo bằng dịch vụ transcription, mỗi mảnh SHALL kèm danh sách từ, mỗi từ có thời điểm bắt đầu và kết thúc tính theo toàn video, nếu dịch vụ trả được. Thời gian từ MUST tăng dần, nằm trong khoảng thời gian của video và được cộng offset như mảnh. Transcript lấy từ phụ đề YouTube SHALL không có danh sách từ.

#### Scenario: Video được chép lời
- **WHEN** một video không có phụ đề tác giả được chép lời bằng dịch vụ có hỗ trợ thời gian từ
- **THEN** `source.json` của video có danh sách từ kèm thời gian cho từng mảnh
- **AND** từ đầu tiên của mảnh không bắt đầu trước mảnh quá 0,5 giây, và từ cuối cùng không kết thúc sau mảnh quá 0,5 giây

#### Scenario: Audio chia nhiều đoạn
- **WHEN** audio được chia thành hai đoạn, đoạn đầu dài 600 giây
- **THEN** thời gian của mọi từ trong đoạn thứ hai lớn hơn hoặc bằng 600 giây

#### Scenario: Cache chép lời cũ không có thời gian từ
- **WHEN** video đã được chép lời trước thay đổi này (`source.json` không có danh sách từ) và job chạy lại mà không chỉ định làm lại từ `source`
- **THEN** hệ thống không gọi lại dịch vụ transcription
- **AND** các bước sau vẫn chạy được, dùng thời gian ước lượng

#### Scenario: Phụ đề tác giả
- **WHEN** transcript được lấy từ phụ đề tiếng Anh do tác giả upload
- **THEN** các mảnh trong `source.json` không có danh sách từ
