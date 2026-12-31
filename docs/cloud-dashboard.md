# Dashboard trên Cloudflare

Đưa dashboard vietsub lên Cloudflare để xem danh sách video và tải `en.srt`, `vi.srt`, `cues.json`,
`vi.ogg` (file giọng Việt, nếu đã tạo) từ bất cứ đâu có mạng (máy khác, điện thoại), kể cả khi Mac tắt. Chỉ bạn vào được.

Cách hoạt động:

```
Mac (server vietsub) ──S3 API, token chỉ ghi được 1 bucket──▶ R2 bucket ◀──binding chỉ đọc── Worker (workers.dev)
                                                                                              ▲
                                                               trình duyệt ── Cloudflare Access (chỉ email của bạn)
```

- Server tự đẩy ba file của video và danh sách video lên R2 sau mỗi lần dịch xong, dịch lại câu hay áp lại
  glossary. `vietsub push` đồng bộ lại thủ công.
- Worker chỉ đọc R2, không có route ghi, không có API key nào trên Cloudflare.
- Cloudflare Access chặn mọi người trừ email của bạn; Worker tự kiểm thêm JWT của Access.
- Mọi thứ dùng gói free: R2 10 GB và 1 triệu lần ghi mỗi tháng, Worker 100.000 request/ngày, Zero Trust Free.

Thời gian làm lần đầu: khoảng 20–30 phút. Các bước trên Cloudflare dashboard có thể đổi tên nút theo thời gian;
tài liệu này viết theo giao diện tháng 11/2026.

## 0. Chuẩn bị trên Mac

- Server đã chạy được (`server/README.md`).
- Node ≥ 22.12 cho `wrangler`. Gặp lỗi "Wrangler requires at least Node.js v22.12.0" nghĩa là shell vẫn đang
  dùng Node mặc định (20). Có `fnm` thì cài Node 22 (`fnm install 22`) rồi chọn một trong hai cách:

  - **Nối fnm vào zsh** (làm một lần, nên dùng): thêm dòng sau vào cuối `~/.zshrc` rồi mở terminal mới.

    ```bash
    eval "$(fnm env --use-on-cd --shell zsh)"
    ```

    Từ đó mỗi lần `cd cloud`, fnm đọc `cloud/.node-version` và chuyển sang Node 22; ra khỏi thư mục thì về
    Node mặc định. Kiểm: `cd cloud && node --version` phải ≥ v22.12. Các lệnh `npx wrangler …` trong tài liệu
    này chạy nguyên văn.

  - **Không sửa shell**: thêm `fnm exec --using=22 --` trước mọi lệnh `npm`/`npx` trong `cloud/`, vd.
    `fnm exec --using=22 -- npx wrangler deploy`.

  Lệnh `fnm use` chỉ chạy được khi đã nối fnm vào shell như cách thứ nhất.

## 1. Tài khoản Cloudflare và bucket R2

1. Tạo tài khoản tại <https://dash.cloudflare.com/sign-up> (hoặc dùng tài khoản sẵn có).
2. Vào **Storage & databases → R2 → Overview**. Lần đầu, làm theo bước checkout để bật R2 (gói R2 có hạn mức
   miễn phí hằng tháng; dashboard có thể yêu cầu thêm phương thức thanh toán). Dùng cho phụ đề thì luôn nằm
   trong hạn mức free.
3. Chọn **Create bucket**, đặt tên `vietsub-dashboard`, để mặc định vị trí và storage class, rồi **Create bucket**.

   Đặt tên khác thì sửa `bucket_name` trong `cloud/wrangler.jsonc` cho khớp.

## 2. Token R2 cho Mac

Token này chỉ ghi được vào đúng bucket ở bước 1.

1. Ở **R2 → Overview**, chọn **Manage** ở mục **API Tokens** (hoặc **Manage R2 API Tokens**).
2. Chọn **Create Account API token**.
3. **Permissions**: chọn **Object Read & Write**.
4. **Specify bucket(s)**: chọn **Apply to specific buckets only**, rồi chọn `vietsub-dashboard`.
5. Chọn **Create API Token**.
6. Trang kết quả hiện **Access Key ID**, **Secret Access Key** và endpoint dạng
   `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`. Secret chỉ hiện một lần — chép ngay.
