# Vietsub — Chrome extension

Hiển thị phụ đề tiếng Việt từ server vietsub chạy local lên player YouTube (design D15).

## Cài đặt

1. Chạy server: `cd server && uv run vietsub serve` (xem `server/README.md`).
2. Chrome → `chrome://extensions` → bật **Developer mode** → **Load unpacked** → chọn thư mục `extension/`.
3. Mở một video YouTube: nút **Vietsub** nằm bên phải thanh điều khiển của player.

Server chạy cổng khác `8765` (`VIETSUB_PORT`) → bấm biểu tượng extension, sửa **Server** thành
`http://127.0.0.1:<cổng>` rồi **Lưu**. Chỉ nhận địa chỉ trên máy này (`127.0.0.1` / `localhost`).

## Trạng thái nút

| Nhãn | Ý nghĩa | Bấm |
|---|---|---|
| `Vietsub…` | đang kiểm tra | — |
| `Vietsub +` | chưa có phụ đề | tạo job dịch |
| `Vietsub 42%` + vạch vàng | đang xử lý (di chuột xem bước) | xem tiến độ |
| `Vietsub` + vạch đỏ | đang bật | tắt |
| `Vietsub` mờ | đang tắt | bật |
| `Vietsub !` | lỗi (di chuột xem chi tiết) | thử lại |
| `Vietsub ✕` | không kết nối được server | hiện hướng dẫn + thử lại |

## Bảng "Kiểm tra bản dịch"

Video có phụ đề từ server local có một vạch nhỏ ở **mép phải** trang (vàng: còn vấn đề, xanh: không có).
Rê chuột vào hiện nút tròn **VI** kèm số mục cần xem; bấm để mở bảng. Cũng mở được từ popup (fieldset
**Kiểm tra bản dịch** → nút **Kiểm tra**). Đóng bằng **×** hoặc **Esc**. Bảng không hiện ở chế độ toàn màn hình.

- Tab **Câu (n)**, **Glossary (n)**, **Đã bỏ qua (n)**; chip lọc theo loại vấn đề: Từ tiếng Anh, Chữ ngôn ngữ khác,
  Mất nhãn người nói, Thiếu thuật ngữ, Độ dài bất thường.
- Mọi số đếm (tiêu đề, badge, tab, chip, popup) tính theo **mục**: một câu hoặc một thuật ngữ còn vấn đề tính là 1,
  dù có nhiều cụm tiếng Anh hay nhiều lý do. Tiêu đề = Câu + Glossary.
- Mỗi câu: mốc thời gian (bấm để tua video tới câu đó), câu EN, câu VI có tô sáng phần bị báo, lý do.
- Danh sách tính lại theo glossary ghi đè, danh sách cho phép và mục đã bỏ qua hiện hành mỗi lần mở — **$0**.

### Quy ước Accept

Không thao tác nào gửi request ghi hoặc tốn phí khi chưa bấm **Accept**. Bấm một nút thao tác chỉ mở **thanh xác
nhận** ở đáy bảng (nêu thao tác, phạm vi, chi phí ước tính); **Huỷ** thì không có gì xảy ra.

| Nút | Thao tác | Chi phí |
|---|---|---|
| **Dịch lại câu này** / chọn nhiều câu → **Dịch lại k câu** (**Bỏ chọn** để xoá lựa chọn) | dịch lại các câu đã chọn (job, hiện tiến độ; xong thì hiện chi phí thực) | **tốn phí** (ước tính ~2× chi phí dịch trung bình mỗi câu) |
| **Thêm vào glossary** → **Gợi ý nghĩa (tốn phí)** | mô hình gợi ý nghĩa, hiện trong ô sửa được; chưa ghi gì | **tốn phí** (nhỏ) |
| **Thêm vào glossary** → tự gõ nghĩa → **Lưu vào glossary** | ghi `cụm: nghĩa` vào file ghi đè rồi áp lại glossary | $0 |
| **Lưu nghĩa** (tab Glossary) | sửa nghĩa của thuật ngữ trong file ghi đè | $0 |
| **Luôn dịch** / **Loại trừ** | ghi `từ: ~` — không còn là thuật ngữ, luôn dịch sang tiếng Việt (câu đã dịch cần **Dịch lại**) | $0 |
| **Loại trừ thuật ngữ** (mục "Thiếu thuật ngữ") | ghi `thuật ngữ: ~` — bỏ thuật ngữ glossary bị báo nhầm (vd. `Go` khớp động từ "go"); xác nhận nêu số câu đang báo thiếu, mọi câu đó hết báo; nghĩa ghi đè cũ (nếu có) bị thay | $0 |
| **Bỏ qua** / **Khôi phục** | ẩn/hiện lại một vấn đề cho riêng video này | $0 |
| **Luôn cho phép** | không báo từ tiếng Anh này cho mọi video (`~/.vietsub/english_allowlist.yaml`) | $0 |

Sau thao tác làm đổi bản dịch hoặc glossary, phụ đề và khung thuật ngữ tự tải lại, không phải tải lại trang.
Trong khi video đang có job (dịch, dịch lại, gợi ý), server từ chối thao tác ghi — bảng báo "Video đang có job chưa xong".

## Cấu trúc

- `api.js` — nơi duy nhất gọi server; `getSubs` đi qua danh sách nguồn đọc.
- `background.js` — service worker, chuyển message của content script/popup cho `api.js`.
- `content.js` + `overlay.css` — nút, overlay, khung thuật ngữ; `selectors.js` — mọi selector YouTube.
- `cues.js` — hàm thuần (binary search, thuật ngữ, cài đặt, ID video).
- `review.js` — hàm thuần của bảng Kiểm tra (mô tả vấn đề, tô sáng, payload, chi phí, đếm); `panel.js` — bảng
  Kiểm tra trong Shadow DOM.
- `popup.html/js` — tuỳ chọn hiển thị (`chrome.storage.sync`), số vấn đề + nút **Kiểm tra** của tab đang mở, và địa
  chỉ server (`chrome.storage.local`).

## Test

```sh
cd extension && node --test
```
