# Spec Delta

## ADDED Requirements

### Requirement: Thẻ trạng thái video trong popup
Khi tab đang mở là trang xem video YouTube, popup SHALL hiện ở đầu một thẻ trạng thái của video đó. Thẻ gồm ID video, trạng thái (giống trạng thái nút Vietsub, kèm bước và % khi đang xử lý), nguồn phụ đề và số cue khi đã có phụ đề. Nguồn phụ đề là "Server local" hoặc "File .srt" kèm tên file đã nạp. Thẻ tự cập nhật khi trạng thái đổi lúc popup đang mở.

#### Scenario: Video đã dịch từ server
- **WHEN** tab đang mở là video đã dịch có 1.234 cue lấy từ server local và người dùng mở popup
- **THEN** thẻ hiện ID video, trạng thái "Đang bật", nguồn "Server local" và "1.234 cue"

#### Scenario: Video đang dịch
- **WHEN** video đang có job ở bước dịch, tiến độ 42%, và người dùng mở popup
- **THEN** thẻ hiện trạng thái đang xử lý với bước "dịch" và 42%
- **AND** khi job chuyển sang bước kế tiếp trong lúc popup còn mở, thẻ hiện bước mới mà không phải mở lại popup

#### Scenario: Video dùng phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `en.srt` và `vi.srt`
- **THEN** thẻ hiện nguồn "File .srt" kèm hai tên file và không hiện số mục cần xem hay nút "Kiểm tra"

#### Scenario: Server không chạy
- **WHEN** server local không chạy và video chưa có phụ đề nạp tay
- **THEN** thẻ hiện trạng thái không kết nối được server, khu Kết nối của popup tự mở kèm hướng dẫn khởi động server, và mục chọn file `.srt` vẫn hiện bên dưới thẻ

#### Scenario: Trang không phải video
- **WHEN** tab đang mở không phải trang xem video YouTube
- **THEN** popup thay thẻ bằng dòng nhắc mở một video YouTube và vẫn hiện các tuỳ chọn hiển thị

### Requirement: Bật/tắt phụ đề từ popup
Khi video đang mở có phụ đề (từ server hoặc nạp tay), thẻ trạng thái SHALL có nút bật/tắt phụ đề, tác dụng như bấm nút Vietsub trên player. Popup MUST NOT có thao tác tạo job dịch; việc dịch video vẫn bắt đầu từ nút trên player.

#### Scenario: Tắt từ popup
- **WHEN** phụ đề đang bật và người dùng bấm "Tắt" trong thẻ
- **THEN** phụ đề trên video biến mất, nút Vietsub trên player ở trạng thái đang tắt và thẻ đổi sang trạng thái "Đang tắt"

#### Scenario: Video chưa có phụ đề
- **WHEN** video chưa có phụ đề ở server và chưa nạp tay
- **THEN** thẻ không có nút bật/tắt và không có nút dịch

### Requirement: Tuỳ chỉnh vị trí phụ đề
Popup SHALL có thanh kéo "Khoảng cách đáy" đặt khoảng cách từ đáy player tới vùng phụ đề, theo % chiều cao player, từ 2% đến 40%, mặc định 4%. Thanh kéo hiện giá trị đang chọn và áp lên video ngay khi kéo. Khung thuật ngữ MUST giữ vị trí ngay phía trên vùng phụ đề. Khi thanh điều khiển của YouTube đang hiện, phụ đề MUST NOT bị nó che. Giá trị MUST được ghi nhớ giữa các lần mở trình duyệt.

#### Scenario: Đẩy phụ đề lên cao
- **WHEN** người dùng kéo "Khoảng cách đáy" tới 30% trong khi video đang phát có phụ đề
- **THEN** vùng phụ đề và khung thuật ngữ dời lên, đáy vùng phụ đề cách đáy player khoảng 30% chiều cao player, mà không phải tải lại trang

#### Scenario: Thanh điều khiển hiện ra
- **WHEN** khoảng cách đáy là 4% và người dùng rê chuột lên player làm thanh điều khiển hiện ra
- **THEN** phụ đề dời lên phía trên thanh điều khiển, không chồng lên thanh điều khiển

#### Scenario: Toàn màn hình
- **WHEN** khoảng cách đáy là 30% và người dùng bật toàn màn hình
- **THEN** phụ đề vẫn cách đáy màn hình khoảng 30% chiều cao

