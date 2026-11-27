# ai-providers Specification

## Purpose
Cho người dùng nhập, kiểm tra và quản lý key của các dịch vụ AI app đang dùng ngay trong popup của extension, chọn ngôn ngữ đích và model tra từ. Key chỉ được cất ở server local (macOS Keychain hoặc `server/.env`), chỉ đi qua mạng dưới dạng đã mã hoá, và không bao giờ nằm trong extension.

## Requirements

### Requirement: Tab Dịch vụ AI trong popup
Popup SHALL có tab "Dịch vụ AI" liệt kê đúng bốn dịch vụ: OpenAI (API key; dùng cho dịch, tra từ, Whisper), Deepgram (API key), Rev.ai (access token), AssemblyAI (API key). Mỗi dịch vụ có ô nhập, trạng thái (chưa có / đã lưu / từ `server/.env` / hợp lệ / không hợp lệ), nút "Lưu", "Kiểm tra" và "Xoá". Tab MUST NOT cho thêm dịch vụ nào khác. Khi server local không chạy, tab SHALL báo cần chạy server và vô hiệu các nút.

#### Scenario: Mở tab lần đầu
- **WHEN** server đang chạy, Keychain và `server/.env` chưa có key nào, người dùng mở tab "Dịch vụ AI"
- **THEN** tab hiện bốn dòng OpenAI, Deepgram, Rev.ai, AssemblyAI, mỗi dòng có trạng thái "chưa có"
- **AND** không có nút hay ô nào để thêm dịch vụ khác

#### Scenario: Server không chạy
- **WHEN** server local không chạy và người dùng mở tab "Dịch vụ AI"
- **THEN** tab báo cần chạy server local, các nút "Lưu", "Kiểm tra", "Xoá" bị vô hiệu

### Requirement: Key chỉ cất ở server
Bấm "Lưu" SHALL gửi key tới server local để server cất vào macOS Keychain của người dùng; extension MUST NOT lưu key ở bất kỳ vùng lưu trữ nào (`storage.local`, `storage.sync`, `storage.session`, IndexedDB, `localStorage`). "Xoá" SHALL gỡ key khỏi Keychain. Ô nhập rỗng hoặc chỉ có khoảng trắng MUST NOT được gửi.

#### Scenario: Lưu key OpenAI
- **WHEN** người dùng dán key OpenAI "sk-proj-AbCdEf123456" rồi bấm "Lưu"
- **THEN** Keychain (giả lập trong test) có key đó dưới tên dịch vụ OpenAI
- **AND** ô nhập được xoá trắng, dòng OpenAI hiện "sk-pro****" với trạng thái "đã lưu"
- **AND** mọi vùng lưu trữ của extension và DOM của popup không chứa chuỗi key đầy đủ

### Requirement: Che key đã lưu
Sau khi lưu, ô nhập SHALL được xoá trắng và dòng đó chỉ hiện tối đa 6 ký tự đầu của key rồi `****`, do server trả về. Popup MUST NOT hiện lại key đầy đủ. Nút hiện/ẩn chỉ có trong ô nhập khi đang gõ key mới.

#### Scenario: Không xem lại được key đã lưu
- **WHEN** dòng OpenAI đang có key đã lưu và người dùng mở lại popup
- **THEN** dòng OpenAI chỉ hiện "sk-pro****", không có nút hiện key đã lưu

#### Scenario: Xoá key
- **WHEN** người dùng bấm "Xoá" ở dòng Deepgram có key trong Keychain
- **THEN** Keychain không còn key Deepgram và dòng Deepgram về trạng thái "chưa có" (hoặc "từ `server/.env`" nếu `.env` có key Deepgram)

#### Scenario: Ô nhập rỗng
- **WHEN** người dùng bấm "Lưu" khi ô nhập chỉ có khoảng trắng
- **THEN** không request nào được gửi, key cũ (nếu có) giữ nguyên và dòng đó báo cần nhập key

### Requirement: Mã hoá key khi gửi tới server
Extension SHALL mã hoá key bằng public key của server local trước khi gửi, theo kiểu lai: key được mã hoá bằng một khoá AES-GCM ngẫu nhiên dùng một lần, khoá AES được bọc bằng RSA-OAEP (SHA-256) với public key lấy từ server. Request lưu key MUST NOT chứa key dạng gốc. Private key của server SHALL nằm trong Keychain và MUST NOT rời khỏi server. Server MUST từ chối payload không giải mã được.

#### Scenario: Xem tab Network khi lưu key
- **WHEN** DevTools của popup đang mở tab Network và người dùng lưu key OpenAI "sk-proj-AbCdEf123456"
- **THEN** body của request lưu key chỉ có chuỗi đã mã hoá, không chứa "sk-proj-AbCdEf123456" hay đoạn nào dài hơn 6 ký tự của nó

#### Scenario: Payload hỏng
- **WHEN** server nhận request lưu key với chuỗi mã hoá bị sửa một byte
- **THEN** server trả lỗi, Keychain không đổi và lỗi không chứa nội dung payload

