# API key cho vietsub

Có hai chỗ đặt key OpenAI, Deepgram, Rev.ai, AssemblyAI và Google Cloud. Nếu có cả hai, server dùng key trong kho key.

1. **Kho key của hệ điều hành** (khuyên dùng), nhập qua popup của extension: mục 2.
2. **File `server/.env`**, chữ thường trên đĩa: mục 3.

Bối cảnh thiết kế: D19 của [`add-vietsub-mvp`](../openspec/changes/archive/2026-11-13-add-vietsub-mvp/design.md), D108 và D124
của [`remove-glossary-add-word-lookup`](../openspec/changes/archive/2026-11-28-remove-glossary-add-word-lookup/design.md),
D138–D141 của [`add-cross-platform-key-store`](../openspec/changes/archive/2026-12-23-add-cross-platform-key-store/design.md).

## 1. Khi nào cần key

- Dịch video, tra từ và chép lời video không có phụ đề cần key thật và tốn phí.
- Test không cần key: dùng client giả và key giả `sk-test-not-a-real-key` (`server/tests/conftest.py`), không bao giờ đọc
  `server/.env` thật.

## 2. Nhập key qua popup (khuyên dùng)

Cần `VIETSUB_EXTENSION_ID` trong `server/.env` (không phải bí mật; tab **Dịch vụ AI** hiện đúng dòng cần thêm), rồi khởi động
lại server. Mở popup → tab **Dịch vụ AI** → dán key → **Lưu** → **Kiểm tra**.

Key đi như sau:

1. Popup lấy public key của server và mã hoá key ngay trong popup (AES-GCM 256, khoá AES bọc bằng RSA-OAEP), rồi xoá ô nhập.
2. Extension gửi bản đã mã hoá tới server trên `127.0.0.1`. Extension không lưu key ở đâu cả.
3. Server giải mã trong bộ nhớ và cất vào kho key: macOS Keychain, Windows Credential Manager, hoặc Secret Service/KWallet trên
   Linux. Không có kho nào thì server không lưu key; khi đó dùng mục 3.
4. Server không bao giờ trả lại key, chỉ trả dạng che (tối đa 6 ký tự đầu + `****`).

Mỗi kho bảo vệ key trước chương trình khác ở mức khác nhau: xem [Rủi ro khi lưu key](../README.md#rủi-ro-khi-lưu-key).

## 3. Đặt key trong `server/.env`

Tên biến: `OPENAI_API_KEY`, `DEEPGRAM_API_KEY`, `REVAI_ACCESS_TOKEN`, `ASSEMBLYAI_API_KEY`,
`GOOGLE_TTS_API_KEY` (không có tiền tố `VIETSUB_`).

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

## 4. Những điều không làm

- Không dán key vào hội thoại Claude Code.
- Không dùng tiền tố `!` trong Claude Code để thao tác với key — nội dung lệnh và output
  đi vào transcript `~/.claude/projects/...` và được gửi lên server.
- Không gõ `echo 'OPENAI_API_KEY=...'` trong terminal (ghi vào `~/.zsh_history`).
- Không `export OPENAI_API_KEY` trong `~/.zshrc`.
- Không commit `server/.env`; không in key ra log hay thông điệp lỗi.

`.claude/settings.json` có `permissions.deny` cho `Read`/`Edit` mọi `.env` — chỉ chống sơ
suất, không chặn được lệnh Bash.

## 5. Kiểm tra biến môi trường shell

Biến môi trường của shell **thắng** `.env` trong pydantic-settings. Kiểm tra mà không in giá trị:

```bash
printenv OPENAI_API_KEY > /dev/null && echo có || echo không
```

Nếu ra `có`: gỡ dòng `export OPENAI_API_KEY=...` khỏi `~/.zshrc` (hoặc file profile khác),
mở shell mới và kiểm tra lại — để không âm thầm dùng key của project khác.

## 6. Giới hạn chi tiêu

- Tạo key riêng cho một project trên OpenAI dashboard, đặt budget theo tháng cho project đó. Với dịch vụ chép lời, nạp ít
  credit.
- `VIETSUB_COST_WARN_USD` (mặc định 2.0) chỉ in cảnh báo khi chi phí một video vượt ngưỡng,
  **không** chặn việc gọi API.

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
tạo giọng nào). Hoặc thêm vào `server/.env` theo cách ở mục 3 rồi khởi động lại server:

```
GOOGLE_TTS_API_KEY=...
```

Khi lộ key: xoá key ở trang Credentials, tạo key mới và giới hạn lại như bước 4.

## 8. Khi lộ key

1. Thu hồi key ngay ở trang của dịch vụ (OpenAI dashboard, Deepgram, Rev.ai, AssemblyAI).
2. Tạo key mới, nhập lại qua popup (mục 2) hoặc ghi vào `server/.env` (mục 3).
3. Xoá transcript hay lịch sử shell là **không đủ** — nội dung đã được gửi đi.
