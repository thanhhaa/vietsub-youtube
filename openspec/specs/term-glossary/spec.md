# term-glossary Specification

## Purpose

Quản lý danh sách thuật ngữ học thuật của mỗi video cùng nghĩa tiếng Việt dạng diễn giải dễ hiểu, cho phép người dùng ghi đè lâu dài, và xác định thuật ngữ nào xuất hiện trong từng cue để hiển thị.

## Requirements

### Requirement: Tạo glossary từ toàn bộ transcript
Trước khi dịch, hệ thống SHALL tạo glossary cho video từ toàn bộ transcript, kèm tóm tắt chủ đề ngắn. Mỗi mục glossary gồm thuật ngữ tiếng Anh, nghĩa tiếng Việt và các biến thể viết khác.

Glossary SHALL bao gồm mọi từ chuyên ngành mà phụ đề giữ nguyên tiếng Anh — kể cả danh từ cơ bản của ngành (ví dụ "weight", "bias"), tính từ chuyên ngành (ví dụ "stochastic", "overparameterized") và ký hiệu đọc thành lời (ví dụ "theta star").

#### Scenario: Transcript bài giảng machine learning
- **WHEN** transcript có nhiều lần nhắc "gradient descent" và "loss"
- **THEN** glossary của video có mục cho "gradient descent" và "loss", mỗi mục có nghĩa tiếng Việt không rỗng

Từ thông dụng của ngành đã có tên tiếng Việt chuẩn mà người học không cần tên tiếng Anh để tra cứu (ví dụ "model" → "mô hình", "parameter" → "tham số", "architecture" → "kiến trúc") SHALL NOT được đưa vào glossary; các từ này được dịch sang tiếng Việt trong câu. Thuật ngữ cần tra cứu bằng tên tiếng Anh vẫn được đưa vào kể cả khi đã có tên tiếng Việt (ví dụ "deep learning", "neural network").

#### Scenario: Thuật ngữ cơ bản của ngành
- **WHEN** transcript nói "update the weights of that model" và "weights and biases"
- **THEN** glossary của video có mục cho "weight" và "bias"
- **AND** glossary không có mục cho "model"

### Requirement: Nghĩa tiếng Việt là diễn giải dễ hiểu
Nghĩa tiếng Việt của mỗi thuật ngữ MUST là cách diễn giải ngắn, dễ hiểu với người chưa biết thuật ngữ, ưu tiên cách gọi phổ biến trong tài liệu tiếng Việt. Nghĩa MUST NOT là thuật ngữ tiếng Anh ghép thêm vài chữ Việt, và MUST NOT chứa từ tiếng Anh nào ngoài: tên riêng không dịch được, từ vay mượn phổ biến (ví dụ "internet"), và thuật ngữ khác có trong glossary của cùng video được nhắc tới trong phần giải thích.

#### Scenario: Thuật ngữ chưa có cách dịch thống nhất
- **WHEN** glossary được tạo cho thuật ngữ "gradient descent" và không có ghi đè của người dùng
- **THEN** nghĩa tiếng Việt là một cụm diễn giải mở đầu bằng tiếng Việt (ví dụ "phương pháp giảm dần độ dốc"), không phải "hạ gradient"

#### Scenario: Nghĩa nhắc tới thuật ngữ khác của glossary
- **WHEN** glossary của video có cả "batch" và "batch size", và nghĩa của "batch size" là "số lượng mẫu trong mỗi batch"
- **THEN** nghĩa này hợp lệ vì "batch" là thuật ngữ có trong glossary của video

#### Scenario: Nghĩa chỉ là thuật ngữ ghép thêm chữ Việt
- **WHEN** nghĩa của "stochastic gradient descent" là "gradient descent ngẫu nhiên"
- **THEN** nghĩa này không hợp lệ dù "gradient descent" có trong glossary, vì phần đầu nghĩa là thuật ngữ tiếng Anh chứ không phải diễn giải

#### Scenario: Thuật ngữ mang tên riêng
- **WHEN** glossary được tạo cho thuật ngữ "sigmoid"
- **THEN** nghĩa tiếng Việt được phép chứa tên "sigmoid" (ví dụ "hàm sigmoid — hàm nén giá trị vào khoảng 0 đến 1")

#### Scenario: Khái niệm dịch được
- **WHEN** glossary được tạo cho thuật ngữ "transformer"
- **THEN** nghĩa tiếng Việt là một cụm diễn giải (ví dụ "kiến trúc mạng nơ-ron dựa trên cơ chế chú ý"), không phải "mô hình transformer"