7. Thêm bốn dòng vào `server/.env` (file đã có quyền 600, không commit):

   ```bash
   VIETSUB_R2_ACCOUNT_ID=<ACCOUNT_ID trong endpoint>
   VIETSUB_R2_ACCESS_KEY_ID=<Access Key ID>
   VIETSUB_R2_SECRET_ACCESS_KEY=<Secret Access Key>
   VIETSUB_R2_BUCKET=vietsub-dashboard
   ```

   Kiểm quyền file: `ls -l server/.env` phải ra `-rw-------`.

Đủ bốn biến thì đồng bộ bật. Thiếu một biến thì đồng bộ tắt và `vietsub serve` ghi cảnh báo nêu tên biến thiếu.

## 3. Deploy Worker

```bash
cd cloud
npm install
npm test                       # test chạy không cần mạng
npx wrangler login --use-keyring --scopes account:read user:read workers:write workers_scripts:write
npx wrangler whoami            # kiểm đúng tài khoản và đúng bốn scope (cộng offline_access)
npx wrangler deploy
```

`wrangler deploy` in địa chỉ dạng `https://vietsub-dashboard.<subdomain>.workers.dev`. Lần đầu dùng Workers,
wrangler có thể hỏi để tạo subdomain `workers.dev` cho tài khoản.

Lúc này mở địa chỉ đó sẽ thấy `Forbidden` (403): đúng như thiết kế, vì Worker chưa có cấu hình Access.

### Quyền của `wrangler login`

Gõ `npx wrangler login` không kèm gì thì wrangler xin khoảng 30 scope (D1, Pages, KV, Queues, Workers AI,
Containers, Email, Turnstile…). Dự án này chỉ cần bốn scope:

| Scope | Dùng để |
|---|---|
| `account:read` | đọc thông tin tài khoản, chọn account khi deploy |
| `user:read` | `wrangler whoami`, liệt kê account bạn là thành viên |
| `workers:write` | kiểm bucket R2 `vietsub-dashboard` có tồn tại khi deploy (binding `BUCKET`) |
| `workers_scripts:write` | upload Worker, bật subdomain `workers.dev`, `wrangler secret put`, `wrangler delete` |

- Wrangler tự xin thêm `offline_access` (refresh token) để bạn không phải đăng nhập lại mỗi giờ.
- Trang cấp quyền trên trình duyệt chỉ liệt kê những scope mà lệnh đã xin. Muốn đổi quyền thì chạy lại
  `wrangler login` với `--scopes` khác; nếu trang hiện danh sách dài thì bạn đã quên `--scopes`, chọn **Deny**
  rồi chạy lại.
- `--use-keyring` cất token trong macOS Keychain thay vì file văn bản trong thư mục cấu hình của wrangler.
  Lần đầu macOS có thể hỏi quyền truy cập Keychain.
- Token này chỉ để deploy và đặt secret; server vietsub không dùng nó. Deploy xong mà chưa cần deploy lại thì
  `npx wrangler logout` để thu hồi; lần sau cần thì đăng nhập lại bằng lệnh ở trên.

`wrangler deploy` báo `Authentication error` hoặc thiếu quyền (thường do Cloudflare đổi API) thì thêm scope theo
tên trong thông báo lỗi, hoặc đăng nhập lại bằng `npx wrangler login --use-keyring` (quyền mặc định) cho lần
deploy đó.

## 4. Tạo Zero Trust organization (gói Free)

1. Trên Cloudflare dashboard, chọn **Zero Trust**.
2. Chọn một **team name** (vd. `vietsub-<tên bạn>`). Team domain của bạn sẽ là
   `https://<team name>.cloudflareaccess.com` — ghi lại, dùng ở bước 7.
3. Chọn gói **Zero Trust Free** và nhập thông tin thanh toán. Bước này bắt buộc kể cả với gói Free, nhưng
   Cloudflare không trừ tiền.

Team name xem lại được ở **Zero Trust → Settings**.

## 5. Bật cách đăng nhập: mã OTP qua email và passkey

