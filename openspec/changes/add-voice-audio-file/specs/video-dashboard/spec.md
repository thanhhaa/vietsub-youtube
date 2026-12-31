# Spec Delta

## MODIFIED Requirements

### Requirement: Thông tin từng video
Mỗi mục trong `videos` SHALL có: `video_id`; `url` (`https://www.youtube.com/watch?v=<video_id>`); `title`; `duration` (giây); `updated_at` (ISO 8601 có múi giờ); `status`; `source`; `cost_usd`; `review_open`; `stale_from`; `files` (tên các file tải được qua `GET /videos/{video_id}/files/{name}`: `["en.srt", "vi.srt", "cues.json"]` khi có `cues.json`, thêm `"vi.ogg"` khi có file giọng còn khớp bản dịch, ngược lại rỗng). Trường không có dữ liệu thì là `null`, riêng `cost_usd` mặc định 0.

#### Scenario: Video đã dịch xong
- **WHEN** video `abc123def45` có `meta.json` với tiêu đề "Intro to LLMs", thời lượng 3588 giây, nguồn `transcribed`, chi phí 0.546765, 95 mục kiểm tra còn mở, và có `cues.json`
- **THEN** mục của video có `title` "Intro to LLMs", `duration` 3588, `source` "transcribed", `cost_usd` 0.546765, `review_open` 95, `status` "done", `url` "https://www.youtube.com/watch?v=abc123def45"

#### Scenario: Video thiếu meta.json
- **WHEN** thư mục `abc123def45` chỉ có thư mục `audio/`
- **THEN** mục của video có `title`, `duration`, `source` là `null`, `cost_usd` là 0 và `status` là "incomplete"

#### Scenario: meta.json hỏng
- **WHEN** `meta.json` của `abc123def45` không phải JSON hợp lệ
- **THEN** `GET /videos` vẫn trả 200; mục của video có các trường lấy từ meta là `null`, và các video khác không bị ảnh hưởng

#### Scenario: Có file giọng
- **WHEN** video `abc123def45` có `cues.json` và file giọng còn khớp bản dịch
- **THEN** mục của video có `files` là `["en.srt", "vi.srt", "cues.json", "vi.ogg"]`

### Requirement: Tải file phụ đề
`GET /videos/{video_id}/files/{name}` SHALL trả nội dung file `name` của video, với `name` là một trong `en.srt`, `vi.srt`, `cues.json`, `vi.ogg`, kèm header `Content-Disposition: attachment`. Nội dung file phụ đề MUST giống file cùng tên mà chức năng xuất ghi ra thư mục xuất; cache thiếu `.srt` thì sinh từ `cues.json` mà không ghi vào cache. `video_id` không hợp lệ trả 422; `name` khác các giá trị trên, video chưa có `cues.json`, hoặc file giọng chưa có hay đã cũ, trả 404.

#### Scenario: Tải phụ đề tiếng Việt
- **WHEN** video `abc123def45` có tiêu đề "Intro to LLMs: Part 1" và có `cues.json`, người dùng bấm link `VI`
- **THEN** trình duyệt lưu file `Intro to LLMs： Part 1 [abc123def45].vi.srt` có nội dung giống `vi.srt` của video

#### Scenario: Không đọc được file khác trong cache
- **WHEN** gọi `GET /videos/abc123def45/files/meta.json` hoặc `GET /videos/abc123def45/files/..%2Fx`
- **THEN** server trả 404 và không đọc file đó

#### Scenario: Cache cũ thiếu srt
- **WHEN** video có `cues.json` nhưng không có `en.srt`
- **THEN** `GET /videos/{id}/files/en.srt` trả 200 với nội dung sinh từ `cues.json`, và cache vẫn không có `en.srt`

#### Scenario: Video chưa có phụ đề
- **WHEN** video chưa có `cues.json`
- **THEN** endpoint trả 404 cho cả bốn file

#### Scenario: Tải file giọng
- **WHEN** video `abc123def45` có tiêu đề "Intro to LLMs", có file giọng còn khớp và người dùng bấm link `Giọng`
- **THEN** trình duyệt lưu file `Intro to LLMs [abc123def45].vi.ogg`

#### Scenario: File giọng đã cũ
- **WHEN** bản dịch của video đã đổi sau khi tạo file giọng
- **THEN** `GET /videos/{id}/files/vi.ogg` trả 404

### Requirement: Cột tải về
Với mỗi video đã có `cues.json`, trang SHALL hiện ba link `EN`, `VI`, `JSON` tới `GET /videos/{video_id}/files/{name}` ở cột "Tải về" (dạng bảng) hoặc hàng cuối thẻ (dạng thẻ), và thêm link `Giọng` khi video có file giọng còn khớp bản dịch. Video chưa có `cues.json` thì cột hiện "—" và thẻ không có hàng link.

#### Scenario: Video đã dịch
- **WHEN** video `abc123def45` có `cues.json`
- **THEN** dòng của video có link `EN`, `VI`, `JSON` lần lượt trỏ tới `/videos/abc123def45/files/en.srt`, `/videos/abc123def45/files/vi.srt`, `/videos/abc123def45/files/cues.json`

#### Scenario: Video dở dang
- **WHEN** video chưa có `cues.json`
- **THEN** cột "Tải về" của dòng đó hiện "—"

#### Scenario: Có file giọng
- **WHEN** video `abc123def45` có `cues.json` và file giọng còn khớp bản dịch
- **THEN** dòng của video có thêm link `Giọng` trỏ tới `/videos/abc123def45/files/vi.ogg`

### Requirement: Trạng thái video
`status` SHALL là `"running"` khi server đang có job dịch hoặc dịch lại chưa xong (đang chờ hoặc đang chạy) cho video đó. Job tạo file giọng không tính. Nếu không có job như vậy, `status` là `"done"` khi cache có `cues.json`, ngược lại là `"incomplete"`.

#### Scenario: Job đang chạy
- **WHEN** video `abc123def45` đã có `cues.json` và đang có job dịch lại chưa xong
- **THEN** `status` của video là "running"

#### Scenario: Dịch dở rồi dừng
- **WHEN** video `abc123def45` có `meta.json` và `source.json` nhưng không có `cues.json`, và không có job nào
- **THEN** `status` của video là "incomplete"

#### Scenario: Đang tạo file giọng
- **WHEN** video `abc123def45` có `cues.json` và đang tạo file giọng
- **THEN** `status` của video là "done"
