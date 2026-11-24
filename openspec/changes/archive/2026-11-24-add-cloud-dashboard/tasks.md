# Tasks

Các nhóm làm theo thứ tự phụ thuộc: tách hàm dùng chung, cấu hình, module đồng bộ, gắn vào các luồng, lệnh `push`, trang dashboard, Worker, hướng dẫn, cuối cùng là deploy và nghiệm thu thật.

Task có bước thao tác trên Cloudflare hoặc kiểm tra thủ công trên trình duyệt hay điện thoại chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test: `cd server && uv run pytest` (server), `cd cloud && node --test` (Worker).

## 1. Tách hàm tải file dùng chung (D89)

- [x] 1.1 Tạo `server/vietsub/downloads.py`, chuyển `download_filename`, `content_disposition` và `DOWNLOAD_MEDIA_TYPES` từ `api.py` sang. `api.py` import lại từ module mới, endpoint giữ nguyên hành vi.

  Xác minh: các test tải file hiện có trong `test_api.py` (tên file, `filename*`, 404/422) vẫn qua mà không sửa test; toàn bộ `uv run pytest` qua.

## 2. Cấu hình R2 (D95)

- [x] 2.1 `config.py`: thêm `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key: SecretStr | None`, `r2_bucket` (chuỗi rỗng thành `None`). Thêm `cloud_sync_enabled` (đủ bốn giá trị) và `missing_cloud_settings()` (tên biến `VIETSUB_R2_*` còn thiếu khi có một phần; không có giá trị nào thì trả danh sách rỗng). `vietsub serve` ghi cảnh báo khi cấu hình chỉ có một phần.

  Xác minh: `test_config.py` có các ca: không biến nào thì tắt và không có tên thiếu; đủ bốn thì bật; thiếu secret thì tắt và trả đúng tên biến; giá trị rỗng coi như thiếu; `repr(settings)` không chứa giá trị secret. `test_cli.py`: `serve` với cấu hình một phần thì log có cảnh báo nêu tên biến thiếu (mock `uvicorn.run`).

- [x] 2.2 `server/.env.example` và bảng biến trong `server/README.md`: thêm bốn biến `VIETSUB_R2_*` (để trống, ghi chú "đủ bốn biến thì bật đồng bộ lên Cloudflare, xem `docs/cloud-dashboard.md`").

  Xác minh: đọc lại hai file; tên biến khớp với `Settings` (test 2.1 dùng đúng các tên này).

## 3. Module đồng bộ `cloud.py` (D86, D87, D89, D90)

- [x] 3.1 Thêm `boto3` vào `server/pyproject.toml` bằng `uv add boto3`.

  Xác minh: `uv sync` thành công, `uv run python -c "import boto3"` chạy được, `uv.lock` được cập nhật.

- [x] 3.2 Tạo `server/vietsub/cloud.py` gồm `ObjectStore` (Protocol), `R2Store` (client `boto3` với endpoint R2, `region_name="auto"`, credentials tường minh, connect 10 giây, read 10 giây, tối đa 1 lần thử lại, import `boto3` lười) và `cloud_store(settings)` (trả `None` khi tắt).

  Xác minh: `tests/test_cloud.py`:
  - `cloud_store` trả `None` khi chưa cấu hình;
  - `R2Store.put` qua `botocore.stub.Stubber` gửi đúng `Bucket`, `Key`, `ContentType`, `ContentDisposition` (không gọi mạng);
  - client được tạo với endpoint `https://<account_id>.r2.cloudflarestorage.com`.

- [x] 3.3 `cloud.py`: `sync_index(settings, store)` (dựng `list_videos(..., active=lambda _: False)` cộng `synced_at`, ghi `index.json`), `sync_video(settings, video_id, store)` (ghi `videos/<id>/<name>` cho ba file, nội dung qua `export.file_bytes`, header qua `downloads.py`, ghi file trước rồi mới ghi `index.json`) và `sync_after_write(settings, video_id)` (tắt thì không làm gì; bắt mọi lỗi và `log.warning` kèm video và lý do).

  Xác minh: `test_cloud.py` dùng `FakeStore` với cache tạm:
  - thứ tự các lần `put`: ba file rồi `index.json`;
  - nội dung, `Content-Type`, `Content-Disposition` giống phản hồi `GET /videos/{id}/files/{name}` của `TestClient`, kể cả khi cache thiếu `en.srt`;
  - `index.json` có cùng các trường như `GET /videos`, thêm `synced_at` có múi giờ, và không có `status` "running" dù `active` của API trả `True`;
  - store ném lỗi thì `sync_after_write` không ném, log có cảnh báo nêu video, và log không chứa giá trị secret;
  - không có lời gọi nào xoá object (`FakeStore` không có `delete`);
  - cache không đổi (tên, nội dung, mtime) sau khi đồng bộ.

