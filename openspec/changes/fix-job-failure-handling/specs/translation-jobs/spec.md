# Spec Delta

## ADDED Requirements

### Requirement: Thông báo lỗi OpenAI ở job dịch
Khi job dịch hoặc dịch lại câu thất bại vì key OpenAI sai hoặc hết hạn, hết credit, bị giới hạn tốc độ hay lỗi mạng, thông điệp lỗi SHALL là câu tiếng Việt nêu đúng nguyên nhân và việc cần làm. Thông điệp MUST NOT chứa key hay một phần của key.

#### Scenario: Key hết hạn
- **WHEN** OpenAI (mock) trả 401 với nội dung key đã hết hạn ở bước tóm tắt
- **THEN** thông điệp nêu bước tóm tắt, nói key sai, hết hạn hoặc bị thu hồi, và chỉ tới tab "Dịch vụ AI" cùng `OPENAI_API_KEY`

#### Scenario: Hết credit
- **WHEN** OpenAI (mock) trả 429 với mã `insufficient_quota`
- **THEN** thông điệp nói tài khoản hết credit hoặc vượt hạn mức, không nói là gọi quá nhanh

## MODIFIED Requirements

### Requirement: Cache theo từng bước và tiếp tục khi lỗi
Kết quả của mỗi bước pipeline SHALL được lưu bền vững theo video. Khi chạy lại một job từng thất bại, các bước đã hoàn tất MUST được tái sử dụng thay vì gọi lại dịch vụ trả phí. Khi dịch lại một video đã có bản dịch, bản dịch cũ MUST được giữ nguyên cho tới khi bản mới có đủ mọi câu; phần mới dịch dở SHALL được dùng tiếp ở lần chạy sau nếu câu nguồn, tóm tắt, prompt và cấu hình dịch không đổi.

#### Scenario: Job lỗi giữa bước dịch rồi chạy lại
- **WHEN** một job đã hoàn tất bước transcript và tóm tắt chủ đề nhưng lỗi ở bước dịch, sau đó được chạy lại
- **THEN** lần chạy lại không gọi lại transcription hay tạo lại tóm tắt chủ đề

#### Scenario: Dịch lại thất bại
- **WHEN** video có bản dịch đủ 113 câu, prompt dịch đã đổi, và job làm mới lỗi ở cụm đầu tiên vì key hết hạn
- **THEN** bản dịch 113 câu và phụ đề của video không đổi, video vẫn được báo là có kết quả cũ

#### Scenario: Dịch lại lỗi giữa chừng rồi chạy lại
- **WHEN** job làm mới dịch xong cụm 1 trong 3 cụm rồi lỗi, sau đó được chạy lại
- **THEN** lần chạy lại chỉ gửi cụm 2 và 3, rồi thay bản dịch cũ bằng bản mới
- **AND** chi phí của video không còn tính bản dịch cũ

#### Scenario: Câu nguồn đã đổi
- **WHEN** bước ghép câu tạo ra các câu khác trước và bước dịch sau đó lỗi
- **THEN** bản dịch cũ còn trong cache ở file riêng, phụ đề đang hiện không đổi, và bản dịch cũ không bị ghép với câu mới
