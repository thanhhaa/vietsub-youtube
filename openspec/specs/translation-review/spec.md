# translation-review Specification

## Purpose

Phát hiện bằng code (không tốn phí) các vấn đề của bản dịch và glossary của một video theo glossary hiện hành, và cung cấp các thao tác sửa có kiểm soát — dịch lại câu, gợi ý và ghi nghĩa glossary, bỏ qua, cho phép từ — chỉ chạy khi người dùng bấm Accept.

## Requirements

### Requirement: Phát hiện từ tiếng Anh ngoài glossary trong câu tiếng Việt
Hệ thống SHALL phát hiện trong mỗi câu tiếng Việt các từ tiếng Anh không thuộc: thuật ngữ glossary của video, tên riêng, từ viết tắt toàn chữ hoa, code, ký hiệu, từ trong danh sách cho phép. Các từ tiếng Anh đứng liền nhau được gộp thành một cụm. Từ tiếng Việt viết không dấu không bị coi là từ tiếng Anh.

#### Scenario: Từ đơn bị giữ tiếng Anh
- **WHEN** câu EN là "We have different parameters." và câu VI là "Chúng ta có các parameters khác nhau.", glossary không có "parameter"
- **THEN** câu đó có vấn đề "từ tiếng Anh" với cụm "parameters"

#### Scenario: Cụm chuyên ngành không có trong glossary
- **WHEN** câu VI là "Ta thêm một linear layer vào cuối mạng." và glossary không có "linear layer", "linear" hay "layer"
- **THEN** câu đó có đúng một vấn đề "từ tiếng Anh" với cụm "linear layer"

#### Scenario: Thuật ngữ glossary, tên riêng và từ viết tắt
- **WHEN** câu VI là "Llama 2 dùng gradient descent và GPU để huấn luyện." và glossary có "gradient descent"
- **THEN** câu đó không có vấn đề "từ tiếng Anh"

#### Scenario: Từ tiếng Việt không dấu
- **WHEN** câu VI là "Con số này cho ta biết mô hình tốt đến đâu."
- **THEN** các từ "Con", "cho", "ta" không bị coi là từ tiếng Anh và câu không có vấn đề "từ tiếng Anh"

#### Scenario: Từ đã khai báo loại trừ
- **WHEN** file ghi đè có `layer: ~` và câu VI chứa "các layer"
- **THEN** câu đó có vấn đề "từ tiếng Anh" với cụm "layer"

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

### Requirement: Phát hiện nghĩa glossary vi phạm quy ước
Hệ thống SHALL phát hiện mục glossary của video có nghĩa tiếng Việt mở đầu bằng từ tiếng Anh, hoặc chứa từ tiếng Anh không thuộc: thuật ngữ khác trong glossary của cùng video, tên riêng, từ viết tắt toàn chữ hoa, từ trong danh sách cho phép. Thuật ngữ của chính mục đó xuất hiện trong nghĩa cũng được báo để người dùng quyết định.

#### Scenario: Nghĩa chứa từ tiếng Anh khác
- **WHEN** glossary có "prompt injection" với nghĩa "kỹ thuật chèn lệnh để hijack mô hình" và "hijack" không phải thuật ngữ của video
- **THEN** mục "prompt injection" có vấn đề "nghĩa glossary" kèm từ "hijack"

#### Scenario: Nghĩa nhắc thuật ngữ khác của glossary
- **WHEN** glossary có "batch" và "batch size" với nghĩa "số lượng mẫu trong mỗi batch"
- **THEN** mục "batch size" không có vấn đề "nghĩa glossary"

#### Scenario: Nghĩa mở đầu bằng thuật ngữ tiếng Anh
- **WHEN** glossary có "gradient descent" và "stochastic gradient descent" với nghĩa "gradient descent ngẫu nhiên"
- **THEN** mục "stochastic gradient descent" có vấn đề "nghĩa glossary" với lý do nghĩa mở đầu bằng tiếng Anh

#### Scenario: Nghĩa chứa chính thuật ngữ
- **WHEN** glossary có "sigmoid" với nghĩa "hàm sigmoid, nén giá trị vào khoảng 0 đến 1"
- **THEN** mục "sigmoid" có vấn đề "nghĩa glossary" với lý do nghĩa chứa chính thuật ngữ

