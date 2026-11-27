# Spec Delta

## ADDED Requirements

### Requirement: Popup chia tab
Popup SHALL có ba tab ở đầu: "Phụ đề" (mọi nội dung popup có trước change này), "Glossary" (glossary của người dùng) và "Dịch vụ AI". Popup mở ở tab đã chọn lần trước, lần đầu là "Phụ đề". Đổi tab MUST NOT làm mất file phụ đề đang chọn dở hay giá trị đang gõ trong tab khác khi popup chưa đóng.

#### Scenario: Mở popup lần đầu
- **WHEN** người dùng mở popup lần đầu sau khi cài bản có change này
- **THEN** tab "Phụ đề" đang chọn và hiện thẻ video, file phụ đề, kết nối server, tuỳ chọn hiển thị như trước

#### Scenario: Nhớ tab
- **WHEN** người dùng chọn tab "Dịch vụ AI", đóng popup rồi mở lại
- **THEN** popup mở ở tab "Dịch vụ AI"

#### Scenario: Đổi tab giữ file đang chọn
- **WHEN** người dùng chọn file `.srt` tiếng Anh ở tab "Phụ đề", chuyển sang tab "Glossary" rồi quay lại
- **THEN** file `.srt` vẫn hiện là đang chọn, chưa áp dụng

### Requirement: Accept trước thao tác tốn phí hoặc sửa dữ liệu trong bảng Kiểm tra
Trong bảng Kiểm tra, extension MUST NOT gửi yêu cầu dịch lại, bỏ qua hay cho phép từ khi người dùng chưa bấm Accept cho thao tác đó. Trước khi Accept, bảng SHALL nêu rõ thao tác, phạm vi (số câu, các từ) và chi phí ước tính nếu thao tác tốn phí. Nút "Dịch" của hộp tra từ là thao tác chủ động của người dùng và không cần thêm bước Accept.

#### Scenario: Chọn nhiều câu để dịch lại
- **WHEN** người dùng chọn 5 câu có vấn đề "từ tiếng Anh" và bấm "Dịch lại"
- **THEN** bảng hiện xác nhận "dịch lại 5 câu" kèm chi phí ước tính và nút Accept, chưa có request nào tới server
- **AND** chỉ khi bấm Accept, yêu cầu dịch lại 5 câu đó mới được gửi và bảng hiện tiến độ job

#### Scenario: Chọn tất cả câu đang hiện
- **WHEN** bảng lọc theo "Từ tiếng Anh" đang hiện 8 câu cùng còn từ "self-improvement" và người dùng bấm "Chọn tất cả (8)"
- **THEN** cả 8 câu được chọn, nút đổi thành "Dịch lại 8 câu" kèm chi phí ước tính
- **AND** bấm nút đó rồi Accept chỉ gửi một yêu cầu dịch lại cho cả 8 câu, chưa có request nào trước khi Accept

#### Scenario: Huỷ trước khi Accept
- **WHEN** người dùng bấm "Dịch lại" rồi bấm Huỷ ở bước xác nhận
- **THEN** không có request nào tới server và danh sách giữ nguyên

#### Scenario: Cho phép một từ
- **WHEN** người dùng bấm "Luôn cho phép" cho "internet" ở một câu rồi bấm Accept
- **THEN** chỉ sau khi bấm Accept, yêu cầu thêm "internet" vào danh sách cho phép mới được gửi

## MODIFIED Requirements

### Requirement: Khung thuật ngữ
Khi câu EN của cue đang hiển thị chứa từ có trong glossary của người dùng (theo capability `term-glossary`), extension SHALL hiện một khung ở phía trái màn hình, nằm phía trên vùng phụ đề, liệt kê mỗi mục trên một dòng theo dạng `<Từ> /<IPA>/ (<từ loại>): <Nghĩa>` (ví dụ `Habit /ˈhæb.ɪt/ (n): Thói quen`), ở mọi lần từ đó xuất hiện. Khi cue không chứa từ nào của glossary, khung MUST ẩn.

#### Scenario: Cue có hai thuật ngữ
- **WHEN** glossary của người dùng có "loss" và "gradient descent", và cue đang hiển thị có câu EN "We minimize the loss with gradient descent."
- **THEN** khung hiện hai dòng cho "loss" và "gradient descent", mỗi dòng có cách đọc, từ loại và nghĩa đã lưu theo đúng dạng trên (ví dụ `Gradient descent /ˌɡreɪ.di.ənt dɪˈsent/ (n): Thuật toán giảm đạo hàm`)

#### Scenario: Nghĩa vừa một dòng
- **WHEN** cue có mục `Share my thoughts /ʃeə maɪ θɔːts/ (phrase): Chia sẻ suy nghĩ của mình` trên video rộng như khung xem thường của YouTube
- **THEN** mục nằm trên một dòng; khung được rộng tới bằng vùng phụ đề, chỉ mục dài hơn thế mới xuống dòng

#### Scenario: Thuật ngữ lặp lại ở cue sau
- **WHEN** "gradient descent" xuất hiện lại ở một cue sau đó
- **THEN** khung lại hiện dòng "gradient descent"

#### Scenario: Từ chưa tra
- **WHEN** cue đang hiển thị chứa "stochastic" nhưng glossary của người dùng không có "stochastic"
- **THEN** khung không có dòng nào cho "stochastic"

#### Scenario: Tắt khung thuật ngữ
- **WHEN** người dùng tắt khung thuật ngữ trong cài đặt
- **THEN** khung không hiển thị với mọi cue cho đến khi bật lại