### Requirement: Glossary ghi đè của người dùng
Hệ thống SHALL đọc một file glossary ghi đè do người dùng quản lý, dùng chung cho mọi video. Mục trong file ghi đè MUST thắng mục do mô hình tạo cho cùng thuật ngữ, và mỗi mục glossary MUST ghi rõ nguồn là `override` hay `llm`. Mục ghi đè có giá trị rỗng tường minh (`~` hoặc `null`) khai báo từ đó không phải thuật ngữ: từ đó MUST bị loại khỏi glossary của mọi video.

#### Scenario: Ghi đè nghĩa của một thuật ngữ
- **WHEN** file ghi đè có dòng `gradient descent: phương pháp giảm dần độ dốc`
- **THEN** glossary của mọi video được dịch mới hoặc được áp dụng lại glossary sau thời điểm sửa file có "gradient descent" mang đúng nghĩa đó với nguồn `override`

#### Scenario: Loại một từ khỏi glossary
- **WHEN** file ghi đè có dòng `parameter: ~` và mô hình tạo glossary có mục "parameter"
- **THEN** glossary của video không có mục "parameter", và từ "parameter" không được coi là thuật ngữ khi dịch, kiểm tra hay gắn vào cue

#### Scenario: File ghi đè không tồn tại
- **WHEN** file ghi đè chưa được tạo
- **THEN** hệ thống xử lý bình thường với glossary rỗng từ phía ghi đè, không báo lỗi

#### Scenario: File ghi đè sai cú pháp
- **WHEN** file ghi đè không đọc được do sai cú pháp
- **THEN** job kết thúc với lỗi nêu đường dẫn file và vị trí lỗi, trước mọi lần gọi dịch vụ trả phí

### Requirement: Xác định thuật ngữ của câu
Hệ thống SHALL xác định tập thuật ngữ của mỗi câu bằng so khớp trên câu tiếng Anh gốc: không phân biệt hoa thường, theo ranh giới từ, có tính các biến thể đã khai báo và dạng số nhiều đơn giản. Quy tắc so khớp này cũng được dùng khi tìm thuật ngữ trong câu tiếng Việt.

#### Scenario: Biến thể và số nhiều trong câu gốc
- **WHEN** glossary có "gradient descent" với biến thể "gradient-descent" và có "weight", câu gốc là "Gradient-descent updates the Weights"
- **THEN** tập thuật ngữ của câu gồm "gradient descent" và "weight"

#### Scenario: Không khớp một phần từ
- **WHEN** glossary có "loss" và câu gốc chỉ chứa "glossary"
- **THEN** tập thuật ngữ của câu không có "loss"

### Requirement: Gắn thuật ngữ cho từng cue
Mỗi thuật ngữ của câu SHALL được gắn vào mọi cue của câu có phần tiếng Việt chứa thuật ngữ đó; thuật ngữ không có trong phần tiếng Việt của cue nào được gắn vào cue đầu tiên của câu. Danh sách thuật ngữ của mỗi cue không trùng lặp, theo thứ tự xuất hiện trong phần tiếng Việt, thuật ngữ gắn dự phòng đứng sau cùng.

#### Scenario: Thuật ngữ viết hoa và số nhiều
- **WHEN** câu gốc là "Gradient Descent updates the weights", glossary có "gradient descent", "weight", và câu nằm trong một cue duy nhất có phần tiếng Việt "Gradient descent cập nhật các weights"
- **THEN** danh sách thuật ngữ của cue là ["gradient descent", "weight"]

#### Scenario: Thuật ngữ nằm ở cue sau của câu
- **WHEN** câu gốc "We minimize the loss with gradient descent." được chia thành hai cue có phần tiếng Việt lần lượt là "Chúng ta tối thiểu hoá loss" và "bằng gradient descent."
- **THEN** cue thứ nhất có danh sách thuật ngữ ["loss"] và cue thứ hai có ["gradient descent"]

#### Scenario: Thuật ngữ không có trong phần tiếng Việt
- **WHEN** câu gốc chứa "loss" (có trong glossary) nhưng phần tiếng Việt của mọi cue thuộc câu đó đều không chứa "loss"
- **THEN** "loss" được gắn vào cue đầu tiên của câu và không được gắn vào cue nào khác của câu

### Requirement: Áp dụng lại glossary không cần dịch lại
Người dùng SHALL có thể áp dụng file ghi đè mới nhất cho một video đã dịch mà không gọi lại dịch vụ trả phí nào; câu phụ đề giữ nguyên, chỉ nghĩa thuật ngữ và danh sách thuật ngữ của các cue được cập nhật.

#### Scenario: Sửa nghĩa thuật ngữ cho video đã dịch
- **WHEN** người dùng sửa file ghi đè rồi yêu cầu áp dụng lại glossary cho một video đã có trong cache
- **THEN** phụ đề của video phản ánh nghĩa mới
- **AND** số token và chi phí ghi trong metadata không đổi
