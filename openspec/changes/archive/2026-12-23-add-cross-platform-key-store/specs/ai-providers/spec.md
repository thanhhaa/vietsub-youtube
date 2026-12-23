# Spec Delta

## MODIFIED Requirements

### Requirement: Key chỉ cất ở server
Bấm "Lưu" SHALL gửi key tới server local để server cất vào kho key của hệ điều hành (xem "Kho key theo hệ điều hành"); extension MUST NOT lưu key ở bất kỳ vùng lưu trữ nào (`storage.local`, `storage.sync`, `storage.session`, IndexedDB, `localStorage`). "Xoá" SHALL gỡ key khỏi kho key. Ô nhập rỗng hoặc chỉ có khoảng trắng MUST NOT được gửi.

#### Scenario: Lưu key OpenAI
- **WHEN** người dùng dán key OpenAI "sk-proj-AbCdEf123456" rồi bấm "Lưu"
- **THEN** kho key (giả lập trong test) có key đó dưới tên dịch vụ OpenAI
- **AND** ô nhập được xoá trắng, dòng OpenAI hiện "sk-pro****" với trạng thái "đã lưu"
- **AND** mọi vùng lưu trữ của extension và DOM của popup không chứa chuỗi key đầy đủ

### Requirement: Mã hoá key khi gửi tới server
Extension SHALL mã hoá key bằng public key của server local trước khi gửi, theo kiểu lai: key được mã hoá bằng một khoá AES-GCM ngẫu nhiên dùng một lần, khoá AES được bọc bằng RSA-OAEP (SHA-256) với public key lấy từ server. Request lưu key MUST NOT chứa key dạng gốc. Private key của server SHALL chỉ nằm trong bộ nhớ của server, được tạo mới mỗi lần server chạy, MUST NOT được ghi vào kho key hay đĩa và MUST NOT rời khỏi server. Server MUST từ chối payload không giải mã được.

#### Scenario: Xem tab Network khi lưu key
- **WHEN** DevTools của popup đang mở tab Network và người dùng lưu key OpenAI "sk-proj-AbCdEf123456"
- **THEN** body của request lưu key chỉ có chuỗi đã mã hoá, không chứa "sk-proj-AbCdEf123456" hay đoạn nào dài hơn 6 ký tự của nó

#### Scenario: Payload hỏng
- **WHEN** server nhận request lưu key với chuỗi mã hoá bị sửa một byte
- **THEN** server trả lỗi, kho key không đổi và lỗi không chứa nội dung payload

#### Scenario: Server khởi động lại
- **WHEN** server khởi động lại rồi người dùng bấm "Lưu" trong popup đang mở
- **THEN** popup lấy public key mới và lưu được key
- **AND** payload mã hoá bằng public key trước khi khởi động lại bị từ chối với mã 400

#### Scenario: Lấy public key không ghi vào kho key
- **WHEN** popup lấy public key lần đầu sau khi server chạy
- **THEN** kho key không có mục mới nào

#### Scenario: Dọn khoá cũ
- **WHEN** kho key còn mục `transport-private-key` của phiên bản trước và server khởi động
- **THEN** mục đó bị xoá, các key dịch vụ giữ nguyên
- **AND** nếu không xoá được, server vẫn khởi động

### Requirement: Nguồn key của server
Server SHALL dùng key theo thứ tự: kho key của hệ điều hành trước, rồi `server/.env`. Mọi job, lệnh dòng lệnh, tra từ và kiểm tra key dùng cùng thứ tự này. Key trong `server/.env` hiện ở popup với nguồn "từ `server/.env`" và MUST NOT xoá được từ popup. Thay key có hiệu lực từ job hoặc lần tra từ kế tiếp, không cần khởi động lại server.

#### Scenario: Keychain ưu tiên hơn .env
- **WHEN** `server/.env` có key OpenAI A và kho key có key OpenAI B
- **THEN** mọi lần gọi OpenAI (mock) của job kế tiếp dùng key B

#### Scenario: Không có key ở đâu cả
- **WHEN** video cần transcription, kho key và `server/.env` đều không có key dịch vụ transcription nào
- **THEN** job lỗi với thông báo thiếu key, hướng dẫn nhập key ở tab "Dịch vụ AI" hoặc trong `server/.env`