### Requirement: Danh sách kiểm tra theo glossary hiện hành
Hệ thống SHALL trả về cho một video đã dịch danh sách vấn đề gồm: từ tiếng Anh, chữ ngôn ngữ khác, mất nhãn người nói, thiếu thuật ngữ, tỉ lệ độ dài bất thường (theo câu) và nghĩa glossary (theo thuật ngữ), kèm số đếm theo loại. Danh sách MUST được tính tại thời điểm yêu cầu với file ghi đè, danh sách cho phép và trạng thái bỏ qua hiện hành, và MUST NOT gọi dịch vụ trả phí hay sửa file nào.

#### Scenario: Xem danh sách không tốn phí
- **WHEN** client yêu cầu danh sách kiểm tra của một video đã dịch
- **THEN** phản hồi có các vấn đề kèm id câu, thời điểm bắt đầu, câu EN, câu VI và chi tiết từng vấn đề
- **AND** không client OpenAI (mock) nào bị gọi và không file nào trong cache hay thư mục cấu hình bị thay đổi

#### Scenario: Sửa file ghi đè thấy ngay trong danh sách
- **WHEN** câu VI chứa "linear layer" đang bị báo "từ tiếng Anh", rồi người dùng thêm "linear layer" vào file ghi đè và yêu cầu lại danh sách
- **THEN** câu đó không còn vấn đề "từ tiếng Anh" với cụm "linear layer"

#### Scenario: Video chưa dịch
- **WHEN** client yêu cầu danh sách kiểm tra của video chưa có phụ đề
- **THEN** phản hồi là lỗi không tìm thấy

#### Scenario: Đếm theo mục
- **WHEN** câu 152 có hai cụm tiếng Anh "parameters" và "cost", và thuật ngữ "sigmoid" có hai lý do nghĩa glossary
- **THEN** số đếm "từ tiếng Anh" là 1, số đếm "nghĩa glossary" là 1 và tổng số mục cần xem là 2

### Requirement: Lưu kết quả phát hiện vào metadata
Khi job dịch hoàn tất và khi áp dụng lại glossary, hệ thống SHALL ghi các vấn đề theo câu và theo thuật ngữ vào metadata của video, cùng định dạng với cảnh báo hiện có, để client không truy cập được server vẫn biết số vấn đề.

#### Scenario: Job xong có vấn đề mới
- **WHEN** một job dịch hoàn tất và câu 152 giữ "parameters" ngoài glossary
- **THEN** metadata trong kết quả phụ đề có cảnh báo loại "từ tiếng Anh" cho câu 152 kèm cụm "parameters"

### Requirement: Không thao tác tốn phí hay sửa dữ liệu khi chưa Accept
Ngoài việc tự dịch lại câu có chữ ngôn ngữ khác trong job, hệ thống MUST NOT tự gọi dịch vụ trả phí hay sửa bản dịch, glossary, file ghi đè, danh sách cho phép hoặc trạng thái bỏ qua vì một vấn đề được phát hiện. Mỗi thao tác như vậy chỉ chạy theo một yêu cầu tường minh từ client, gửi sau khi người dùng bấm Accept.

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

### Requirement: Gợi ý nghĩa cho cụm tiếng Anh
Theo yêu cầu kèm danh sách cụm tiếng Anh, hệ thống SHALL gọi mô hình một lần để gợi ý nghĩa tiếng Việt dạng diễn giải cho từng cụm, dùng tóm tắt video và câu chứa cụm làm ngữ cảnh. Gợi ý được trả về cho client, cộng chi phí vào metadata, và MUST NOT được ghi vào glossary hay file nào khác.

#### Scenario: Gợi ý nghĩa cho "linear layer"
- **WHEN** client yêu cầu gợi ý nghĩa cho "linear layer" của một video
- **THEN** kết quả của job có mục "linear layer" với nghĩa tiếng Việt không rỗng
- **AND** file ghi đè và glossary của video không đổi

