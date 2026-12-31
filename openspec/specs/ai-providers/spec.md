# ai-providers Specification

## Purpose
Cho người dùng nhập, kiểm tra và quản lý key của các dịch vụ AI app đang dùng ngay trong popup của extension, chọn ngôn ngữ đích và model tra từ. Key chỉ được cất ở server local (macOS Keychain, Windows Credential Manager, Secret Service/KWallet trên Linux, hoặc `server/.env`), chỉ đi qua mạng dưới dạng đã mã hoá, và không bao giờ nằm trong extension.

## Requirements

### Requirement: Tab Dịch vụ AI trong popup
Popup SHALL có tab "Dịch vụ AI" liệt kê đúng năm dịch vụ: OpenAI (API key; dùng cho dịch, tra từ, Whisper), Deepgram (API key), Rev.ai (access token), AssemblyAI (API key), Google Cloud (API key; dùng cho Voice sub). Mỗi dịch vụ có ô nhập, trạng thái (chưa có / đã lưu / từ `server/.env` / hợp lệ / không hợp lệ), nút "Lưu", "Kiểm tra" và "Xoá". Tab MUST NOT cho thêm dịch vụ nào khác. Khi server local không chạy, tab SHALL báo cần chạy server và vô hiệu các nút.

#### Scenario: Mở tab lần đầu
- **WHEN** server đang chạy, Keychain và `server/.env` chưa có key nào, người dùng mở tab "Dịch vụ AI"
- **THEN** tab hiện năm dòng OpenAI, Deepgram, Rev.ai, AssemblyAI, Google Cloud, mỗi dòng có trạng thái "chưa có"
- **AND** không có nút hay ô nào để thêm dịch vụ khác

#### Scenario: Server không chạy
- **WHEN** server local không chạy và người dùng mở tab "Dịch vụ AI"
- **THEN** tab báo cần chạy server local, các nút "Lưu", "Kiểm tra", "Xoá" bị vô hiệu

### Requirement: Key chỉ cất ở server
Bấm "Lưu" SHALL gửi key tới server local để server cất vào kho key của hệ điều hành (xem "Kho key theo hệ điều hành"); extension MUST NOT lưu key ở bất kỳ vùng lưu trữ nào (`storage.local`, `storage.sync`, `storage.session`, IndexedDB, `localStorage`). "Xoá" SHALL gỡ key khỏi kho key. Ô nhập rỗng hoặc chỉ có khoảng trắng MUST NOT được gửi.

#### Scenario: Lưu key OpenAI
- **WHEN** người dùng dán key OpenAI "sk-proj-AbCdEf123456" rồi bấm "Lưu"
- **THEN** kho key (giả lập trong test) có key đó dưới tên dịch vụ OpenAI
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

### Requirement: Kho key theo hệ điều hành
Server SHALL cất key vào kho do hệ điều hành bảo vệ: Keychain trên macOS, Credential Manager trên Windows, Secret Service hoặc KWallet trên Linux. Server MUST NOT ghi key vào file chữ thường hay kho nào khác, kể cả khi biến môi trường hoặc cấu hình của thư viện chỉ tới kho đó.

#### Scenario: Lưu và đọc lại trên từng hệ điều hành
- **WHEN** test tích hợp chạy với kho key thật trên Windows, macOS và Ubuntu có gnome-keyring, lưu key cho cả năm dịch vụ (một key dài 200 ký tự) qua đúng đường mã hoá của popup
- **THEN** năm key đọc lại đúng, xoá một key không ảnh hưởng bốn key còn lại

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

### Requirement: Kiểm tra key Google Cloud
Bấm "Kiểm tra" ở dòng Google Cloud SHALL gửi một request đọc danh sách giọng, không tạo giọng nào. Kết quả "không hợp lệ" SHALL phân biệt: key sai, API Text-to-Speech chưa bật cho dự án của key, tài khoản chưa bật thanh toán, và lỗi mạng.

#### Scenario: Key Google hợp lệ
- **WHEN** người dùng bấm "Kiểm tra" ở dòng Google Cloud và dịch vụ (mock) trả danh sách giọng với HTTP 200
- **THEN** dòng Google Cloud có trạng thái "hợp lệ" và không có request tạo giọng nào

#### Scenario: Key Google sai
- **WHEN** dịch vụ (mock) trả HTTP 400 với lý do `API_KEY_INVALID`
- **THEN** dòng Google Cloud có trạng thái "không hợp lệ" kèm lý do key sai

#### Scenario: API chưa bật
- **WHEN** dịch vụ (mock) trả HTTP 403 với lý do `SERVICE_DISABLED`
- **THEN** dòng Google Cloud có trạng thái "không hợp lệ" kèm hướng dẫn bật Cloud Text-to-Speech API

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
