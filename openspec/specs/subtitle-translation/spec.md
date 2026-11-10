# subtitle-translation Specification

## Purpose

Biến transcript tiếng Anh thành phụ đề tiếng Việt sát nghĩa, giữ thuật ngữ học thuật bằng tiếng Anh, được kiểm tra tự động và chia thành các cue dễ đọc, khớp thời gian video.

## Requirements

### Requirement: Ghép mảnh transcript thành câu
Trước khi dịch, hệ thống SHALL ghép các mảnh transcript liên tiếp thành câu hoàn chỉnh, mỗi câu giữ thời điểm bắt đầu và kết thúc lấy từ các mảnh tạo nên nó.

#### Scenario: Câu bị cắt qua nhiều mảnh
- **WHEN** transcript có các mảnh "We minimize the" (1.0–2.0s) và "loss with gradient descent." (2.0–3.5s)
- **THEN** kết quả có một câu "We minimize the loss with gradient descent." với thời gian 1.0–3.5s

#### Scenario: Transcript thiếu dấu câu
- **WHEN** một chuỗi mảnh liên tiếp không có dấu kết thúc câu và vượt độ dài câu tối đa cấu hình
- **THEN** câu được ngắt tại ranh giới mảnh gần nhất trước giới hạn, ưu tiên chỗ có khoảng lặng dài nhất

### Requirement: Dịch sát nghĩa
Mỗi câu tiếng Việt MUST truyền đạt đầy đủ ý của câu tiếng Anh tương ứng: không tóm tắt, không thêm ý, không bỏ ý; giữ nguyên tên riêng, số liệu, đơn vị, code và công thức.

#### Scenario: Câu chứa số liệu và tên riêng
- **WHEN** câu gốc là "GPT-2 has 1.5 billion parameters."
- **THEN** câu tiếng Việt chứa nguyên văn "GPT-2" và giá trị "1.5" (hoặc "1,5") tỉ tham số

### Requirement: Giữ thuật ngữ bằng tiếng Anh trong câu
Với mỗi thuật ngữ có trong glossary của video xuất hiện trong câu gốc, câu tiếng Việt MUST chứa thuật ngữ đó nguyên văn bằng tiếng Anh, không dịch.

#### Scenario: Câu chứa hai thuật ngữ
- **WHEN** câu gốc là "We minimize the loss with gradient descent." và glossary có "loss", "gradient descent"
- **THEN** câu tiếng Việt chứa nguyên văn "loss" và "gradient descent"

### Requirement: Dịch có ngữ cảnh
Mỗi câu SHALL được dịch khi mô hình được cung cấp tóm tắt chủ đề video, glossary và các câu lân cận trước và sau nó.

#### Scenario: Câu đầu một cụm dịch
- **WHEN** một câu là câu đầu tiên của một cụm dịch nhưng không phải câu đầu của video
- **THEN** request dịch cụm đó chứa các câu ngay trước nó làm ngữ cảnh chỉ đọc, không yêu cầu dịch lại

### Requirement: Kiểm tra tính toàn vẹn kết quả dịch
Hệ thống MUST xác minh mỗi cụm dịch trả về đúng một bản dịch không rỗng cho mỗi câu đã gửi, không thừa và không thiếu, trước khi chấp nhận cụm đó.

#### Scenario: Mô hình bỏ sót một câu
- **WHEN** một cụm gửi 40 câu nhưng kết quả chỉ có 39 bản dịch
- **THEN** cụm đó bị từ chối và được dịch lại

#### Scenario: Thử lại thất bại nhiều lần
- **WHEN** một cụm vẫn không hợp lệ sau số lần thử lại tối đa
- **THEN** cụm được chia nhỏ hơn và dịch lại từng phần
- **AND** nếu phần nhỏ nhất vẫn thất bại, job kết thúc với lỗi nêu khoảng thời gian video bị ảnh hưởng

### Requirement: Cảnh báo dịch thiếu thuật ngữ hoặc rút gọn
Hệ thống SHALL ghi cảnh báo, không chặn kết quả, khi một câu tiếng Việt thiếu thuật ngữ glossary có trong câu gốc hoặc có độ dài bất thường so với câu gốc.

#### Scenario: Câu dịch quá ngắn
- **WHEN** độ dài câu tiếng Việt nhỏ hơn ngưỡng tỉ lệ tối thiểu so với câu gốc
- **THEN** metadata kết quả có cảnh báo kèm id câu đó

### Requirement: Chia cue hiển thị theo thời gian
Hệ thống SHALL chia mỗi câu thành các cue hiển thị tối đa 2 dòng và không vượt số ký tự mỗi dòng cấu hình, phân bổ thời gian của câu cho các cue theo tỉ lệ độ dài, và cue tiếng Anh với tiếng Việt dùng chung mốc thời gian.

#### Scenario: Câu tiếng Việt dài
- **WHEN** một câu tiếng Việt dài hơn sức chứa của một cue
- **THEN** câu được chia thành nhiều cue liên tiếp không chồng thời gian, nằm trọn trong khoảng thời gian của câu gốc

#### Scenario: Chế độ song ngữ khớp nhau
- **WHEN** một cue được hiển thị ở chế độ song ngữ
- **THEN** phần tiếng Anh và tiếng Việt của cue đó cùng bắt đầu và kết thúc tại một mốc thời gian

### Requirement: Xuất phụ đề dạng SRT
Hệ thống SHALL xuất được phụ đề tiếng Anh và tiếng Việt thành hai file SRT hợp lệ, mở được bằng trình phát video thông dụng.

#### Scenario: Xuất SRT sau khi dịch xong
- **WHEN** một video được dịch xong
- **THEN** cache của video có `en.srt` và `vi.srt` với số thứ tự cue tăng dần và timestamp định dạng `HH:MM:SS,mmm`
