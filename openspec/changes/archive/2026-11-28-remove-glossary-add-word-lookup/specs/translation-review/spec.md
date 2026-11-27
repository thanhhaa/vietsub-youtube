# Spec Delta

## ADDED Requirements

### Requirement: Phát hiện từ tiếng Anh trong câu tiếng Việt
Hệ thống SHALL phát hiện trong mỗi câu tiếng Việt các từ tiếng Anh không thuộc: tên riêng, từ viết tắt toàn chữ hoa, code, ký hiệu, từ trong danh sách cho phép, thuật ngữ trong danh sách tự động của video (requirement "Danh sách thuật ngữ giữ nguyên của video" của `subtitle-translation`). Các từ tiếng Anh đứng liền nhau được gộp thành một cụm. Từ tiếng Việt viết không dấu không bị coi là từ tiếng Anh.

#### Scenario: Từ đơn bị giữ tiếng Anh
- **WHEN** câu EN là "We have different parameters." và câu VI là "Chúng ta có các parameters khác nhau."
- **THEN** câu đó có vấn đề "từ tiếng Anh" với cụm "parameters"

#### Scenario: Thuật ngữ bị giữ tiếng Anh
- **WHEN** câu VI là "Ta thêm một linear layer vào cuối mạng." và "linear layer" không thuộc danh sách giữ nguyên của video
- **THEN** câu đó có đúng một vấn đề "từ tiếng Anh" với cụm "linear layer"

#### Scenario: Tên riêng và từ viết tắt
- **WHEN** câu VI là "Llama 2 dùng GPU để huấn luyện."
- **THEN** câu đó không có vấn đề "từ tiếng Anh"

#### Scenario: Từ tiếng Việt không dấu
- **WHEN** câu VI là "Con số này cho ta biết mô hình tốt đến đâu."
- **THEN** các từ "Con", "cho", "ta" không bị coi là từ tiếng Anh và câu không có vấn đề "từ tiếng Anh"

#### Scenario: Thuật ngữ trong danh sách tự động
- **WHEN** danh sách tự động của video có "gradient descent" và câu VI là "Ta dùng gradient descent để tối ưu."
- **THEN** câu đó không có vấn đề "từ tiếng Anh"

#### Scenario: Glossary của người dùng không ảnh hưởng
- **WHEN** glossary của người dùng trong extension có "gradient descent", danh sách giữ nguyên của video không có "gradient descent", và câu VI là "Ta dùng gradient descent."
- **THEN** câu đó vẫn có vấn đề "từ tiếng Anh" với cụm "gradient descent"

### Requirement: Danh sách kiểm tra hiện hành
Hệ thống SHALL trả về cho một video đã dịch danh sách vấn đề theo câu gồm: từ tiếng Anh, chữ ngôn ngữ khác, mất nhãn người nói, tỉ lệ độ dài bất thường, kèm số đếm theo loại và số câu cần xem. Danh sách MUST được tính tại thời điểm yêu cầu với danh sách cho phép và trạng thái bỏ qua hiện hành, và MUST NOT gọi dịch vụ trả phí hay sửa file nào.

#### Scenario: Xem danh sách không tốn phí
- **WHEN** client yêu cầu danh sách kiểm tra của một video đã dịch
- **THEN** phản hồi có các vấn đề kèm id câu, thời điểm bắt đầu, câu EN, câu VI và chi tiết từng vấn đề
- **AND** không client OpenAI (mock) nào bị gọi và không file nào trong cache hay thư mục cấu hình bị thay đổi

#### Scenario: Cho phép một từ thấy ngay trong danh sách
- **WHEN** câu VI chứa "internet" đang bị báo "từ tiếng Anh", rồi người dùng thêm "internet" vào danh sách cho phép và yêu cầu lại danh sách
- **THEN** câu đó không còn vấn đề "từ tiếng Anh" với "internet"

#### Scenario: Video chưa dịch
- **WHEN** client yêu cầu danh sách kiểm tra của video chưa có phụ đề
- **THEN** phản hồi là lỗi không tìm thấy

#### Scenario: Đếm theo câu
- **WHEN** câu 152 có hai cụm tiếng Anh "parameters" và "cost", và câu 153 mất nhãn người nói
- **THEN** số đếm "từ tiếng Anh" là 1, số đếm "mất nhãn người nói" là 1 và tổng số mục cần xem là 2

#### Scenario: Cache cũ có glossary
- **WHEN** cache của video có `glossary_llm.json` và cảnh báo thiếu thuật ngữ từ phiên bản trước
- **THEN** danh sách kiểm tra không có nhóm glossary và không có vấn đề "thiếu thuật ngữ"

## MODIFIED Requirements

### Requirement: Lưu kết quả phát hiện vào metadata
Khi job dịch hoàn tất và khi job dịch lại câu hoàn tất, hệ thống SHALL ghi các vấn đề theo câu vào metadata của video, cùng định dạng với cảnh báo hiện có, để client không truy cập được server vẫn biết số vấn đề.

