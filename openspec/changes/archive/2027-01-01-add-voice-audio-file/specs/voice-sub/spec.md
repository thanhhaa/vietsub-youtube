# Spec Delta

## MODIFIED Requirements

### Requirement: Nút Voice sub trên player
Khi video có phụ đề từ server local hoặc có file giọng đã áp dụng, player SHALL có nút "Voice sub" để bật/tắt đọc bản dịch, thể hiện trạng thái tắt, đang chuẩn bị, đang bật. Nút dùng được cả khi phụ đề Vietsub đang tắt. Voice sub MUST tắt khi mở hoặc tải lại một video, và chỉ bật khi người dùng bấm nút.

#### Scenario: Bật voice sub
- **WHEN** video đã dịch đang phát và người dùng bấm "Voice sub"
- **THEN** nút chuyển sang đang chuẩn bị rồi đang bật, và giọng đọc bắt đầu từ câu gần nhất có thể đọc

#### Scenario: Tắt voice sub
- **WHEN** giọng đang đọc và người dùng bấm "Voice sub"
- **THEN** giọng dừng ngay, tiếng gốc trở lại âm lượng bình thường, không request tạo giọng nào được gửi thêm

#### Scenario: Sang video khác
- **WHEN** voice sub đang bật ở video A và trang chuyển sang video B đã dịch (người dùng bấm hoặc YouTube tự phát tiếp)
- **THEN** giọng của video A dừng ngay, voice sub ở video B đang tắt và không có request tạo giọng nào cho video B

#### Scenario: Phụ đề đang tắt
- **WHEN** người dùng tắt phụ đề Vietsub trong lúc voice sub đang bật
- **THEN** phụ đề biến mất còn giọng vẫn đọc tiếp

#### Scenario: Phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp từ `.srt` hoặc `cues.json` và không có file giọng đã áp dụng
- **THEN** player không có nút "Voice sub" và popup nêu voice sub cần phụ đề từ server local hoặc file giọng

#### Scenario: Phụ đề nạp tay kèm file giọng
- **WHEN** video đang dùng phụ đề nạp từ `cues.json` và có file giọng đã áp dụng
- **THEN** player có nút "Voice sub"

### Requirement: Tua video khi voice sub bật
Khi vị trí phát nhảy tới điểm khác, giọng đang đọc SHALL dừng ngay. Khi giọng lấy từ server: nếu điểm mới cách đầu câu chứa nó không quá 1 giây, câu đó SHALL được đọc từ đầu; nếu xa hơn, giọng SHALL đọc từ câu kế tiếp. Khi phát từ file giọng thì theo requirement "Phát giọng từ file theo video" của capability `voice-audio-file`.

#### Scenario: Nghe lại bằng phím S
- **WHEN** voice sub và phụ đề đang bật, giọng đang đọc câu 12 và người dùng nhấn S
- **THEN** giọng dừng rồi đọc lại câu 12 từ đầu, kể cả khi giọng trễ và video đã sang câu 13 hoặc đang dừng chờ

#### Scenario: Tua vào giữa câu
- **WHEN** giọng lấy từ server và người dùng tua tới giây thứ 5 của câu 30 (dài 9 giây)
- **THEN** câu 30 không được đọc, tiếng gốc ở âm lượng bình thường cho tới khi câu 31 được đọc

### Requirement: Bắt kịp khi câu đọc dài hơn chỗ của nó
Khi giọng lấy từ server và câu đọc dài hơn khoảng thời gian tới câu có lời kế tiếp, giọng SHALL được tăng tốc vừa đủ, tối đa 1,3 lần so với tốc độ phát của video, và giữ nguyên cao độ. Khi đã qua đầu câu kế tiếp 1 giây mà câu hiện tại chưa đọc xong, extension SHALL dừng video, rồi tự phát tiếp khi câu đọc xong. Khi phát từ file giọng, extension MUST NOT dừng video để chờ.

#### Scenario: Tăng tốc là đủ
- **WHEN** câu 12 đọc mất 6 giây ở tốc độ thường và câu 13 bắt đầu sau câu 12 đúng 5 giây
- **THEN** câu 12 được đọc ở 1,2× và video không dừng

#### Scenario: Phải dừng video
- **WHEN** câu 12 đọc mất 9,1 giây ở tốc độ thường và câu 13 bắt đầu sau câu 12 đúng 5 giây
- **THEN** câu 12 được đọc ở 1,3×, video dừng khi đã qua đầu câu 13 một giây, rồi tự phát tiếp khoảng 1 giây sau, và câu 13 được đọc ngay

#### Scenario: Người dùng bấm phát lúc video đang chờ
- **WHEN** video đang dừng để chờ giọng và người dùng bấm phát
- **THEN** video phát tiếp ngay và không bị dừng lại vì cùng câu đó

#### Scenario: Tra từ lúc video đang chờ
- **WHEN** video đang dừng để chờ giọng và người dùng bấm một từ trên dòng tiếng Anh
- **THEN** giọng dừng, video không tự phát trong lúc hộp tra từ mở, và khi đóng hộp thì video cùng giọng chạy tiếp

### Requirement: Hiện lượng đã dùng và chi phí
Server SHALL ghi số ký tự đã gửi thành công tới dịch vụ đọc cho từng video và tính chi phí ước tính theo bảng giá của dự án. Khi voice sub đã được bật trên video đang mở, thẻ trạng thái trong popup SHALL hiện trạng thái voice sub, số ký tự và chi phí đó; phát từ file giọng thì chỉ hiện trạng thái. Câu lấy từ cache MUST NOT làm tăng số này.

#### Scenario: Xem chi phí
- **WHEN** video đã tạo giọng 12.345 ký tự với giá 30 USD mỗi 1 triệu ký tự và người dùng mở popup lúc voice sub đang bật
- **THEN** thẻ hiện voice sub đang bật, "12.345 ký tự" và "≈ $0.37"

#### Scenario: Nghe lại không tăng
- **WHEN** người dùng nghe lại đoạn đã có trong cache
- **THEN** số ký tự và chi phí không đổi

#### Scenario: Phát từ file giọng
- **WHEN** voice sub đang phát từ file giọng đã áp dụng và người dùng mở popup
- **THEN** thẻ hiện voice sub đang bật, không kèm số ký tự hay chi phí