## 4. Gắn đồng bộ vào các luồng ghi kết quả (D88)

- [x] 4.1 Gọi `sync_after_write(settings, video_id)` ở ba nơi: cuối `PipelineRunner.run()` sau `_step_cues`; cuối `reglossary()`; luồng dịch lại trong `review_actions.py` sau `cache.save_meta(meta)` và trước khi ném lại lỗi dịch.

  Xác minh:
  - `test_pipeline.py`: monkeypatch `sync_after_write` ghi lại lời gọi. Job chạy xong thì có đúng một lời gọi; tại thời điểm gọi, `meta.json` trên đĩa đã có khoá `cues` mới (`stale_from` là `None`).
  - `reglossary` thì có một lời gọi.
  - `test_review_actions.py`: dịch lại thì có một lời gọi, và lúc gọi `review_open` trong `meta.json` đã là giá trị mới; dịch lại lỗi một phần vẫn có lời gọi rồi mới ném lỗi.
  - Một ca với cấu hình R2 đầy đủ và `FakeStore` ném lỗi: job vẫn `done` và `cues.json` có trong cache.
  - Toàn bộ `uv run pytest` qua.

## 5. Lệnh `vietsub push`

- [x] 5.1 `cli.py`: thêm lệnh `push <id>...` và `push --all`. Lệnh đẩy ba file của từng video có `cues.json`, rồi ghi `index.json` một lần ở cuối; in "Đã đồng bộ N video"; báo lỗi cho từng ID chưa có `cues.json`; thoát với mã 1 khi có lỗi. Đồng bộ đang tắt thì báo lỗi, nêu các biến cần đặt, không gửi request nào.

  Xác minh: `test_cli.py` với `FakeStore` (monkeypatch `cloud_store`):
  - `--all` trên cache có video xong và video dở dang thì chỉ đẩy file của video xong, `index.json` có đủ mục, mã thoát 0;
  - ID chưa dịch thì có thông báo lỗi nêu ID, mã thoát 1;
  - đồng bộ tắt thì có thông báo nêu `VIETSUB_R2_*`, mã thoát 1, `FakeStore` không nhận lời gọi nào;
  - store ném lỗi với một video thì lệnh báo lỗi video đó, vẫn đồng bộ các video khác, mã thoát 1.

- [x] 5.2 `server/README.md`: thêm `vietsub push` vào phần lệnh, kèm một câu về tự đồng bộ.

  Xác minh: lệnh trong README chạy đúng như ghi (`uv run vietsub push --help`).

## 6. Dashboard hiện thời điểm đồng bộ (D94)

- [x] 6.1 `dashboard.html`: khi dữ liệu `/videos` có `synced_at` thì dòng tổng hiện thêm "Đồng bộ lúc …", dùng hàm định dạng ngày của cột cập nhật. Không có trường này thì không hiện.

  Xác minh:
  - Dùng Playwright mở trang với `/videos` giả có `synced_at` "2026-11-25T08:30:00+07:00": trang hiện "Đồng bộ lúc 25/11 08:30".
  - Mở `http://127.0.0.1:8765/dashboard` thật: không có chữ "Đồng bộ lúc".
  - Ở độ rộng 390px và 760px trang không có thanh cuộn ngang.
  - Thử tay đạt.

## 7. Worker trong `cloud/` (D91, D92, D93)

- [x] 7.1 Tạo `cloud/package.json` (devDependencies `wrangler`, dependencies `jose`, script `test: node --test`), `cloud/wrangler.jsonc` (`workers_dev: true`, `preview_urls: false`, binding R2 `BUCKET`, rule `**/*.html` dạng Text, không có giá trị gắn tài khoản ngoài tên bucket) và `cloud/.gitignore` (`node_modules`, `.wrangler`, `.dev.vars`).

  Xác minh: `cd cloud && npm install` thành công; `npx wrangler deploy --dry-run --outdir .wrangler/dry-run` đóng gói được `worker.js` cùng `dashboard.html` (chạy sau 7.2).

- [x] 7.2 `cloud/src/worker.js`: route và header theo D93 (`/` chuyển hướng, `/dashboard`, `/videos` với danh sách rỗng khi chưa có `index.json`, `/videos/{id}/files/{name}` với kiểm tra `id` và `name`, 405 cho phương thức khác, 404 cho đường dẫn khác, `HEAD` không có body, `X-Robots-Tag: noindex` cho mọi phản hồi). Handler nhận `env`, HTML và hàm kiểm tra truy cập qua tham số để test được.

  Xác minh: `cloud/tests/worker.test.js` (`node --test`) với R2 giả (`get` trả object có `body` và `writeHttpMetadata`) và hàm kiểm tra luôn cho qua, phủ từng scenario trong các requirement "Route của Worker", "Tải file từ Worker" và "Header bảo mật của Worker", kể cả `..%2F..%2Findex.json` trả 404 và R2 giả không nhận `get` nào với key ngoài `index.json` và `videos/<id>/<name>`. Thêm `server/tests/test_cloud_worker.py`: chuỗi `DASHBOARD_CSP` có nguyên văn trong `cloud/src/worker.js`.