1. Vào **Zero Trust → Integrations → Identity providers**.
2. **Add new identity provider** → **One-time PIN** → lưu.
3. **Add new identity provider** → **Passkeys**. Có thể bật **Automatically prompt on the login page** để lần sau
   trình duyệt tự hỏi passkey. Lưu.

Organization mới có sẵn **Cloudflare identity provider** (đăng nhập bằng tài khoản Cloudflare); để nguyên hay gỡ
khỏi ứng dụng ở bước 6 đều được, vì policy vẫn chỉ cho email của bạn.

## 6. Bật Cloudflare Access cho Worker

Từ cuối năm 2026, Access của một Worker được bật ở tab **Access** của Worker. Luồng bật nhanh ở đó chỉ có hai
loại policy: **Cloudflare account** và **Email domain**. Không loại nào giới hạn được đúng một email, vì vậy hãy tạo
policy riêng trước rồi chọn lại nó khi bật Access.

1. **Tạo policy chỉ gồm email của bạn**: **Zero Trust → Access controls → Policies → Add a policy**.
   - Policy name: `vietsub-owner`.
   - Action: **Allow**.
   - Include: **chỉ một** rule **Emails** = email của bạn. Không thêm rule nào khác.
   - Session duration: **1 month** (nếu có ô này). Lưu.
2. Vào **Workers & Pages** → `vietsub-dashboard` → tab **Access** → **Protect this Worker behind Access**.
3. Phạm vi: chọn **All traffic**. **Previews only** chỉ chặn preview, còn `workers.dev` vẫn ai cũng vào được.
4. **Authentication policy**: chọn policy có sẵn `vietsub-owner`.

   Nếu không chọn được policy có sẵn, chọn **Cloudflare account** (chỉ thành viên tài khoản Cloudflare của bạn
   vào được), làm tiếp rồi sửa lại ở bước 6.
5. Session duration: **1 month** nếu có ô này. Chọn **Apply Access**.
6. **Kiểm ứng dụng Access vừa tạo**: **Zero Trust → Access controls → Applications** → ứng dụng của Worker
   `vietsub-dashboard` → **Edit**.
   - **Policies**: chỉ còn `vietsub-owner`. Gỡ mọi policy khác mà dashboard tự gắn, kể cả **Cloudflare account**
     từ bước 4.
   - **Login methods**: bật **One-time PIN** và **Passkeys**, hoặc bật **Accept all available identity providers**.
   - **Session Duration**: **1 month**. Lưu.

   Muốn ít phải đăng nhập lại hơn nữa thì đặt thêm global session duration ở
   **Zero Trust → Access controls → Access settings → Set your global session duration** (tối đa 1 tháng).

> **Cảnh báo.** Đừng chọn **Email domain** với `gmail.com` hay bất kỳ tên miền email công cộng nào: làm vậy thì
> **mọi người** có địa chỉ ở tên miền đó đều vào được. Cũng không dùng **Everyone** hay **Login Methods**
> (vd. `Login Methods = One-time PIN`) trong rule Include của policy Allow, vì hai cách đó cũng cho bất kỳ ai có
> email hợp lệ vào được. Worker vẫn kiểm audience của JWT, nhưng một policy quá rộng vẫn cấp được JWT hợp lệ.

Bảo vệ theo Worker sẽ phủ mọi địa chỉ của Worker: `workers.dev`, preview URL và custom domain nếu sau này có thêm.

**Giao diện cũ.** Nếu Worker chưa có tab **Access**, nút bật nằm ở **Settings → Domains & Routes**, dòng
`workers.dev` → **Enable Cloudflare Access**. Sau đó chọn **Manage Cloudflare Access** và sửa policy tự tạo
(`vietsub-dashboard - Production`) thành Include **chỉ một** rule **Emails** = email của bạn, rồi làm tiếp từ bước 6.6.

## 7. Đặt `TEAM_DOMAIN` và `POLICY_AUD` cho Worker

1. Lấy AUD tag: **Zero Trust → Access controls → Applications** → **Edit** ứng dụng của Worker ở bước 6 →
   **Additional settings** → chép **Application Audience (AUD) Tag**. Tag không đổi trừ khi xoá và tạo lại ứng dụng.
