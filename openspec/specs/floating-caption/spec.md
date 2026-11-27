# floating-caption Specification

## Purpose

Hiển thị phụ đề Vietsub trong một hộp nổi nằm trên mọi cửa sổ và app khác, giống Chrome Live Caption. Người dùng vẫn đọc được phụ đề khi chuyển sang tab hoặc app khác trong lúc video YouTube tiếp tục phát.

## Requirements

### Requirement: Mở và đóng hộp nổi từ player
Trên trang xem video có phụ đề Vietsub, extension SHALL thêm nút "Hộp nổi" vào thanh điều khiển player, cạnh nút Vietsub. Bấm nút khi hộp đang đóng thì mở hộp nổi; bấm khi hộp đang mở thì đóng hộp. Nút MUST thể hiện hộp đang mở hay đóng. Khi video chưa có phụ đề, hoặc trình duyệt không hỗ trợ cửa sổ nổi, nút MUST NOT hiện.

#### Scenario: Mở hộp nổi
- **WHEN** video đang phát có phụ đề Vietsub đang bật và người dùng bấm nút "Hộp nổi"
- **THEN** một cửa sổ nổi mở ra, hiện phụ đề của video, và nút "Hộp nổi" ở trạng thái đang mở

#### Scenario: Bấm lần nữa để đóng
- **WHEN** hộp nổi đang mở và người dùng bấm nút "Hộp nổi" trên player
- **THEN** cửa sổ nổi đóng lại và nút trở về trạng thái đang đóng

#### Scenario: Đóng bằng nút của cửa sổ
- **WHEN** hộp nổi đang mở và người dùng đóng cửa sổ bằng nút đóng của chính cửa sổ đó
- **THEN** nút "Hộp nổi" trên player trở về trạng thái đang đóng

#### Scenario: Video chưa có phụ đề
- **WHEN** người dùng mở một video chưa có phụ đề Vietsub
- **THEN** thanh điều khiển player không có nút "Hộp nổi"

#### Scenario: Trình duyệt không hỗ trợ
- **WHEN** trình duyệt không có Document Picture-in-Picture
- **THEN** không có nút "Hộp nổi", và phụ đề trên video vẫn hoạt động như trước

### Requirement: Hộp nổi luôn hiện trên các cửa sổ khác
Hộp nổi SHALL nằm trên mọi cửa sổ khác, kể cả cửa sổ của app khác, cho tới khi người dùng đóng hộp hoặc đóng tab YouTube. Người dùng MUST kéo được hộp tới vị trí bất kỳ và đổi được cỡ hộp.

#### Scenario: Chuyển sang app khác
- **WHEN** hộp nổi đang mở và người dùng chuyển sang VS Code
- **THEN** hộp nổi vẫn hiện phía trên cửa sổ VS Code và phụ đề tiếp tục chạy theo video

#### Scenario: Đóng tab YouTube
- **WHEN** hộp nổi đang mở và người dùng đóng tab YouTube
- **THEN** hộp nổi đóng theo

### Requirement: Đồng bộ thời gian khi tab bị ẩn
Khi hộp nổi đang mở, câu đang phát trong hộp SHALL là câu chứa thời điểm phát hiện tại của video, với độ trễ không quá 100 ms. Điều này MUST đúng cả khi tab YouTube bị ẩn, cửa sổ Chrome bị thu nhỏ, hoặc người dùng đang dùng app khác.

#### Scenario: Tab YouTube bị ẩn
- **WHEN** hộp nổi đang mở, người dùng chuyển sang tab khác trong cùng cửa sổ Chrome, và video chạy tiếp tới một câu mới
- **THEN** câu mới hiện trong hộp không chậm quá 100 ms so với thời điểm bắt đầu của câu

#### Scenario: Đổi tốc độ phát
- **WHEN** hộp nổi đang mở và video phát ở tốc độ 2x
- **THEN** các câu trong hộp vẫn khớp thời điểm phát, không trễ dồn theo thời gian

