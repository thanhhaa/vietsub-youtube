# Spec Delta

## MODIFIED Requirements

### Requirement: Theo dõi tiến độ job
Hệ thống SHALL cho phép truy vấn trạng thái job gồm: trạng thái (`queued`, `running`, `done`, `error`), loại job (`translate` — tạo phụ đề, `retranslate` — dịch lại câu đã chọn, `suggest` — gợi ý nghĩa), tên bước hiện tại, tiến độ từ 0 đến 1, thông điệp lỗi nếu có, chi phí tích luỹ, và kết quả của job khi loại job có kết quả trả về (gợi ý nghĩa).

#### Scenario: Job đang dịch
- **WHEN** client truy vấn một job đang ở bước dịch
- **THEN** phản hồi có trạng thái `running`, tên bước dịch và tiến độ tăng dần qua các lần truy vấn

#### Scenario: Job lỗi
- **WHEN** một job thất bại
- **THEN** phản hồi có trạng thái `error` và thông điệp nêu bước thất bại cùng nguyên nhân

#### Scenario: Job gợi ý nghĩa hoàn tất
- **WHEN** client truy vấn một job loại `suggest` đã xong
- **THEN** phản hồi có trạng thái `done`, loại `suggest` và kết quả gồm từng cụm kèm nghĩa gợi ý

## ADDED Requirements

### Requirement: Vấn đề kiểm tra trong bảng đối chiếu
Cột cảnh báo của `review.md` SHALL gồm mọi loại vấn đề của capability `translation-review`, và danh sách glossary SHALL ghi vấn đề nghĩa glossary; vấn đề đã bỏ qua được ghi rõ "đã bỏ qua". Danh sách cho phép MUST được đọc tại thời điểm tạo file.

#### Scenario: Cảnh báo loại mới trong review
- **WHEN** câu 152 có vấn đề "từ tiếng Anh" với "parameters" và vấn đề "nghĩa glossary" của "sigmoid" đã được bỏ qua
- **THEN** dòng câu 152 trong `review.md` có cảnh báo từ tiếng Anh "parameters"
- **AND** mục "sigmoid" trong danh sách glossary ghi vấn đề nghĩa kèm "đã bỏ qua"