2. Trong `cloud/`:

   ```bash
   npx wrangler secret put TEAM_DOMAIN    # nhập: https://<team name>.cloudflareaccess.com  (không có / cuối)
   npx wrangler secret put POLICY_AUD     # nhập: AUD tag vừa chép
   ```

   Mỗi lệnh tự deploy một phiên bản mới của Worker.

## 8. Kiểm Preview URL đang tắt

Vào **Workers & Pages → vietsub-dashboard → Settings → Domains & Routes**: **Preview URLs** phải đang tắt
(`cloud/wrangler.jsonc` có `"preview_urls": false`, mỗi lần deploy giữ nguyên). Không bật lại: preview URL là
địa chỉ khác, không thuộc ứng dụng Access ở bước 6.

## 9. Đẩy dữ liệu lần đầu

Khởi động lại server để nạp `.env` mới, rồi đồng bộ mọi video đã dịch:

```bash
cd server
uv run vietsub push --all       # in "Đã đồng bộ N video", N = số video có cues.json; $0
```

Kiểm trên Cloudflare dashboard: **R2 → vietsub-dashboard → Objects** có `index.json` và `videos/<id>/` cho từng video.

Từ giờ server tự đồng bộ sau mỗi lần dịch xong, dịch lại câu hay áp lại glossary. Đẩy thất bại (mất mạng, token
sai…) chỉ ghi cảnh báo vào log của `vietsub serve`; chạy lại `vietsub push <id>` hoặc `--all` khi cần.

## 10. Mở dashboard

Mở `https://vietsub-dashboard.<subdomain>.workers.dev/dashboard` (trên điện thoại cũng được):

1. Trang đăng nhập Access hiện ra. Nhập email của bạn → **Send login code** → nhập mã nhận qua email (hết hạn
   sau 10 phút). Hoặc dùng passkey nếu đã đăng ký.
2. Dashboard hiện đủ video, dòng tổng có "Đồng bộ lúc …" (thời điểm danh sách được đẩy lên lần cuối).
3. Link `EN` / `VI` / `JSON` (và `Audio` khi video có file giọng) tải file với tên giống khi tải từ dashboard local.

Dashboard trên cloud là ảnh chụp lúc đồng bộ: không có trạng thái "Đang dịch", video dịch dở hiện "Dở dang".
Muốn dịch, dịch lại hay sửa glossary thì vẫn dùng extension hoặc CLI trên Mac.

Nhập một email khác vào trang đăng nhập: Access vẫn báo "đã gửi mã" (để không lộ email nào được phép) nhưng không
có email nào được gửi tới địa chỉ đó.

## Sự cố thường gặp

- **`Forbidden` sau khi đã đăng nhập Access**: kiểm `TEAM_DOMAIN` (đúng `https://<team>.cloudflareaccess.com`)
  và `POLICY_AUD` (đúng AUD tag của ứng dụng bảo vệ `workers.dev`), đặt lại bằng `npx wrangler secret put`.
  `npx wrangler secret list` phải in đúng hai **tên** `TEAM_DOMAIN` và `POLICY_AUD`. Nếu thấy tên là một URL hay
  chuỗi hex thì giá trị đã bị gõ vào chỗ tên: chạy lại `secret put` với đúng tên (giá trị nhập ở dấu nhắc
  "Enter a secret value"), rồi `npx wrangler secret delete <tên sai>`.
- **`vietsub push` báo đồng bộ đang tắt**: thiếu biến `VIETSUB_R2_*` trong `server/.env`; lệnh in tên biến thiếu.
- **`vietsub push` báo `AccessDenied` / `InvalidAccessKeyId`**: token sai, đã bị thu hồi, hoặc không có quyền
  trên bucket trong `VIETSUB_R2_BUCKET`. Tạo token mới (bước 2).
- **R2 từ chối vì checksum** (lỗi nhắc tới `checksum`, `x-amz-checksum` hoặc `NotImplemented`): bản `botocore`
  mới tự gửi header checksum. Cần tạo client với `request_checksum_calculation="when_required"` và
  `response_checksum_validation="when_required"` trong `server/vietsub/cloud.py` (rủi ro đã ghi trong design).
