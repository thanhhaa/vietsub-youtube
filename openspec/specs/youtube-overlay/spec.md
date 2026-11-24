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

### Requirement: Thẻ trạng thái video trong popup
Khi tab đang mở là trang xem video YouTube, popup SHALL hiện ở đầu một thẻ trạng thái của video đó. Thẻ gồm ID video, trạng thái (giống trạng thái nút Vietsub, kèm bước và % khi đang xử lý), nguồn phụ đề và số cue khi đã có phụ đề. Nguồn phụ đề là "Server local", "File .srt" kèm tên file đã nạp, hoặc "File cues.json" kèm tên file đã nạp. Thẻ tự cập nhật khi trạng thái đổi lúc popup đang mở.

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

#### Scenario: Video dùng cues.json nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `cues.json` có 1.234 cue
- **THEN** thẻ hiện nguồn "File cues.json" kèm tên file, "1.234 cue", và không hiện số mục cần xem hay nút "Kiểm tra"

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

### Requirement: Báo phụ đề cũ trong popup
Khi video đang dùng phụ đề từ server local và server trả `stale_from` khác `null`, thẻ trạng thái video trong popup SHALL hiện một dòng báo phụ đề được tạo bằng phiên bản cũ, nêu tên bước (theo nhãn bước của tiến độ job) và cho biết có thể tốn phí. Kèm theo là nút "Làm mới". Phụ đề cũ vẫn hiển thị trên video cho đến khi bản mới sẵn sàng.

#### Scenario: Video có phụ đề cũ
- **WHEN** tab đang mở là video có phụ đề từ server với `stale_from` là `sentences`, và người dùng mở popup
- **THEN** thẻ trạng thái có dòng báo phụ đề cũ, có nhãn bước "Ghép câu" và lưu ý có thể tốn phí, cùng nút "Làm mới"
- **AND** phụ đề cũ vẫn hiện trên video

#### Scenario: Phụ đề không cũ
- **WHEN** tab đang mở là video có phụ đề từ server với `stale_from` là `null`
- **THEN** thẻ trạng thái không có dòng báo phụ đề cũ và không có nút "Làm mới"

#### Scenario: Phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp tay từ `.srt` hoặc `cues.json`
- **THEN** thẻ trạng thái không có dòng báo phụ đề cũ, kể cả khi phụ đề trên server của video đó đã cũ

### Requirement: Làm mới phụ đề cũ
Bấm "Làm mới" SHALL gửi yêu cầu tạo phụ đề cho video mà không chỉ định bước làm lại, để server tự chạy lại các bước đã cũ. Trong lúc job chạy, thẻ và nút Vietsub hiện tiến độ như một job dịch thường. Khi job xong, phụ đề mới SHALL được tải và hiển thị mà không cần tải lại trang.

#### Scenario: Làm mới thành công
- **WHEN** người dùng bấm "Làm mới" trên video có `stale_from` là `sentences`
- **THEN** thẻ hiện trạng thái đang xử lý kèm bước và %
- **AND** khi job xong, phụ đề trên video được thay bằng bản mới và dòng báo phụ đề cũ biến mất

#### Scenario: Làm mới thất bại
- **WHEN** job làm mới lỗi (ví dụ API key hết hạn)
- **THEN** thẻ hiện lỗi kèm thông điệp của server
- **AND** phụ đề cũ vẫn hiển thị trên video
