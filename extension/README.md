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

## Cấu trúc

- `api.js` — nơi duy nhất gọi server; `getSubs` đi qua danh sách nguồn đọc.
- `background.js` — service worker, chuyển message của content script/popup cho `api.js`.
- `content.js` + `overlay.css` — nút, overlay, khung thuật ngữ; `selectors.js` — mọi selector YouTube.
- `cues.js` — hàm thuần (binary search, thuật ngữ, cài đặt, ID video).
- `popup.html/js` — tuỳ chọn hiển thị (`chrome.storage.sync`) và địa chỉ server (`chrome.storage.local`).

## Test

```sh
cd extension && node --test
```
