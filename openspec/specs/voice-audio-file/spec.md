# voice-audio-file Specification

## Purpose

Cho người dùng tạo một file giọng Việt trọn video, tải về từ dashboard rồi nạp vào extension trên máy khác để nghe Voice sub mà không cần server.

## Requirements

### Requirement: Nội dung file giọng
File giọng của một video SHALL là một file Ogg Opus một kênh có trục thời gian trùng với video: giọng của mỗi câu bắt đầu ở đầu câu đó, hoặc ngay sau khi câu trước đọc xong nếu câu trước kéo dài. Chữ được đọc và giọng giống Voice sub. File MUST chứa ID video và mốc bắt đầu, kết thúc của giọng từng câu.

#### Scenario: Câu đủ chỗ
- **WHEN** câu 12 bắt đầu ở giây 40, giọng dài 3 giây và câu 13 bắt đầu ở giây 45
- **THEN** trong file, giọng câu 12 nằm từ giây 40 đến giây 43, sau đó là im lặng tới giây 45

#### Scenario: Câu không có lời
- **WHEN** câu 20 chỉ có "[nhạc]"
- **THEN** file không có giọng ở câu 20 và không có mốc cho câu 20

### Requirement: Câu dài trong file giọng
Câu có giọng dài hơn khoảng trống tới đầu câu có lời kế tiếp SHALL được đọc nhanh vừa đủ để khớp, tối đa 1,3 lần và giữ nguyên cao độ. Vẫn chưa đủ thì câu kế tiếp bắt đầu trễ; giọng hai câu MUST NOT chồng lên nhau và không câu nào bị bỏ.

#### Scenario: Tăng tốc vừa đủ
- **WHEN** giọng câu 12 dài 6 giây, câu 13 bắt đầu sau đầu câu 12 đúng 5 giây
- **THEN** giọng câu 12 được đọc nhanh 1,2 lần và câu 13 bắt đầu đúng giờ

#### Scenario: Vượt mức tối đa
- **WHEN** giọng câu 12 dài 8 giây, câu 13 bắt đầu sau đầu câu 12 đúng 5 giây
- **THEN** giọng câu 12 được đọc nhanh 1,3 lần và giọng câu 13 bắt đầu ngay sau đó, trễ khoảng 1,15 giây

### Requirement: Tạo file có xác nhận chi phí
Khi video đang mở dùng phụ đề từ server local và chưa có file giọng còn khớp, popup SHALL có nút "Tạo file giọng Việt". Bấm nút hiện số ký tự chưa có giọng và chi phí ước tính; chỉ sau khi người dùng xác nhận, server mới tạo. Server MUST từ chối và không gọi dịch vụ đọc nếu số ký tự cần tạo lớn hơn số người dùng đã xác nhận.

#### Scenario: Chưa có câu nào
- **WHEN** video có 10.000 ký tự cần đọc, chưa câu nào có giọng, giá 30 USD mỗi 1 triệu ký tự, và người dùng bấm "Tạo file giọng Việt"
- **THEN** popup hiện "10.000 ký tự" và "≈ $0.30" kèm nút xác nhận và nút huỷ, và chưa có request nào tới dịch vụ đọc

#### Scenario: Đã nghe hết video
- **WHEN** mọi câu của video đã có giọng trong cache
- **THEN** popup nêu không tốn thêm phí, và tạo file không gọi dịch vụ đọc lần nào

#### Scenario: Bản dịch đổi sau khi xem giá
- **WHEN** người dùng đã xác nhận 2.000 ký tự nhưng lúc server nhận yêu cầu thì cần tạo 5.000 ký tự
- **THEN** server từ chối, không gọi dịch vụ đọc, và popup hiện chi phí mới để xác nhận lại

### Requirement: Tiến độ và lỗi khi tạo file
Việc tạo file SHALL chạy nền trên server và tiếp tục khi popup đóng; mở lại popup thấy tiến độ. Khi lỗi, popup SHALL nêu nguyên nhân và cách sửa như lỗi của Voice sub, kể cả khi lỗi xảy ra lúc popup đang đóng, và không có file dở dang nào tải được. Tạo lại sau lỗi MUST chỉ tốn phí cho câu chưa có giọng. Video đang có việc khác chưa xong thì yêu cầu bị từ chối kèm lý do.

