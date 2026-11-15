# Spec Delta

## ADDED Requirements

### Requirement: Nạp file cues.json cho video đang mở
Mục chọn file trong popup SHALL có thêm dòng thứ ba "Đầy đủ", đặt dưới hai dòng `.srt` và ngăn cách bằng chữ "hoặc", để chọn một file `cues.json` do pipeline xuất ra. Khi file hợp lệ, dòng này hiện số cue và số thuật ngữ đọc được. Phụ đề chỉ được áp dụng khi người dùng bấm "Áp dụng". `cues.json` đã áp dụng cũng là phụ đề nạp tay, theo mọi yêu cầu về phụ đề nạp tay.

#### Scenario: Nạp cues.json
- **WHEN** người dùng mở popup trên video `abc123def45`, chọn `cues.json` của chính video đó (1.234 cue, 87 thuật ngữ) ở dòng "Đầy đủ"
- **THEN** dòng "Đầy đủ" hiện tên file, "1.234 cue · 87 thuật ngữ" và nhãn chưa áp dụng; phụ đề trên video chưa đổi
- **AND** người dùng bấm "Áp dụng" thì video hiển thị phụ đề EN/VI từ file theo chế độ hiển thị hiện tại mà không phải tải lại trang

#### Scenario: Mở lại video đã nạp cues.json khi không có server
- **WHEN** người dùng đã áp dụng `cues.json` cho video A, đóng trình duyệt, mở lại và xem video A trong khi server không chạy
- **THEN** phụ đề và khung thuật ngữ hiển thị ngay, không có thông báo server không kết nối được

#### Scenario: Popup ngoài trang video
- **WHEN** tab đang mở là trang chủ YouTube
- **THEN** popup không hiện dòng chọn `cues.json`

### Requirement: Đọc file cues.json
Hệ thống SHALL đọc `cues.json` mã hoá UTF-8 dạng JSON gồm `video_id`, `cues` và `glossary`. Cue hợp lệ có `start`, `end` là số với `end > start`, `en`/`vi` là chuỗi trong đó ít nhất một chuỗi không rỗng, và `terms` là danh sách chuỗi (thiếu thì coi như rỗng). Cue hỏng hoặc chồng thời gian với cue trước bị bỏ qua. Mục glossary thiếu `en` hoặc `vi` bị bỏ qua. Mọi trường khác (kể cả `meta`) bị bỏ, không lưu.

#### Scenario: File do pipeline xuất ra
- **WHEN** người dùng nạp `cues.json` lấy từ cache của một video đã dịch
- **THEN** số cue và số thuật ngữ đọc được bằng số trong file, mỗi cue giữ đúng thời gian, nội dung EN, VI và danh sách thuật ngữ

#### Scenario: Có cue hỏng
- **WHEN** `cues.json` có 100 cue, trong đó 2 cue có `end` nhỏ hơn `start`
- **THEN** 98 cue được nhận và dòng "Đầy đủ" báo đã bỏ qua 2 cue hỏng

#### Scenario: File không phải cues.json
- **WHEN** người dùng chọn một file không phải JSON, hoặc JSON không có mảng `cues` với ít nhất một cue hợp lệ
- **THEN** dòng "Đầy đủ" báo file không đọc được, file không vào bản nháp và phụ đề hiện tại của video giữ nguyên

#### Scenario: File của video khác
- **WHEN** video đang mở là `abc123def45` và người dùng chọn `cues.json` có `video_id` là `xyz987uvw65`
- **THEN** dòng "Đầy đủ" báo file thuộc video `xyz987uvw65` chứ không phải video đang mở, file không vào bản nháp và không áp dụng được

### Requirement: Mỗi video chỉ dùng một nguồn nạp tay
Phụ đề nạp tay của một video SHALL đến từ đúng một nguồn: cặp file `.srt` hoặc một file `cues.json`. Áp dụng nguồn này MUST thay hoàn toàn nguồn kia, không trộn nội dung hay thuật ngữ giữa hai nguồn. Trước khi áp dụng `.srt` thay cho `cues.json` đang dùng, popup MUST báo rằng khung thuật ngữ sẽ không còn.

#### Scenario: Thay cues.json bằng .srt
- **WHEN** video đang dùng `cues.json`, người dùng chọn `vi-v2.srt` ở dòng Tiếng Việt
- **THEN** popup báo áp dụng sẽ thay `cues.json` và mất khung thuật ngữ
- **AND** người dùng bấm "Áp dụng" thì video chỉ hiển thị dòng VI từ `vi-v2.srt`, không có dòng EN và không có khung thuật ngữ

#### Scenario: Thay .srt bằng cues.json
- **WHEN** video đang dùng `en.srt` và `vi.srt`, người dùng chọn `cues.json` của video đó rồi bấm "Áp dụng"
- **THEN** cả dòng EN, dòng VI và thuật ngữ đều lấy từ `cues.json`, không còn nội dung nào từ hai file `.srt`

#### Scenario: Bản nháp có cues.json
- **WHEN** người dùng đã chọn `en.srt` nhưng chưa áp dụng, rồi chọn `cues.json` ở dòng "Đầy đủ"
- **THEN** `en.srt` bị bỏ khỏi bản nháp và hai dòng `.srt` không chọn được file cho tới khi người dùng bỏ `cues.json` khỏi bản nháp