- [x] 7.3 `worker.js`: `verifyAccess` bằng `jose` theo D92, chạy trước mọi route. Thiếu `TEAM_DOMAIN` hoặc `POLICY_AUD`, thiếu header, chữ ký sai, hết hạn, sai `aud` hoặc sai `iss` thì trả 403 với body không có dữ liệu.

  Xác minh: `worker.test.js` tạo cặp khoá RSA bằng `jose` và dùng `createLocalJWKSet`. Các ca: JWT hợp lệ thì 200; không header thì 403; ký bằng khoá khác thì 403; hết hạn thì 403; sai audience thì 403; sai issuer thì 403; thiếu `POLICY_AUD` thì 403 cả với JWT hợp lệ; `POST` không JWT thì 403 (kiểm tra trước 405). `node --test` qua và không gọi mạng.

- [x] 7.4 `cloud/README.md`: cấu trúc thư mục, lệnh test, lệnh deploy, các secret cần đặt (`TEAM_DOMAIN`, `POLICY_AUD`), trỏ sang `docs/cloud-dashboard.md`.

  Xác minh: các lệnh trong README chạy được như ghi (`npm install`, `node --test`, `npx wrangler deploy --dry-run`).

## 8. Hướng dẫn thiết lập Cloudflare

- [x] 8.1 Viết `docs/cloud-dashboard.md`, gồm:
  - tạo tài khoản và bucket R2;
  - tạo token R2 "Object Read & Write" chỉ cho bucket đó, ghi bốn biến vào `server/.env`;
  - `wrangler login` và `wrangler deploy`;
  - tạo Zero Trust organization gói Free (có bước nhập thông tin thanh toán, không bị trừ tiền);
  - bật Access cho `workers.dev`, sửa policy chỉ còn `Emails = <email>`, cảnh báo không dùng `Everyone` hay `Login Methods`;
  - bật OTP và passkey, đặt session 1 tháng;
  - lấy `TEAM_DOMAIN`, `POLICY_AUD` rồi `wrangler secret put`;
  - kiểm Preview URL đang tắt;
  - `vietsub push --all`;
  - thu hồi và tạo lại token khi lộ, xoá video thủ công trên R2, rollback.

  Xác minh: người dùng làm theo hướng dẫn ở nhóm 9 mà không cần bước nào ngoài tài liệu; bước nào thiếu thì bổ sung ngay.

## 9. Deploy và nghiệm thu thật

- [x] 9.1 Người dùng làm theo `docs/cloud-dashboard.md` tới hết bước deploy, Access và secret; chạy `vietsub push --all`.

  Xác minh: lệnh in đúng số video có `cues.json` trong cache và thoát với mã 0. Trên Cloudflare dashboard, bucket có `index.json` và `videos/<id>/` cho từng video đó. Nếu R2 từ chối vì checksum thì áp cấu hình `when_required` (rủi ro trong design), thêm test cho tham số đó, rồi chạy lại.

- [x] 9.2 Kiểm tự đồng bộ: chạy `vietsub reglossary <id>` cho một video đã dịch.

  Xác minh: `synced_at` trên dashboard cloud đổi sang thời điểm vừa chạy, và `vi.srt` tải từ cloud giống `vi.srt` trong cache (`cmp`).

- [x] 9.3 Nghiệm thu truy cập theo requirement "Truy cập từ mọi nơi chỉ dành cho người được cấp quyền":
  - mở dashboard trên điện thoại qua 4G, chưa đăng nhập: thấy trang đăng nhập Access; đăng nhập bằng OTP thì thấy đủ video, tải được `EN`/`VI`/`JSON` với tên file giống bản local;
  - nhập một email khác: không có mail chứa mã;
  - Preview URL đang tắt;
  - phản hồi `/dashboard` có `X-Robots-Tag`, CSP, `Cache-Control` đúng spec, và tab Network chỉ có request tới `workers.dev` của Worker;
  - dashboard local vẫn như cũ và không có "Đồng bộ lúc".

  Xác minh: kiểm từng mục.

## Workflow follow-up

- Archive change sau khi hoàn tất nhóm 9, tạo main spec `cloud-dashboard`.
- Cập nhật memory `cloud-dashboard-plan` theo trạng thái thực tế.
