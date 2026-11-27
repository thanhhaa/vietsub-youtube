# Spec Delta

## ADDED Requirements

### Requirement: Hiển thị phụ đề nạp tay kèm khung từ đã tra
Phụ đề nạp tay SHALL hiển thị theo chế độ hiển thị (EN, VI, song ngữ), cỡ chữ, vị trí và độ mờ nền hiện hành, đồng bộ thời gian như phụ đề từ server. Với mọi nguồn nạp tay (`.srt` hoặc `cues.json`), khung thuật ngữ SHALL hiển thị theo glossary của người dùng như với phụ đề từ server, và từ trên dòng EN SHALL tra được (capability `word-lookup`). Bảng Kiểm tra bản dịch và nút mép phải MUST NOT xuất hiện cho video đang dùng phụ đề nạp tay.

#### Scenario: Khung thuật ngữ với .srt
- **WHEN** video đang hiển thị phụ đề nạp từ `.srt`, tuỳ chọn khung thuật ngữ đang bật, glossary của người dùng có "gradient descent" và câu EN của cue hiện tại chứa "gradient descent"
- **THEN** khung thuật ngữ hiện dòng "gradient descent" trong suốt thời gian của cue đó

#### Scenario: Chỉ có file VI
- **WHEN** video đang hiển thị phụ đề nạp chỉ từ `.srt` tiếng Việt (không có dòng EN)
- **THEN** khung thuật ngữ không hiện và không có từ nào bấm được

#### Scenario: Glossary trong file cues.json cũ bị bỏ qua
- **WHEN** video đang hiển thị phụ đề nạp từ `cues.json` cũ có cue với `terms` là `["gradient descent"]` và mục glossary tương ứng, nhưng glossary của người dùng không có "gradient descent"
- **THEN** khung thuật ngữ không có dòng "gradient descent"

#### Scenario: Tắt khung thuật ngữ
- **WHEN** video đang hiển thị phụ đề nạp tay và người dùng tắt tuỳ chọn khung thuật ngữ
- **THEN** khung thuật ngữ ẩn ngay, phụ đề vẫn hiển thị

#### Scenario: Không có bảng Kiểm tra
- **WHEN** video đang dùng phụ đề nạp tay, từ `.srt` hoặc từ `cues.json`
- **THEN** không có nút ở mép phải trang và popup không hiện nút "Kiểm tra"

## MODIFIED Requirements

### Requirement: Đọc file cues.json
Hệ thống SHALL đọc `cues.json` mã hoá UTF-8 dạng JSON gồm `video_id` và `cues`. Cue hợp lệ có `start`, `end` là số với `end > start`, `en`/`vi` là chuỗi trong đó ít nhất một chuỗi không rỗng. Cue hỏng hoặc chồng thời gian với cue trước bị bỏ qua. Mọi trường khác (kể cả `glossary`, `terms` của cue và `meta`) bị bỏ, không lưu.

#### Scenario: File do pipeline xuất ra
- **WHEN** người dùng nạp `cues.json` lấy từ cache của một video đã dịch
- **THEN** số cue đọc được bằng số trong file, mỗi cue giữ đúng thời gian, nội dung EN và VI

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

## REMOVED Requirements

### Requirement: Hiển thị phụ đề nạp tay
**Reason**: Khung thuật ngữ không còn lấy từ `terms`/`glossary` của file mà từ glossary của người dùng, và hiện được với cả `.srt`.
**Migration**: Thay bằng requirement "Hiển thị phụ đề nạp tay kèm khung từ đã tra". Phụ đề nạp tay đã lưu vẫn hiển thị bình thường.
