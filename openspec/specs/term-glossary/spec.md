# term-glossary Specification

## Purpose

Quản lý danh sách thuật ngữ học thuật của mỗi video cùng nghĩa tiếng Việt dạng diễn giải dễ hiểu, cho phép người dùng ghi đè lâu dài, và xác định thuật ngữ nào xuất hiện trong từng cue để hiển thị.

## Requirements

### Requirement: Tạo glossary từ toàn bộ transcript
Trước khi dịch, hệ thống SHALL tạo glossary cho video từ toàn bộ transcript, kèm tóm tắt chủ đề ngắn. Mỗi mục glossary gồm thuật ngữ tiếng Anh, nghĩa tiếng Việt và các biến thể viết khác.

#### Scenario: Transcript bài giảng machine learning
- **WHEN** transcript có nhiều lần nhắc "gradient descent" và "loss"
- **THEN** glossary của video có mục cho "gradient descent" và "loss", mỗi mục có nghĩa tiếng Việt không rỗng

### Requirement: Nghĩa tiếng Việt là diễn giải dễ hiểu
Nghĩa tiếng Việt của mỗi thuật ngữ MUST là cách diễn giải ngắn, dễ hiểu với người chưa biết thuật ngữ, ưu tiên cách gọi phổ biến trong tài liệu tiếng Việt; MUST NOT là dạng ghép nửa tiếng Anh nửa tiếng Việt.

#### Scenario: Thuật ngữ chưa có cách dịch thống nhất
- **WHEN** glossary được tạo cho thuật ngữ "gradient descent" và không có ghi đè của người dùng
- **THEN** nghĩa tiếng Việt là một cụm diễn giải hoàn toàn bằng tiếng Việt (ví dụ "phương pháp giảm dần độ dốc"), không phải "hạ gradient"

### Requirement: Glossary ghi đè của người dùng
Hệ thống SHALL đọc một file glossary ghi đè do người dùng quản lý, dùng chung cho mọi video. Mục trong file ghi đè MUST thắng mục do mô hình tạo cho cùng thuật ngữ, và mỗi mục glossary MUST ghi rõ nguồn là `override` hay `llm`.

#### Scenario: Ghi đè nghĩa của một thuật ngữ
- **WHEN** file ghi đè có dòng `gradient descent: phương pháp giảm dần độ dốc`
- **THEN** glossary của mọi video được xử lý sau đó có "gradient descent" mang đúng nghĩa đó với nguồn `override`

#### Scenario: File ghi đè không tồn tại
- **WHEN** file ghi đè chưa được tạo
- **THEN** hệ thống xử lý bình thường với glossary rỗng từ phía ghi đè, không báo lỗi

#### Scenario: File ghi đè sai cú pháp
- **WHEN** file ghi đè không đọc được do sai cú pháp
- **THEN** job kết thúc với lỗi nêu đường dẫn file và vị trí lỗi, trước mọi lần gọi dịch vụ trả phí

### Requirement: Gắn thuật ngữ cho từng cue
Hệ thống SHALL xác định danh sách thuật ngữ xuất hiện trong mỗi cue bằng so khớp không phân biệt hoa thường, theo ranh giới từ, có tính các biến thể đã khai báo và dạng số nhiều đơn giản, theo thứ tự xuất hiện và không trùng lặp.

#### Scenario: Thuật ngữ viết hoa và số nhiều
- **WHEN** câu gốc của cue là "Gradient Descent updates the weights" và glossary có "gradient descent", "weight"
- **THEN** danh sách thuật ngữ của cue là ["gradient descent", "weight"]

#### Scenario: Không khớp một phần từ
- **WHEN** glossary có "loss" và câu gốc chỉ chứa "glossary"
- **THEN** cue đó không được gắn thuật ngữ "loss"

### Requirement: Áp dụng lại glossary không cần dịch lại
Người dùng SHALL có thể áp dụng file ghi đè mới nhất cho một video đã dịch mà không gọi lại dịch vụ trả phí nào; câu phụ đề giữ nguyên, chỉ nghĩa thuật ngữ và danh sách thuật ngữ của các cue được cập nhật.

#### Scenario: Sửa nghĩa thuật ngữ cho video đã dịch
- **WHEN** người dùng sửa file ghi đè rồi yêu cầu áp dụng lại glossary cho một video đã có trong cache
- **THEN** phụ đề của video phản ánh nghĩa mới
- **AND** số token và chi phí ghi trong metadata không đổi
