# cloud-dashboard Specification

## Purpose

Cho người dùng xem danh sách video đã vietsub và tải `en.srt`, `vi.srt`, `cues.json` từ bất cứ đâu có mạng, kể cả khi Mac tắt: server đồng bộ dữ liệu lên Cloudflare R2, một Worker chỉ đọc phục vụ dashboard và chỉ người được cấp quyền truy cập được.

## Requirements

### Requirement: Cấu hình đồng bộ
Việc đồng bộ SHALL bật khi `server/.env` có đủ bốn giá trị: account id, access key id, secret access key và tên bucket R2. Không có giá trị nào thì đồng bộ tắt, server chạy như trước. Thiếu một phần thì đồng bộ cũng tắt, và server ghi một cảnh báo nêu tên biến còn thiếu khi khởi động. Secret access key MUST NOT xuất hiện trong log, phản hồi API hay output của lệnh.

#### Scenario: Chưa cấu hình
- **WHEN** `server/.env` không có biến R2 nào và một job dịch xong
- **THEN** job hoàn tất như trước, không có request nào tới R2 và log không có cảnh báo về đồng bộ

#### Scenario: Cấu hình thiếu
- **WHEN** `server/.env` có account id, access key id, tên bucket nhưng thiếu secret access key, và server khởi động
- **THEN** log có một cảnh báo nêu tên biến secret access key còn thiếu, và không có request nào tới R2

#### Scenario: Secret không bị lộ
- **WHEN** đồng bộ bật với secret `s3cr3t-value` và một lần đồng bộ thất bại vì R2 từ chối
- **THEN** log, `GET /health` và output của `vietsub push` không chứa chuỗi `s3cr3t-value`

### Requirement: Lỗi đồng bộ không làm hỏng job
Khi không đẩy được lên R2 (mất mạng, token sai hoặc hết quyền, bucket không tồn tại, quá thời gian chờ), server SHALL vẫn hoàn tất job và giữ kết quả trong cache như khi đồng bộ tắt, đồng thời ghi một cảnh báo vào log nêu video và lý do. Mỗi lệnh ghi lên R2 MUST có giới hạn thời gian chờ kết nối, thời gian chờ đọc và số lần thử lại, và lệnh ghi đầu tiên thất bại MUST dừng cả lần đồng bộ, để khi mất mạng hoặc R2 không phản hồi thì job chỉ chậm thêm khoảng 40 giây.

#### Scenario: Mất mạng khi job xong
- **WHEN** đồng bộ bật, R2 không kết nối được và job dịch video `abc123def45` hoàn tất
- **THEN** job có trạng thái `done`, `cues.json` có trong cache, và log có cảnh báo nêu `abc123def45` và lý do lỗi

#### Scenario: Lệnh ghi đầu tiên thất bại thì dừng
- **WHEN** đồng bộ bật và lệnh ghi file đầu tiên của video `abc123def45` lên R2 thất bại
- **THEN** server không gửi thêm lệnh ghi nào trong lần đồng bộ đó (kể cả `index.json`) và log có cảnh báo nêu `abc123def45`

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

### Requirement: Không xoá dữ liệu trên cloud
Server và lệnh `vietsub push` MUST NOT xoá object nào trên R2. Video bị xoá khỏi cache local vẫn còn file trên R2, nhưng không còn trong danh sách video ở lần ghi danh sách tiếp theo.

#### Scenario: Video đã xoá khỏi cache
- **WHEN** `abc123def45` đã được đồng bộ, sau đó thư mục `abc123def45` bị xoá khỏi cache, và người dùng chạy `vietsub push --all`
- **THEN** ba file của `abc123def45` vẫn còn trên R2 và danh sách video trên R2 không có mục `abc123def45`

### Requirement: Danh sách video trên cloud
Danh sách video trên R2 SHALL có cùng cấu trúc với phản hồi `GET /videos` của server local, được tính từ cache tại lúc đồng bộ, và có thêm trường `synced_at` (ISO 8601 có múi giờ). Danh sách gồm mọi video trong cache, kể cả video dở dang. `status` chỉ là `"done"` hoặc `"incomplete"`, không bao giờ là `"running"`.

#### Scenario: Đồng bộ khi một video khác đang dịch
- **WHEN** video `xyz987uvw65` đang có job dịch chưa xong, chưa có `cues.json`, và việc đồng bộ của `abc123def45` ghi lại danh sách
- **THEN** mục `xyz987uvw65` trong danh sách trên R2 có `status` là "incomplete"

#### Scenario: Thời điểm đồng bộ
- **WHEN** danh sách được ghi lên R2 lúc 2026-11-25 08:30 giờ máy
- **THEN** `synced_at` của danh sách biểu diễn đúng thời điểm đó, kèm độ lệch múi giờ

### Requirement: File phụ đề trên cloud
Mỗi file `en.srt`, `vi.srt`, `cues.json` trên R2 SHALL có nội dung, `Content-Type` và `Content-Disposition` giống phản hồi `GET /videos/{video_id}/files/{name}` của server local tại lúc đồng bộ, kể cả khi cache thiếu `.srt` và phải sinh từ `cues.json`.

#### Scenario: Tên file tải về giống bản local
- **WHEN** video `PxCxlsl_YwY` có tiêu đề "Lec 1: Dot product | MIT" và đã đồng bộ
- **THEN** tải `en.srt` của video từ cloud lưu file tên `Lec 1： Dot product ｜ MIT [PxCxlsl_YwY].en.srt`, nội dung giống file tải từ server local

### Requirement: Chỉ người được Access cho phép mới vào được
Worker SHALL từ chối với mã 403, không trả dữ liệu, mọi request không có JWT của Cloudflare Access hợp lệ: thiếu JWT, chữ ký sai, hết hạn, hoặc sai audience hay issuer. Thiếu cấu hình để kiểm tra JWT thì Worker cũng từ chối mọi request.

