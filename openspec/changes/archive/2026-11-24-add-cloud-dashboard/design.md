# Design

## Context

Lý do thay đổi xem ở proposal.md, mục Why. Hành vi cần đạt xem ở `specs/cloud-dashboard/spec.md`. Hiện trạng code liên quan:

- `library.py`: `list_videos(settings, active=...)` dựng `VideoLibrary` (danh sách video và `totals`) từ cache. Hàm chỉ đọc, và `active` được truyền từ ngoài vào (D78, D79).
- `api.py`: `download_filename`, `content_disposition`, `DOWNLOAD_MEDIA_TYPES` và `DASHBOARD_CSP` nằm trong module API. `GET /videos/{id}/files/{name}` đọc nội dung qua `export.file_bytes` (D84).
- `pipeline.write_outputs` là điểm ghi kết quả duy nhất, có ba nơi gọi: `PipelineRunner._step_cues`, `reglossary()` và luồng dịch lại trong `review_actions.py`. Thứ tự lưu `meta.json` quanh lời gọi này khác nhau giữa ba nơi:
  - `_step_cues` gọi `write_outputs` **trước** `_mark_ran("cues")`, tức là trước khi khoá của bước `cues` được lưu vào meta;
  - `review_actions` gọi `write_outputs` **trước** `cache.save_meta(meta)`;
  - `reglossary()` lưu meta trước rồi mới gọi `write_outputs`.
- `export_video` là tiền lệ cho kiểu "ghi ra ngoài, lỗi chỉ cảnh báo" (add-export-dir D53). Lệnh `vietsub export [--all]` là tiền lệ cho lệnh đồng bộ lại.
- `dashboard.html` gọi `fetch("/videos")` và tạo link `/videos/{id}/files/{name}` bằng đường dẫn tương đối, nên chạy được trên bất kỳ origin nào phục vụ cùng ba route.
- Extension test bằng `node --test`, server test bằng `uv run pytest`. Không test nào gọi mạng thật.

Ràng buộc từ Cloudflare gói free (tra tài liệu ngày 24/11/2026):
- Worker: 100.000 request/ngày. Vượt mức thì trả lỗi 1027, không tính tiền.
- R2: 10 GB, 1 triệu thao tác ghi và 10 triệu thao tác đọc mỗi tháng, egress miễn phí.
- Access: bật bằng một nút cho `workers.dev`. Tài liệu khuyến nghị Worker tự kiểm JWT trong header `Cf-Access-Jwt-Assertion`.
- Không có WAF custom rules cho `workers.dev`.

## Goals / Non-Goals

**Goals:**

- Dữ liệu trên cloud được tính bằng đúng code của dashboard local (`list_videos`, `file_bytes`, hàm tên file), không có bản sao logic nào bằng JS.
- Worker nhỏ và chỉ đọc. Không có secret nào ghi được R2 nằm trên Cloudflare.
- Không request nào tới được dữ liệu nếu không đi qua Access, kể cả khi Access bị tắt nhầm.
- Không test nào gọi Cloudflare thật.

**Non-Goals:**

- Đồng bộ hai chiều, hay phát hiện khác biệt giữa local và cloud.
- Tối ưu số lần ghi. Mỗi lần đồng bộ ghi 4 object, rất xa giới hạn free.

## Decisions

### D85. Mac ghi thẳng vào R2 qua S3 API bằng token chỉ có quyền trên một bucket

Server dùng token R2 loại "Object Read & Write", giới hạn trong đúng bucket của dashboard. Token nằm trong `server/.env`. Worker chỉ có binding đọc bucket và không có route ghi. Phương án này được chọn ngày 24/11/2026.

- Phương án thay thế: endpoint ghi trên Worker, bảo vệ bằng token riêng. Bị loại vì Worker sẽ có đường ghi mở ra internet, thêm một secret trên Cloudflare, và thêm mã xác thực phải viết.
- Phương án thay thế: gọi `wrangler r2 object put` bằng subprocess. Bị loại vì server phải phụ thuộc Node, và `wrangler login` cấp token OAuth có quyền rộng trên cả tài khoản.

