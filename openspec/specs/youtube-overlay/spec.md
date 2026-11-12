# youtube-overlay Specification

## Purpose

Cho phép người dùng yêu cầu và xem phụ đề tiếng Việt ngay trên trang xem video YouTube, kèm khung giải thích thuật ngữ, đồng bộ chính xác với video.

## Requirements

### Requirement: Nút Vietsub trên player
Trên trang xem video YouTube, extension SHALL thêm một nút "Vietsub" vào thanh điều khiển của player, thể hiện một trong các trạng thái: chưa có phụ đề, đang xử lý (kèm tiến độ và tên bước), đang bật, đang tắt, lỗi, server không kết nối được.

#### Scenario: Mở video chưa dịch
- **WHEN** người dùng mở một video chưa có phụ đề trong cache
- **THEN** nút hiển thị trạng thái chưa có phụ đề

#### Scenario: Bấm nút để dịch
- **WHEN** người dùng bấm nút ở trạng thái chưa có phụ đề
- **THEN** extension gửi yêu cầu tạo phụ đề và nút hiển thị tiến độ cho đến khi job hoàn tất hoặc lỗi

#### Scenario: Mở lại video đã dịch
- **WHEN** người dùng mở một video đã có phụ đề trong cache
- **THEN** phụ đề được tải và hiển thị mà người dùng không phải bấm dịch lại

#### Scenario: Server chưa chạy
- **WHEN** extension không kết nối được tới server local
- **THEN** nút hiển thị trạng thái server không kết nối được kèm hướng dẫn khởi động server

### Requirement: Chuyển video trong cùng tab
Extension SHALL nhận biết khi người dùng chuyển sang video khác mà trang không tải lại, và cập nhật phụ đề cùng trạng thái nút theo video mới.

#### Scenario: Bấm sang video đề xuất
- **WHEN** người dùng đang xem video A có phụ đề rồi bấm vào video B trong danh sách đề xuất
- **THEN** phụ đề của video A biến mất và nút phản ánh trạng thái của video B

### Requirement: Ba chế độ hiển thị phụ đề
Extension SHALL cho phép chọn một trong ba chế độ: chỉ tiếng Anh, chỉ tiếng Việt, song ngữ. Ở chế độ song ngữ, dòng tiếng Anh nằm trên dòng tiếng Việt. Lựa chọn MUST được ghi nhớ giữa các lần mở trình duyệt.

#### Scenario: Đổi sang chế độ song ngữ
- **WHEN** người dùng chọn chế độ song ngữ trong khi video đang phát
- **THEN** cue đang hiển thị lập tức đổi sang hiện cả hai dòng mà không phải tải lại trang

#### Scenario: Ghi nhớ lựa chọn
- **WHEN** người dùng chọn chỉ tiếng Việt, đóng rồi mở lại trình duyệt và xem một video đã dịch
- **THEN** phụ đề hiển thị ở chế độ chỉ tiếng Việt

### Requirement: Khung thuật ngữ
Khi cue đang hiển thị có thuật ngữ, extension SHALL hiện một khung ở phía trái màn hình, nằm phía trên vùng phụ đề, liệt kê mỗi thuật ngữ trên một dòng theo dạng `<thuật ngữ> — <nghĩa tiếng Việt>`, ở mọi lần thuật ngữ xuất hiện. Khi cue không có thuật ngữ, khung MUST ẩn.

#### Scenario: Cue có hai thuật ngữ
- **WHEN** cue đang hiển thị có thuật ngữ "loss" và "gradient descent"
- **THEN** khung hiện hai dòng "loss — hàm mất mát" và "gradient descent — phương pháp giảm dần độ dốc" (theo glossary hiện hành)

#### Scenario: Thuật ngữ lặp lại ở cue sau
- **WHEN** "gradient descent" xuất hiện lại ở một cue sau đó
- **THEN** khung lại hiện dòng "gradient descent — phương pháp giảm dần độ dốc"

#### Scenario: Tắt khung thuật ngữ
- **WHEN** người dùng tắt khung thuật ngữ trong cài đặt
- **THEN** khung không hiển thị với mọi cue cho đến khi bật lại

### Requirement: Đồng bộ thời gian
Cue hiển thị SHALL là cue chứa thời điểm phát hiện tại của video, với độ trễ hiển thị không quá 100 ms, kể cả khi tua, tạm dừng hoặc đổi tốc độ phát.

#### Scenario: Tua video
- **WHEN** người dùng tua tới thời điểm 10:00
- **THEN** cue chứa thời điểm 10:00 được hiển thị ngay, không còn cue cũ

#### Scenario: Khoảng lặng giữa các cue
- **WHEN** thời điểm phát nằm giữa hai cue
- **THEN** không có phụ đề và khung thuật ngữ nào được hiển thị

### Requirement: Hiển thị đúng ở mọi kích thước player
Phụ đề và khung thuật ngữ SHALL hiển thị đúng vị trí ở chế độ xem mặc định, chế độ rạp và toàn màn hình, với cỡ chữ người dùng chỉnh được.

#### Scenario: Chuyển sang toàn màn hình
- **WHEN** người dùng bật toàn màn hình trong khi phụ đề đang hiển thị
- **THEN** phụ đề và khung thuật ngữ vẫn hiển thị trên video

### Requirement: Ẩn khi đang chiếu quảng cáo
Extension MUST ẩn phụ đề và khung thuật ngữ trong lúc player đang chiếu quảng cáo.

#### Scenario: Quảng cáo chen giữa
- **WHEN** một quảng cáo bắt đầu phát giữa video
- **THEN** phụ đề và khung thuật ngữ bị ẩn cho đến khi quảng cáo kết thúc

### Requirement: Ẩn phụ đề gốc của YouTube
Khi phụ đề Vietsub đang bật và tuỳ chọn "ẩn phụ đề gốc YouTube" đang bật, extension SHALL ẩn phần hiển thị phụ đề gốc của player YouTube để hai lớp phụ đề không chồng lên nhau. Khi tắt Vietsub hoặc tắt tuỳ chọn, phụ đề gốc MUST hiển thị lại theo cài đặt CC hiện tại của người dùng mà không phải tải lại trang; extension MUST NOT thay đổi cài đặt CC của YouTube.

#### Scenario: Bật Vietsub khi CC của YouTube đang bật
- **WHEN** CC của YouTube đang bật, tuỳ chọn ẩn phụ đề gốc đang bật và người dùng bật Vietsub
- **THEN** chỉ phụ đề Vietsub hiển thị trên video, không còn phụ đề gốc của YouTube

#### Scenario: Tắt Vietsub
- **WHEN** CC của YouTube đang bật và người dùng tắt Vietsub
- **THEN** phụ đề gốc của YouTube hiển thị lại mà không phải tải lại trang

### Requirement: Không lộ khoá API
Extension MUST NOT lưu, nhận hoặc gửi khoá API của dịch vụ dịch; mọi request tới dịch vụ trả phí đi qua server local.

#### Scenario: Kiểm tra lưu trữ của extension
- **WHEN** kiểm tra toàn bộ dữ liệu extension đã lưu
- **THEN** không có khoá API nào trong đó
