# Spec Delta

## ADDED Requirements

### Requirement: Ảnh thumbnail của video
Mỗi video trên dashboard SHALL có ảnh thumbnail tỉ lệ 16:9 của YouTube đứng trước tiêu đề, ở mọi bố cục. Bấm ảnh mở video trên YouTube trong tab mới. Không có ảnh hoặc ảnh không tải được thì chỗ đó SHALL là khung trống cùng kích thước. Request ảnh MUST NOT kèm địa chỉ của dashboard, và ảnh ở xa vùng đang xem MUST NOT được tải trước khi người dùng cuộn tới gần.

#### Scenario: Video có ảnh
- **WHEN** mở dashboard có video `abc123def45` và YouTube có ảnh của video này
- **THEN** dòng của video có ảnh đứng trước tiêu đề, và bấm ảnh mở `https://www.youtube.com/watch?v=abc123def45` trong tab mới

#### Scenario: Video không còn ảnh
- **WHEN** YouTube không có ảnh cho video, hoặc máy không truy cập được máy chủ ảnh
- **THEN** dòng của video có khung trống cùng kích thước, tiêu đề và các cột khác hiện bình thường

#### Scenario: Danh sách dài
- **WHEN** dashboard có 200 video và người dùng chưa cuộn trang
- **THEN** ảnh của các video ở cuối danh sách chưa được tải

#### Scenario: Không lộ địa chỉ dashboard
- **WHEN** trình duyệt tải ảnh từ dashboard cloud
- **THEN** request ảnh không có header `Referer`

## MODIFIED Requirements

### Requirement: Trang dashboard
`GET /dashboard` SHALL trả một trang HTML (`text/html`), lấy dữ liệu từ `GET /videos` cùng server. Trừ ảnh thumbnail, trang MUST NOT tải tài nguyên nào từ máy khác (script, font, ảnh, stylesheet). Mỗi video là một dòng của bảng, hoặc một thẻ khi cửa sổ hẹp, gồm: thời điểm cập nhật, trạng thái (chấm màu trước tiêu đề), tiêu đề, thời lượng, nguồn transcript, số mục kiểm tra còn mở, kết quả cũ, chi phí và link tải file phụ đề. Trang MUST NOT có cột trạng thái riêng.

#### Scenario: Mở dashboard
- **WHEN** server đang chạy và người dùng mở `http://127.0.0.1:8765/dashboard`
- **THEN** trang hiện một dòng cho mỗi video trong cache, video cập nhật mới nhất ở trên cùng

#### Scenario: Không tải tài nguyên ngoài
- **WHEN** mở dashboard với tab Network của DevTools
- **THEN** mọi request đều tới `127.0.0.1:8765`, trừ request ảnh thumbnail tới `https://i.ytimg.com`

#### Scenario: Cache rỗng
- **WHEN** cache chưa có video nào và người dùng mở dashboard
- **THEN** trang hiện thông báo chưa có video nào thay vì bảng rỗng

#### Scenario: Server không trả được danh sách
- **WHEN** trang đã tải nhưng request `GET /videos` thất bại
- **THEN** trang hiện thông báo lỗi kèm mã lỗi HTTP hoặc lý do, không để trống trang

### Requirement: Bố cục theo độ rộng cửa sổ
Trang SHALL đổi bố cục theo độ rộng viewport. Từ 1024px trở lên là bảng đủ cột. Từ 720px đến dưới 1024px là bảng không có cột nguồn, nguồn hiện ở dòng phụ dưới tiêu đề. Dưới 720px mỗi video là một thẻ. Ở mọi độ rộng từ 360px trở lên, trang MUST NOT cuộn ngang và mọi thông tin của video MUST nhìn thấy được mà không cần cuộn ngang. Ở dạng bảng, hàng tiêu đề cột SHALL dính ở đầu màn hình khi cuộn trang.

#### Scenario: Chia đôi màn hình
- **WHEN** cửa sổ rộng 760px
- **THEN** trang là bảng không có cột nguồn, cột kiểm tra, chi phí và tải về nằm trong màn hình, nguồn hiện dưới tiêu đề, không có thanh cuộn ngang

#### Scenario: Cửa sổ hẹp
- **WHEN** cửa sổ rộng 390px
- **THEN** mỗi video là một thẻ có ảnh thumbnail, chấm trạng thái, tiêu đề, ID, nguồn, thời lượng, chi phí, thời điểm cập nhật và link tải (nếu có); video có mục kiểm tra hoặc kết quả cũ hiện thêm nhãn tương ứng; không có thanh cuộn ngang

#### Scenario: Tiêu đề cột dính
- **WHEN** cửa sổ rộng 1280px và người dùng cuộn trang xuống quá hàng tiêu đề cột
- **THEN** hàng tiêu đề cột vẫn hiện ở đầu màn hình
