# Thử tay trên Windows 11

CI đã chạy test và lưu key giả vào Credential Manager thật trên Windows, nhưng không mở popup, không chạy Chrome thật và không
gọi dịch vụ thật. Danh sách này kiểm những phần đó. README chỉ ghi Windows đã hỗ trợ khi **mọi mục đạt**.

Thiết kế: D152 của change `test-windows-manually`.

## 1. Chuẩn bị

- **Key thử riêng**, không dùng key hằng ngày: một key OpenAI và một key Google Cloud (Voice sub). Đặt giới hạn chi tiêu thấp cho
  key OpenAI, giới hạn key Google chỉ dùng Cloud Text-to-Speech ([`api-key.md`](api-key.md)). Ngân sách Google chỉ gửi cảnh báo,
  không chặn việc gọi API.
- **Hai video YouTube tiếng Anh ngắn** (dưới 10 phút để đỡ tốn phí):
  - Video 1 **có** phụ đề tác giả: bánh răng → Subtitles/CC có dòng "English" **không** kèm "(auto-generated)".
  - Video 2 **không có** phụ đề tác giả: chỉ có "English (auto-generated)" hoặc không có gì. Video này cần ffmpeg và được chép lời
    qua API.
- Khoảng 90 GB đĩa trống trên máy chủ.

## 2. Dựng máy ảo (Mac Intel, VirtualBox)

Đã tra ngày 2026-12-28: VirtualBox 7.2.24 có bản cho macOS trên Intel và hỗ trợ khách Windows 11. Chưa kiểm chứng nó chạy trên
macOS 26. Không mở được VM thì dùng máy Windows mượn hoặc VM Windows trên cloud, rồi làm từ mục 3.

1. Tải bản **macOS / Intel hosts** (`…-OSX.dmg`) ở <https://www.virtualbox.org/wiki/Downloads>. So kết quả lệnh sau với dòng
   `-OSX.dmg` trong file SHA256 checksums trên trang đó:

   ```bash
   shasum -a 256 ~/Downloads/VirtualBox-*-OSX.dmg
   ```

2. Cài. Nếu macOS chặn phần mở rộng của Oracle: System Settings → Privacy & Security → **Allow**, rồi khởi động lại máy.
3. Đăng ký và tải ISO **Windows 11 Enterprise** 64-bit (bản thử 90 ngày, không phải LTSC) ở
   <https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise>.
4. Tạo VM mới:

   | Mục | Giá trị |
   |---|---|
   | ISO | file vừa tải; tắt cài đặt tự động (unattended) |
   | OS | Windows 11 (64-bit) |
   | RAM / CPU | 6144 MB / 2 |
   | Đĩa | 80 GB, cấp phát động |
   | System | EFI bật, TPM 2.0, Secure Boot bật |
   | Network | NAT |

5. Cài Windows. Ở bước đăng nhập chọn **Sign-in options → Domain join instead** để tạo tài khoản cục bộ, không cần tài khoản
   Microsoft. Đặt mật khẩu cho tài khoản.
6. Cài Guest Additions: menu **Devices → Insert Guest Additions CD image**, chạy bộ cài trong Windows, khởi động lại. Kiểm tra VM
   có tiếng.
7. Chạy Windows Update cho tới khi hết bản cập nhật, rồi tắt máy và chụp snapshot tên **`sach`**.

**Không chụp snapshot sau khi đã nhập key:** snapshot giữ key trên đĩa của máy chủ. Muốn thử lại từ đầu thì quay về `sach`.

## 3. Cài app

Trong **PowerShell** (không cần quyền quản trị). Làm đúng thứ tự như người dùng mới.

```powershell
winget install --id=Git.Git -e
winget install --id=astral-sh.uv -e
winget install --id=Gyan.FFmpeg -e
winget install --id=Google.Chrome -e
```

Đóng PowerShell và mở lại để nhận PATH mới:

```powershell
git clone https://github.com/thanhhaa/vietsub-youtube.git
cd vietsub-youtube\server
git rev-parse --short HEAD      # ghi vào bảng kết quả
uv sync
uv run pytest -q
```

Trong Chrome: mở `chrome://extensions` → bật **Developer mode** → **Load unpacked** → chọn thư mục `vietsub-youtube\extension`.

## 4. Danh sách thử

Ghi **Đạt** hoặc **Hỏng** cho từng mục ở bảng mục 6. Mục hỏng: ghi thông báo lỗi, rồi thử tiếp các mục không phụ thuộc vào nó.
Không chụp màn hình khi ô key đang hiện chữ.

### Cài đặt và ID extension

- **C1.** Bốn lệnh `winget`, `uv sync` chạy xong không lỗi; `ffmpeg -version` và `ffprobe -version` in ra phiên bản.
- **C2.** `uv run pytest -q` không có test nào hỏng.
- **C3.** Chưa tạo `.env`, chạy `uv run vietsub serve`. Server chạy và cảnh báo thiếu `.env` và `VIETSUB_EXTENSION_ID`, chữ tiếng
  Việt đọc được.
- **C4.** Mở popup → tab **Dịch vụ AI**. Popup báo server từ chối extension và hiện dòng `VIETSUB_EXTENSION_ID=…`.
- **C5.** Dừng server (Ctrl+C). Tạo `.env` bằng ID trong popup rồi chạy lại server:

  ```powershell
  # trong thư mục server; thay <ID> bằng giá trị popup hiện
  Set-Content -Encoding ascii .env "VIETSUB_EXTENSION_ID=<ID>"
  uv run vietsub serve
  ```

  Tab **Dịch vụ AI** hết báo lỗi, các dịch vụ ghi "Chưa có".

