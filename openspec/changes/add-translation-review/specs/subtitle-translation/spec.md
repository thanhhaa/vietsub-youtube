# Spec Delta

## MODIFIED Requirements

### Requirement: Ghép mảnh transcript thành câu
Trước khi dịch, hệ thống SHALL ghép các mảnh transcript liên tiếp thành câu hoàn chỉnh, mỗi câu giữ thời điểm bắt đầu và kết thúc lấy từ các mảnh tạo nên nó. Với transcript từ dịch vụ transcription, trước khi ghép, mỗi mảnh chứa dấu kết thúc câu ở giữa SHALL được tách tại đó (trừ viết tắt và số thập phân), thời gian của mảnh chia cho các phần theo tỉ lệ số ký tự; việc này MUST NOT gọi lại dịch vụ transcription.

#### Scenario: Câu bị cắt qua nhiều mảnh
- **WHEN** transcript có các mảnh "We minimize the" (1.0–2.0s) và "loss with gradient descent." (2.0–3.5s)
- **THEN** kết quả có một câu "We minimize the loss with gradient descent." với thời gian 1.0–3.5s

#### Scenario: Transcript thiếu dấu câu
- **WHEN** một chuỗi mảnh liên tiếp không có dấu kết thúc câu và vượt độ dài câu tối đa cấu hình
- **THEN** câu được ngắt tại ranh giới mảnh gần nhất trước giới hạn, ưu tiên chỗ có khoảng lặng dài nhất

#### Scenario: Mảnh transcription chứa ranh giới câu
- **WHEN** transcript có nguồn transcription, gồm mảnh "a conventional warehouse. So on wet days, we" (10.0–14.0s) rồi mảnh "store the bikes there." (14.0–16.0s)
- **THEN** một câu kết thúc bằng "a conventional warehouse." và kết thúc trong khoảng 10.0–14.0s theo tỉ lệ ký tự
- **AND** câu kế tiếp là "So on wet days, we store the bikes there." bắt đầu đúng tại điểm tách và kết thúc lúc 16.0s

#### Scenario: Viết tắt và số thập phân bên trong mảnh
- **WHEN** transcript có nguồn transcription, gồm mảnh "e.g. a value of 3.5 is fine" không có dấu kết thúc câu nào khác
- **THEN** mảnh không bị tách

#### Scenario: Phụ đề tác giả không bị tách bên trong mảnh
- **WHEN** transcript có nguồn phụ đề tác giả, gồm mảnh "Right. So let's begin" (5.0–7.0s)
- **THEN** mảnh không bị tách bên trong và các câu được ghép như trước thay đổi này

### Requirement: Cảnh báo dịch thiếu thuật ngữ hoặc rút gọn
Hệ thống SHALL ghi cảnh báo, không chặn kết quả, khi một câu tiếng Việt thiếu thuật ngữ glossary có trong câu gốc (thuật ngữ `override`: sau khi đã hết số lần dịch lại; thuật ngữ `llm`: ngay lần đầu), hoặc có độ dài bất thường so với câu gốc. Khi vẫn thiếu thuật ngữ, hệ thống SHALL giữ bản dịch thiếu ít thuật ngữ nhất trong các lần thử. Cùng cơ chế cảnh báo này SHALL ghi các vấn đề do capability `translation-review` phát hiện: từ tiếng Anh ngoài glossary, chữ ngôn ngữ khác còn sót sau khi tự dịch lại, mất nhãn người nói.

#### Scenario: Câu dịch quá ngắn
- **WHEN** độ dài câu tiếng Việt nhỏ hơn ngưỡng tỉ lệ tối thiểu so với câu gốc
- **THEN** metadata kết quả có cảnh báo kèm id câu đó

#### Scenario: Vẫn thiếu thuật ngữ sau khi hết lượt dịch lại
- **WHEN** một câu vẫn thiếu thuật ngữ glossary sau số lần dịch lại tối đa
- **THEN** job vẫn hoàn tất với trạng thái `done`
- **AND** metadata kết quả có cảnh báo kèm id câu và các thuật ngữ bị thiếu

#### Scenario: Câu mất nhãn người nói
- **WHEN** câu gốc là "SARA BEERY: Yes, exactly." và bản dịch là "Đúng vậy."
- **THEN** job vẫn hoàn tất với trạng thái `done`
- **AND** metadata kết quả có cảnh báo mất nhãn người nói kèm id câu đó

## ADDED Requirements

### Requirement: Tự dịch lại câu lẫn chữ ngôn ngữ khác
Trong job dịch, khi bản dịch đã hợp lệ của một câu chứa chữ ngôn ngữ khác (theo quy tắc của capability `translation-review`), hệ thống SHALL tự gửi dịch lại riêng các câu đó đúng một lần, kèm nhắc rõ đoạn chữ lạ. Bản không còn chữ lạ được dùng; nếu vẫn còn, giữ bản có ít chữ lạ hơn (hoà thì bản đầu) và ghi cảnh báo. Lần dịch lại lỗi không làm job thất bại.

#### Scenario: Dịch lại thành công
- **WHEN** bản dịch đầu của câu "Does that make sense?" là "Như vậy có منط?"
- **THEN** câu đó được gửi dịch lại một lần trong request có nhắc đoạn "منط"
- **AND** nếu bản sau không còn chữ lạ thì bản đó được dùng và metadata không có cảnh báo chữ ngôn ngữ khác cho câu đó

#### Scenario: Vẫn còn chữ lạ sau khi dịch lại
- **WHEN** bản dịch lại của câu vẫn chứa chữ Cyrillic không có trong câu gốc
- **THEN** không có lần dịch lại thứ hai cho câu đó
- **AND** job hoàn tất với trạng thái `done` và metadata có cảnh báo chữ ngôn ngữ khác kèm id câu

#### Scenario: Không có chữ lạ
- **WHEN** mọi bản dịch của một cụm chỉ chứa chữ Latin
- **THEN** không có request dịch lại nào vì chữ ngôn ngữ khác cho cụm đó