### Requirement: Tải lại phụ đề sau khi bản dịch hoặc glossary đổi
Sau khi một thao tác từ bảng Kiểm tra làm đổi bản dịch của video đang xem hoàn tất, extension SHALL tải lại phụ đề và danh sách kiểm tra của video đó mà người dùng không phải tải lại trang. Khi glossary của người dùng đổi (tra từ, xoá mục), khung thuật ngữ SHALL cập nhật mà không cần tải lại phụ đề hay trang.

#### Scenario: Dịch lại xong
- **WHEN** job dịch lại câu 152 hoàn tất trong khi video đang phát
- **THEN** cue của câu 152 hiển thị bản dịch mới mà không phải tải lại trang
- **AND** câu 152 không còn trong danh sách nếu vấn đề đã được sửa

#### Scenario: Ghi glossary xong
- **WHEN** video đang dừng ở cue có câu EN chứa "linear layer" và người dùng tra "linear layer" thành công
- **THEN** khung thuật ngữ hiện dòng "linear layer" kèm cách đọc và nghĩa vừa tra mà không phải tải lại trang

#### Scenario: Xoá mục glossary khi đang xem
- **WHEN** video đang dừng ở cue có "loss" trong khung thuật ngữ và người dùng xoá "loss" trong tab "Glossary"
- **THEN** khung thuật ngữ trên trang không còn dòng "loss" mà không phải tải lại trang

### Requirement: Bảng Kiểm tra bản dịch trên trang xem video
Trên trang xem video đã dịch, extension SHALL có một bảng "Kiểm tra bản dịch" dạng panel cố định bên phải trang, mở bằng nút ở mép phải hoặc từ popup. Bảng liệt kê vấn đề theo nhóm (câu, đã bỏ qua) kèm số đếm. Mọi số đếm trên bảng, nút mép phải và popup tính theo câu. Mỗi mục câu hiện mốc thời gian, câu EN, câu VI có tô sáng phần bị báo và lý do. Bảng không bắt buộc hiển thị ở chế độ toàn màn hình.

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

#### Scenario: Không còn nhóm glossary
- **WHEN** người dùng mở bảng Kiểm tra của bất kỳ video nào
- **THEN** bảng không có nhóm glossary và không có nút "Thêm vào glossary", "Luôn dịch", "Loại trừ" hay "Loại trừ thuật ngữ"

### Requirement: Số vấn đề và nút Kiểm tra trong popup
Khi tab đang mở là trang xem một video đã dịch, popup SHALL hiện số câu còn vấn đề chưa bỏ qua của video đó và nút "Kiểm tra" mở bảng Kiểm tra trên trang. Khi tab đang mở không phải trang xem video đã dịch, popup SHALL nêu rõ điều đó và không hiện nút.

#### Scenario: Mở popup trên video có vấn đề
- **WHEN** tab đang mở là video đã dịch có 12 câu còn vấn đề chưa bỏ qua và người dùng mở popup
- **THEN** popup hiện "12 mục cần xem" và nút "Kiểm tra"
- **AND** bấm "Kiểm tra" thì bảng Kiểm tra mở trên trang video đó

#### Scenario: Mở popup ngoài trang video
- **WHEN** tab đang mở là trang chủ YouTube
- **THEN** popup không hiện nút "Kiểm tra" và nêu cần mở một video đã dịch

### Requirement: Không lộ khoá API
Extension MUST NOT lưu hay nhận lại khoá API của bất kỳ dịch vụ AI nào; mọi request tới dịch vụ trả phí (kể cả tra từ và kiểm tra key) đi qua server local. Key người dùng nhập ở tab "Dịch vụ AI" chỉ tồn tại trong ô nhập cho tới khi được mã hoá và gửi tới server theo capability `ai-providers`.

#### Scenario: Kiểm tra lưu trữ của extension
- **WHEN** người dùng đã lưu đủ bốn key ở tab "Dịch vụ AI", rồi kiểm tra toàn bộ dữ liệu extension đã lưu (`storage.local`, `storage.sync`, `storage.session`, IndexedDB)
- **THEN** không có khoá API nào trong đó, chỉ có dạng che và trạng thái

#### Scenario: Extension không gọi thẳng dịch vụ AI
- **WHEN** người dùng tra từ, kiểm tra key và tạo phụ đề
- **THEN** service worker chỉ gửi request tới server local, không request nào tới host của OpenAI, Deepgram, Rev.ai hay AssemblyAI

## REMOVED Requirements

### Requirement: Cảnh báo xung đột khi cho phép hoặc luôn dịch một từ
**Reason**: Danh sách luôn dịch (`từ: ~`) của file ghi đè bị bỏ nên không còn xung đột với danh sách cho phép.
**Migration**: Không cần thao tác; "Luôn cho phép" vẫn hoạt động, không còn thanh nêu xung đột.

### Requirement: Xung đột có sẵn hiện trong bảng Kiểm tra
**Reason**: Như trên, không còn danh sách luôn dịch để xung đột.
**Migration**: Không cần thao tác. File ghi đè cũ bị xoá bằng lệnh `vietsub cleanup-glossary`.

### Requirement: Accept trước mọi thao tác tốn phí hoặc sửa dữ liệu
**Reason**: Các thao tác ghi glossary, gợi ý nghĩa, loại trừ bị bỏ; nút "Dịch" của tra từ không đi qua bước Accept.
**Migration**: Thay bằng requirement "Accept trước thao tác tốn phí hoặc sửa dữ liệu trong bảng Kiểm tra" (dịch lại, bỏ qua, cho phép từ vẫn cần Accept).
