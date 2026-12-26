# Spec Delta

## Purpose

Cho người dùng bằng chứng kiểm chứng được về việc kiểm tra bảo mật mã nguồn, kênh báo lỗ hổng riêng tư, và điều kiện phải đạt trước khi công khai mã nguồn.

## ADDED Requirements

### Requirement: Điều kiện trước khi công khai
Repo MUST NOT chuyển sang public trước khi có báo cáo rà soát không còn mục chưa xử lý và người bảo trì xác nhận. Báo cáo SHALL phủ key trong toàn bộ lịch sử mọi nhánh, tag và ref của pull request (kể cả đã đóng), email và đường dẫn cá nhân, định danh hạ tầng cloud, nội dung có bản quyền, PR và log của kiểm tra tự động. Báo cáo MUST NOT chứa giá trị key.

#### Scenario: Có key thật trong lịch sử
- **WHEN** rà soát tìm thấy một key thật trong một commit cũ
- **THEN** báo cáo ghi loại key, file và commit nhưng không ghi giá trị; key được thu hồi và repo vẫn private tới khi người bảo trì quyết cách xử lý

#### Scenario: Có commit mới sau lần rà soát
- **WHEN** một nhánh hoặc pull request có commit mới sau lần rà soát gần nhất
- **THEN** repo vẫn private tới khi các commit đó được rà soát và không có mục mới chưa xử lý

#### Scenario: Người bảo trì chưa xác nhận
- **WHEN** mọi mục trong báo cáo đã xử lý nhưng người bảo trì chưa xác nhận
- **THEN** repo vẫn private

### Requirement: Kênh báo lỗ hổng
Repo SHALL có `SECURITY.md` nêu cách báo lỗ hổng riêng tư qua GitHub, phạm vi, phiên bản được hỗ trợ và giới hạn bảo vệ key trên từng hệ điều hành. `SECURITY.md` MUST NOT chứa email cá nhân.

#### Scenario: Người ngoài báo lỗ hổng
- **WHEN** một tài khoản GitHub khác mở tab Security của repo public
- **THEN** tài khoản đó thấy nút báo lỗ hổng riêng tư và nội dung `SECURITY.md`

### Requirement: Chặn lộ key
Mỗi pull request và mỗi lần đẩy lên `main` SHALL được quét key trong các commit mới. Khi tìm thấy, kiểm tra SHALL thất bại và log MUST NOT hiện giá trị key. Ngoại lệ SHALL khai báo từng trường hợp kèm lý do, không bỏ qua cả thư mục mã nguồn.

#### Scenario: Commit có key
- **WHEN** quét một repo tạm có commit chứa chuỗi đúng dạng key OpenAI giả
- **THEN** lệnh quét thoát với mã khác 0 và output không có chuỗi đó

#### Scenario: Key giả trong test hiện có
- **WHEN** quét toàn bộ lịch sử với cấu hình của repo
- **THEN** không còn cảnh báo nào ngoài các ngoại lệ đã khai báo lý do

### Requirement: Phân tích mã bởi bên thứ ba
Khi repo public, mã Python, JavaScript và workflow SHALL được phân tích bảo mật ở mỗi pull request, mỗi lần đẩy lên `main` và hằng tuần. Cảnh báo mức cao trở lên SHALL được sửa, hoặc bỏ qua kèm lý do ghi lại, trước khi badge được gắn vào README.

#### Scenario: Lần phân tích đầu tiên
- **WHEN** lần phân tích đầu tiên trên `main` xong
- **THEN** mọi cảnh báo mức cao trở lên có trạng thái đã sửa hoặc đã bỏ qua kèm lý do

### Requirement: Điểm quy trình công khai
Khi repo public, điểm quy trình bảo mật của repo SHALL được một bên thứ ba tính, cập nhật ít nhất hằng tuần và công bố ở trang ai cũng mở được mà không cần đăng nhập.

#### Scenario: Xem điểm
- **WHEN** người dùng chưa đăng nhập bấm badge điểm trong README
- **THEN** trang của bên thứ ba hiện điểm từng mục và ngày tính

### Requirement: Trình bày kết quả trung thực
README SHALL có link tới kết quả của từng bên và một câu nói mỗi badge kiểm tra gì. README MUST NOT nói app "được chứng nhận an toàn" hay tương đương, và SHALL nói đây là quét tự động, không phải audit của chuyên gia.

#### Scenario: Badge và mô tả
- **WHEN** người dùng đọc mục "Kiểm tra bảo mật" của README
- **THEN** mỗi badge có link mở được và mô tả phạm vi, kèm câu nói giới hạn của quét tự động

#### Scenario: Badge không có dữ liệu
- **WHEN** một dịch vụ chưa có kết quả cho repo
- **THEN** README không có badge của dịch vụ đó

### Requirement: Quyền tối thiểu cho công cụ quét
Workflow quét SHALL chỉ có quyền cần thiết ở từng job, ghim action theo commit SHA đầy đủ và MUST NOT dùng secret của repo. Ứng dụng bên thứ ba SHALL chỉ được cấp quyền vào repo này.

#### Scenario: Soát workflow quét
- **WHEN** test soát workflow của repo chạy
- **THEN** mọi workflow quét có quyền mặc định chỉ đọc, action ngoài có SHA 40 ký tự và không tham chiếu `secrets.`

### Requirement: Xác nhận trên Windows thật
Trước khi README ghi Windows là đã hỗ trợ, luồng cài đặt, lưu key, tạo phụ đề và xoá key SHALL được thử tay trên Windows 11 với Chrome thật và kết quả được ghi lại. Trước đó README SHALL ghi Windows mới qua kiểm tra tự động.

#### Scenario: Thử tay đạt
- **WHEN** người bảo trì chạy hết danh sách thử trên Windows 11 và mọi mục đạt
- **THEN** tài liệu ghi ngày, bản Windows, bản Chrome, commit và README ghi Windows đã thử

#### Scenario: Thử tay có mục hỏng
- **WHEN** một mục trong danh sách thử hỏng
- **THEN** mục đó được ghi lại và README vẫn ghi Windows chưa thử tay xong

### Requirement: Server local chỉ phục vụ địa chỉ loopback
Server SHALL từ chối mọi request có header `Host` không phải `127.0.0.1`, `localhost` hoặc `[::1]` (cổng bất kỳ), trước khi xử lý. Request bị từ chối MUST NOT tạo job, ghi file hay trả dữ liệu.

#### Scenario: Tên miền lạ trỏ về máy
- **WHEN** một request `POST /jobs` tới server có `Host` là `evil.example:8765`
- **THEN** server trả 400 và không tạo job

#### Scenario: Extension và dashboard
- **WHEN** extension hoặc trang `/dashboard` gọi server qua `127.0.0.1:8765`
- **THEN** request được xử lý như trước

### Requirement: Key không đi theo chuyển hướng
Khi gọi dịch vụ ngoài bằng key của người dùng, server MUST NOT đi theo phản hồi chuyển hướng (3xx) và MUST NOT gửi key tới địa chỉ khác địa chỉ của dịch vụ. Phản hồi 3xx SHALL được báo là lỗi của dịch vụ, thông báo và log không chứa key.

#### Scenario: Dịch vụ trả về chuyển hướng
- **WHEN** một request có key tới dịch vụ chép lời nhận phản hồi 302 trỏ sang host khác
- **THEN** server không gửi request nào tới host đó và báo lỗi của dịch vụ
