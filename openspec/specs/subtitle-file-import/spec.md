# subtitle-file-import Specification

## Purpose

Cho phép xem phụ đề Vietsub trên một video YouTube khi không có server, bằng cách nạp thủ công file `.srt` tiếng Anh và/hoặc tiếng Việt. Ví dụ: file do pipeline xuất ra rồi mang sang máy khác.

## Requirements

### Requirement: Nạp file .srt cho video đang mở
Khi tab đang mở là trang xem một video YouTube, popup SHALL có sẵn, ngay dưới thẻ trạng thái video, một mục chọn file gồm hai dòng "Tiếng Anh" và "Tiếng Việt"; mỗi dòng chọn một file `.srt` bằng hộp chọn file, không mở thêm cửa sổ hay tab nào. Người dùng nạp được chỉ EN, chỉ VI hoặc cả hai. Phụ đề chỉ được áp dụng khi người dùng bấm nút "Áp dụng".

#### Scenario: Nạp cả hai file
- **WHEN** người dùng mở popup trên video `abc123def45`, chọn `en.srt` ở dòng Tiếng Anh, `vi.srt` ở dòng Tiếng Việt rồi bấm "Áp dụng"
- **THEN** video đó hiển thị phụ đề từ hai file theo chế độ hiển thị hiện tại mà không phải tải lại trang

#### Scenario: Chỉ nạp file tiếng Việt
- **WHEN** người dùng chỉ nạp `vi.srt` và chế độ hiển thị là song ngữ
- **THEN** chỉ dòng tiếng Việt được hiển thị, không có dòng tiếng Anh trống

#### Scenario: Đổi riêng một file
- **WHEN** video đang dùng phụ đề nạp tay từ `en.srt` và `vi.srt`, người dùng chọn `vi-v2.srt` ở dòng Tiếng Việt rồi bấm "Áp dụng"
- **THEN** dòng VI lấy từ `vi-v2.srt` và dòng EN vẫn lấy từ `en.srt`

#### Scenario: Popup ngoài trang video
- **WHEN** tab đang mở là trang chủ YouTube
- **THEN** popup không hiện mục chọn file `.srt`

### Requirement: Giữ file đã chọn khi popup đóng
File `.srt` đã chọn trong popup MUST được giữ lại theo video khi popup đóng, kể cả đóng ngoài ý muốn, và hiện lại khi mở popup trên video đó cho tới khi người dùng bấm "Áp dụng" hoặc "Bỏ chọn". File đã chọn nhưng chưa áp dụng MUST NOT làm đổi phụ đề trên video.

#### Scenario: Popup đóng giữa chừng
- **WHEN** người dùng chọn `vi.srt`, popup đóng trước khi bấm "Áp dụng", rồi người dùng mở lại popup trên cùng video
- **THEN** dòng Tiếng Việt vẫn hiện `vi.srt` là file đã chọn chưa áp dụng, và phụ đề trên video chưa đổi
- **AND** người dùng chọn tiếp `en.srt` rồi bấm "Áp dụng" thì video hiển thị phụ đề từ cả hai file

#### Scenario: Bỏ chọn
- **WHEN** người dùng đã chọn file nhưng chưa áp dụng và bấm "Bỏ chọn"
- **THEN** các file đã chọn bị bỏ và phụ đề trên video không đổi

### Requirement: Đọc file .srt
Hệ thống SHALL đọc file `.srt` mã hoá UTF-8 (có hoặc không có BOM), chấp nhận xuống dòng `\n` hoặc `\r\n`, timestamp dạng `HH:MM:SS,mmm` hoặc `HH:MM:SS.mmm`, và cue nhiều dòng (các dòng nối bằng khoảng trắng). Thẻ định dạng đơn giản (`<i>`, `<b>`, `<u>`, `<font …>`) bị bỏ, chỉ giữ chữ. Cue hỏng bị bỏ qua. File không có cue hợp lệ nào thì bị từ chối kèm thông báo lỗi, không áp dụng gì.

#### Scenario: File do pipeline xuất ra
- **WHEN** người dùng nạp `vi.srt` lấy từ cache của một video đã dịch
- **THEN** số cue đọc được bằng số cue trong file và mỗi cue có đúng thời điểm bắt đầu, kết thúc và nội dung

#### Scenario: Cue nhiều dòng có thẻ in nghiêng
- **WHEN** một cue có hai dòng "Xin chào" và "<i>các bạn</i>"
- **THEN** nội dung cue là "Xin chào các bạn"

#### Scenario: File không phải .srt
- **WHEN** người dùng nạp một file văn bản không có cue hợp lệ nào
- **THEN** popup báo file không đọc được ở dòng tương ứng, nút "Áp dụng" không áp dụng file đó và phụ đề hiện tại của video giữ nguyên

