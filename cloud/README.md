# vietsub — cloud

Worker chỉ đọc trên Cloudflare, phục vụ dashboard vietsub từ bucket R2 để xem danh sách video và tải
`en.srt` / `vi.srt` / `cues.json` / `vi.ogg` ở mọi nơi, kể cả khi Mac tắt (change `add-cloud-dashboard`).
Mac là nơi duy nhất ghi vào R2 (`vietsub push` và tự đồng bộ của server); Worker không có route ghi.

Hướng dẫn thiết lập từ đầu (R2, token, deploy, Cloudflare Access): [`docs/cloud-dashboard.md`](../docs/cloud-dashboard.md).

## Cấu trúc

```
cloud/
  package.json          jose (kiểm JWT), wrangler (deploy); script test/deploy/dry-run
  wrangler.jsonc        workers_dev: true, preview_urls: false, binding R2 BUCKET, rule *.html → Text
  .node-version         22 (wrangler cần Node ≥ 22.12; fnm nối vào shell thì tự chuyển)
  src/index.js          entry: đóng gói server/vietsub/static/dashboard.html (một bản HTML duy nhất)
  src/worker.js         route, header, verifyAccess (JWT của Access) — chạy được trong node --test
  tests/worker.test.js  node --test, R2 giả và khoá RSA tự tạo, không gọi mạng
```

Route (mọi request phải có JWT Access hợp lệ, nếu không trả 403):

| Route | Phản hồi |
|---|---|
| `GET /` | 302 tới `/dashboard` |
| `GET /dashboard` | `dashboard.html` của server, cùng CSP với dashboard local |
| `GET /videos` | `index.json` trên R2; chưa đồng bộ lần nào thì danh sách rỗng |
| `GET /videos/{id}/files/{name}` | `videos/<id>/<name>` trên R2; `name` chỉ là `en.srt`, `vi.srt`, `cues.json`, `vi.ogg` |

`vi.ogg` là file giọng Việt, chỉ có với video đã tạo file giọng từ extension: server đẩy lên ngay sau khi tạo xong, và
`vietsub push` đẩy lại khi file còn khớp bản dịch. Dung lượng khoảng 4 MB cho video 17 phút, 17 MB cho video 72 phút,
tính vào dung lượng lưu trữ của R2. Bản dịch đổi, hoặc bản mới chưa đẩy được, thì danh sách bỏ link `Giọng`, còn object cũ vẫn nằm trên R2.
Worker deploy trước khi có `vi.ogg` trả 404 cho file này: phải deploy lại.

`HEAD` như `GET` nhưng không có body; phương thức khác 405; đường dẫn khác 404. Mọi phản hồi có
`X-Robots-Tag: noindex`.

## Lệnh

Cần Node ≥ 22.12. `.node-version` chỉ có tác dụng khi fnm đã nối vào shell: thêm
`eval "$(fnm env --use-on-cd --shell zsh)"` vào `~/.zshrc` rồi mở terminal mới, từ đó `cd cloud` tự chuyển sang
Node 22. Không muốn sửa shell thì thêm `fnm exec --using=22 --` trước mỗi lệnh `npm`/`npx` bên dưới.

```bash
cd cloud
npm install
node --test                 # hoặc: npm test
npx wrangler deploy --dry-run --outdir .wrangler/dry-run   # đóng gói thử, không cần đăng nhập
npx wrangler login --use-keyring --scopes account:read user:read workers:write workers_scripts:write
                            # một lần, mở trình duyệt; chỉ xin 4 scope cần thiết, token cất trong Keychain
npx wrangler deploy         # deploy lên <name>.<subdomain>.workers.dev
```

`dashboard.html` và CSP (trong `src/worker.js`) được đóng gói lúc deploy: sửa một trong hai thì phải deploy lại, chưa
deploy thì dashboard cloud giữ bản cũ. Các bước deploy lại, kiểm tra và quay về bản trước:
[`docs/cloud-dashboard.md`](../docs/cloud-dashboard.md#deploy-lại-khi-trang-hoặc-worker-đổi).

Ảnh thumbnail do trình duyệt tải thẳng từ Google, không qua Worker: xem mục "Dashboard" trong
[`server/README.md`](../server/README.md#7-dashboard).

Vì sao chỉ bốn scope và xử lý khi deploy báo thiếu quyền: xem mục "Quyền của `wrangler login`" trong
[`docs/cloud-dashboard.md`](../docs/cloud-dashboard.md).

## Secret của Worker

Không có giá trị nào gắn với tài khoản nằm trong repo. Đặt bằng `wrangler secret put` (mỗi lệnh tạo và
deploy một phiên bản mới):

| Secret | Giá trị |
|---|---|
| `TEAM_DOMAIN` | `https://<team>.cloudflareaccess.com` (team domain của Zero Trust, không có `/` cuối) |
| `POLICY_AUD` | Application Audience (AUD) Tag của ứng dụng Access bảo vệ `workers.dev` |

```bash
npx wrangler secret put TEAM_DOMAIN
npx wrangler secret put POLICY_AUD
```

Thiếu một trong hai thì Worker từ chối mọi request (403), kể cả khi đã đăng nhập Access.