### Requirement: Tuỳ chỉnh độ mờ nền phụ đề
Popup SHALL có thanh kéo "Độ mờ nền" đặt độ đục của nền sau chữ phụ đề và khung thuật ngữ, từ 0% (không nền) đến 100% (nền đặc), mặc định 75%. Thanh kéo hiện giá trị và áp ngay khi kéo. Màu chữ và màu nền MUST giữ nguyên như hiện tại. Giá trị MUST được ghi nhớ giữa các lần mở trình duyệt.

#### Scenario: Bỏ nền
- **WHEN** người dùng kéo "Độ mờ nền" về 0%
- **THEN** chữ phụ đề và khung thuật ngữ hiển thị không có nền, chữ vẫn màu như trước

#### Scenario: Ghi nhớ
- **WHEN** người dùng đặt độ mờ nền 40%, đóng rồi mở lại trình duyệt và xem video đã dịch
- **THEN** nền phụ đề hiển thị với độ đục 40% và thanh kéo trong popup ở 40%

### Requirement: Cảnh báo xung đột khi cho phép hoặc luôn dịch một từ
Trong bảng Kiểm tra, khi người dùng bấm "Luôn cho phép" một từ đang được đánh dấu luôn dịch (`từ: ~`), hoặc bấm "Luôn dịch", "Loại trừ" hay "Loại trừ thuật ngữ" với một từ đang trong danh sách cho phép, thanh xác nhận SHALL nêu xung đột. Thanh xác nhận cũng SHALL nêu rằng Accept sẽ gỡ từ đó khỏi danh sách bên kia. So khớp không phân biệt hoa thường và tính dạng số nhiều. Từ thuộc danh sách cho phép có sẵn của hệ thống không gỡ được; khi đó thanh xác nhận nêu rõ từ vẫn không bị báo.

#### Scenario: Luôn cho phép một từ đang luôn dịch
- **WHEN** file ghi đè có `layer: ~` và người dùng bấm "Luôn cho phép" cho "layer"
- **THEN** thanh xác nhận nêu "layer" đang được đánh dấu luôn dịch và Accept sẽ gỡ `layer: ~`, chưa có request nào tới server
- **AND** khi bấm Accept, "layer" có trong danh sách cho phép và file ghi đè không còn mục "layer"

#### Scenario: Luôn dịch một từ đang được cho phép
- **WHEN** danh sách cho phép có "data set" và người dùng bấm "Luôn dịch" cho "data set"
- **THEN** thanh xác nhận nêu "data set" đang được cho phép và Accept sẽ gỡ nó khỏi danh sách cho phép
- **AND** khi bấm Accept, file ghi đè có `data set: ~` và danh sách cho phép không còn "data set"

#### Scenario: Dạng số nhiều
- **WHEN** file ghi đè có `parameter: ~` và người dùng bấm "Luôn cho phép" cho "parameters"
- **THEN** thanh xác nhận nêu xung đột với "parameter"

#### Scenario: Từ có sẵn của hệ thống
- **WHEN** người dùng bấm "Luôn dịch" cho "video", một từ thuộc danh sách cho phép có sẵn
- **THEN** thanh xác nhận nêu "video" thuộc danh sách có sẵn nên vẫn không bị báo trong câu VI dù đã luôn dịch

#### Scenario: Không có xung đột
- **WHEN** người dùng bấm "Luôn cho phép" cho một từ không có trong file ghi đè
- **THEN** thanh xác nhận giống như trước change này, không nhắc tới xung đột

### Requirement: Xung đột có sẵn hiện trong bảng Kiểm tra
Khi danh sách cho phép của người dùng và danh sách luôn dịch của file ghi đè có từ chung, bảng Kiểm tra SHALL hiện một dòng cảnh báo cho mỗi từ chung. Mỗi dòng có hai lựa chọn "Giữ luôn dịch" (gỡ khỏi danh sách cho phép) và "Giữ cho phép" (gỡ mục luôn dịch). Mỗi lựa chọn chỉ chạy sau khi bấm Accept. Dòng cảnh báo không tính vào số mục cần xem.

#### Scenario: Xung đột do sửa tay
- **WHEN** danh sách cho phép có "data set" và file ghi đè có `data set: ~`, rồi người dùng mở bảng Kiểm tra
- **THEN** bảng hiện cảnh báo xung đột cho "data set" kèm hai lựa chọn, số mục cần xem không đổi vì cảnh báo này

#### Scenario: Giữ luôn dịch
- **WHEN** người dùng chọn "Giữ luôn dịch" cho "data set" rồi bấm Accept
- **THEN** "data set" bị gỡ khỏi danh sách cho phép, file ghi đè giữ `data set: ~` và dòng cảnh báo biến mất
