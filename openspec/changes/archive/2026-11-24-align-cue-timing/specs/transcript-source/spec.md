# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
