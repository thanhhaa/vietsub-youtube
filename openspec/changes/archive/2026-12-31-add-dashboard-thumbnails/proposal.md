# Proposal

## Why

Dashboard chỉ có chữ. Khi danh sách dài, người dùng phải đọc từng tiêu đề để tìm video đã xem; ảnh thumbnail giúp nhận ra video ngay.

## What Changes

- Mỗi video trên dashboard có ảnh thumbnail 16:9 đứng trước tiêu đề, ở cả ba bố cục (bảng, bảng gọn, thẻ). Bấm ảnh mở video trên YouTube
  trong tab mới, giống bấm tiêu đề.
- Ảnh lấy từ `https://i.ytimg.com`, chỉ tải khi hàng sắp hiện ra. Ảnh lỗi hoặc không có thì hiện khung trống cùng kích thước.
- Dashboard được phép tải ảnh từ đúng một host ngoài là `i.ytimg.com`. Script, font, stylesheet và mọi request khác vẫn chỉ tới địa chỉ
  của trang. Áp dụng cho cả dashboard local và dashboard cloud.

## Capabilities

### New Capabilities

Không có.

### Modified Capabilities
- `video-dashboard`: thêm ảnh thumbnail; trang được tải ảnh từ `i.ytimg.com` thay vì không tải gì từ máy khác.
- `cloud-dashboard`: CSP của Worker cho phép cùng host ảnh đó.

## Ngoài phạm vi

- Lưu ảnh vào cache của server hoặc lên R2; xem dashboard khi không có mạng.
- Bố cục dạng lưới, xem trước video khi di chuột, đổi cỡ ảnh.
- Thumbnail trong popup của extension.
- Trường mới trong `GET /videos`.

## Impact

- **Server:** `static/dashboard.html`, `DASHBOARD_CSP` trong `api.py`.
- **Cloud:** `DASHBOARD_CSP` trong `cloud/src/worker.js`. Phải deploy lại Worker thì dashboard cloud mới có ảnh.
- **Riêng tư:** mở dashboard thì trình duyệt gửi request tới Google cho ảnh của các video đang hiện (Google thấy địa chỉ IP và ID video;
  không có `Referer`).
- **Tài liệu:** `server/README.md`, `cloud/README.md`.
