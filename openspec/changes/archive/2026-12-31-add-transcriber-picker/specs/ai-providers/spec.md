# Spec Delta

## ADDED Requirements

### Requirement: Chọn dịch vụ chép lời trong popup
Tab "Dịch vụ AI" SHALL có ô chọn dịch vụ chép lời ưu tiên, gồm "Mặc định của server" và các dịch vụ có trong thứ tự cấu hình của server, theo đúng thứ tự đó. Dịch vụ chưa có key SHALL hiện kèm chữ "chưa có key" và không chọn được. Đổi lựa chọn SHALL được lưu ngay ở server. Extension MUST NOT lưu lựa chọn này.

#### Scenario: Chưa chọn gì
- **WHEN** server chưa lưu lựa chọn nào, cả bốn dịch vụ đều có key, và người dùng mở tab "Dịch vụ AI"
- **THEN** ô chọn hiện "Mặc định của server", cùng các mục Deepgram, Rev.ai, AssemblyAI, Whisper

#### Scenario: Chọn Rev.ai
- **WHEN** người dùng chọn "Rev.ai"
- **THEN** server lưu lựa chọn, và mở lại popup vẫn thấy "Rev.ai"
- **AND** không vùng lưu trữ nào của extension chứa lựa chọn này

#### Scenario: Quay về mặc định
- **WHEN** đang chọn "Rev.ai" và người dùng chọn "Mặc định của server"
- **THEN** server bỏ lựa chọn đã lưu, thứ tự thử trở lại đúng thứ tự cấu hình

#### Scenario: Whisper dùng key OpenAI
- **WHEN** chưa có key OpenAI
- **THEN** mục Whisper hiện "chưa có key" và không chọn được

#### Scenario: Cấu hình chỉ cho hai dịch vụ
- **WHEN** thứ tự cấu hình của server là `assemblyai,deepgram`
- **THEN** ô chọn chỉ có "Mặc định của server", AssemblyAI, Deepgram

### Requirement: Hiện thứ tự chép lời đang dùng
Nhóm chọn dịch vụ chép lời SHALL hiện thứ tự thử đang có hiệu lực, và nói rõ rằng lựa chọn chỉ dùng cho video không có phụ đề tác giả, còn video đã chép lời giữ nguyên. Khi dịch vụ đang chọn không còn key, nhóm SHALL báo điều đó.

#### Scenario: Thứ tự sau khi chọn
- **WHEN** thứ tự cấu hình là Deepgram → Rev.ai → AssemblyAI → Whisper và người dùng chọn "Rev.ai"
- **THEN** nhóm hiện "Rev.ai → Deepgram → AssemblyAI → Whisper"

#### Scenario: Xoá key của dịch vụ đang chọn
- **WHEN** đang chọn "Rev.ai" và người dùng xoá key Rev.ai ở cùng tab, `server/.env` không có key này
- **THEN** ô chọn vẫn là "Rev.ai", và nhóm báo ngay Rev.ai chưa có key nên dịch vụ kế tiếp sẽ được dùng

#### Scenario: Lưu key mới
- **WHEN** AssemblyAI chưa có key và người dùng lưu key AssemblyAI ở cùng tab
- **THEN** mục AssemblyAI chọn được ngay, không cần mở lại popup

### Requirement: Ô chọn dịch vụ chép lời khi server không sẵn sàng
Khi server không chạy hoặc từ chối extension, ô chọn dịch vụ chép lời SHALL bị vô hiệu. Khi server là bản cũ chưa hỗ trợ, nhóm này SHALL ẩn đi và phần còn lại của tab hoạt động bình thường. Lưu lựa chọn thất bại thì ô chọn SHALL trở về giá trị trước đó và hiện lý do.

#### Scenario: Server không chạy
- **WHEN** server local không chạy và người dùng mở tab "Dịch vụ AI"
- **THEN** ô chọn dịch vụ chép lời bị vô hiệu

#### Scenario: Server bản cũ
- **WHEN** server trả danh sách key nhưng không có thông tin về dịch vụ chép lời
- **THEN** nhóm chọn dịch vụ chép lời không hiện, các dòng key vẫn dùng được

#### Scenario: Server không lưu được
- **WHEN** người dùng chọn "Rev.ai" và server báo không ghi được file cài đặt
- **THEN** ô chọn trở về giá trị trước đó, và nhóm hiện lý do không lưu được

## MODIFIED Requirements

### Requirement: Chỉ extension được quản lý key
Các endpoint đọc danh sách, lưu, xoá và kiểm tra key, cùng endpoint lưu dịch vụ chép lời ưu tiên, SHALL chỉ chấp nhận request từ extension đã cấu hình: header `Origin` là origin của extension, hoặc (khi trình duyệt không gửi `Origin`) header `X-Vietsub-Extension` bằng ID extension và request không cùng origin với server. Server MUST từ chối mọi origin khác, trang `/dashboard` của chính server, và request không có cả hai header.

#### Scenario: Extension gọi GET không có Origin
- **WHEN** service worker của extension gửi `GET /keys` không có `Origin` nhưng có `X-Vietsub-Extension` đúng ID
- **THEN** server trả danh sách key

#### Scenario: Extension lưu dịch vụ chép lời không có Origin
- **WHEN** service worker của extension gửi `PUT /transcriber` không có `Origin` nhưng có `X-Vietsub-Extension` đúng ID
- **THEN** server lưu lựa chọn

#### Scenario: Server chưa đặt ID extension
- **WHEN** `VIETSUB_EXTENSION_ID` trống và popup mở tab "Dịch vụ AI"
- **THEN** server trả 403 `extension_id_missing` và popup hiện đúng dòng `VIETSUB_EXTENSION_ID=<ID của extension>` cần thêm vào `server/.env`

#### Scenario: Trang web khác gọi endpoint key
- **WHEN** một request tới endpoint xoá key có `Origin` là `https://example.com`
- **THEN** server trả lỗi bị từ chối và Keychain không đổi

#### Scenario: Trang web khác đổi dịch vụ chép lời
- **WHEN** một request tới `PUT /transcriber` có `Origin` là `https://example.com`
- **THEN** server trả lỗi bị từ chối và lựa chọn đã lưu không đổi
