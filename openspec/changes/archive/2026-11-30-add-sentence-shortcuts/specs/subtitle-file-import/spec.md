# Spec Delta

## MODIFIED Requirements

### Requirement: Đọc file cues.json
Hệ thống SHALL đọc `cues.json` mã hoá UTF-8 dạng JSON gồm `video_id` và `cues`. Cue hợp lệ có `start`, `end` là số với `end > start`, `en`/`vi` là chuỗi trong đó ít nhất một chuỗi không rỗng. Cue hỏng hoặc chồng thời gian với cue trước bị bỏ qua. Trường `sid` (số thứ tự câu, số nguyên dương) của cue được giữ khi mọi cue được nhận đều có `sid` hợp lệ và không giảm; ngược lại `sid` bị bỏ ở mọi cue. Mọi trường khác (kể cả `glossary`, `terms` của cue và `meta`) bị bỏ, không lưu.

#### Scenario: File do pipeline xuất ra
- **WHEN** người dùng nạp `cues.json` lấy từ cache của một video đã dịch
- **THEN** số cue đọc được bằng số trong file, mỗi cue giữ đúng thời gian, nội dung EN và VI

#### Scenario: File có số thứ tự câu
- **WHEN** người dùng nạp `cues.json` do pipeline mới xuất ra, mỗi cue có `sid`
- **THEN** dữ liệu lưu của video giữ `sid` của từng cue, và phím tắt tua theo câu dùng đúng ranh giới câu đó

#### Scenario: sid không hợp lệ
- **WHEN** `cues.json` có cue thiếu `sid`, hoặc `sid` không phải số nguyên dương, hoặc `sid` giảm dần theo thời gian
- **THEN** file vẫn được nhận với đủ cue hợp lệ, và không cue nào trong dữ liệu lưu có `sid`

#### Scenario: File cũ có glossary
- **WHEN** người dùng nạp `cues.json` xuất từ phiên bản cũ, có `glossary` và `terms`
- **THEN** file được nhận với đủ cue hợp lệ, và dữ liệu lưu của video không có `glossary` hay `terms`

#### Scenario: Có cue hỏng
- **WHEN** `cues.json` có 100 cue, trong đó 2 cue có `end` nhỏ hơn `start`
- **THEN** 98 cue được nhận và dòng "Đầy đủ" báo đã bỏ qua 2 cue hỏng

#### Scenario: File không phải cues.json
- **WHEN** người dùng chọn một file không phải JSON, hoặc JSON không có mảng `cues` với ít nhất một cue hợp lệ
- **THEN** dòng "Đầy đủ" báo file không đọc được, file không vào bản nháp và phụ đề hiện tại của video giữ nguyên

#### Scenario: File của video khác
- **WHEN** video đang mở là `abc123def45` và người dùng chọn `cues.json` có `video_id` là `xyz987uvw65`
- **THEN** dòng "Đầy đủ" báo file thuộc video `xyz987uvw65` chứ không phải video đang mở, file không vào bản nháp và không áp dụng được
