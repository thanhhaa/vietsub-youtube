# OpenAI API key cho vietsub

Hướng dẫn thao tác rút từ design D19 (`openspec/changes/add-vietsub-mvp/design.md`).
Key chỉ tồn tại phía server: file `server/.env`, biến `OPENAI_API_KEY` (không tiền tố).
Extension không bao giờ nhận, lưu hay gửi key.

## 1. Khi nào cần key

- Lần gọi trả phí đầu tiên là task 5.5 (`vietsub run` với video thật).
- Trước đó mọi test dùng client mock và key giả `sk-test-not-a-real-key`
  (fixture trong `server/tests/conftest.py`); test không bao giờ đọc `server/.env` thật.
- Chưa cần key thì chưa tạo `server/.env`.

## 2. Tạo `server/.env` an toàn

Tạo file với quyền `600` ngay từ đầu (quyền `644` mặc định cho mọi tài khoản trên máy đọc được):

```bash
(umask 077; touch server/.env)
ls -l server/.env   # phải là -rw-------
```

Sau đó mở bằng editor và thêm dòng:

```
OPENAI_API_KEY=sk-...
```

Hoặc, trong một cửa sổ terminal **riêng** (không phải Claude Code):

```bash
read -rs KEY && printf 'OPENAI_API_KEY=%s\n' "$KEY" >> server/.env && unset KEY
```

`server/.env` đã bị `.gitignore` loại; kiểm tra bằng `git check-ignore server/.env`.
Giới hạn: quyền `600` không chặn được chương trình chạy dưới chính tài khoản của bạn.

## 3. Những điều không làm

- Không dán key vào hội thoại Claude Code.
- Không dùng tiền tố `!` trong Claude Code để thao tác với key — nội dung lệnh và output
  đi vào transcript `~/.claude/projects/...` và được gửi lên server.
- Không gõ `echo 'OPENAI_API_KEY=...'` trong terminal (ghi vào `~/.zsh_history`).
- Không `export OPENAI_API_KEY` trong `~/.zshrc`.
- Không commit `server/.env`; không in key ra log hay thông điệp lỗi.

`.claude/settings.json` có `permissions.deny` cho `Read`/`Edit` mọi `.env` — chỉ chống sơ
suất, không chặn được lệnh Bash.

## 4. Kiểm tra biến môi trường shell

Biến môi trường của shell **thắng** `.env` trong pydantic-settings. Kiểm tra mà không in giá trị:

```bash
printenv OPENAI_API_KEY > /dev/null && echo có || echo không
```

Nếu ra `có`: gỡ dòng `export OPENAI_API_KEY=...` khỏi `~/.zshrc` (hoặc file profile khác),
mở shell mới và kiểm tra lại — để không âm thầm dùng key của project khác.

## 5. Giới hạn chi tiêu

- Tạo key riêng cho một project trên OpenAI dashboard, đặt budget theo tháng cho project đó.
- `VIETSUB_COST_WARN_USD` (mặc định 2.0) chỉ in cảnh báo khi chi phí một video vượt ngưỡng,
  **không** chặn việc gọi API.

## 6. Khi lộ key

1. Revoke key ngay trên OpenAI dashboard.
2. Tạo key mới, ghi vào `server/.env` theo mục 2.
3. Xoá transcript hay lịch sử shell là **không đủ** — nội dung đã được gửi đi.

## 7. Key Google Cloud cho Voice sub

`GOOGLE_TTS_API_KEY` cần cho Voice sub (đọc phụ đề tiếng Việt). Không dùng Voice sub thì không cần key này.
Làm trên <https://console.cloud.google.com>:

1. **Tạo dự án** riêng, vd. `vietsub`, và gắn tài khoản thanh toán (Billing) cho dự án đó. Chưa gắn thì **Kiểm tra** báo
   chưa bật thanh toán.
2. **Bật API**: APIs & Services → Library → tìm "Cloud Text-to-Speech API" → **Enable**. Chờ vài phút cho có hiệu lực.
3. **Tạo key**: APIs & Services → Credentials → Create credentials → **API key**.
4. **Giới hạn key**: mở key vừa tạo → API restrictions → **Restrict key** → chỉ chọn Cloud Text-to-Speech API. Key bị lộ
   thì cũng không gọi được dịch vụ khác của dự án.
5. **Đặt cảnh báo ngân sách**: Billing → Budgets & alerts → Create budget, chọn dự án vừa tạo và số tiền mỗi tháng.
   Ngân sách này chỉ gửi email cảnh báo, **không** tự chặn việc gọi API.

Nhập key ở tab **Dịch vụ AI** của popup, dòng **Google Cloud** → **Lưu** → **Kiểm tra** (chỉ đọc danh sách giọng, không
tạo giọng nào). Hoặc thêm vào `server/.env` theo cách ở mục 2 rồi khởi động lại server:

```
GOOGLE_TTS_API_KEY=...
```

Khi lộ key: xoá key ở trang Credentials, tạo key mới và giới hạn lại như bước 4.