#### Scenario: Đóng popup giữa chừng
- **WHEN** file đang tạo được 40%, người dùng đóng popup rồi mở lại
- **THEN** popup hiện tiến độ hiện tại, không quay lại từ đầu

#### Scenario: Hết hạn mức giữa chừng
- **WHEN** dịch vụ đọc báo hết hạn mức sau khi đã tạo giọng cho 100 trong 300 câu
- **THEN** popup báo lỗi hạn mức, dashboard không có link file giọng, và lần tạo sau chỉ gửi 200 câu còn thiếu

#### Scenario: Lỗi khi popup đang đóng
- **WHEN** việc tạo file lỗi vì hết hạn mức trong lúc popup đang đóng, rồi người dùng mở lại popup
- **THEN** popup nêu lỗi hạn mức cạnh nút "Tạo file giọng Việt", và không còn nêu sau khi tạo lại thành công

#### Scenario: Video đang dịch lại
- **WHEN** video đang có việc dịch lại chưa xong và người dùng xác nhận tạo file giọng
- **THEN** server từ chối, popup nêu video đang có việc khác, và không gọi dịch vụ đọc

### Requirement: File giọng khớp bản dịch hiện tại
Khi chữ được đọc hoặc thời gian của bất kỳ câu nào thay đổi sau khi tạo file, file SHALL bị coi là cũ: không còn tải được từ dashboard và popup lại có nút tạo file. Thay đổi không ảnh hưởng tới chữ được đọc và thời gian câu MUST NOT làm file cũ.

#### Scenario: Dịch lại một câu
- **WHEN** video có file giọng và người dùng dịch lại câu 12 thành câu khác
- **THEN** dashboard không còn link file giọng của video, và popup nêu chi phí tạo lại chỉ gồm câu 12

#### Scenario: Chỉ đổi mục kiểm tra
- **WHEN** người dùng bỏ qua một mục trong bảng Kiểm tra
- **THEN** file giọng vẫn tải được

### Requirement: Endpoint tạo file chỉ dành cho extension
Endpoint xem chi phí và endpoint tạo file giọng MUST chỉ nhận request từ extension đã cấu hình, theo yêu cầu "Chỉ extension được quản lý key" của capability `ai-providers`. Phản hồi và log MUST NOT chứa key.

#### Scenario: Trang web khác gọi
- **WHEN** request tạo file giọng có `Origin` là `https://example.com`
- **THEN** server trả 403 và không gọi dịch vụ đọc

#### Scenario: Request đúng như Chrome gửi
- **WHEN** extension xem chi phí bằng `GET` không có `Origin`, rồi tạo file bằng `POST` có `Origin` của extension
- **THEN** cả hai request được nhận

### Requirement: Chọn file giọng trong popup
Khối FILE PHỤ ĐỀ của popup SHALL có dòng "Giọng Việt" để chọn file giọng cho video đang mở. File được đọc ngay khi chọn, hiện tên, số câu và thời lượng ở trạng thái chưa áp dụng, và vẫn còn khi popup đóng rồi mở lại. Chọn file giọng MUST NOT làm thay đổi file phụ đề đang chọn hoặc đang dùng. File chỉ có hiệu lực sau khi bấm "Áp dụng".

#### Scenario: Chọn rồi áp dụng
- **WHEN** người dùng chọn `vi.ogg` của video đang mở rồi bấm "Áp dụng"
- **THEN** dòng "Giọng Việt" hiện tên file với nhãn đang dùng, và nút "Voice sub" có trên player mà không cần tải lại trang

#### Scenario: Chọn cùng cues.json
- **WHEN** người dùng chọn `cues.json` và file giọng của cùng video rồi bấm "Áp dụng"
- **THEN** video hiện phụ đề từ `cues.json` và Voice sub đọc từ file giọng

