# translation-review Specification

## Purpose

Phát hiện bằng code (không tốn phí) các vấn đề của bản dịch và glossary của một video theo glossary hiện hành, và cung cấp các thao tác sửa có kiểm soát — dịch lại câu, gợi ý và ghi nghĩa glossary, bỏ qua, cho phép từ — chỉ chạy khi người dùng bấm Accept.

## Requirements

### Requirement: Phát hiện chữ của ngôn ngữ khác trong câu tiếng Việt
Hệ thống SHALL phát hiện câu tiếng Việt chứa chữ cái thuộc hệ chữ khác Latin và Hy Lạp (ví dụ Arabic, Cyrillic, chữ Hán, Hangul) mà câu EN tương ứng không chứa. Chữ Hy Lạp được bỏ qua vì dùng làm ký hiệu toán học.

#### Scenario: Chữ Arabic lọt vào câu
- **WHEN** câu EN là "Does that make sense?" và câu VI là "Như vậy có منط?"
- **THEN** câu đó có vấn đề "chữ ngôn ngữ khác" kèm đoạn chữ "منط"

#### Scenario: Ký hiệu Hy Lạp
- **WHEN** câu EN là "theta star is the optimum." và câu VI là "θ* là điểm tối ưu."
- **THEN** câu đó không có vấn đề "chữ ngôn ngữ khác"

#### Scenario: Câu gốc đã có chữ đó
- **WHEN** câu EN chứa tên "Дмитрий" và câu VI giữ nguyên "Дмитрий"
- **THEN** câu đó không có vấn đề "chữ ngôn ngữ khác"

### Requirement: Phát hiện mất nhãn người nói
Khi câu EN mở đầu bằng nhãn người nói (một hoặc vài từ viết hoa toàn bộ, theo sau là dấu hai chấm), hệ thống SHALL phát hiện câu tiếng Việt tương ứng không mở đầu bằng một nhãn viết hoa toàn bộ theo sau là dấu hai chấm.

#### Scenario: Mất nhãn tên người
- **WHEN** câu EN là "SARA BEERY: Yes, exactly." và câu VI là "Đúng vậy."
- **THEN** câu đó có vấn đề "mất nhãn người nói" kèm nhãn "SARA BEERY:"

#### Scenario: Nhãn vai trò đã dịch
- **WHEN** câu EN là "AUDIENCE: What about bias?" và câu VI là "KHÁN GIẢ: Còn bias thì sao?"
- **THEN** câu đó không có vấn đề "mất nhãn người nói"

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

### Requirement: Dịch lại các câu đã chọn
Theo yêu cầu kèm danh sách id câu, hệ thống SHALL dịch lại riêng các câu đó với cùng ngữ cảnh như lần dịch đầu, kèm lời nhắc theo vấn đề hiện có của từng câu. Kết quả hợp lệ thay bản dịch cũ (vẫn giữ quy tắc giữ bản thiếu ít thuật ngữ `override` nhất); sau đó cue, SRT và cảnh báo được cập nhật, chi phí cộng vào metadata. Câu khác MUST giữ nguyên.

#### Scenario: Dịch lại câu giữ từ tiếng Anh
- **WHEN** client yêu cầu dịch lại câu 152 đang có vấn đề "từ tiếng Anh" với cụm "parameters"
- **THEN** request gửi mô hình chứa câu 152 kèm lời nhắc dịch "parameters" sang tiếng Việt
- **AND** sau khi xong, phụ đề của video dùng bản dịch mới cho câu 152, các câu khác không đổi, và chi phí trong metadata tăng đúng bằng chi phí của lần gọi đó

#### Scenario: Kết quả dịch lại không hợp lệ
- **WHEN** mô hình trả bản dịch rỗng cho câu 152 ở mọi lần thử
- **THEN** bản dịch cũ của câu 152 được giữ và job kết thúc với trạng thái lỗi nêu câu 152

#### Scenario: Id câu không tồn tại
- **WHEN** client yêu cầu dịch lại câu có id không có trong video
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và không job nào được tạo

### Requirement: Bỏ qua vấn đề theo video
Hệ thống SHALL cho phép đánh dấu bỏ qua một vấn đề cụ thể của một video và khôi phục lại. Vấn đề đã bỏ qua MUST NOT được tính vào số đếm của video đó (mục chỉ còn vấn đề đã bỏ qua không được tính), và việc bỏ qua MUST NOT ảnh hưởng tới video khác. Trạng thái bỏ qua tồn tại qua các lần khởi động lại server.

#### Scenario: Bỏ qua rồi khôi phục
- **WHEN** người dùng bỏ qua vấn đề "nghĩa glossary" của "sigmoid" ở video A
- **THEN** danh sách kiểm tra của video A không tính vấn đề đó và liệt kê nó trong nhóm đã bỏ qua
- **AND** sau khi khôi phục, vấn đề được tính lại
- **AND** danh sách của video B có cùng vấn đề vẫn tính vấn đề đó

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

### Requirement: Thao tác trả phí chạy dưới dạng job
Dịch lại câu và gợi ý nghĩa SHALL chạy dưới dạng job trong cùng hàng đợi với job dịch, theo dõi được trạng thái và chi phí như job dịch. Trong khi video có job chưa xong, mọi yêu cầu sửa dữ liệu của video đó (dịch lại, gợi ý, ghi glossary kèm áp dụng lại, bỏ qua) MUST bị từ chối với lỗi xung đột.

#### Scenario: Gửi dịch lại khi video đang dịch
- **WHEN** video đang có job dịch chạy dở và client yêu cầu dịch lại câu 10 của video đó
- **THEN** phản hồi là lỗi xung đột và không job mới nào được tạo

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

### Requirement: Không dịch lại từng câu khi bản dịch thiếu câu
Khi bản dịch của video chưa có đủ mọi câu (lần làm mới trước bị lỗi), yêu cầu dịch lại từng câu SHALL kết thúc với lỗi hướng dẫn làm mới phụ đề trước. Phụ đề đang dùng MUST NOT đổi và MUST NOT có lần gọi dịch vụ trả phí nào.

#### Scenario: Bản dịch đang trống
- **WHEN** video có phụ đề nhưng bản dịch trong cache trống, và người dùng dịch lại câu 5 trong bảng Kiểm tra
- **THEN** job lỗi với hướng dẫn làm mới phụ đề, phụ đề giữ nguyên và mô hình không được gọi