#### Scenario: Máy không có kho key
- **WHEN** máy Linux không có Secret Service và `server/.env` có key OpenAI
- **THEN** job, tra từ và kiểm tra key dùng key trong `server/.env`

## ADDED Requirements

### Requirement: Kho key theo hệ điều hành
Server SHALL cất key vào kho do hệ điều hành bảo vệ: Keychain trên macOS, Credential Manager trên Windows, Secret Service hoặc KWallet trên Linux. Server MUST NOT ghi key vào file chữ thường hay kho nào khác, kể cả khi biến môi trường hoặc cấu hình của thư viện chỉ tới kho đó.

#### Scenario: Lưu và đọc lại trên từng hệ điều hành
- **WHEN** test tích hợp chạy với kho key thật trên Windows, macOS và Ubuntu có gnome-keyring, lưu key cho cả bốn dịch vụ (một key dài 200 ký tự) qua đúng đường mã hoá của popup
- **THEN** bốn key đọc lại đúng, xoá một key không ảnh hưởng ba key còn lại

#### Scenario: Cấu hình chỉ tới kho chữ thường
- **WHEN** thư viện kho key được cấu hình dùng kho ghi file chữ thường và người dùng bấm "Lưu"
- **THEN** server từ chối với mã `key_store_unavailable` và không file nào chứa key

### Requirement: Báo rõ khi không có kho key
Khi không có kho key dùng được, `vietsub serve` SHALL cảnh báo một lần lúc khởi động và vẫn chạy. Danh sách key trả cho popup SHALL cho biết kho không dùng được; popup SHALL vô hiệu nút "Lưu", nêu cách khắc phục và cách dùng `server/.env`. Request lưu hoặc xoá key SHALL trả 503 với mã `key_store_unavailable`.

#### Scenario: Linux không có Secret Service
- **WHEN** server chạy trên máy không có kho key và người dùng mở tab "Dịch vụ AI"
- **THEN** tab nói máy chưa có kho key, chỉ cách cài Secret Service và cách đặt key trong `server/.env`; nút "Lưu" bị vô hiệu
- **AND** nút "Kiểm tra" của dịch vụ có key trong `server/.env` vẫn dùng được

#### Scenario: Cảnh báo không lặp
- **WHEN** server không có kho key chạy ba job liên tiếp
- **THEN** log chỉ có một cảnh báo thiếu kho key

### Requirement: Lỗi kho key không lộ key
Mọi lỗi của kho key, gồm cả lỗi riêng của hệ điều hành, SHALL được đổi thành lỗi của server với thông báo tiếng Việt. Thông báo, log và phản hồi MUST NOT chứa key hay nội dung lỗi gốc. Lỗi của kho đang dùng được (bị khoá, bị từ chối, vượt giới hạn) SHALL trả 503 với mã `key_store_error`.

#### Scenario: Hệ điều hành báo lỗi khi ghi
- **WHEN** kho key ném một lỗi lạ có chứa "sk-proj-SECRET" trong thông báo lúc lưu key
- **THEN** server trả 503 mã `key_store_error`, và phản hồi lẫn log không chứa "SECRET"

#### Scenario: Kho key bị khoá
- **WHEN** người dùng từ chối mở khoá kho key khi bấm "Xoá"
- **THEN** popup báo kho key bị khoá hoặc từ chối, key vẫn còn

### Requirement: Tên kho key đúng theo máy
Popup SHALL hiện tên kho key do server trả về (macOS Keychain, Windows Credential Manager, Secret Service, KWallet) ở thông báo lưu, xoá và phần "Key được cất ở đâu". Lời nhắc dùng Python riêng SHALL chỉ hiện khi server chạy trên macOS.

#### Scenario: Lưu key trên Windows
- **WHEN** server trả tên kho "Windows Credential Manager" và người dùng lưu một key
- **THEN** popup hiện "Đã lưu vào Windows Credential Manager." và không có chữ "Keychain" nào trong tab

#### Scenario: Không nhắc Python riêng ngoài macOS
- **WHEN** server chạy trên Windows hoặc Linux và popup mở tab "Dịch vụ AI"
- **THEN** tab không hiện lời nhắc chạy `setup-python.sh` và log không cảnh báo Python dùng chung
