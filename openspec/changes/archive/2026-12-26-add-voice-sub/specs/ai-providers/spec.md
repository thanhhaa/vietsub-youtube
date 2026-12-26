# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Tab Dịch vụ AI trong popup
Popup SHALL có tab "Dịch vụ AI" liệt kê đúng năm dịch vụ: OpenAI (API key; dùng cho dịch, tra từ, Whisper), Deepgram (API key), Rev.ai (access token), AssemblyAI (API key), Google Cloud (API key; dùng cho Voice sub). Mỗi dịch vụ có ô nhập, trạng thái (chưa có / đã lưu / từ `server/.env` / hợp lệ / không hợp lệ), nút "Lưu", "Kiểm tra" và "Xoá". Tab MUST NOT cho thêm dịch vụ nào khác. Khi server local không chạy, tab SHALL báo cần chạy server và vô hiệu các nút.

#### Scenario: Mở tab lần đầu
- **WHEN** server đang chạy, Keychain và `server/.env` chưa có key nào, người dùng mở tab "Dịch vụ AI"
- **THEN** tab hiện năm dòng OpenAI, Deepgram, Rev.ai, AssemblyAI, Google Cloud, mỗi dòng có trạng thái "chưa có"
- **AND** không có nút hay ô nào để thêm dịch vụ khác

#### Scenario: Server không chạy
- **WHEN** server local không chạy và người dùng mở tab "Dịch vụ AI"
- **THEN** tab báo cần chạy server local, các nút "Lưu", "Kiểm tra", "Xoá" bị vô hiệu

### Requirement: Kho key theo hệ điều hành
Server SHALL cất key vào kho do hệ điều hành bảo vệ: Keychain trên macOS, Credential Manager trên Windows, Secret Service hoặc KWallet trên Linux. Server MUST NOT ghi key vào file chữ thường hay kho nào khác, kể cả khi biến môi trường hoặc cấu hình của thư viện chỉ tới kho đó.

#### Scenario: Lưu và đọc lại trên từng hệ điều hành
- **WHEN** test tích hợp chạy với kho key thật trên Windows, macOS và Ubuntu có gnome-keyring, lưu key cho cả năm dịch vụ (một key dài 200 ký tự) qua đúng đường mã hoá của popup
- **THEN** năm key đọc lại đúng, xoá một key không ảnh hưởng bốn key còn lại

#### Scenario: Cấu hình chỉ tới kho chữ thường
- **WHEN** thư viện kho key được cấu hình dùng kho ghi file chữ thường và người dùng bấm "Lưu"
- **THEN** server từ chối với mã `key_store_unavailable` và không file nào chứa key
