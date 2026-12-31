# Spec Delta

## ADDED Requirements

### Requirement: Đồng bộ file giọng
Khi đồng bộ bật và một video vừa tạo xong file giọng, server SHALL đẩy file đó lên R2 rồi ghi lại danh sách video. File giọng trên R2 có nội dung và tên tải về giống bản local. Danh sách chỉ nêu file giọng còn khớp bản dịch lúc đồng bộ và đã đẩy thành công đúng bản đó. Đẩy file giọng lỗi MUST NOT làm việc tạo file trên máy bị coi là lỗi.

#### Scenario: Tạo xong file giọng
- **WHEN** đồng bộ bật và file giọng của `abc123def45` vừa tạo xong
- **THEN** dashboard cloud có link `Audio` ở dòng của video, tải được file giống bản trên máy

#### Scenario: Dịch lại sau khi đã đẩy file giọng
- **WHEN** file giọng đã ở trên R2 và người dùng dịch lại một câu
- **THEN** sau lần đồng bộ kế tiếp dashboard cloud không còn link `Audio` ở dòng của video, và không object nào trên R2 bị xoá

#### Scenario: Mất mạng khi đẩy
- **WHEN** file giọng vừa tạo xong nhưng R2 không truy cập được
- **THEN** file giọng vẫn tải được từ dashboard local, và log của server có cảnh báo nêu video

#### Scenario: Video khác đồng bộ sau khi đẩy lỗi
- **WHEN** đẩy file giọng của video A bị lỗi, rồi video B dịch xong và được đồng bộ
- **THEN** danh sách trên cloud không có link `Audio` ở video A, kể cả khi R2 còn file giọng cũ của A; chạy `vietsub push` cho A thì link có lại

## MODIFIED Requirements

### Requirement: Lệnh đồng bộ thủ công
Lệnh `vietsub push` SHALL đẩy lên R2 ba file phụ đề, và file giọng nếu còn khớp bản dịch, của các video đã có `cues.json` (theo các ID truyền vào, hoặc mọi video với `--all`), rồi ghi lại danh sách video trên R2. Lệnh không gọi dịch vụ trả phí nào, in số video đã đồng bộ, báo lỗi rõ cho từng ID không có `cues.json` và trả mã thoát khác 0 khi có lỗi. Khi đồng bộ đang tắt, lệnh báo lỗi và không gửi request nào.

#### Scenario: Đồng bộ mọi video
- **WHEN** cache có 13 video, 12 video có `cues.json`, và người dùng chạy `vietsub push --all`
- **THEN** R2 có ba file của 12 video đó, danh sách trên R2 có 13 mục, lệnh in đã đồng bộ 12 video và thoát với mã 0

#### Scenario: ID chưa dịch
- **WHEN** người dùng chạy `vietsub push xyz987uvw65` với video chưa có `cues.json`
- **THEN** lệnh báo lỗi nêu `xyz987uvw65` chưa có `cues.json` và thoát với mã khác 0

#### Scenario: Đồng bộ đang tắt
- **WHEN** `server/.env` không có cấu hình R2 và người dùng chạy `vietsub push --all`
- **THEN** lệnh báo đồng bộ đang tắt, nêu các biến cần đặt, thoát với mã khác 0 và không gửi request nào

#### Scenario: Video có file giọng
- **WHEN** video `abc123def45` có file giọng còn khớp và người dùng chạy `vietsub push abc123def45`
- **THEN** R2 có bốn file của video, và lệnh không gọi dịch vụ đọc

### Requirement: Tải file từ Worker
`GET /videos/{video_id}/files/{name}` trên Worker SHALL trả file tương ứng trên R2 kèm `Content-Type` và `Content-Disposition` đã lưu. `name` chỉ nhận `en.srt`, `vi.srt`, `cues.json`, `vi.ogg`. `video_id` không hợp lệ trả 422; `name` khác các giá trị trên, hoặc file chưa có trên R2, trả 404. Worker MUST NOT đọc object nào khác trên R2 qua route này.

#### Scenario: Tải phụ đề tiếng Việt
- **WHEN** `abc123def45` đã đồng bộ và người dùng bấm link `VI` trên dashboard cloud
- **THEN** trình duyệt lưu file `vi.srt` của video, tên và nội dung giống khi tải từ server local

#### Scenario: Đọc object khác
- **WHEN** gửi `GET /videos/abc123def45/files/index.json` hoặc `GET /videos/abc123def45/files/..%2F..%2Findex.json` kèm JWT hợp lệ
- **THEN** Worker trả 404

#### Scenario: ID không hợp lệ
- **WHEN** gửi `GET /videos/abc/files/vi.srt` kèm JWT hợp lệ
- **THEN** Worker trả 422

#### Scenario: Tải file giọng
- **WHEN** file giọng của `abc123def45` đã đồng bộ và người dùng bấm link `Audio` trên dashboard cloud
- **THEN** trình duyệt lưu file `vi.ogg` của video, tên và nội dung giống khi tải từ server local