### D86. Dùng `boto3` với endpoint R2

Client S3 được tạo với `endpoint_url=https://<account_id>.r2.cloudflarestorage.com`, `region_name="auto"` và credentials truyền tường minh, để `boto3` không tự đọc `~/.aws` hay biến `AWS_*`. Giới hạn thời gian: connect 10 giây, read 10 giây, tối đa 1 lần thử lại (chế độ retry `standard`, tức tối đa 2 lần gửi). Một lệnh ghi thất bại chờ tối đa khoảng (10 + 10) × 2 = 40 giây, cộng thời gian chờ ngắn giữa hai lần gửi. Lệnh ghi đầu tiên thất bại sẽ dừng cả lần đồng bộ, nên khi mất mạng hoặc R2 không phản hồi, job chỉ chậm thêm khoảng 40 giây. Giới hạn read tính cho mỗi lần chờ dữ liệu, không phải tổng thời gian một lệnh ghi. Vì vậy khi mạng rất chậm nhưng vẫn gửi được từng chút, một lần đồng bộ có thể lâu hơn; với 4 file tổng khoảng 300 KB thì trường hợp này hiếm. Đã cân nhắc chạy đồng bộ trong thread và chỉ chờ tối đa 60 giây: cách đó bảo đảm trần tuyệt đối, nhưng một lần ghi bị treo có thể ghi đè `index.json` mới hơn bằng bản cũ, và code phức tạp hơn, nên không chọn. `boto3` được import lười trong `cloud.py`, nên khi đồng bộ tắt thì không phải tải module này.

- Phương án thay thế: tự ký SigV4 bằng `urllib`. Bị loại vì dễ sai, phải tự bảo trì, trong khi tài liệu R2 dùng `boto3` làm ví dụ chính.
- Phương án thay thế: đặt tên biến theo chuẩn `AWS_ACCESS_KEY_ID`... Bị loại vì dễ đụng công cụ AWS khác trên máy, và `boto3` tự đọc các biến đó ngoài ý muốn.

### D87. Module `cloud.py` với giao diện `ObjectStore` nhỏ

`cloud.py` gồm:

- `ObjectStore` (Protocol): `put(key, data, *, content_type, content_disposition=None)`;
- `R2Store`: bọc client `boto3`, map tham số sang `put_object(Bucket, Key, Body, ContentType, ContentDisposition)`;
- `cloud_store(settings) -> ObjectStore | None`: trả `None` khi đồng bộ tắt;
- `missing_cloud_settings(settings) -> list[str]`: tên biến còn thiếu khi cấu hình chỉ có một phần;
- `sync_video(settings, video_id, store) -> bool`: đẩy ba file, rồi ghi danh sách;
- `sync_index(settings, store) -> None`: chỉ ghi danh sách;
- `sync_after_write(settings, video_id) -> None`: hàm các luồng gọi. Hàm tự lấy store, đồng bộ tắt thì không làm gì, và bắt mọi `Exception` để chỉ `log.warning` kèm video và lý do. Thông điệp lỗi không bao giờ chứa secret, vì secret chỉ nằm trong `SecretStr` và client.

Test dùng `FakeStore` ghi lại các lần `put`. Riêng `R2Store` có một test dùng `botocore.stub.Stubber` để kiểm tham số gửi đi, không gọi mạng.

- Phương án thay thế: gọi `boto3` trực tiếp trong các hàm đồng bộ. Bị loại vì test phải mock sâu vào `boto3`, và logic dựng nội dung khó test riêng.

### D88. Đồng bộ chạy sau lần lưu meta cuối cùng của mỗi luồng, không chạy trong `write_outputs`

Ba điểm gọi `sync_after_write(settings, video_id)`:

1. `PipelineRunner.run()`: sau khi `_step_cues` xong (lúc đó `_mark_ran("cues")` đã lưu meta), trước khi trả `PipelineResult`. Điểm này phủ cả job từ extension lẫn `vietsub run`.
2. `reglossary()`: sau `write_outputs`. Meta đã được lưu trước đó.
3. Luồng dịch lại trong `review_actions.py`: sau `cache.save_meta(meta)`, trước khi ném lại lỗi dịch nếu có, vì kết quả đã được ghi vào cache.