### Key

Mở một cửa sổ PowerShell thứ hai để kiểm kho key. Lệnh này chỉ in tên mục, không in key:

```powershell
cmdkey /list | Select-String vietsub
```

- **K1.** Dán key OpenAI → **Lưu**. Popup báo "Đã lưu vào Windows Credential Manager.", ô nhập trống, hàng chỉ hiện key dạng che.
- **K2.** `cmdkey` có mục `vietsub` và `vietsub-meta`. Control Panel → Credential Manager → Windows Credentials cũng thấy hai mục đó.
- **K3.** **Kiểm tra** → "hợp lệ".
- **K4.** Lưu và kiểm tra key Google Cloud. Cả hai dịch vụ vẫn "hợp lệ". Mục cũ đổi tên thành `openai@vietsub` là đúng: Windows đặt
  tên như vậy khi có từ hai key.
- **K5.** Khởi động lại Windows, chạy lại server, mở popup. Hai key vẫn còn và **Kiểm tra** vẫn "hợp lệ".
- **K6.** Tìm phần đầu của key trong thư mục app và dữ liệu. Lệnh hỏi 12 ký tự đầu nên key không vào lịch sử PowerShell; kết quả phải
  là `0`:

  ```powershell
  # trong thư mục server
  $p = Read-Host "12 ký tự đầu của key OpenAI"
  (Get-ChildItem .., "$HOME\.vietsub", "$HOME\Documents\Vietsub" -Recurse -File -Force -ErrorAction SilentlyContinue |
    Select-String -SimpleMatch $p -List | Measure-Object).Count
  Remove-Variable p
  ```

  Làm lại mục này sau P2, khi đã có cache và log của video.

### Phụ đề

- **P1.** Video 1 (có phụ đề tác giả): bấm **Vietsub +** trên player. Tiến độ chạy tới 100%, phụ đề hiện trên video, tiếng Việt đủ dấu.
- **P2.** Video 2 (không có phụ đề tác giả): như P1. Server chép lời bằng dịch vụ có key; chỉ có key OpenAI thì dùng Whisper.
- **P3.** Mở `Documents\Vietsub\<ID video>`: có `cues.json`, `en.srt`, `vi.srt`; mở `vi.srt` bằng Notepad thấy tiếng Việt đúng.
- **P4.** Tải lại trang: phụ đề hiện lại ngay, không tạo job mới.
- **P5.** Bấm một từ tiếng Anh trên phụ đề: hộp tra từ hiện nghĩa; nút phát âm có tiếng.
- **P6.** <http://127.0.0.1:8765/dashboard> liệt kê cả hai video.

### Phím tắt

Bật phụ đề, để video đang phát và không gõ trong ô nào:

- **T1.** **S** về đầu câu hiện tại. **D** sang câu sau.
- **T2.** **A** khi đã nghe câu quá 3 giây thì về đầu câu đó; nhấn tiếp ngay thì về câu trước.
- **T3.** Gõ `a`, `s`, `d` trong ô tìm kiếm của YouTube: chữ hiện bình thường, video không tua.
- **T4.** Tắt Vietsub: ba phím không còn tua video.

### Voice sub

- **V1.** Bấm **Voice sub** trên Video 1: nghe bản dịch tiếng Việt khớp với câu đang nói, tiếng gốc nhỏ lại.
- **V2.** Tua tới chỗ khác: giọng dừng và đọc theo vị trí mới. **S** đọc lại câu.
- **V3.** Bấm **Voice sub** lần nữa: giọng dừng, tiếng gốc trở lại như cũ.
- **V4.** Tải lại trang: Voice sub đang tắt.

### Dọn key

- **D1.** Bấm **Xoá** ở cả hai dịch vụ. Popup báo "Đã xoá khỏi Windows Credential Manager.", trạng thái về "Chưa có".
- **D2.** `cmdkey /list | Select-String vietsub` không in gì.
- **D3.** Khởi động lại server, mở popup: vẫn "Chưa có".

## 5. Sau khi thử

1. **Thu hồi cả hai key** ở trang OpenAI và Google Cloud, kể cả khi D1–D3 đạt.
2. Quay VM về snapshot `sach`, hoặc xoá VM kèm đĩa.

## 6. Kết quả

Chép khối này cho mỗi lần thử. Không ghi key, email hay tên tài khoản.

| | |
|---|---|
| Ngày | *chưa thử* |
| Windows (`winver`) | |
| Chrome (`chrome://version`) | |
| Commit | |
| Máy | VirtualBox / máy thật / cloud |
| Video 1, Video 2 | |

| Mục | Kết quả | Ghi chú |
|---|---|---|
| C1 | | |
| C2 | | |
| C3 | | |
| C4 | | |
| C5 | | |
| K1 | | |
| K2 | | |
| K3 | | |
| K4 | | |
| K5 | | |
| K6 | | |
| P1 | | |
| P2 | | |
| P3 | | |
| P4 | | |
| P5 | | |
| P6 | | |
| T1 | | |
| T2 | | |
| T3 | | |
| T4 | | |
| V1 | | |
| V2 | | |
| V3 | | |
| V4 | | |
| D1 | | |
| D2 | | |
| D3 | | |