#### Scenario: Gọi thẳng không qua Access
- **WHEN** gửi `GET /videos` tới Worker không kèm header JWT của Access
- **THEN** Worker trả 403 và phản hồi không chứa dữ liệu video nào

#### Scenario: JWT sai audience
- **WHEN** gửi `GET /videos` kèm JWT có chữ ký hợp lệ nhưng audience của ứng dụng Access khác
- **THEN** Worker trả 403

#### Scenario: Worker thiếu cấu hình
- **WHEN** Worker được deploy mà chưa đặt audience của ứng dụng Access, và có request `GET /dashboard` kèm JWT hợp lệ
- **THEN** Worker trả 403

### Requirement: Truy cập từ mọi nơi chỉ dành cho người được cấp quyền
Địa chỉ `workers.dev` của Worker SHALL được bảo vệ bằng Cloudflare Access với policy chỉ cho phép email được cấp quyền, đăng nhập bằng mã OTP qua email hoặc passkey. Preview URL của Worker MUST tắt.

#### Scenario: Mở từ điện thoại qua 4G
- **WHEN** người dùng mở `https://<worker>.<subdomain>.workers.dev/dashboard` trên điện thoại dùng 4G, chưa đăng nhập
- **THEN** trang đăng nhập Access hiện ra; nhập email được cấp quyền và mã nhận qua email thì vào được dashboard với đủ video và tải được file

#### Scenario: Email khác
- **WHEN** nhập một email khác email được cấp quyền vào trang đăng nhập Access
- **THEN** không có email chứa mã nào được gửi tới địa chỉ đó và không vào được dashboard

#### Scenario: Preview URL
- **WHEN** xem tab Domains của Worker trên Cloudflare dashboard
- **THEN** Preview URL đang tắt

### Requirement: Route của Worker
Worker SHALL chỉ phục vụ: `GET /dashboard` (cùng trang với dashboard local), `GET /` (chuyển hướng tới `/dashboard`), `GET /videos` (danh sách video trên R2) và `GET /videos/{video_id}/files/{name}` (file trên R2). `HEAD` được xử lý như `GET` nhưng không có body. Phương thức khác trả 405, đường dẫn khác trả 404.

#### Scenario: Phương thức ghi
- **WHEN** gửi `POST /videos` hoặc `PUT /videos/abc123def45/files/vi.srt` kèm JWT hợp lệ
- **THEN** Worker trả 405 và R2 không thay đổi

#### Scenario: Chưa đồng bộ lần nào
- **WHEN** R2 chưa có danh sách video và có request `GET /videos` kèm JWT hợp lệ
- **THEN** Worker trả 200 với `videos` rỗng và `totals.count` bằng 0

#### Scenario: Đường dẫn lạ
- **WHEN** gửi `GET /jobs` kèm JWT hợp lệ
- **THEN** Worker trả 404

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

### Requirement: Header bảo mật của Worker
Mọi phản hồi của Worker SHALL có `X-Robots-Tag: noindex`. Trang `/dashboard` SHALL có cùng `Content-Security-Policy` với dashboard local, nên không tải tài nguyên nào từ máy khác ngoài ảnh thumbnail từ `https://i.ytimg.com`. `/dashboard` và `/videos` có `Cache-Control: private, no-cache`.

#### Scenario: Header của trang
- **WHEN** mở dashboard cloud với tab Network của DevTools
- **THEN** phản hồi `/dashboard` có `X-Robots-Tag: noindex`, `Content-Security-Policy` giống dashboard local, `Cache-Control: private, no-cache`, và mọi request của trang đều tới địa chỉ `workers.dev` của Worker, trừ request ảnh thumbnail tới `https://i.ytimg.com`

### Requirement: Dashboard hiện thời điểm đồng bộ
Khi dữ liệu `/videos` có `synced_at`, trang dashboard SHALL hiện "Đồng bộ lúc …" ở dòng tổng, theo cùng định dạng ngày giờ với cột cập nhật. Khi không có `synced_at` (server local), trang MUST NOT hiện dòng này.

#### Scenario: Dashboard cloud
- **WHEN** danh sách trên R2 có `synced_at` là 25/11/2026 08:30 giờ máy, năm hiện tại là 2026, và người dùng mở dashboard cloud
- **THEN** trang hiện "Đồng bộ lúc 25/11 08:30"

#### Scenario: Dashboard local
- **WHEN** người dùng mở `http://127.0.0.1:8765/dashboard`
- **THEN** trang không có chữ "Đồng bộ lúc"

### Requirement: Tự đồng bộ khi bản dịch thay đổi
Khi đồng bộ bật, mỗi lần kết quả của một video được ghi vào cache (job dịch xong, dịch lại câu từ bảng Kiểm tra xong), server SHALL đẩy `en.srt`, `vi.srt`, `cues.json` của video đó lên R2, rồi ghi lại danh sách video trên R2. Việc đồng bộ chạy sau khi `meta.json` đã ghi xong, nên danh sách phản ánh chi phí, số mục kiểm tra và `stale_from` mới nhất.

#### Scenario: Job dịch xong
- **WHEN** đồng bộ bật và job dịch video `abc123def45` hoàn tất
- **THEN** R2 có ba file mới của `abc123def45` với nội dung giống bản trong cache, và mục `abc123def45` trong danh sách trên R2 có `cost_usd`, `review_open` bằng giá trị trong `meta.json` sau job

#### Scenario: Dịch lại câu từ bảng Kiểm tra
- **WHEN** đồng bộ bật và job dịch lại câu của `abc123def45` xong
- **THEN** ba file của `abc123def45` trên R2 giống bản trong cache sau job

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