Nếu gọi trong `write_outputs` như `export_video`, danh sách trên cloud sẽ tính `stale_from` từ meta chưa có khoá `cues` mới (báo nhầm là kết quả cũ), và `review_open` của luồng dịch lại sẽ là giá trị cũ.

- Phương án thay thế: gọi trong `write_outputs`. Bị loại vì lý do ở trên.
- Phương án thay thế: gọi khi `JobManager` đánh dấu job xong. Bị loại vì bỏ sót `vietsub run` và `vietsub reglossary` từ CLI.

### D89. Bố cục object trên R2 và header tải về tính sẵn trên Mac

```
index.json                      danh sách video + synced_at
videos/<video_id>/en.srt        Content-Type, Content-Disposition lưu kèm object
videos/<video_id>/vi.srt
videos/<video_id>/cues.json
```

`download_filename`, `content_disposition` và `DOWNLOAD_MEDIA_TYPES` chuyển từ `api.py` sang module mới `vietsub/downloads.py`, cho cả `api.py` và `cloud.py` dùng. `api.py` import lại các tên đó, nên hành vi endpoint không đổi. Nội dung file lấy qua `export.file_bytes`, nên cache thiếu `.srt` vẫn đồng bộ được. Worker chép header từ HTTP metadata của object (`writeHttpMetadata`).

- Phương án thay thế: Worker tự tính tên file. Bị loại vì phải chép cách `sanitize_filename` của yt-dlp sang JS, và hai bản sẽ lệch nhau.

### D90. `index.json` được dựng lại toàn bộ từ cache mỗi lần ghi, sau khi file đã lên xong

`sync_index` gọi `list_videos(settings, active=lambda _: False)`, thêm `synced_at = datetime.now().astimezone()`, rồi ghi `index.json`. Trong `sync_video`, ba file được ghi trước, danh sách ghi sau, nên danh sách không bao giờ trỏ tới file chưa có. `vietsub push --all` ghi file của mọi video có `cues.json`, rồi ghi danh sách một lần ở cuối.

Mac là nơi duy nhất ghi. Hai lần ghi chồng nhau (job xong đúng lúc đang chạy `push`) đều dựng từ cùng cache trên đĩa, nên lần nào ghi sau cũng cho kết quả đúng. `active` luôn `False` vì danh sách là ảnh chụp: một video đang dịch dở hiện là "Dở dang".

- Phương án thay thế: mỗi video một `summary.json`, Worker gọi `list()` rồi đọc từng file. Bị loại vì mỗi lần mở trang tốn N+1 thao tác đọc, chậm hơn, và Worker phải tự tính `totals` và thứ tự sắp xếp.
- Phương án thay thế: chỉ cập nhật mục của video vừa đổi trong `index.json`. Bị loại vì phải đọc rồi sửa object trên R2, có thể ghi đè lẫn nhau, và không tự sửa được khi danh sách đã lệch.

### D91. Worker JavaScript trong `cloud/`; `dashboard.html` được đóng gói từ chính file của server

```
cloud/
  package.json        devDependencies: wrangler; dependencies: jose
  wrangler.jsonc      main, compatibility_date, workers_dev: true, preview_urls: false,
                      r2_buckets: [{binding: "BUCKET", bucket_name}], rules: *.html -> Text
  src/worker.js       export default { fetch } + các hàm thuần để test
  tests/worker.test.js  node --test
```

`worker.js` dùng `import dashboardHtml from "../../server/vietsub/static/dashboard.html"` (module dạng Text, wrangler đóng gói lúc deploy). Như vậy chỉ có một bản HTML. Khi `dashboard.html` đổi thì deploy lại Worker. Trong test Node, HTML được đọc bằng `fs` và truyền vào handler, nên test không phụ thuộc bước đóng gói.