#### Scenario: Job xong có vấn đề mới
- **WHEN** một job dịch hoàn tất và câu 152 giữ "parameters" bằng tiếng Anh
- **THEN** metadata trong kết quả phụ đề có cảnh báo loại "từ tiếng Anh" cho câu 152 kèm cụm "parameters"

### Requirement: Không thao tác tốn phí hay sửa dữ liệu khi chưa Accept
Ngoài việc tự dịch lại câu có chữ ngôn ngữ khác trong job, hệ thống MUST NOT tự gọi dịch vụ trả phí hay sửa bản dịch, danh sách cho phép hoặc trạng thái bỏ qua vì một vấn đề được phát hiện. Mỗi thao tác như vậy chỉ chạy theo một yêu cầu tường minh từ client, gửi sau khi người dùng bấm Accept.

#### Scenario: Phát hiện nhiều vấn đề sau job
- **WHEN** job dịch hoàn tất với 93 câu có vấn đề "từ tiếng Anh"
- **THEN** số lần gọi mô hình của job không tăng vì các vấn đề này và bản dịch của 93 câu giữ nguyên

### Requirement: Danh sách từ tiếng Anh được cho phép
Hệ thống SHALL đọc một file danh sách từ tiếng Anh được phép, dùng chung cho mọi video, thêm được một từ vào file và gỡ được một từ khỏi file theo yêu cầu. Từ trong danh sách MUST NOT bị báo là từ tiếng Anh trong câu. File không tồn tại được hiểu là danh sách rỗng; file sai cú pháp làm yêu cầu danh sách kiểm tra lỗi kèm đường dẫn và vị trí lỗi. Khi gỡ, mọi dòng khác và comment MUST giữ nguyên, bản trước khi ghi được lưu thành bản sao.

#### Scenario: Luôn cho phép một từ
- **WHEN** người dùng cho phép "internet" và câu VI của hai video khác nhau chứa "internet"
- **THEN** danh sách kiểm tra của cả hai video không báo "internet"

#### Scenario: File danh sách chưa tồn tại
- **WHEN** file danh sách cho phép chưa được tạo
- **THEN** danh sách kiểm tra được trả về bình thường

#### Scenario: Gỡ từ khỏi danh sách cho phép
- **WHEN** danh sách cho phép có các dòng "- input", "- data set", "- cost" và một comment đầu file, và client yêu cầu gỡ "Data Set"
- **THEN** file còn "- input", "- cost" và comment đầu file, không còn "data set"

## REMOVED Requirements

### Requirement: Phát hiện từ tiếng Anh ngoài glossary trong câu tiếng Việt
**Reason**: Không còn glossary của video để làm ngoại lệ.
**Migration**: Thay bằng requirement "Phát hiện từ tiếng Anh trong câu tiếng Việt" (cùng quy tắc; ngoại lệ glossary thay bằng danh sách tự động của video, bỏ từ loại trừ).

### Requirement: Phát hiện nghĩa glossary vi phạm quy ước
**Reason**: Không còn nghĩa glossary do pipeline tạo.
**Migration**: Không cần thao tác. Cảnh báo `glossary_warnings` trong `meta.json` cũ bị bỏ qua khi đọc.

### Requirement: Danh sách kiểm tra theo glossary hiện hành
**Reason**: Danh sách không còn phụ thuộc glossary hay file ghi đè.
**Migration**: Thay bằng requirement "Danh sách kiểm tra hiện hành".

### Requirement: Gợi ý nghĩa cho cụm tiếng Anh
**Reason**: Nghĩa của từ giờ lấy qua tra từ trên overlay; endpoint gợi ý nghĩa bị bỏ.
**Migration**: Dùng tra từ trên dòng EN (capability `word-lookup`).

### Requirement: Ghi file glossary ghi đè theo yêu cầu
**Reason**: File glossary ghi đè bị bỏ cùng glossary tự động.
**Migration**: Endpoint ghi glossary bị bỏ. Từ cần nhớ được lưu trong glossary của người dùng ở extension.

### Requirement: Gỡ từ khỏi danh sách cho phép khi ghi file glossary ghi đè
**Reason**: Đi kèm thao tác ghi file glossary ghi đè đã bỏ.
**Migration**: Gỡ từ khỏi danh sách cho phép vẫn làm được bằng yêu cầu gỡ của requirement "Danh sách từ tiếng Anh được cho phép".

### Requirement: Cho phép một từ kèm giải quyết xung đột
**Reason**: Không còn danh sách luôn dịch (`từ: ~`) để xung đột.
**Migration**: Yêu cầu cho phép một từ vẫn hoạt động; tuỳ chọn giải quyết xung đột và tham số video bị bỏ qua.

### Requirement: Báo cáo kiểm tra nêu xung đột giữa cho phép và luôn dịch
**Reason**: Như trên.
**Migration**: Báo cáo kiểm tra không còn các trường danh sách luôn dịch và xung đột.
