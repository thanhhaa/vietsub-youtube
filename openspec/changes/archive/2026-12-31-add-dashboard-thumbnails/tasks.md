# Tasks

## 1. Thumbnail trên dashboard

- [x] 1.1 Mở CSP cho ảnh (D169) ở `server/vietsub/api.py` và `cloud/src/worker.js`. Xác minh: `test_api.py` kiểm `img-src` có đúng `'self' https://i.ytimg.com` và các chỉ thị khác không đổi; `test_cloud_worker.py` và `cloud/tests` xanh.
- [x] 1.2 Thêm ảnh vào `renderRow` của `dashboard.html` theo D168, D170–D172, gồm khung trống khi lỗi. Xác minh: mở dashboard bằng Chrome với cache thật, mọi video có ảnh; một video có ID không tồn tại hiện khung trống; request ảnh không có `Referer`. Kết quả (Chrome 159): 19/19 video thật có ảnh; ID không tồn tại (404) và khi chặn `i.ytimg.com` đều hiện khung trống; không có `Referer` (ảnh đối chứng thì có); bấm ảnh mở tab YouTube; 200 video chưa cuộn chỉ tải 24 ảnh đầu.
- [x] 1.3 CSS cho ba bố cục (D173). Xác minh: ảnh chụp ở 1280, 760 và 390px, sáng và tối, `document.documentElement.scrollWidth` không vượt viewport ở cả ba và ở 360px; hàng tiêu đề cột vẫn dính. Kết quả: `scrollWidth` bằng viewport ở 1280, 760, 390 và 360px, cả sáng và tối; tiêu đề cột dính ở 1280 và 760px.
- [x] 1.4 Cập nhật `server/README.md` (ảnh lấy từ đâu, Google thấy gì) và `cloud/README.md` (deploy lại Worker). Xác minh: đọc lại, không có đường dẫn máy.

## 2. Kiểm tra chung

- [x] 2.1 Chạy `scripts/test-all.sh` và `npm test` trong `cloud/`. Xác minh: mọi phần xanh.
- [x] 2.2 Dùng tab Network trên dashboard local: mọi request tới địa chỉ của trang hoặc `https://i.ytimg.com/vi/`. Xác minh: ghi danh sách host đã thấy. Kết quả (Chrome 159, 19 video thật và một ID không tồn tại): chỉ có địa chỉ của trang (`http://127.0.0.1:<cổng>`) và `https://i.ytimg.com/vi/`.

## Workflow follow-up

- Deploy lại Worker (các bước ở `docs/cloud-dashboard.md`, mục "Deploy lại khi trang hoặc Worker đổi"), rồi mở dashboard cloud xem ảnh.
- Archive sau khi PR được merge.