## MODIFIED Requirements

### Requirement: Giữ file đã chọn khi popup đóng
File đã chọn trong popup (`.srt` hoặc `cues.json`) MUST được giữ lại theo video khi popup đóng, kể cả đóng ngoài ý muốn, và hiện lại khi mở popup trên video đó cho tới khi người dùng bấm "Áp dụng" hoặc "Bỏ chọn". File đã chọn nhưng chưa áp dụng MUST NOT làm đổi phụ đề trên video.

#### Scenario: Popup đóng giữa chừng
- **WHEN** người dùng chọn `vi.srt`, popup đóng trước khi bấm "Áp dụng", rồi người dùng mở lại popup trên cùng video
- **THEN** dòng Tiếng Việt vẫn hiện `vi.srt` là file đã chọn chưa áp dụng, và phụ đề trên video chưa đổi
- **AND** người dùng chọn tiếp `en.srt` rồi bấm "Áp dụng" thì video hiển thị phụ đề từ cả hai file

#### Scenario: Popup đóng khi đã chọn cues.json
- **WHEN** người dùng chọn `cues.json`, popup đóng trước khi bấm "Áp dụng", rồi người dùng mở lại popup trên cùng video
- **THEN** dòng "Đầy đủ" vẫn hiện `cues.json` là file đã chọn chưa áp dụng, và phụ đề trên video chưa đổi

#### Scenario: Bỏ chọn
- **WHEN** người dùng đã chọn file nhưng chưa áp dụng và bấm "Bỏ chọn"
- **THEN** các file đã chọn bị bỏ và phụ đề trên video không đổi

### Requirement: Hiển thị phụ đề nạp tay
Phụ đề nạp tay SHALL hiển thị theo chế độ hiển thị (EN, VI, song ngữ), cỡ chữ, vị trí và độ mờ nền hiện hành, đồng bộ thời gian như phụ đề từ server. Với phụ đề nạp từ `cues.json`, khung thuật ngữ SHALL hiển thị như với phụ đề từ server, theo `terms` của từng cue và nghĩa trong `glossary` của file. Khung thuật ngữ MUST NOT hiển thị với phụ đề nạp từ `.srt`. Bảng Kiểm tra bản dịch và nút mép phải MUST NOT xuất hiện cho video đang dùng phụ đề nạp tay.

#### Scenario: Không có khung thuật ngữ
- **WHEN** video đang hiển thị phụ đề nạp từ `.srt` và tuỳ chọn khung thuật ngữ đang bật
- **THEN** không có khung thuật ngữ nào được hiển thị

#### Scenario: Khung thuật ngữ với cues.json
- **WHEN** video đang hiển thị phụ đề nạp từ `cues.json`, tuỳ chọn khung thuật ngữ đang bật, và cue hiện tại có `terms` là `["gradient descent"]` với glossary của file có mục `gradient descent — phương pháp giảm dần độ dốc`
- **THEN** khung thuật ngữ hiện "gradient descent — phương pháp giảm dần độ dốc" trong suốt thời gian của cue đó

#### Scenario: Thuật ngữ không có trong glossary của file
- **WHEN** một cue trong `cues.json` có thuật ngữ không có mục tương ứng trong `glossary` của file
- **THEN** thuật ngữ đó không hiện trong khung, các thuật ngữ khác của cue vẫn hiện

#### Scenario: Tắt khung thuật ngữ
- **WHEN** video đang hiển thị phụ đề nạp từ `cues.json` và người dùng tắt tuỳ chọn khung thuật ngữ
- **THEN** khung thuật ngữ ẩn ngay, phụ đề vẫn hiển thị

#### Scenario: Không có bảng Kiểm tra
- **WHEN** video đang dùng phụ đề nạp tay, từ `.srt` hoặc từ `cues.json`
- **THEN** không có nút ở mép phải trang và popup không hiện nút "Kiểm tra"

### Requirement: Gỡ phụ đề nạp tay
Khi video đang mở có phụ đề nạp tay, popup SHALL hiện nút "Gỡ file". Bấm nút thì xoá phụ đề nạp tay của video đó (dù nạp từ `.srt` hay `cues.json`), rồi extension tải lại phụ đề của video theo server mà không phải tải lại trang.

#### Scenario: Gỡ khi server có phụ đề
- **WHEN** video A có phụ đề nạp tay, server có phụ đề cho video A và người dùng bấm "Gỡ file"
- **THEN** phụ đề của server hiển thị thay thế và khung thuật ngữ hoạt động lại

#### Scenario: Gỡ khi server không chạy
- **WHEN** người dùng bấm "Gỡ file" trong khi server không chạy
- **THEN** nút Vietsub chuyển sang trạng thái server không kết nối được và không còn phụ đề nạp tay nào hiển thị

#### Scenario: Gỡ cues.json
- **WHEN** video A đang dùng `cues.json`, server không có phụ đề cho video A và người dùng bấm "Gỡ file"
- **THEN** phụ đề và khung thuật ngữ từ `cues.json` biến mất, nút Vietsub về trạng thái chưa có phụ đề