### Requirement: Hộp nổi chỉ hiện câu đang nói
Hộp nổi SHALL chỉ hiện một câu phụ đề: câu đang nói. Hộp MUST NOT hiện câu trước hay câu sau. Khối gồm khung thuật ngữ và câu MUST nằm chính giữa hộp theo cả chiều ngang và chiều dọc, kể cả khi người dùng đổi cỡ hộp. Trước câu đầu tiên của video, phần chữ để trống.

#### Scenario: Đang nói giữa video
- **WHEN** câu 12 đang phát
- **THEN** phần chữ của hộp chỉ có câu 12, ở dạng sáng, các dòng căn giữa và cả khối nằm chính giữa hộp

#### Scenario: Chuyển câu
- **WHEN** câu 12 kết thúc và câu 13 bắt đầu ngay sau đó
- **THEN** phần chữ thay câu 12 bằng câu 13, vẫn chỉ một câu

### Requirement: Khoảng lặng giữ câu vừa nói
Trong khoảng lặng giữa hai câu, hộp nổi SHALL giữ câu vừa nói ở dạng nhạt cho tới khi câu sau bắt đầu, để phần chữ không chớp trống. Khung thuật ngữ MUST ẩn trong khoảng lặng.

#### Scenario: Khoảng lặng
- **WHEN** câu 12 vừa kết thúc và câu 13 chưa bắt đầu
- **THEN** hộp vẫn hiện câu 12 ở dạng nhạt, và khung thuật ngữ ẩn

### Requirement: Tua video thì hộp hiện ngay câu tại điểm mới
Khi người dùng tua video, hộp nổi SHALL hiện ngay câu tại thời điểm vừa tua tới, theo cùng quy tắc như khi phát liên tục, và không giữ lại câu của vị trí cũ.

#### Scenario: Tua tới
- **WHEN** hộp đang hiện câu 12 và người dùng tua tới 30:00, rơi vào câu 400
- **THEN** hộp chỉ hiện câu 400, ở dạng sáng

#### Scenario: Tua vào khoảng lặng
- **WHEN** người dùng tua tới thời điểm nằm giữa câu 399 và câu 400
- **THEN** hộp hiện câu 399 ở dạng nhạt

### Requirement: Chế độ hiển thị trong hộp nổi
Hộp nổi SHALL theo chế độ hiển thị đang chọn (chỉ tiếng Anh, chỉ tiếng Việt, song ngữ) và theo cỡ chữ trong cài đặt. Ở chế độ song ngữ, mỗi câu MUST hiện dòng tiếng Anh nhỏ và nhạt ở trên dòng tiếng Việt. Đổi chế độ hoặc cỡ chữ MUST áp ngay vào hộp đang mở.

#### Scenario: Song ngữ
- **WHEN** chế độ là song ngữ và câu đang phát có EN "we update the weights", VI "ta cập nhật weights"
- **THEN** hộp hiện "we update the weights" nhỏ, nhạt, ngay trên "ta cập nhật weights"

#### Scenario: Đổi chế độ khi hộp đang mở
- **WHEN** hộp nổi đang mở ở chế độ song ngữ và người dùng chọn chỉ tiếng Việt trong popup
- **THEN** câu đang hiện trong hộp chỉ còn dòng tiếng Việt, không phải mở lại hộp

### Requirement: Khung thuật ngữ trong hộp nổi
Khi câu EN đang phát chứa từ có trong glossary của người dùng (theo capability `term-glossary`) và công tắc "Khung thuật ngữ" đang bật, hộp nổi SHALL hiện phía trên câu đang nói một khung liệt kê các mục đó, mỗi mục một dòng theo dạng `<Từ> /<IPA>/ (<từ loại>): <Nghĩa>` (ví dụ `Habit /ˈhæb.ɪt/ (n): Thói quen`). Khung MUST ẩn khi không có câu nào đang phát, khi câu đó không chứa từ nào của glossary, hoặc khi công tắc đang tắt.

#### Scenario: Câu có thuật ngữ
- **WHEN** glossary của người dùng có "gradient descent" và câu đang phát có câu EN chứa "gradient descent"
- **THEN** đầu hộp hiện dòng "gradient descent" kèm cách đọc và nghĩa đã lưu