### Requirement: Ghi file glossary ghi đè theo yêu cầu
Theo yêu cầu kèm các mục (thuật ngữ, nghĩa) hoặc các từ loại trừ, hệ thống SHALL ghi chúng vào file ghi đè: mục đã có thì sửa tại chỗ, mục mới thì thêm cuối file. Mọi comment, thứ tự và mục khác MUST giữ nguyên, bản trước khi ghi được lưu thành bản sao. Sau khi ghi, glossary được áp dụng lại cho video không tốn phí.

#### Scenario: Thêm thuật ngữ mới
- **WHEN** client gửi mục "linear layer" với nghĩa "lớp tuyến tính, phép nhân ma trận cộng hệ số chệch" cho một video
- **THEN** file ghi đè có thêm mục đó ở cuối, mọi dòng cũ (kể cả comment) giữ nguyên
- **AND** glossary của video có "linear layer" với nguồn `override` và cue chứa "linear layer" trong câu VI được gắn thuật ngữ đó

#### Scenario: Sửa nghĩa của mục đã có
- **WHEN** file ghi đè có mục "loss" dạng `{vi: ..., aliases: [loss function]}` và client gửi nghĩa mới cho "loss"
- **THEN** chỉ giá trị `vi` của "loss" đổi; aliases và mọi dòng khác giữ nguyên

#### Scenario: Chọn dịch thay vì thêm vào glossary
- **WHEN** client gửi từ loại trừ "jailbreak"
- **THEN** file ghi đè có `jailbreak: ~` và "jailbreak" không còn là thuật ngữ trong glossary của video

#### Scenario: Nghĩa rỗng
- **WHEN** client gửi mục có nghĩa rỗng
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và file ghi đè không đổi

### Requirement: Gỡ từ khỏi danh sách cho phép khi ghi file glossary ghi đè
Yêu cầu ghi file glossary ghi đè SHALL nhận thêm danh sách từ cần gỡ khỏi danh sách cho phép (kể cả dạng số ít/số nhiều); hệ thống gỡ các từ đó trước khi ghi file ghi đè. Nếu một trong hai file lỗi thì không file nào bị đổi.

#### Scenario: Luôn dịch kèm gỡ khỏi danh sách cho phép
- **WHEN** danh sách cho phép có "data set" và client gửi từ loại trừ "data set" kèm yêu cầu gỡ "data set" khỏi danh sách cho phép
- **THEN** file ghi đè có `data set: ~`, danh sách cho phép không còn "data set" và danh sách kiểm tra không còn xung đột "data set"

#### Scenario: File ghi đè hỏng khi có yêu cầu gỡ
- **WHEN** file ghi đè đang sai cú pháp và client gửi từ loại trừ kèm yêu cầu gỡ khỏi danh sách cho phép
- **THEN** phản hồi là lỗi kèm vị trí lỗi, và cả file ghi đè lẫn danh sách cho phép đều không đổi

### Requirement: Bỏ qua vấn đề theo video
Hệ thống SHALL cho phép đánh dấu bỏ qua một vấn đề cụ thể của một video và khôi phục lại. Vấn đề đã bỏ qua MUST NOT được tính vào số đếm của video đó (mục chỉ còn vấn đề đã bỏ qua không được tính), và việc bỏ qua MUST NOT ảnh hưởng tới video khác. Trạng thái bỏ qua tồn tại qua các lần khởi động lại server.

#### Scenario: Bỏ qua rồi khôi phục
- **WHEN** người dùng bỏ qua vấn đề "nghĩa glossary" của "sigmoid" ở video A
- **THEN** danh sách kiểm tra của video A không tính vấn đề đó và liệt kê nó trong nhóm đã bỏ qua
- **AND** sau khi khôi phục, vấn đề được tính lại
- **AND** danh sách của video B có cùng vấn đề vẫn tính vấn đề đó

