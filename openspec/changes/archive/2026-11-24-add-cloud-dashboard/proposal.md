# Proposal

## Why

Dashboard (`GET /dashboard`) và việc tải `en.srt`, `vi.srt`, `cues.json` hiện chỉ dùng được trên Mac, khi server local đang chạy tại `127.0.0.1`. Mục tiêu là xem danh sách video và tải file phụ đề ở bất cứ đâu có mạng (máy khác, điện thoại), kể cả khi Mac tắt. Yêu cầu là không đưa API key, pipeline hay endpoint ghi nào lên internet, và chỉ người được cấp quyền xem được.

Cloudflare gói free đáp ứng được: R2 lưu file (10 GB, không tính egress), Worker trên `*.workers.dev` phục vụ trang, Cloudflare Access chặn mọi người trừ email được cấp quyền.

## What Changes

- **Đồng bộ lên R2 từ Mac.** Server ghi thẳng vào một bucket R2 qua S3 API. Token chỉ có quyền trên bucket đó và nằm trong `server/.env`. Thiếu cấu hình thì không đồng bộ, mọi thứ chạy như hiện nay.
  - Tự động: mỗi khi kết quả của một video được ghi vào cache (job dịch xong, dịch lại câu từ bảng Kiểm tra, áp lại glossary), server đẩy ba file của video đó lên R2 và cập nhật danh sách video trên R2.
  - Thủ công: lệnh mới `vietsub push <id>...` và `vietsub push --all` để đồng bộ lại, ví dụ cho các video đã dịch trước khi có change này hoặc sau một lần đẩy thất bại.
  - Đẩy thất bại (mất mạng, sai token…) chỉ ghi cảnh báo vào log, không làm hỏng job hay cache.
- **Worker chỉ đọc trên `workers.dev`** (thư mục mới `cloud/`). Worker đọc R2 qua binding và phục vụ cùng ba route với server local: `/dashboard` (dùng lại nguyên `dashboard.html`), `/videos` và `/videos/{video_id}/files/{name}`. Worker không có route ghi nào.
- **Chỉ người được cấp quyền xem được.** Cloudflare Access đứng trước Worker, policy chỉ cho email được cấp quyền (đăng nhập bằng mã OTP qua email hoặc passkey). Worker tự kiểm tra thêm JWT của Access và từ chối mọi request không có JWT hợp lệ.
- **Trang dashboard hiện thời điểm đồng bộ** khi dữ liệu đến từ cloud. Trên server local, trang giữ nguyên như hiện nay.
- Thêm hướng dẫn thiết lập Cloudflare (tài khoản, bucket, token, deploy, Access) vào `docs/`.

## Capabilities

### New Capabilities

- `cloud-dashboard`: đồng bộ danh sách video và file phụ đề từ server lên Cloudflare R2, và phục vụ dashboard chỉ đọc, chỉ người được cấp quyền truy cập được, trên Cloudflare Worker.

### Modified Capabilities

(không có — dashboard local, `GET /videos` và endpoint tải file giữ nguyên hành vi)

## Impact

- `server/vietsub/cloud.py` (mới): dựng nội dung đồng bộ (danh sách video, ba file, header tải về) và đẩy lên R2.
- `server/vietsub/config.py`: thêm bốn biến cấu hình R2 (account id, access key id, secret access key, tên bucket). Secret dùng `SecretStr`.
- `server/vietsub/pipeline.py`, `server/vietsub/review_actions.py`: gọi đồng bộ sau khi kết quả và `meta.json` đã ghi xong.
- `server/vietsub/cli.py`: lệnh `push`.
- `server/vietsub/api.py`: tách `download_filename` / `content_disposition` / bảng media type để `cloud.py` dùng chung (không đổi hành vi endpoint).
- `server/vietsub/static/dashboard.html`: hiện "Đồng bộ lúc …" khi `/videos` có trường `synced_at`.
- `server/pyproject.toml`: thêm phụ thuộc `boto3`.
- `cloud/` (mới): Worker JavaScript, `wrangler.jsonc`, `package.json` (`jose`, `wrangler`), test bằng `node --test`.
- `docs/cloud-dashboard.md` (mới), `server/README.md`, `server/.env.example`.
- Dịch vụ ngoài: Cloudflare (R2, Workers, Zero Trust Access), đều dùng gói free.
- Không đổi cấu trúc cache, định dạng `cues.json` hay extension.

## Out of scope

- Xoá video trên cloud. Xoá video khỏi cache local không xoá bản trên R2, và `push --all` không bao giờ xoá object nào.
- Extension đọc phụ đề từ cloud (ý tưởng `add-cloud-sync` đã bỏ ngày 15/11/2026).
- Mọi thao tác ghi từ cloud: tạo job, dịch lại, sửa glossary, đánh dấu mục kiểm tra.
- Đồng bộ các file khác trong cache (`review.md`, `source.json`, audio…).
- Trạng thái "Đang dịch" trên cloud: danh sách trên cloud là ảnh chụp lúc đồng bộ, chỉ có "Xong" hoặc "Dở dang".
- Hàng đợi hoặc tự thử lại khi đẩy thất bại; hiện trạng thái đồng bộ trong popup hay trên dashboard local.
- Domain riêng, WAF custom rules, nhiều người dùng.
