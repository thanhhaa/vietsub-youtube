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

### Requirement: Xuất bảng đối chiếu để đánh giá bản dịch
Hệ thống SHALL cung cấp lệnh dòng lệnh tạo file `review.md` cho một video từ dữ liệu đã có trong cache, gồm: bảng theo câu (id, thời điểm bắt đầu, câu EN, câu VI, thuật ngữ của câu, cảnh báo), danh sách glossary kèm nguồn (`llm`/`override`) và vấn đề nghĩa glossary, và tóm tắt token cùng chi phí. Cảnh báo gồm mọi loại vấn đề của capability `translation-review`; vấn đề đã bỏ qua được ghi rõ "đã bỏ qua". Glossary ghi đè và danh sách cho phép MUST được đọc tại thời điểm tạo file. Lệnh MUST NOT gọi bất kỳ dịch vụ trả phí nào. Câu chưa có bản dịch MUST được đánh dấu "chưa dịch".

#### Scenario: Tạo review không tốn phí
- **WHEN** người dùng chạy lệnh review cho video đã có bản dịch trong cache
- **THEN** `review.md` được tạo và không client OpenAI/YouTube (mock) nào bị gọi

#### Scenario: Sửa glossary ghi đè thấy ngay trong review
- **WHEN** người dùng đổi nghĩa "loss" trong file ghi đè rồi chạy lại lệnh review
- **THEN** glossary trong `review.md` hiện nghĩa mới với nguồn `override`, không có lần gọi trả phí nào

#### Scenario: Câu thiếu thuật ngữ được đánh dấu
- **WHEN** câu EN chứa "gradient descent" nhưng câu VI không chứa
- **THEN** dòng của câu đó trong `review.md` có cảnh báo thiếu thuật ngữ "gradient descent"

#### Scenario: Bản dịch dở dang
- **WHEN** job lỗi sau khi dịch xong 2/5 cụm và người dùng chạy lệnh review
- **THEN** `review.md` có đủ mọi câu; các câu thuộc 3 cụm chưa dịch được đánh dấu "chưa dịch"

#### Scenario: Cảnh báo loại mới trong review
- **WHEN** câu 152 có vấn đề "từ tiếng Anh" với "parameters" và vấn đề "nghĩa glossary" của "sigmoid" đã được bỏ qua
- **THEN** dòng câu 152 trong `review.md` có cảnh báo từ tiếng Anh "parameters"
- **AND** mục "sigmoid" trong danh sách glossary ghi vấn đề nghĩa kèm "đã bỏ qua"