#### Scenario: Câu sau không có thuật ngữ
- **WHEN** câu kế tiếp bắt đầu và câu EN của nó không chứa từ nào của glossary
- **THEN** khung thuật ngữ trong hộp ẩn

#### Scenario: Xoá mục glossary khi hộp nổi đang mở
- **WHEN** hộp nổi đang hiện dòng "loss" trong khung thuật ngữ và người dùng xoá "loss" trong tab "Glossary"
- **THEN** khung thuật ngữ trong hộp không còn dòng "loss" mà không cần đóng mở lại hộp

### Requirement: Ẩn phụ đề trên video khi hộp nổi đang mở
Khi hộp nổi đang mở, extension SHALL ẩn phụ đề và khung thuật ngữ Vietsub trên video. Khi hộp đóng, phụ đề trên video MUST hiện lại theo trạng thái Vietsub hiện tại mà không phải tải lại trang. Tuỳ chọn ẩn phụ đề gốc YouTube giữ nguyên tác dụng.

#### Scenario: Mở hộp
- **WHEN** phụ đề Vietsub đang hiện trên video và người dùng mở hộp nổi
- **THEN** phụ đề trên video biến mất, phụ đề chỉ còn hiện trong hộp

#### Scenario: Đóng hộp
- **WHEN** Vietsub đang bật và người dùng đóng hộp nổi
- **THEN** phụ đề hiện lại trên video tại câu đang phát

### Requirement: Hộp nổi theo trạng thái của video
Hộp nổi SHALL phản ánh trạng thái của tab đang mở nó:
- khi đang chiếu quảng cáo: ẩn chữ và báo đang có quảng cáo;
- khi Vietsub bị tắt: báo phụ đề đang tắt;
- khi chuyển sang video khác trong cùng tab: xoá chữ của video cũ và hiện phụ đề của video mới; nếu video mới chưa có phụ đề, hoặc trang không còn là trang xem video, thì báo điều đó.

#### Scenario: Quảng cáo chen giữa
- **WHEN** hộp nổi đang mở và một quảng cáo bắt đầu phát
- **THEN** hộp không hiện câu nào và hiện thông báo đang có quảng cáo cho tới khi quảng cáo kết thúc

#### Scenario: Tắt Vietsub
- **WHEN** hộp nổi đang mở và người dùng bấm nút Vietsub để tắt
- **THEN** hộp xoá chữ và hiện thông báo phụ đề Vietsub đang tắt

#### Scenario: Chuyển sang video chưa dịch
- **WHEN** hộp nổi đang mở cho video A và người dùng bấm sang video B chưa có phụ đề
- **THEN** hộp không còn câu nào của video A và hiện thông báo video này chưa có phụ đề Vietsub

#### Scenario: Chuyển sang video đã dịch
- **WHEN** hộp nổi đang mở cho video A và người dùng bấm sang video B đã có phụ đề
- **THEN** hộp không còn câu nào của video A và hiện phụ đề của video B khi video B phát

### Requirement: Trạng thái hộp nổi trong popup
Khi tab đang mở là trang xem video có phụ đề, thẻ video trong popup SHALL cho biết hộp nổi đang mở hay đóng. Khi hộp đang mở, thẻ MUST có nút "Đóng hộp nổi". Khi hộp đang đóng, thẻ MUST hiện hướng dẫn bấm nút "Hộp nổi" trên player để mở. Popup MUST NOT tự mở hộp nổi.

#### Scenario: Hộp đang mở
- **WHEN** hộp nổi đang mở và người dùng mở popup trên tab video đó
- **THEN** thẻ video hiện hộp nổi đang mở kèm nút "Đóng hộp nổi"
- **AND** bấm nút thì hộp nổi đóng, phụ đề hiện lại trên video, và thẻ chuyển sang hướng dẫn mở hộp

#### Scenario: Hộp đang đóng
- **WHEN** video có phụ đề, hộp nổi đang đóng, và người dùng mở popup
- **THEN** thẻ video hiện hướng dẫn bấm nút "Hộp nổi" trên player, không có nút mở hộp