- Phương án thay thế: mỗi lần `push`, Mac đẩy cả `dashboard.html` lên R2. Bị loại vì trang có thể lệch phiên bản với route của Worker, và trang được phục vụ từ dữ liệu ghi được.
- Phương án thay thế: Workers Static Assets. Bị loại vì request tới asset không đi qua Worker, nên không kiểm được JWT ở tầng hai và phải đặt header qua file `_headers` riêng.
- Phương án thay thế: Python Worker chạy FastAPI. Bị loại vì không tái dùng được code server (code đó phụ thuộc filesystem và yt-dlp), và khởi động chậm hơn.

### D92. Worker tự kiểm JWT của Access bằng `jose` và từ chối khi thiếu cấu hình

`verifyAccess(request, env, jwks)` đọc header `Cf-Access-Jwt-Assertion` và gọi `jwtVerify(token, jwks, {issuer: env.TEAM_DOMAIN, audience: env.POLICY_AUD})`. `jwks` mặc định là `createRemoteJWKSet(new URL(env.TEAM_DOMAIN + "/cdn-cgi/access/certs"))`, tạo một lần cho mỗi isolate. Thiếu `TEAM_DOMAIN` hoặc `POLICY_AUD`, thiếu header, hoặc kiểm tra thất bại thì trả 403 với body chữ ngắn. Bước kiểm tra chạy trước mọi route, kể cả 404 và 405.

`TEAM_DOMAIN` và `POLICY_AUD` đặt bằng `wrangler secret put`. Đây không phải bí mật, nhưng gắn với tài khoản, nên không đưa vào `wrangler.jsonc` trong repo. Test tạo cặp khoá RSA bằng `jose` và dùng `createLocalJWKSet`, nên không gọi mạng.

- Phương án thay thế: chỉ dựa vào Access, không kiểm trong Worker. Bị loại vì nếu Access bị tắt nhầm hoặc policy bị sửa thành `Everyone`, dữ liệu lộ ngay. Tài liệu Cloudflare cũng khuyến nghị kiểm JWT.
- Phương án thay thế: tự kiểm RS256 bằng WebCrypto. Bị loại vì phải tự xử lý JWKS, `kid`, `exp`/`nbf`, dễ sai hơn một thư viện chuyên dụng.

### D93. Route, header và trường hợp chưa có dữ liệu

- `GET|HEAD /`: 302 tới `/dashboard`.
- `/dashboard`: HTML với `Content-Security-Policy` (hằng số giống `DASHBOARD_CSP`), `Cache-Control: private, no-cache`.
- `/videos`: body của `index.json`, `Content-Type: application/json`, `Cache-Control: private, no-cache`. Chưa có `index.json` thì trả `{"videos": [], "totals": {"count": 0, "duration": 0, "cost_usd": 0}}`.
- `/videos/{id}/files/{name}`: kiểm `id` theo `^[A-Za-z0-9_-]{11}$` (cùng quy tắc với `ids.py`), sai thì 422. `name` thuộc danh sách cố định, sai thì 404. Key được dựng từ hai giá trị đã kiểm, nên không đọc được object nào khác.
- Phương thức khác `GET`/`HEAD` trả 405, đường dẫn khác trả 404.
- Mọi phản hồi, kể cả 403, có `X-Robots-Tag: noindex`.

Một test Python đọc `cloud/src/worker.js` và kiểm chuỗi `DASHBOARD_CSP` có trong đó, để hai nơi không lệch nhau.

- Phương án thay thế: trả 404 khi chưa có `index.json`. Bị loại vì trang sẽ hiện lỗi, trong khi "chưa có video" mới đúng với tình trạng thật.

### D94. Dashboard hiện "Đồng bộ lúc …" ở dòng tổng khi có `synced_at`

`dashboard.html` đọc `data.synced_at`. Có giá trị thì thêm một đoạn "· Đồng bộ lúc dd/mm HH:MM" vào dòng tổng, dùng lại hàm định dạng ngày của cột cập nhật. Server local không trả trường này, nên trang local không đổi.

- Phương án thay thế: một banner riêng phía trên bảng. Bị loại vì chiếm chỗ trên màn hình hẹp; dòng tổng đã là nơi đặt thông tin chung.

### D95. Bốn biến cấu hình; cấu hình thiếu thì coi như tắt và cảnh báo

