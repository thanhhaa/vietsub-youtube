# Spec Delta

## ADDED Requirements

### Requirement: Danh sách thuật ngữ giữ nguyên của video
Mỗi video SHALL có danh sách thuật ngữ giữ nguyên tiếng Anh, gộp từ hai nguồn:
- **Tự động**: mô hình chọn một lần trên toàn transcript, cùng lượt tạo tóm tắt chủ đề. Mỗi mục gồm dạng chuẩn, cách viết khác và cách phát âm (IPA), MUST NOT có nghĩa tiếng Việt.
- **Người dùng**: từ trong danh sách cho phép (`translation-review`), không gồm danh sách có sẵn của hệ thống.

#### Scenario: Thuật ngữ tự động
- **WHEN** transcript nhắc "gradient descent" ở nhiều câu và mô hình (mock) chọn "gradient descent" vào danh sách tự động
- **THEN** mục "gradient descent" trong danh sách có cách viết khác (có thể rỗng) và cách phát âm IPA, không có nghĩa tiếng Việt
- **AND** mô hình được gọi đúng một lần cho cả tóm tắt chủ đề và danh sách tự động

#### Scenario: Từ trong danh sách cho phép
- **WHEN** danh sách cho phép có "internet", danh sách tự động không có, và câu gốc là "The internet changed everything."
- **THEN** câu tiếng Việt chứa nguyên văn "internet"

#### Scenario: Hư từ trong danh sách cho phép
- **WHEN** danh sách cho phép có "of" và câu gốc là "A part of it has to wait."
- **THEN** request dịch không yêu cầu giữ "of" (hư từ một chữ không vào danh sách giữ nguyên)

#### Scenario: Video đời thường
- **WHEN** video là vlog chia sẻ cá nhân, có tiêu đề "Self improvement means letting go of yourself"
- **THEN** prompt chọn thuật ngữ cho phép danh sách tự động rỗng, và yêu cầu không coi chủ đề chính hay từ trong tiêu đề là thuật ngữ

### Requirement: Giữ thuật ngữ trong danh sách giữ nguyên
Với mỗi thuật ngữ trong danh sách giữ nguyên của video xuất hiện trong câu gốc, request dịch SHALL yêu cầu câu tiếng Việt chứa thuật ngữ đó nguyên văn bằng tiếng Anh, không dịch và không thêm nghĩa trong ngoặc. Khi bản dịch vẫn bỏ mất thuật ngữ, hệ thống MUST NOT dịch lại và MUST NOT ghi cảnh báo vì lý do đó.

#### Scenario: Câu chứa hai thuật ngữ
- **WHEN** câu gốc là "We minimize the loss with gradient descent." và danh sách giữ nguyên của video có "loss", "gradient descent"
- **THEN** câu đó trong request dịch (mock) được đánh dấu phải giữ "loss" và "gradient descent"

#### Scenario: Bản dịch bỏ mất thuật ngữ
- **WHEN** câu gốc chứa "gradient descent" thuộc danh sách giữ nguyên và bản dịch trả về không chứa "gradient descent"
- **THEN** bản dịch đó được dùng làm kết quả, câu không được gửi dịch lại và metadata không có cảnh báo thiếu thuật ngữ

### Requirement: Danh sách cho phép chỉ áp dụng cho lần dịch sau
Danh sách cho phép SHALL được đọc tại thời điểm dịch. Thêm hay gỡ một từ MUST NOT làm phụ đề đã có bị coi là cũ và MUST NOT tự dịch lại video nào.

#### Scenario: Thêm từ vào danh sách cho phép sau khi dịch
- **WHEN** video `abc123def45` đã dịch xong với `stale_from` là `null`, rồi người dùng thêm "dropout" vào danh sách cho phép
- **THEN** `stale_from` của video vẫn là `null` và không job nào được tạo
- **AND** lần dịch lại câu chứa "dropout" sau đó đánh dấu "dropout" phải giữ nguyên trong request dịch

### Requirement: Danh sách tự động không hiển thị
Danh sách tự động MUST NOT hiện cho người xem như glossary, MUST NOT có trong phản hồi phụ đề, `cues.json` hay bản xuất, và MUST NOT ghi vào glossary của người dùng.

#### Scenario: Không hiện như glossary
- **WHEN** danh sách tự động của video có "gradient descent" và glossary của người dùng không có "gradient descent"
- **THEN** khung thuật ngữ không có dòng "gradient descent" và phản hồi phụ đề không có trường nào chứa danh sách tự động

### Requirement: Video dịch trước thay đổi này tạo lại từ đầu
Khi một video dịch trước thay đổi này được làm mới, tóm tắt chủ đề và danh sách tự động SHALL được tạo mới bằng mô hình. Dữ liệu glossary cũ MUST NOT được dùng lại.

