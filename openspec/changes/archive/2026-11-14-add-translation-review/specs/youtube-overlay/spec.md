# Spec Delta

## ADDED Requirements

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