### Requirement: Ghép phụ đề EN và VI có thời gian khác nhau
Khi nạp cả hai file, hệ thống SHALL ghép thành một dòng thời gian. Tại mọi thời điểm phát, dòng EN hiển thị cue EN chứa thời điểm đó và dòng VI hiển thị cue VI chứa thời điểm đó, dù hai file có số cue hay ranh giới thời gian khác nhau.

#### Scenario: Hai file cùng thời gian
- **WHEN** `en.srt` và `vi.srt` có cùng số cue và cùng thời gian từng cue
- **THEN** mỗi cue hiển thị cặp EN/VI tương ứng, chuyển cue đúng tại ranh giới như file gốc

#### Scenario: Hai file lệch ranh giới
- **WHEN** EN có cue 00:00:01–00:00:04 "Hello world" và VI có cue 00:00:02–00:00:05 "Xin chào thế giới"
- **THEN** lúc 00:00:01.5 chỉ dòng EN hiện, lúc 00:00:03 cả hai dòng hiện, lúc 00:00:04.5 chỉ dòng VI hiện

### Requirement: Phụ đề nạp tay được lưu theo video và ưu tiên hơn server
Phụ đề nạp tay SHALL được lưu theo ID video trên máy đang dùng và tồn tại qua các lần tải lại trang và mở lại trình duyệt. Với video có phụ đề nạp tay, extension MUST hiển thị bản nạp tay thay cho phụ đề của server, kể cả khi server đang chạy và có phụ đề cho video đó, và MUST NOT gửi yêu cầu tạo phụ đề tới server cho video đó.

#### Scenario: Mở lại video đã nạp tay
- **WHEN** người dùng đã nạp `.srt` cho video A, đóng trình duyệt, mở lại và xem video A trong khi server không chạy
- **THEN** phụ đề nạp tay hiển thị ngay, nút Vietsub ở trạng thái đang bật, không có thông báo server không kết nối được

#### Scenario: Server cũng có phụ đề
- **WHEN** server đang chạy và có phụ đề cho video A, và video A cũng có phụ đề nạp tay
- **THEN** phụ đề hiển thị là bản nạp tay

#### Scenario: Video khác không bị ảnh hưởng
- **WHEN** người dùng nạp `.srt` cho video A rồi chuyển sang video B chưa nạp
- **THEN** video B hiển thị theo trạng thái của server như trước, không dùng phụ đề của video A

### Requirement: Hiển thị phụ đề nạp tay
Phụ đề nạp tay SHALL hiển thị theo chế độ hiển thị (EN, VI, song ngữ), cỡ chữ, vị trí và độ mờ nền hiện hành, đồng bộ thời gian như phụ đề từ server. Khung thuật ngữ MUST NOT hiển thị với phụ đề nạp tay. Bảng Kiểm tra bản dịch và nút mép phải MUST NOT xuất hiện cho video đang dùng phụ đề nạp tay.

#### Scenario: Không có khung thuật ngữ
- **WHEN** video đang hiển thị phụ đề nạp tay và tuỳ chọn khung thuật ngữ đang bật
- **THEN** không có khung thuật ngữ nào được hiển thị

#### Scenario: Không có bảng Kiểm tra
- **WHEN** video đang dùng phụ đề nạp tay
- **THEN** không có nút ở mép phải trang và popup không hiện nút "Kiểm tra"

### Requirement: Gỡ phụ đề nạp tay
Khi video đang mở có phụ đề nạp tay, popup SHALL hiện nút "Gỡ .srt". Bấm nút thì xoá phụ đề nạp tay của video đó, rồi extension tải lại phụ đề của video theo server mà không phải tải lại trang.

#### Scenario: Gỡ khi server có phụ đề
- **WHEN** video A có phụ đề nạp tay, server có phụ đề cho video A và người dùng bấm "Gỡ .srt"
- **THEN** phụ đề của server hiển thị thay thế và khung thuật ngữ hoạt động lại

#### Scenario: Gỡ khi server không chạy
- **WHEN** người dùng bấm "Gỡ .srt" trong khi server không chạy
- **THEN** nút Vietsub chuyển sang trạng thái server không kết nối được và không còn phụ đề nạp tay nào hiển thị

### Requirement: Giới hạn lưu trữ
Khi lưu phụ đề nạp tay thất bại vì hết dung lượng lưu trữ của extension, popup SHALL báo lỗi kèm gợi ý gỡ phụ đề nạp tay của video khác, và phụ đề hiện tại của video MUST giữ nguyên.

#### Scenario: Hết dung lượng
- **WHEN** việc lưu phụ đề nạp tay bị từ chối vì vượt hạn mức lưu trữ
- **THEN** popup hiện thông báo lỗi, các file đã chọn vẫn được giữ và video vẫn hiển thị phụ đề như trước khi nạp