### Requirement: Từ chối file giọng không dùng được
Popup SHALL từ chối file không phải file giọng do vietsub tạo, file hỏng, và file thuộc video khác, kèm lý do. File bị từ chối MUST NOT thay file giọng đang dùng hoặc đang chờ áp dụng.

#### Scenario: File của video khác
- **WHEN** đang mở video `abc123def45` và người dùng chọn file giọng của `xyz987uvw65`
- **THEN** dòng "Giọng Việt" báo file thuộc video `xyz987uvw65`, và file đang dùng giữ nguyên

#### Scenario: File nhạc bất kỳ
- **WHEN** người dùng chọn một file `.ogg` không do vietsub tạo
- **THEN** dòng "Giọng Việt" báo đây không phải file giọng vietsub

### Requirement: Lưu và gỡ file giọng
File giọng đã áp dụng SHALL được lưu theo video trên máy và còn dùng được sau khi khởi động lại trình duyệt, không tính vào giới hạn lưu trữ của phụ đề nạp tay. Người dùng gỡ được file giọng riêng, không ảnh hưởng tới phụ đề. Máy không đủ chỗ lưu thì popup báo lỗi và file đang dùng giữ nguyên.

#### Scenario: File của video dài
- **WHEN** người dùng áp dụng file giọng 17 MB của video 72 phút
- **THEN** file được lưu, và khởi động lại trình duyệt rồi mở video thì Voice sub vẫn dùng được

#### Scenario: Gỡ file giọng
- **WHEN** Voice sub đang đọc từ file và người dùng gỡ file giọng trong popup
- **THEN** giọng dừng, tiếng gốc trở lại âm lượng bình thường, và phụ đề nạp tay vẫn hiển thị

### Requirement: Phát giọng từ file theo video
Khi video có file giọng đã áp dụng, Voice sub SHALL phát file đó thay cho giọng từ server, kể cả khi video không có phụ đề hoặc server không chạy, và MUST NOT gửi request tạo giọng nào. Giọng phát, dừng, tua và đổi tốc độ theo video, lệch không quá 0,3 giây khi video phát ổn định. Voice sub MUST NOT dừng video để chờ giọng.

#### Scenario: Máy không chạy server
- **WHEN** server không chạy, video có file giọng đã áp dụng và người dùng bấm "Voice sub"
- **THEN** giọng đọc khớp vị trí đang phát và không có thông báo lỗi kết nối

#### Scenario: Tua vào giữa câu
- **WHEN** Voice sub đang bật và người dùng tua tới giữa một câu
- **THEN** giọng đọc tiếp từ đúng vị trí đó của câu

#### Scenario: Đổi tốc độ và dừng
- **WHEN** người dùng đặt tốc độ 1,5× rồi dừng video, sau đó phát tiếp
- **THEN** giọng đọc ở 1,5× không đổi cao độ, dừng cùng video và đọc tiếp đúng chỗ

#### Scenario: Quảng cáo
- **WHEN** quảng cáo bắt đầu trong lúc giọng đang đọc
- **THEN** giọng dừng trong quảng cáo và tiếp tục đúng vị trí khi video trở lại

### Requirement: Giảm tiếng gốc khi phát từ file
Khi phát từ file, tiếng gốc SHALL giảm theo mức đã chỉnh trong popup ở những đoạn có giọng, và trở lại âm lượng bình thường ở đoạn không có giọng dài hơn 1,5 giây, khi tắt Voice sub, khi có quảng cáo và khi chuyển video.

#### Scenario: Đoạn không có lời
- **WHEN** hai câu liên tiếp trong file cách nhau 10 giây im lặng
- **THEN** tiếng gốc trở lại âm lượng bình thường trong khoảng im lặng rồi giảm khi câu sau bắt đầu

#### Scenario: Tắt giữa câu
- **WHEN** giọng đang đọc từ file và người dùng bấm "Voice sub"
- **THEN** giọng dừng ngay và tiếng gốc trở lại âm lượng bình thường
