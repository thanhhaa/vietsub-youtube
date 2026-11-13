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

### Requirement: Bảng Kiểm tra bản dịch trên trang xem video
Trên trang xem video đã dịch, extension SHALL có một bảng "Kiểm tra bản dịch" dạng panel cố định bên phải trang, mở bằng nút ở mép phải hoặc từ popup. Bảng liệt kê vấn đề theo nhóm (câu, glossary, đã bỏ qua) kèm số đếm. Mọi số đếm trên bảng, nút mép phải và popup tính theo mục (câu hoặc thuật ngữ), nên tổng ở tiêu đề bằng tổng hai nhóm câu và glossary. Mỗi mục câu hiện mốc thời gian, câu EN, câu VI có tô sáng phần bị báo và lý do. Bảng không bắt buộc hiển thị ở chế độ toàn màn hình.

#### Scenario: Mở bảng từ mép phải
- **WHEN** người dùng đang xem video đã dịch và bấm nút ở mép phải trang
- **THEN** bảng Kiểm tra mở ra, liệt kê các vấn đề hiện hành của video kèm số đếm theo nhóm

#### Scenario: Bấm vào một mục câu
- **WHEN** người dùng bấm vào mốc thời gian của mục câu 152 bắt đầu lúc 12:34
- **THEN** video tua tới 12:34 và cue của câu đó được hiển thị

#### Scenario: Video không có vấn đề
- **WHEN** danh sách kiểm tra của video không có vấn đề nào chưa bỏ qua
- **THEN** bảng hiện thông báo không có vấn đề và nút ở mép phải không có số đếm

#### Scenario: Server không kết nối được
- **WHEN** người dùng mở bảng trong khi server local không chạy
- **THEN** bảng hiện thông báo không kết nối được server kèm hướng dẫn khởi động server

#### Scenario: Chuyển sang video khác
- **WHEN** bảng đang mở cho video A và người dùng chuyển sang video B trong cùng tab
- **THEN** bảng hiển thị danh sách của video B hoặc đóng lại nếu video B chưa dịch, không còn mục nào của video A

### Requirement: Accept trước mọi thao tác tốn phí hoặc sửa dữ liệu
Extension MUST NOT gửi yêu cầu dịch lại, gợi ý nghĩa, ghi glossary, loại trừ, bỏ qua hay cho phép từ khi người dùng chưa bấm Accept cho thao tác đó. Trước khi Accept, bảng SHALL nêu rõ thao tác, phạm vi (số câu, các từ) và chi phí ước tính nếu thao tác tốn phí.

#### Scenario: Chọn nhiều câu để dịch lại
- **WHEN** người dùng chọn 5 câu có vấn đề "từ tiếng Anh" và bấm "Dịch lại"
- **THEN** bảng hiện xác nhận "dịch lại 5 câu" kèm chi phí ước tính và nút Accept, chưa có request nào tới server
- **AND** chỉ khi bấm Accept, yêu cầu dịch lại 5 câu đó mới được gửi và bảng hiện tiến độ job

#### Scenario: Thêm cụm vào glossary với gợi ý của mô hình
- **WHEN** người dùng chọn "Thêm vào glossary" cho cụm "linear layer" rồi bấm Accept ở bước gợi ý nghĩa
- **THEN** extension gửi yêu cầu gợi ý nghĩa và hiện nghĩa gợi ý trong ô sửa được
- **AND** file ghi đè chỉ được ghi khi người dùng bấm Accept lần cuối, với đúng nội dung đang có trong ô

#### Scenario: Tự viết nghĩa không cần gợi ý
- **WHEN** người dùng chọn "Thêm vào glossary" cho "linear layer", tự gõ nghĩa và bấm Accept
- **THEN** extension gửi yêu cầu ghi glossary với nghĩa đã gõ và không gửi yêu cầu gợi ý nghĩa nào

#### Scenario: Huỷ trước khi Accept
- **WHEN** người dùng bấm "Dịch lại" rồi bấm Huỷ ở bước xác nhận
- **THEN** không có request nào tới server và danh sách giữ nguyên

#### Scenario: Loại trừ thuật ngữ từ mục thiếu thuật ngữ
- **WHEN** glossary của video có "Go" và 26 câu có vấn đề "thiếu thuật ngữ" "Go", người dùng bấm "Loại trừ thuật ngữ" ở một câu
- **THEN** bảng hiện xác nhận loại "Go" khỏi glossary kèm số câu bị ảnh hưởng là 26, chưa có request nào tới server
- **AND** chỉ khi bấm Accept, file ghi đè mới có `Go: ~`, và sau khi tải lại không còn câu nào có vấn đề "thiếu thuật ngữ" "Go"

### Requirement: Số vấn đề và nút Kiểm tra trong popup
Khi tab đang mở là trang xem một video đã dịch, popup SHALL hiện số mục (câu, thuật ngữ) còn vấn đề chưa bỏ qua của video đó và nút "Kiểm tra" mở bảng Kiểm tra trên trang. Khi tab đang mở không phải trang xem video đã dịch, popup SHALL nêu rõ điều đó và không hiện nút.

#### Scenario: Mở popup trên video có vấn đề
- **WHEN** tab đang mở là video đã dịch có 12 mục còn vấn đề chưa bỏ qua và người dùng mở popup
- **THEN** popup hiện "12 mục cần xem" và nút "Kiểm tra"
- **AND** bấm "Kiểm tra" thì bảng Kiểm tra mở trên trang video đó

#### Scenario: Mở popup ngoài trang video
- **WHEN** tab đang mở là trang chủ YouTube
- **THEN** popup không hiện nút "Kiểm tra" và nêu cần mở một video đã dịch

### Requirement: Tải lại phụ đề sau khi bản dịch hoặc glossary đổi
Sau khi một thao tác từ bảng Kiểm tra làm đổi bản dịch hoặc glossary của video đang xem hoàn tất, extension SHALL tải lại phụ đề và danh sách kiểm tra của video đó mà người dùng không phải tải lại trang.

#### Scenario: Dịch lại xong
- **WHEN** job dịch lại câu 152 hoàn tất trong khi video đang phát
- **THEN** cue của câu 152 hiển thị bản dịch mới mà không phải tải lại trang
- **AND** câu 152 không còn trong danh sách nếu vấn đề đã được sửa

#### Scenario: Ghi glossary xong
- **WHEN** người dùng Accept thêm "linear layer" vào glossary
- **THEN** khung thuật ngữ hiện "linear layer — <nghĩa vừa ghi>" ở các cue có thuật ngữ đó mà không phải tải lại trang