- **"This One-Time PIN has already been used"**: phần mềm quét mail đã mở link trong mail.
  Chọn **Request new code**, hoặc đăng ký passkey để không cần mã.
- **Sửa `dashboard.html` mà trang trên cloud không đổi**: trang được đóng gói lúc deploy — xem
  [Deploy lại khi trang hoặc Worker đổi](#deploy-lại-khi-trang-hoặc-worker-đổi).
- **"Wrangler requires at least Node.js v22.12.0"**: shell đang dùng Node 20; xem bước 0.
- **`wrangler` đòi đăng nhập lại**: đã `wrangler logout` hoặc token hết hạn; chạy lại lệnh `wrangler login` ở
  bước 3.

## Bảo trì

### Deploy lại khi trang hoặc Worker đổi

Cần làm sau khi `main` có thay đổi ở `server/vietsub/static/dashboard.html` hoặc `cloud/`. Dữ liệu trên R2, Access
và hai secret (`TEAM_DOMAIN`, `POLICY_AUD`) giữ nguyên, không phải đặt lại.

1. Lấy code mới, từ thư mục gốc của repo, đang ở nhánh `main`:

   ```bash
   git pull --ff-only
   cd cloud
   npm ci
   npm test
   ```

2. Kiểm đăng nhập. Lệnh dưới phải in đúng tài khoản; nếu báo chưa đăng nhập thì chạy lại `wrangler login` ở bước 3:

   ```bash
   npx wrangler whoami
   ```

3. Đóng gói thử, rồi deploy:

   ```bash
   npx wrangler deploy --dry-run --outdir .wrangler/dry-run
   npx wrangler deploy
   ```

4. Mở `https://vietsub-dashboard.<subdomain>.workers.dev/dashboard`, đăng nhập Access rồi kiểm với DevTools, tab Network:
   - Danh sách video hiện đủ, mỗi video có ảnh thumbnail.
   - Phản hồi `/dashboard` có `Content-Security-Policy` chứa `img-src 'self' https://i.ytimg.com`.
   - Request chỉ tới địa chỉ của Worker và `https://i.ytimg.com`; request ảnh không có header `Referer`.
     Request tới `cloudflareaccess.com` lúc đăng nhập là của Access, không phải của trang.
   - Mở cùng địa chỉ trong cửa sổ ẩn danh vẫn thấy trang đăng nhập Access, không thấy dashboard.

Bản mới có lỗi thì quay về bản trước: `npx wrangler deployments list` để xem các lần deploy, rồi
`npx wrangler rollback`. Lệnh này không đổi dữ liệu trên R2.

### Token R2 bị lộ

1. **R2 → Manage API Tokens**: xoá (hoặc roll) token cũ ngay.
2. Tạo token mới như bước 2, sửa `VIETSUB_R2_ACCESS_KEY_ID` và `VIETSUB_R2_SECRET_ACCESS_KEY` trong `server/.env`.
3. Khởi động lại server. Nếu nghi dữ liệu trên R2 đã bị sửa: `uv run vietsub push --all` ghi lại toàn bộ từ cache.

Token chỉ có quyền trên một bucket chứa phụ đề, nên phạm vi ảnh hưởng chỉ là dữ liệu đó.

### Xoá video trên cloud

Server và `vietsub push` không bao giờ xoá gì trên R2. Video xoá khỏi cache local sẽ biến khỏi danh sách ở lần đồng
bộ sau, nhưng file vẫn còn trên R2. Muốn xoá hẳn: **R2 → vietsub-dashboard → Objects** → chọn thư mục
`videos/<id>/` → xoá.

### Gỡ bỏ (rollback)

- Ngừng đồng bộ: xoá bốn dòng `VIETSUB_R2_*` khỏi `server/.env` rồi khởi động lại server. Không có gì trên Mac
  phụ thuộc vào cloud.
- Gỡ trang: tắt route `workers.dev` ở **Settings → Domains & Routes**, hoặc `cd cloud && npx wrangler delete`.
- Xoá dữ liệu: xoá bucket `vietsub-dashboard` trên R2, xoá token ở **Manage API Tokens**, xoá ứng dụng Access.
