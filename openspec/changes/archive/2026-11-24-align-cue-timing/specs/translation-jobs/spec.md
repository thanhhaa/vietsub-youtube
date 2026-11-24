# Spec Delta

## MODIFIED Requirements

### Requirement: Lấy phụ đề của video
Hệ thống SHALL trả về phụ đề hoàn chỉnh của một video gồm glossary, danh sách cue (thời gian, câu tiếng Anh, câu tiếng Việt, thuật ngữ), metadata và trường `stale_from`; trả lỗi không tìm thấy nếu video chưa có kết quả. `stale_from` là tên bước sớm nhất (`source`, `sentences`, `glossary`, `translation`, `cues`) có kết quả trong cache không còn khớp với code và cấu hình hiện tại, hoặc `null` nếu mọi bước đều khớp. Việc tính `stale_from` MUST NOT gọi dịch vụ trả phí hay sửa cache.

#### Scenario: Video chưa dịch
- **WHEN** client yêu cầu phụ đề của video chưa có kết quả
- **THEN** phản hồi là lỗi không tìm thấy

#### Scenario: Kết quả khớp code hiện tại
- **WHEN** client yêu cầu phụ đề của video vừa được dịch xong bằng code và cấu hình hiện tại
- **THEN** phản hồi có `stale_from` là `null`

#### Scenario: Kết quả tạo bằng thuật toán ghép câu cũ
- **WHEN** client yêu cầu phụ đề của video có `sentences.json` tạo bằng phiên bản thuật toán ghép câu cũ hơn phiên bản hiện tại
- **THEN** phản hồi vẫn chứa cue hiện có trong cache
- **AND** `stale_from` là `sentences`

#### Scenario: Cache dở dang sau lần chạy lỗi
- **WHEN** lần chạy trước đã ghi lại `sentences.json` rồi lỗi ở bước glossary, và client yêu cầu phụ đề của video
- **THEN** phản hồi chứa cue cũ trong cache và `stale_from` là `glossary`

#### Scenario: File cues.json xuất ra không chứa cờ
- **WHEN** video có `stale_from` khác `null` được xuất ra thư mục xuất
- **THEN** `cues.json` trong thư mục xuất không có trường `stale_from`

## ADDED Requirements

### Requirement: Phiên bản cache theo từng bước
Mỗi bước pipeline SHALL có phiên bản thuật toán riêng nằm trong khoá cache của chính bước đó. Tăng phiên bản của một bước MUST làm bước đó và các bước phụ thuộc đầu ra của nó bị coi là cũ, nhưng MUST NOT làm các bước trước nó bị coi là cũ. Khoá của bước chưa từng đổi phiên bản MUST giữ nguyên giá trị như trước thay đổi này.

#### Scenario: Đổi thuật toán ghép câu
- **WHEN** phiên bản bước ghép câu tăng lên, và job chạy lại cho một video đã chép lời trước đó mà không chỉ định bước làm lại
- **THEN** job không gọi lại dịch vụ transcription và không tải lại audio
- **AND** bước ghép câu chạy lại

#### Scenario: Ghép câu ra kết quả y hệt
- **WHEN** phiên bản bước ghép câu tăng lên, nhưng với một video dùng phụ đề tác giả, `sentences.json` tạo lại giống hệt bản cũ từng byte
- **THEN** job không gọi lại dịch vụ tạo glossary hay dịch

#### Scenario: Cache tạo trước thay đổi này
- **WHEN** server chạy code mới với cache tạo trước thay đổi này, của một video có bước `source` chưa đổi phiên bản
- **THEN** bước `source` được coi là khớp và không chạy lại