#### Scenario: Làm mới video cũ
- **WHEN** cache của video có `glossary_llm.json` cũ với tóm tắt và mục "loss", và người dùng bấm "Làm mới"
- **THEN** mô hình (mock) được gọi một lần để tạo tóm tắt và danh sách tự động mới, rồi bước dịch chạy lại
- **AND** tóm tắt và danh sách trong `glossary_llm.json` không xuất hiện trong request nào

### Requirement: Cảnh báo bản dịch rút gọn
Hệ thống SHALL ghi cảnh báo, không chặn kết quả, khi một câu tiếng Việt có độ dài bất thường so với câu gốc theo ngưỡng tỉ lệ cấu hình.

#### Scenario: Câu dịch quá ngắn
- **WHEN** độ dài câu tiếng Việt nhỏ hơn ngưỡng tỉ lệ tối thiểu so với câu gốc
- **THEN** job vẫn hoàn tất với trạng thái `done`
- **AND** metadata kết quả có cảnh báo kèm id câu đó

## MODIFIED Requirements

### Requirement: Dịch có ngữ cảnh
Mỗi câu SHALL được dịch khi mô hình được cung cấp tóm tắt chủ đề video và các câu lân cận trước và sau nó. Tóm tắt chủ đề SHALL được tạo một lần cho mỗi video từ transcript và tái sử dụng cho mọi cụm dịch của video đó.

#### Scenario: Câu đầu một cụm dịch
- **WHEN** một câu là câu đầu tiên của một cụm dịch nhưng không phải câu đầu của video
- **THEN** request dịch cụm đó chứa các câu ngay trước nó làm ngữ cảnh chỉ đọc, không yêu cầu dịch lại

#### Scenario: Tóm tắt dùng chung cho mọi cụm
- **WHEN** một video được dịch thành 5 cụm
- **THEN** cả 5 request dịch chứa cùng một tóm tắt chủ đề và tóm tắt chỉ được tạo một lần

#### Scenario: Request dịch không có nghĩa thuật ngữ
- **WHEN** kiểm tra request dịch gửi tới mô hình (mock) cho cụm có câu chứa "gradient descent" thuộc danh sách giữ nguyên
- **THEN** câu đó trong request có "gradient descent" ở danh sách thuật ngữ giữ nguyên, và request không chứa nghĩa tiếng Việt của thuật ngữ nào

### Requirement: Ghi vấn đề kiểm tra bản dịch vào cảnh báo
Cùng cơ chế cảnh báo dịch (không chặn kết quả), hệ thống SHALL ghi các vấn đề do capability `translation-review` phát hiện: từ tiếng Anh còn sót trong câu VI, chữ ngôn ngữ khác còn sót sau khi tự dịch lại, mất nhãn người nói.

#### Scenario: Câu mất nhãn người nói
- **WHEN** câu gốc là "SARA BEERY: Yes, exactly." và bản dịch là "Đúng vậy."
- **THEN** job vẫn hoàn tất với trạng thái `done`
- **AND** metadata kết quả có cảnh báo mất nhãn người nói kèm id câu đó

### Requirement: Chỉ giữ tiếng Anh cho thuật ngữ và tên riêng
Ngoài thuật ngữ trong danh sách thuật ngữ giữ nguyên của video, tên riêng (người, tổ chức, sản phẩm, model, dataset, sách, hội nghị), từ viết tắt toàn chữ hoa, code, tên biến/hàm, công thức và ký hiệu, câu tiếng Việt MUST NOT giữ từ tiếng Anh nào khác. Người xem tra từ gốc bằng cách bấm từ trên dòng EN (capability `word-lookup`).

#### Scenario: Từ tiếng Anh ngoài glossary
- **WHEN** câu gốc là "35% of the grade will be a final project." và danh sách giữ nguyên của video không có "final project"
- **THEN** câu tiếng Việt dịch "final project" sang tiếng Việt (ví dụ "đồ án cuối kỳ")

#### Scenario: Tên riêng và từ viết tắt
- **WHEN** câu gốc là "Llama 2 was trained on GPUs."
- **THEN** câu tiếng Việt giữ nguyên "Llama 2" và "GPU"

## REMOVED Requirements

### Requirement: Giữ thuật ngữ bằng tiếng Anh trong câu
**Reason**: Thuật ngữ giữ nguyên không còn lấy từ glossary; bỏ vòng dịch lại và cảnh báo khi bản dịch bỏ mất thuật ngữ.
**Migration**: Thay bằng requirement "Giữ thuật ngữ trong danh sách giữ nguyên".

### Requirement: Cảnh báo dịch thiếu thuật ngữ hoặc rút gọn
**Reason**: Không còn cảnh báo thiếu thuật ngữ.
**Migration**: Phần rút gọn chuyển sang requirement "Cảnh báo bản dịch rút gọn". Cảnh báo thiếu thuật ngữ trong `meta.json` cũ bị bỏ qua khi đọc.
