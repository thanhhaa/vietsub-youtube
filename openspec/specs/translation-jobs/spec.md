# translation-jobs Specification

## Purpose

Cung cấp API cục bộ để khởi chạy và theo dõi việc tạo phụ đề cho một video, lấy kết quả từ cache, và minh bạch chi phí của mỗi lần xử lý.

## Requirements

### Requirement: Chỉ lắng nghe trên máy cục bộ
Server MUST chỉ nhận kết nối từ địa chỉ loopback của máy và MUST NOT trả về khoá API trong bất kỳ phản hồi nào.

#### Scenario: Truy cập từ máy khác trong mạng
- **WHEN** một máy khác trong mạng LAN gửi request tới cổng của server
- **THEN** kết nối không được chấp nhận

### Requirement: Khởi chạy job theo video
Hệ thống SHALL nhận yêu cầu tạo phụ đề với ID video và trả về định danh job. Nếu video đã có kết quả hoàn chỉnh trong cache và không yêu cầu làm lại, job MUST hoàn tất ngay mà không gọi dịch vụ trả phí.

#### Scenario: Video chưa từng xử lý
- **WHEN** client gửi yêu cầu cho một ID video chưa có trong cache
- **THEN** phản hồi chứa định danh job với trạng thái `queued` hoặc `running`

#### Scenario: Video đã có trong cache
- **WHEN** client gửi yêu cầu cho một ID video đã có kết quả hoàn chỉnh và không bật cờ làm lại
- **THEN** job có trạng thái `done` ngay trong phản hồi đầu tiên

#### Scenario: ID video không hợp lệ
- **WHEN** client gửi ID không đúng định dạng ID video YouTube
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và không job nào được tạo

#### Scenario: Gửi trùng khi job đang chạy
- **WHEN** client gửi yêu cầu cho một video đang có job chạy dở
- **THEN** phản hồi trả về định danh của job đang chạy đó, không tạo job mới

### Requirement: Theo dõi tiến độ job
Hệ thống SHALL cho phép truy vấn trạng thái job gồm: trạng thái (`queued`, `running`, `done`, `error`), tên bước hiện tại, tiến độ từ 0 đến 1, thông điệp lỗi nếu có, và chi phí tích luỹ.

#### Scenario: Job đang dịch
- **WHEN** client truy vấn một job đang ở bước dịch
- **THEN** phản hồi có trạng thái `running`, tên bước dịch và tiến độ tăng dần qua các lần truy vấn

#### Scenario: Job lỗi
- **WHEN** một job thất bại
- **THEN** phản hồi có trạng thái `error` và thông điệp nêu bước thất bại cùng nguyên nhân

### Requirement: Lấy phụ đề của video
Hệ thống SHALL trả về phụ đề hoàn chỉnh của một video gồm glossary, danh sách cue (thời gian, câu tiếng Anh, câu tiếng Việt, thuật ngữ) và metadata; trả lỗi không tìm thấy nếu video chưa có kết quả.

#### Scenario: Video chưa dịch
- **WHEN** client yêu cầu phụ đề của video chưa có kết quả
- **THEN** phản hồi là lỗi không tìm thấy

### Requirement: Cache theo từng bước và tiếp tục khi lỗi
Kết quả của mỗi bước pipeline SHALL được lưu bền vững theo video. Khi chạy lại một job từng thất bại, các bước đã hoàn tất MUST được tái sử dụng thay vì gọi lại dịch vụ trả phí.

#### Scenario: Job lỗi giữa bước dịch rồi chạy lại
- **WHEN** một job đã hoàn tất bước transcript và glossary nhưng lỗi ở bước dịch, sau đó được chạy lại
- **THEN** lần chạy lại không gọi lại transcription hay tạo glossary

### Requirement: Ghi nhận chi phí
Hệ thống SHALL ghi vào metadata của mỗi video: model đã dùng, nguồn transcript, tổng token đầu vào, token đầu vào được cache, token đầu ra, số phút audio đã transcription và chi phí ước tính bằng USD theo bảng giá cấu hình.

#### Scenario: Xem chi phí sau khi dịch
- **WHEN** một video được dịch xong
- **THEN** metadata có chi phí ước tính lớn hơn 0 và các số token khớp tổng của mọi lần gọi mô hình trong job

### Requirement: Chạy pipeline qua dòng lệnh
Hệ thống SHALL cung cấp lệnh dòng lệnh nhận URL hoặc ID video, chạy đủ pipeline, in tiến độ và chi phí, và để lại các file kết quả trong cache; cùng lệnh áp dụng lại glossary cho video đã dịch.

#### Scenario: Chạy từ URL đầy đủ
- **WHEN** người dùng chạy lệnh với URL dạng `https://www.youtube.com/watch?v=<id>&t=30s`
- **THEN** hệ thống tách đúng ID video và xử lý video đó
