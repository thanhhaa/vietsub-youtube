# Spec Delta

## ADDED Requirements

### Requirement: Lưu dịch vụ chép lời ưu tiên ở server
Server SHALL lưu dịch vụ chép lời ưu tiên của người dùng để dùng lại sau khi khởi động lại. Lựa chọn SHALL áp dụng cho mọi job bắt đầu sau lúc lưu và cho mọi lệnh dòng lệnh có chép lời, không cần khởi động lại server. Job đang chạy giữ thứ tự lúc nó bắt đầu. Server MUST từ chối lưu dịch vụ không có trong thứ tự cấu hình.

#### Scenario: Job kế tiếp dùng lựa chọn mới
- **WHEN** server đang chạy với thứ tự mặc định, người dùng chọn Rev.ai, rồi một video không có phụ đề tác giả được xử lý, và mọi dịch vụ đều có key
- **THEN** transcript được tạo bằng Rev.ai
- **AND** không có request nào gửi tới Deepgram

#### Scenario: Đổi lựa chọn khi job đang chạy
- **WHEN** một job đang chép lời theo thứ tự mặc định và người dùng chọn Rev.ai
- **THEN** job đó tiếp tục theo thứ tự lúc bắt đầu

#### Scenario: Lệnh dòng lệnh
- **WHEN** người dùng đã chọn AssemblyAI trong popup rồi chạy `vietsub run` cho một video không có phụ đề tác giả
- **THEN** transcript được tạo bằng AssemblyAI

#### Scenario: Khởi động lại server
- **WHEN** người dùng đã chọn Rev.ai và server được khởi động lại
- **THEN** lựa chọn vẫn là Rev.ai

#### Scenario: Dịch vụ không có trong cấu hình
- **WHEN** thứ tự cấu hình là `assemblyai,deepgram` và có yêu cầu lưu lựa chọn `whisper`
- **THEN** server từ chối và lựa chọn đã lưu không đổi

### Requirement: Lựa chọn không dùng được thì theo cấu hình
Khi lựa chọn đã lưu không đọc được, sai định dạng, hoặc là dịch vụ không còn trong thứ tự cấu hình, hệ thống SHALL bỏ qua lựa chọn, ghi cảnh báo nêu lý do và dùng thứ tự cấu hình. Job MUST NOT lỗi vì lựa chọn đã lưu.

#### Scenario: File cài đặt hỏng
- **WHEN** file cài đặt không phải JSON hợp lệ và một video không có phụ đề tác giả được xử lý
- **THEN** job chép lời theo thứ tự cấu hình, và log có cảnh báo kèm đường dẫn file

#### Scenario: Dịch vụ bị gỡ khỏi cấu hình
- **WHEN** lựa chọn đã lưu là Rev.ai, và thứ tự cấu hình đổi thành `deepgram,whisper`
- **THEN** job chép lời bằng Deepgram, không có request nào gửi tới Rev.ai

## MODIFIED Requirements

### Requirement: Chọn dịch vụ transcription theo thứ tự ưu tiên
Hệ thống SHALL thử các dịch vụ transcription theo thứ tự cấu hình, mặc định là Deepgram → Rev.ai → AssemblyAI → Whisper, và dùng dịch vụ đầu tiên chép lời thành công. Khi người dùng đã chọn dịch vụ ưu tiên, dịch vụ đó SHALL được thử đầu tiên, các dịch vụ còn lại giữ thứ tự cấu hình. Dịch vụ chưa có key trong cấu hình SHALL bị bỏ qua mà không gửi request nào.

#### Scenario: Có đủ key, Deepgram chạy được
- **WHEN** cả bốn dịch vụ đều có key, và một video không có phụ đề tác giả được xử lý
- **THEN** transcript được tạo bằng Deepgram
- **AND** không có request nào gửi tới Rev.ai, AssemblyAI hay Whisper

#### Scenario: Thiếu key của dịch vụ đầu
- **WHEN** chưa cấu hình key Deepgram, còn key Rev.ai thì có
- **THEN** transcript được tạo bằng Rev.ai
- **AND** không có request nào gửi tới Deepgram

#### Scenario: Đổi thứ tự qua cấu hình
- **WHEN** thứ tự dịch vụ được cấu hình là `assemblyai,deepgram` và cả hai đều có key
- **THEN** transcript được tạo bằng AssemblyAI

#### Scenario: Dịch vụ ưu tiên hết credit
- **WHEN** người dùng chọn AssemblyAI, dịch vụ này trả lỗi hết credit, và các dịch vụ khác đều có key
- **THEN** transcript được tạo bằng Deepgram, dịch vụ đầu tiên trong phần còn lại của thứ tự cấu hình

#### Scenario: Dịch vụ ưu tiên không còn key
- **WHEN** người dùng đã chọn Rev.ai rồi xoá key Rev.ai, và Deepgram có key
- **THEN** transcript được tạo bằng Deepgram
- **AND** không có request nào gửi tới Rev.ai

#### Scenario: Không dịch vụ nào có key
- **WHEN** không dịch vụ nào trong thứ tự cấu hình có key
- **THEN** job kết thúc với lỗi nêu rằng chưa cấu hình key cho dịch vụ transcription nào, kèm tên các biến cần đặt
- **AND** không có request transcription nào được gửi
