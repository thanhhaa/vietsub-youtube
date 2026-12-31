# Design

## Context

Dashboard là một file HTML, CSS và JS nội tuyến (D77), dùng chung cho server local và Worker. CSP hiện là `img-src 'self'`, ghi ở hai nơi
phải giống nhau từng ký tự (`api.py`, `worker.js`; `test_cloud_worker.py` kiểm). Bảng và thẻ là cùng một DOM, CSS đổi cách hiển thị (D83).

Số quyết định của change này: D168–D187.

## Goals / Non-Goals

**Goals:**
- Một cách làm chạy được cho cả dashboard local và cloud, không thêm bước đồng bộ.
- Chỉ mở CSP vừa đủ cho ảnh.

**Non-Goals:**
- Chạy không cần mạng: link tiêu đề cũng cần mạng, nên thiếu ảnh khi mất mạng là chấp nhận được.

## Decisions

### D168: Ảnh lấy thẳng từ `i.ytimg.com`
URL là `https://i.ytimg.com/vi/<video_id>/mqdefault.jpg` (320×180, đúng 16:9), dựng từ `video_id` ở trình duyệt.
- **Phương án khác: server tải ảnh vào cache rồi tự phục vụ.** Giữ được `img-src 'self'`, nhưng cần endpoint mới, tải bù cho video cũ, đẩy
  ảnh lên R2 và thêm route ở Worker. `GET /videos` còn phải giữ nguyên tính chất không gọi mạng (D78).
- **Phương án khác: `hqdefault.jpg` / `maxresdefault.jpg`.** `hqdefault` là 4:3 có viền đen; `maxresdefault` không phải video nào cũng có.

### D169: CSP chỉ thêm một host cho ảnh
`img-src 'self' https://i.ytimg.com`; các chỉ thị khác giữ nguyên.
- **Phương án khác: `img-src https:` hoặc `*.ytimg.com`.** Rộng hơn mức cần; nếu có lỗi chèn nội dung thì dữ liệu gửi ra ngoài được qua URL ảnh.

### D170: Không gửi `Referer`, tải khi cần
Ảnh có `referrerpolicy="no-referrer"`, `loading="lazy"`, `decoding="async"` và `width`/`height` cố định để trang không nhảy khi ảnh về.
- **Phương án khác: để mặc định.** Trình duyệt gửi origin của trang (địa chỉ `workers.dev` riêng của người dùng) cho Google.

### D171: Nhận ra ảnh thay thế của YouTube
Video không có ảnh thì YouTube trả 404 kèm một ảnh xám nhỏ, và trình duyệt vẫn vẽ ảnh đó, không báo `error`. Vì vậy ngoài sự kiện `error`,
ảnh tải xong có bề ngang tự nhiên nhỏ hơn 320 cũng coi là không có, và hiện khung trống.
- **Phương án khác: chỉ nghe `error`.** Khung hiện ảnh xám của YouTube, trông như lỗi giao diện.
- Task 1.2 đối chiếu lại hành vi này với một ID không tồn tại.

### D172: Ảnh là link phụ, không lặp lại với trình đọc màn hình
Ảnh nằm trong link riêng cùng đích với tiêu đề, có `tabindex="-1"` và `aria-hidden="true"`; `alt=""`. Tiêu đề vẫn là link chính.
- **Phương án khác: gộp ảnh và tiêu đề vào một link.** Dòng phụ (ID, nguồn) và chấm trạng thái nằm giữa hai phần nên DOM phải đổi nhiều.

### D173: Kích thước theo bố cục
Từ 1024px: 112×63. Từ 720 đến dưới 1024px: 80×45. Dưới 720px: 112×63, nằm bên trái tiêu đề. Chấm trạng thái vẫn ngay trước tiêu đề.
- **Phương án khác: thẻ dùng ảnh rộng hết khung.** Đẹp hơn nhưng mỗi màn hình điện thoại chỉ còn khoảng hai video.

## Risks / Trade-offs

- [Google biết ID các video trong danh sách và IP] → Không gửi `Referer`, chỉ tải ảnh sắp hiện; ghi rõ trong README.
- [YouTube đổi địa chỉ ảnh] → Khung trống thay ảnh, phần còn lại của dashboard không đổi.
- [Hàng cao hơn nên mỗi màn hình ít video hơn] → Ảnh nhỏ, ô tìm kiếm và sắp xếp vẫn ở trên cùng.
- [Quên deploy lại Worker] → Dashboard cloud giữ bản cũ, không hỏng; README nêu lệnh deploy.
