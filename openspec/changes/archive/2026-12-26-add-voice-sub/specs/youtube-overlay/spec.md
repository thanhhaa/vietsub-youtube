# Spec Delta

## MODIFIED Requirements

### Requirement: Không lộ khoá API
Extension MUST NOT lưu hay nhận lại khoá API của bất kỳ dịch vụ AI nào; mọi request tới dịch vụ trả phí (kể cả tra từ, tạo giọng đọc và kiểm tra key) đi qua server local. Key người dùng nhập ở tab "Dịch vụ AI" chỉ tồn tại trong ô nhập cho tới khi được mã hoá và gửi tới server theo capability `ai-providers`.

#### Scenario: Kiểm tra lưu trữ của extension
- **WHEN** người dùng đã lưu đủ năm key ở tab "Dịch vụ AI", rồi kiểm tra toàn bộ dữ liệu extension đã lưu (`storage.local`, `storage.sync`, `storage.session`, IndexedDB)
- **THEN** không có khoá API nào trong đó, chỉ có dạng che và trạng thái

#### Scenario: Extension không gọi thẳng dịch vụ AI
- **WHEN** người dùng tra từ, kiểm tra key, tạo phụ đề và bật Voice sub
- **THEN** service worker chỉ gửi request tới server local, không request nào tới host của OpenAI, Deepgram, Rev.ai, AssemblyAI hay Google Cloud