### Requirement: Danh sách từ tiếng Anh được cho phép
Hệ thống SHALL đọc một file danh sách từ tiếng Anh được phép, dùng chung cho mọi video, thêm được một từ vào file và gỡ được một từ khỏi file theo yêu cầu. Từ trong danh sách MUST NOT bị báo là từ tiếng Anh trong câu hay trong nghĩa glossary. File không tồn tại được hiểu là danh sách rỗng; file sai cú pháp làm yêu cầu danh sách kiểm tra lỗi kèm đường dẫn và vị trí lỗi. Khi gỡ, mọi dòng khác và comment MUST giữ nguyên, bản trước khi ghi được lưu thành bản sao.

#### Scenario: Luôn cho phép một từ
- **WHEN** người dùng cho phép "internet" và câu VI của hai video khác nhau chứa "internet"
- **THEN** danh sách kiểm tra của cả hai video không báo "internet"

#### Scenario: File danh sách chưa tồn tại
- **WHEN** file danh sách cho phép chưa được tạo
- **THEN** danh sách kiểm tra được trả về bình thường

#### Scenario: Gỡ từ khỏi danh sách cho phép
- **WHEN** danh sách cho phép có các dòng "- input", "- data set", "- cost" và một comment đầu file, và client yêu cầu gỡ "Data Set"
- **THEN** file còn "- input", "- cost" và comment đầu file, không còn "data set"

### Requirement: Cho phép một từ kèm giải quyết xung đột
Yêu cầu cho phép một từ kèm tuỳ chọn giải quyết xung đột SHALL đồng thời gỡ mục luôn dịch (`từ: ~`) của từ đó (kể cả dạng số ít/số nhiều) khỏi file ghi đè. Nếu yêu cầu nêu video, glossary của video đó được áp dụng lại không tốn phí.

#### Scenario: Cho phép kèm giải quyết xung đột
- **WHEN** file ghi đè có `layer: ~` với comment cuối dòng, và client gửi yêu cầu cho phép "layer" kèm tuỳ chọn giải quyết xung đột và ID video A
- **THEN** danh sách cho phép có "layer", file ghi đè không còn dòng `layer: ~`, mọi dòng khác (kể cả comment) giữ nguyên và có bản sao trước khi ghi
- **AND** glossary của video A được áp dụng lại

#### Scenario: Cho phép không kèm giải quyết xung đột
- **WHEN** file ghi đè có `layer: ~` và client gửi yêu cầu cho phép "layer" không kèm tuỳ chọn giải quyết xung đột
- **THEN** danh sách cho phép có "layer" và file ghi đè không đổi

### Requirement: Thao tác trả phí chạy dưới dạng job
Dịch lại câu và gợi ý nghĩa SHALL chạy dưới dạng job trong cùng hàng đợi với job dịch, theo dõi được trạng thái và chi phí như job dịch. Trong khi video có job chưa xong, mọi yêu cầu sửa dữ liệu của video đó (dịch lại, gợi ý, ghi glossary kèm áp dụng lại, bỏ qua) MUST bị từ chối với lỗi xung đột.

#### Scenario: Gửi dịch lại khi video đang dịch
- **WHEN** video đang có job dịch chạy dở và client yêu cầu dịch lại câu 10 của video đó
- **THEN** phản hồi là lỗi xung đột và không job mới nào được tạo

### Requirement: Báo cáo kiểm tra nêu xung đột giữa cho phép và luôn dịch
Báo cáo kiểm tra của một video SHALL kèm danh sách từ cho phép của người dùng, danh sách từ luôn dịch (`từ: ~`) của file ghi đè và danh sách xung đột: từ có trong cả hai, so không phân biệt hoa thường và tính dạng số nhiều. Từ cho phép có sẵn của hệ thống không tính là xung đột. Xung đột không phải vấn đề và MUST NOT được tính vào số đếm.

#### Scenario: Có xung đột
- **WHEN** danh sách cho phép có "data set" và file ghi đè có `data set: ~`
- **THEN** báo cáo có "data set" trong danh sách xung đột và số mục cần xem không đổi so với khi không có xung đột

#### Scenario: Dạng số nhiều
- **WHEN** danh sách cho phép có "parameters" và file ghi đè có `parameter: ~`
- **THEN** báo cáo có một xung đột giữa "parameters" và "parameter"

#### Scenario: Không có xung đột
- **WHEN** hai danh sách không có từ chung
- **THEN** danh sách xung đột rỗng