`Settings` thêm `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key: SecretStr | None` và `r2_bucket` (biến môi trường `VIETSUB_R2_*`, rỗng thì là `None`). Có đủ bốn giá trị thì bật. Không có giá trị nào thì tắt. Có một phần thì tắt và cảnh báo khi `vietsub serve` khởi động. `vietsub push` khi tắt in ra các biến cần đặt.

- Phương án thay thế: có thêm cờ `VIETSUB_CLOUD_SYNC=true` riêng. Bị loại vì có đủ bốn giá trị đã đủ thể hiện ý định bật; thêm cờ chỉ thêm một cách cấu hình sai.

## Risks / Trade-offs

- [`botocore` bản mới tự gửi header checksum mà R2 có thể không chấp nhận] → Task deploy có bước đẩy thật một video và kiểm tra. Nếu bị từ chối, tạo client với `request_checksum_calculation="when_required"` và `response_checksum_validation="when_required"`.
- [Token R2 bị lộ cho phép ghi đè hoặc xoá dữ liệu trong bucket] → Token chỉ có quyền trên một bucket, `server/.env` có quyền 600 và không commit. Dữ liệu chỉ là phụ đề, `vietsub push --all` dựng lại được toàn bộ. Hướng dẫn có bước thu hồi và tạo lại token.
- [Policy Access bị cấu hình quá rộng (`Everyone`, `Login Methods`)] → Worker vẫn kiểm audience của đúng ứng dụng Access, nhưng một policy rộng vẫn cấp JWT hợp lệ. Hướng dẫn và task nghiệm thu kiểm tra policy chỉ có `Emails = <email được cấp quyền>`, và thử đăng nhập bằng email khác.
- [`wrangler login` cấp token OAuth có quyền rộng trên Mac] → Chỉ dùng để deploy. Server không dùng token này (D85).
- [Đồng bộ chạy đồng bộ trong luồng job, có thể làm job kết thúc chậm thêm khoảng 40 giây khi mất mạng, lâu hơn nếu mạng rất chậm] → Giới hạn thời gian và dừng ở lệnh ghi lỗi đầu tiên (D86). Bình thường 4 lệnh ghi với tổng khoảng 300 KB chỉ mất vài giây, nhỏ so với job dịch nhiều phút.
- [Cloud lệch với local khi đồng bộ thất bại, hoặc sau khi đổi code làm `stale_from` khác] → Trang hiện `synced_at`, và `vietsub push --all` sửa toàn bộ.
- [Video đã xoá khỏi cache vẫn còn file trên R2] → Đây là chủ ý (spec "Không xoá dữ liệu trên cloud"). Muốn xoá thì xoá tay trên Cloudflare dashboard. Hướng dẫn có ghi điều này.
- [Phần mềm quét mail mở link làm mã OTP thành "đã dùng"] → Dùng passkey sau lần đăng nhập đầu, hoặc bấm "Request new code".
- [Zero Trust Free đòi nhập thông tin thanh toán khi tạo organization] → Ghi rõ trong hướng dẫn. Cloudflare không trừ tiền gói Free.

## Migration Plan

1. Cài phụ thuộc: `uv sync` (thêm `boto3`), `cd cloud && npm install`.
2. Trên Cloudflare (chi tiết trong `docs/cloud-dashboard.md`): tạo bucket R2, tạo token R2 chỉ có quyền trên bucket đó, rồi ghi bốn biến `VIETSUB_R2_*` vào `server/.env`.
3. `cd cloud && npx wrangler login && npx wrangler deploy`. Bật Access cho `workers.dev`, sửa policy chỉ còn email được cấp quyền, bật OTP và passkey, đặt session 1 tháng. Đặt `TEAM_DOMAIN` và `POLICY_AUD` bằng `wrangler secret put`.
4. Khởi động lại server, chạy `vietsub push --all` cho các video đã có.

Rollback: xoá bốn biến `VIETSUB_R2_*` thì server ngừng đồng bộ. Tắt route `workers.dev` hoặc `npx wrangler delete` thì gỡ trang. Không có gì trên Mac phụ thuộc vào cloud.
