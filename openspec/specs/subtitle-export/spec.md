# subtitle-export Specification

## Purpose

Lấy phụ đề đã dịch (`en.srt`, `vi.srt`, `cues.json`) ra khỏi cache ẩn của server, vào một thư mục dễ thấy hoặc thư mục Downloads, để mang sang máy không chạy server và nạp bằng popup.

## Requirements

### Requirement: Thư mục xuất
Server SHALL dùng một thư mục xuất cấu hình được trong `server/.env`. Mặc định là `~/Documents/Vietsub`; giá trị rỗng thì tắt việc xuất. Mỗi video có một thư mục con đặt tên đúng bằng ID video, chứa đúng ba file `en.srt`, `vi.srt`, `cues.json`, cùng nội dung với bản trong cache.

#### Scenario: Cấu hình mặc định
- **WHEN** `server/.env` không đặt thư mục xuất và job dịch video `abc123def45` xong
- **THEN** `~/Documents/Vietsub/abc123def45/` có `en.srt`, `vi.srt`, `cues.json` giống từng byte với bản trong cache của video đó

#### Scenario: Thư mục tự đặt
- **WHEN** `server/.env` đặt thư mục xuất là một thư mục trong Google Drive và job dịch video `abc123def45` xong
- **THEN** ba file nằm trong `<thư mục đó>/abc123def45/`, và `~/Documents/Vietsub` không được tạo

#### Scenario: Tắt xuất
- **WHEN** thư mục xuất được đặt là rỗng và job dịch xong
- **THEN** không có file nào được ghi ngoài cache

### Requirement: Bản xuất luôn theo kết quả mới nhất
Mỗi khi kết quả của một video được ghi vào cache, server SHALL ghi đè ba file trong thư mục xuất của video đó: khi job dịch xong, khi dịch lại câu từ bảng Kiểm tra xong, và khi áp lại glossary. File được ghi nguyên tử, nên chương trình đồng bộ thư mục không bao giờ thấy file ghi dở. Server MUST NOT xoá hay sửa file nào khác trong thư mục xuất.

#### Scenario: Sửa glossary sau khi dịch
- **WHEN** video `abc123def45` đã có bản xuất và người dùng Accept thêm "linear layer" vào glossary từ bảng Kiểm tra
- **THEN** `cues.json` trong `<thư mục xuất>/abc123def45/` có mục glossary "linear layer" mà không phải chạy lệnh gì thêm

#### Scenario: Dịch lại câu
- **WHEN** job dịch lại câu 152 của video `abc123def45` hoàn tất
- **THEN** `vi.srt` và `cues.json` trong thư mục xuất của video có bản dịch mới của câu 152

#### Scenario: File khác trong thư mục
- **WHEN** người dùng tự để `ghi-chu.txt` trong `<thư mục xuất>/abc123def45/` rồi video đó được dịch lại
- **THEN** `ghi-chu.txt` vẫn còn nguyên

### Requirement: Lỗi xuất không làm hỏng job
Khi không ghi được vào thư mục xuất (không có quyền ghi, ổ đĩa không gắn, đường dẫn là file…), server SHALL vẫn hoàn tất job và giữ kết quả trong cache như khi không có thư mục xuất, đồng thời ghi một cảnh báo vào log nêu đường dẫn và lý do.

#### Scenario: Thư mục xuất không ghi được
- **WHEN** thư mục xuất trỏ tới một đường dẫn không có quyền ghi và job dịch video `abc123def45` chạy xong
- **THEN** job ở trạng thái xong, extension hiển thị phụ đề như bình thường, và log server có cảnh báo nêu đường dẫn thư mục xuất

### Requirement: Xuất video đã dịch từ trước
Lệnh `vietsub export` SHALL ghi bản xuất cho các video đã có `cues.json` trong cache mà không gọi dịch vụ trả phí nào: theo một hoặc nhiều ID video truyền vào, hoặc mọi video với `--all`. Lệnh in số video đã xuất và báo lỗi rõ ràng cho từng ID không có trong cache. Khi việc xuất đang tắt, lệnh báo lỗi và không ghi gì.

#### Scenario: Xuất toàn bộ
- **WHEN** cache có 8 video đã dịch và người dùng chạy `vietsub export --all`
- **THEN** thư mục xuất có 8 thư mục con theo ID, mỗi thư mục đủ ba file, và lệnh in đã xuất 8 video

#### Scenario: ID chưa dịch
- **WHEN** người dùng chạy `vietsub export xyz987uvw65` với một video chưa có trong cache
- **THEN** lệnh báo video `xyz987uvw65` chưa có `cues.json` trong cache, kết thúc với mã lỗi khác 0, và không tạo thư mục cho video đó

#### Scenario: Xuất đang tắt
- **WHEN** thư mục xuất được đặt rỗng và người dùng chạy `vietsub export --all`
- **THEN** lệnh báo việc xuất đang tắt kèm cách bật trong `server/.env`, và không ghi file nào

### Requirement: Popup hiện thư mục xuất
Khu Kết nối của popup SHALL hiện đường dẫn thư mục xuất mà server đang dùng khi kết nối được server, hoặc "tắt" khi việc xuất đang tắt. Không kết nối được server thì không hiện dòng này.

#### Scenario: Server đang chạy
- **WHEN** server đang chạy với thư mục xuất mặc định và người dùng mở popup
- **THEN** khu Kết nối hiện thư mục xuất là đường dẫn đầy đủ của `~/Documents/Vietsub` trên máy chạy server

#### Scenario: Server không chạy
- **WHEN** server không chạy và người dùng mở popup
- **THEN** khu Kết nối không hiện dòng thư mục xuất

### Requirement: Tải cues.json từ popup
Khi video đang mở có phụ đề lấy từ server local, thẻ video trong popup SHALL có nút "Tải cues.json". Bấm nút thì `cues.json` của video được lưu vào thư mục tải về của trình duyệt với tên `<video_id>.cues.json`, nội dung giống `cues.json` server đang có cho video đó. Nút MUST NOT hiện khi video chưa có phụ đề hoặc đang dùng phụ đề nạp tay.

#### Scenario: Tải rồi nạp ở máy khác
- **WHEN** người dùng mở popup trên video `abc123def45` có phụ đề từ server local và bấm "Tải cues.json"
- **THEN** thư mục Downloads có `abc123def45.cues.json`
- **AND** nạp file đó ở dòng "Đầy đủ" của popup trên một máy không chạy server thì video hiển thị phụ đề EN/VI và khung thuật ngữ

#### Scenario: Video dùng phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `.srt` hoặc `cues.json`
- **THEN** thẻ video không có nút "Tải cues.json"

#### Scenario: Tải thất bại
- **WHEN** người dùng bấm "Tải cues.json" nhưng server vừa tắt
- **THEN** thẻ video báo không tải được kèm lý do, và không có file nào được lưu