### Requirement: Server không trả key ra ngoài
Server MUST NOT trả key dạng gốc trong bất kỳ phản hồi nào. Danh sách key server trả cho popup SHALL chỉ gồm, cho mỗi dịch vụ: có key hay không, nguồn (Keychain hoặc `server/.env`), dạng che (tối đa 6 ký tự đầu + `****`) và thời điểm lưu. Key MUST NOT xuất hiện trong log, cache, `meta.json`, bản xuất, R2 hay thông báo lỗi.

#### Scenario: Popup lấy danh sách key
- **WHEN** Keychain có key OpenAI và `server/.env` có key Deepgram, popup yêu cầu danh sách key
- **THEN** phản hồi có OpenAI nguồn Keychain dạng "sk-pro****", Deepgram nguồn `server/.env` dạng che, Rev.ai và AssemblyAI "chưa có"
- **AND** phản hồi không chứa key đầy đủ nào

#### Scenario: Không lưu key vào file của dự án
- **WHEN** một job chạy xong bằng key trong Keychain
- **THEN** không file nào trong thư mục cache, thư mục xuất hay log chứa key đó

### Requirement: Nguồn key của server
Server SHALL dùng key theo thứ tự: Keychain trước, rồi `server/.env`. Mọi job, lệnh dòng lệnh, tra từ và kiểm tra key dùng cùng thứ tự này. Key trong `server/.env` hiện ở popup với nguồn "từ `server/.env`" và MUST NOT xoá được từ popup. Thay key có hiệu lực từ job hoặc lần tra từ kế tiếp, không cần khởi động lại server.

#### Scenario: Keychain ưu tiên hơn .env
- **WHEN** `server/.env` có key OpenAI A và Keychain có key OpenAI B
- **THEN** mọi lần gọi OpenAI (mock) của job kế tiếp dùng key B

#### Scenario: Không có key ở đâu cả
- **WHEN** video cần transcription, Keychain và `server/.env` đều không có key dịch vụ transcription nào
- **THEN** job lỗi với thông báo thiếu key, hướng dẫn nhập key ở tab "Dịch vụ AI" hoặc trong `server/.env`

### Requirement: Chỉ extension được quản lý key
Các endpoint đọc danh sách, lưu, xoá và kiểm tra key SHALL chỉ chấp nhận request từ extension đã cấu hình: header `Origin` là origin của extension, hoặc (khi trình duyệt không gửi `Origin`) header `X-Vietsub-Extension` bằng ID extension và request không cùng origin với server. Server MUST từ chối mọi origin khác, trang `/dashboard` của chính server, và request không có cả hai header.

#### Scenario: Extension gọi GET không có Origin
- **WHEN** service worker của extension gửi `GET /keys` không có `Origin` nhưng có `X-Vietsub-Extension` đúng ID
- **THEN** server trả danh sách key

#### Scenario: Server chưa đặt ID extension
- **WHEN** `VIETSUB_EXTENSION_ID` trống và popup mở tab "Dịch vụ AI"
- **THEN** server trả 403 `extension_id_missing` và popup hiện đúng dòng `VIETSUB_EXTENSION_ID=<ID của extension>` cần thêm vào `server/.env`

#### Scenario: Trang web khác gọi endpoint key
- **WHEN** một request tới endpoint xoá key có `Origin` là `https://example.com`
- **THEN** server trả lỗi bị từ chối và Keychain không đổi

### Requirement: Kiểm tra key
Bấm "Kiểm tra" SHALL yêu cầu server gửi một request đọc không tốn phí tới dịch vụ tương ứng bằng key server đang dùng cho dịch vụ đó, và cập nhật trạng thái thành "hợp lệ" hoặc "không hợp lệ" kèm lý do (key sai, hết credit, lỗi mạng). Kiểm tra MUST NOT tạo job transcription hay request tốn phí nào.

#### Scenario: Key hợp lệ
- **WHEN** người dùng bấm "Kiểm tra" ở dòng AssemblyAI và dịch vụ (mock ở server) trả HTTP 200
- **THEN** dòng AssemblyAI có trạng thái "hợp lệ"

#### Scenario: Key sai
- **WHEN** người dùng bấm "Kiểm tra" ở dòng Rev.ai và dịch vụ (mock ở server) trả HTTP 401
- **THEN** dòng Rev.ai có trạng thái "không hợp lệ" kèm lý do key sai

### Requirement: Ngôn ngữ đích và model tra từ
Tab "Dịch vụ AI" SHALL có ô chọn ngôn ngữ đích, hiện chỉ có "Tiếng Việt" (mặc định), và ô nhập model tra từ của OpenAI với giá trị mặc định là model dịch mặc định của dự án. Model rỗng SHALL được hiểu là model mặc định của server; ô nhập hiện tên model đó làm placeholder. Hai cài đặt này lưu trong extension (không phải bí mật) và được gửi kèm mỗi request tra từ.

#### Scenario: Giá trị mặc định
- **WHEN** người dùng mở tab "Dịch vụ AI" lần đầu
- **THEN** ngôn ngữ đích là "Tiếng Việt" và đó là lựa chọn duy nhất
- **AND** ô model tra từ hiện model mặc định

#### Scenario: Đổi model tra từ
- **WHEN** người dùng đổi model tra từ thành "gpt-5.4" rồi tra một từ
- **THEN** server gọi OpenAI (mock) với model "gpt-5.4"
