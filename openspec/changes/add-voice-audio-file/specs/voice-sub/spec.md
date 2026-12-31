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
