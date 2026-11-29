# subtitle-file-import Specification

## Purpose

Cho phép xem phụ đề Vietsub trên một video YouTube khi không có server, bằng cách nạp thủ công file `.srt` tiếng Anh và/hoặc tiếng Việt, hoặc một file `cues.json` đầy đủ (gồm cả thuật ngữ để hiện khung thuật ngữ). Ví dụ: file do pipeline xuất ra rồi mang sang máy khác.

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

### Requirement: Giới hạn lưu trữ
Khi lưu phụ đề nạp tay thất bại vì hết dung lượng lưu trữ của extension, popup SHALL báo lỗi kèm gợi ý gỡ phụ đề nạp tay của video khác, và phụ đề hiện tại của video MUST giữ nguyên.

#### Scenario: Hết dung lượng
- **WHEN** việc lưu phụ đề nạp tay bị từ chối vì vượt hạn mức lưu trữ
- **THEN** popup hiện thông báo lỗi, các file đã chọn vẫn được giữ và video vẫn hiển thị phụ đề như trước khi nạp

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
