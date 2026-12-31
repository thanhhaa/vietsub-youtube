# voice-sub Specification

## Purpose
Cho người dùng nghe bản dịch tiếng Việt của video YouTube bằng giọng đọc, khớp theo từng câu với video đang phát, để theo dõi nội dung khi không nhìn màn hình, với chi phí chỉ phát sinh cho phần thực sự nghe.

## Requirements

### Requirement: Nút Voice sub trên player
Khi video có phụ đề từ server local hoặc có file giọng đã áp dụng, player SHALL có nút "Voice sub" để bật/tắt đọc bản dịch, thể hiện trạng thái tắt, đang chuẩn bị, đang bật. Nút dùng được cả khi phụ đề Vietsub đang tắt. Voice sub MUST tắt khi mở hoặc tải lại một video, và chỉ bật khi người dùng bấm nút.

#### Scenario: Bật voice sub
- **WHEN** video đã dịch đang phát và người dùng bấm "Voice sub"
- **THEN** nút chuyển sang đang chuẩn bị rồi đang bật, và giọng đọc bắt đầu từ câu gần nhất có thể đọc

#### Scenario: Tắt voice sub
- **WHEN** giọng đang đọc và người dùng bấm "Voice sub"
- **THEN** giọng dừng ngay, tiếng gốc trở lại âm lượng bình thường, không request tạo giọng nào được gửi thêm

#### Scenario: Sang video khác
- **WHEN** voice sub đang bật ở video A và trang chuyển sang video B đã dịch (người dùng bấm hoặc YouTube tự phát tiếp)
- **THEN** giọng của video A dừng ngay, voice sub ở video B đang tắt và không có request tạo giọng nào cho video B

#### Scenario: Phụ đề đang tắt
- **WHEN** người dùng tắt phụ đề Vietsub trong lúc voice sub đang bật
- **THEN** phụ đề biến mất còn giọng vẫn đọc tiếp

#### Scenario: Phụ đề nạp tay
- **WHEN** video đang dùng phụ đề nạp từ `.srt` hoặc `cues.json` và không có file giọng đã áp dụng
- **THEN** player không có nút "Voice sub" và popup nêu voice sub cần phụ đề từ server local hoặc file giọng

#### Scenario: Phụ đề nạp tay kèm file giọng
- **WHEN** video đang dùng phụ đề nạp từ `cues.json` và có file giọng đã áp dụng
- **THEN** player có nút "Voice sub"

### Requirement: Đọc theo câu khớp thời gian video
Khi voice sub bật, mỗi câu hoàn chỉnh của bản dịch SHALL được đọc một lần, theo thứ tự, bắt đầu không sớm hơn thời điểm bắt đầu câu trong video. Các câu MUST NOT đọc chồng lên nhau. Chữ được đọc là chữ tiếng Việt của phụ đề đang dùng.

#### Scenario: Câu gồm nhiều cue
- **WHEN** câu 12 được chia thành ba cue và video phát tới đầu câu 12
- **THEN** cả câu 12 được đọc liền một lần, bắt đầu ở đầu cue thứ nhất

#### Scenario: Dừng và phát lại
- **WHEN** người dùng dừng video lúc giọng đang ở giữa câu 12 rồi phát lại
- **THEN** giọng dừng cùng video và đọc tiếp phần còn lại của câu 12

#### Scenario: Đổi tốc độ phát
- **WHEN** video đang phát ở tốc độ 1,5×
- **THEN** giọng đọc nhanh theo 1,5× (cộng thêm phần bắt kịp nếu có), cao độ giọng không đổi

#### Scenario: Quảng cáo
- **WHEN** quảng cáo bắt đầu chiếu lúc giọng đang đọc
- **THEN** giọng dừng, âm lượng quảng cáo không bị giảm, và giọng đọc lại theo vị trí video sau khi quảng cáo kết thúc

### Requirement: Tua video khi voice sub bật
Khi vị trí phát nhảy tới điểm khác, giọng đang đọc SHALL dừng ngay. Khi giọng lấy từ server: nếu điểm mới cách đầu câu chứa nó không quá 1 giây, câu đó SHALL được đọc từ đầu; nếu xa hơn, giọng SHALL đọc từ câu kế tiếp. Khi phát từ file giọng thì theo requirement "Phát giọng từ file theo video" của capability `voice-audio-file`.

#### Scenario: Nghe lại bằng phím S
- **WHEN** voice sub và phụ đề đang bật, giọng đang đọc câu 12 và người dùng nhấn S
- **THEN** giọng dừng rồi đọc lại câu 12 từ đầu, kể cả khi giọng trễ và video đã sang câu 13 hoặc đang dừng chờ

#### Scenario: Tua vào giữa câu
- **WHEN** giọng lấy từ server và người dùng tua tới giây thứ 5 của câu 30 (dài 9 giây)
- **THEN** câu 30 không được đọc, tiếng gốc ở âm lượng bình thường cho tới khi câu 31 được đọc

### Requirement: Bắt kịp khi câu đọc dài hơn chỗ của nó
Khi giọng lấy từ server và câu đọc dài hơn khoảng thời gian tới câu có lời kế tiếp, giọng SHALL được tăng tốc vừa đủ, tối đa 1,3 lần so với tốc độ phát của video, và giữ nguyên cao độ. Khi đã qua đầu câu kế tiếp 1 giây mà câu hiện tại chưa đọc xong, extension SHALL dừng video, rồi tự phát tiếp khi câu đọc xong. Khi phát từ file giọng, extension MUST NOT dừng video để chờ.

#### Scenario: Tăng tốc là đủ
- **WHEN** câu 12 đọc mất 6 giây ở tốc độ thường và câu 13 bắt đầu sau câu 12 đúng 5 giây
- **THEN** câu 12 được đọc ở 1,2× và video không dừng

#### Scenario: Phải dừng video
- **WHEN** câu 12 đọc mất 9,1 giây ở tốc độ thường và câu 13 bắt đầu sau câu 12 đúng 5 giây
- **THEN** câu 12 được đọc ở 1,3×, video dừng khi đã qua đầu câu 13 một giây, rồi tự phát tiếp khoảng 1 giây sau, và câu 13 được đọc ngay

#### Scenario: Người dùng bấm phát lúc video đang chờ
- **WHEN** video đang dừng để chờ giọng và người dùng bấm phát
- **THEN** video phát tiếp ngay và không bị dừng lại vì cùng câu đó

#### Scenario: Tra từ lúc video đang chờ
- **WHEN** video đang dừng để chờ giọng và người dùng bấm một từ trên dòng tiếng Anh
- **THEN** giọng dừng, video không tự phát trong lúc hộp tra từ mở, và khi đóng hộp thì video cùng giọng chạy tiếp

### Requirement: Giảm tiếng gốc khi đọc
Trong lúc giọng đọc, tiếng gốc SHALL giảm còn phần trăm người dùng chọn (0–100%, bước 5, mặc định 20%) của âm lượng YouTube hiện tại, và SHALL trở lại đủ âm lượng khi không có câu nào được đọc trong hơn 1,5 giây tới hoặc khi voice sub tắt. Giọng đọc theo âm lượng và nút tắt tiếng của YouTube. Extension MUST NOT đổi giá trị âm lượng hiện trên thanh của YouTube.

#### Scenario: Mức mặc định
- **WHEN** âm lượng YouTube là 80%, mức tiếng gốc là 20% và một câu bắt đầu được đọc
- **THEN** tiếng gốc phát ở 16%, giọng đọc ở 80% và thanh âm lượng YouTube vẫn hiện 80%

#### Scenario: Đổi âm lượng lúc đang đọc
- **WHEN** giọng đang đọc và người dùng kéo âm lượng YouTube từ 80% xuống 50%
- **THEN** giọng đọc theo 50%, tiếng gốc còn 10%, và khi đọc xong tiếng gốc trở lại 50%

#### Scenario: Tắt tiếng
- **WHEN** người dùng tắt tiếng YouTube (phím M) lúc giọng đang đọc
- **THEN** cả tiếng gốc và giọng đọc đều im; bật tiếng lại thì cả hai nghe được lại

#### Scenario: Chỉnh mức trong popup
- **WHEN** người dùng kéo "Âm lượng tiếng gốc khi đọc" về 0% lúc giọng đang đọc
- **THEN** tiếng gốc im ngay trong lúc giọng đọc, và mức 0% được ghi nhớ giữa các lần mở trình duyệt

### Requirement: Nghe khi tab ở nền
Voice sub SHALL hoạt động như bình thường khi tab YouTube bị ẩn, cửa sổ thu nhỏ, hoặc người dùng đang ở ứng dụng khác.

#### Scenario: Làm việc ở cửa sổ khác
- **WHEN** voice sub đang bật và người dùng chuyển sang tab khác trong 10 phút (thử tay trên Chrome thật)
- **THEN** các câu vẫn được đọc đúng thứ tự, trễ so với đầu câu không quá 1,5 giây

### Requirement: Chỉ tạo giọng quanh chỗ đang nghe
Khi voice sub bật, extension SHALL chỉ yêu cầu giọng cho câu tại vị trí phát và các câu bắt đầu trong 60 giây tiếp theo. Khi voice sub tắt, MUST NOT có request tạo giọng nào. Câu chưa có giọng lúc tới lượt SHALL được bỏ qua với tiếng gốc ở âm lượng bình thường; video MUST NOT dừng để chờ tạo giọng.

#### Scenario: Bỏ dở video
- **WHEN** người dùng bật voice sub ở đầu video 60 phút rồi tắt ở phút thứ 5
- **THEN** không câu nào bắt đầu sau khoảng phút thứ 6 được gửi tới dịch vụ đọc

#### Scenario: Câu chưa tạo kịp
- **WHEN** giọng của câu 20 chưa về khi video đã qua đầu câu 20 quá 1,5 giây, còn câu 21 đã có
- **THEN** câu 20 không được đọc, tiếng gốc nghe bình thường, và câu 21 được đọc đúng lúc

### Requirement: Cache giọng theo nội dung câu
Server SHALL lưu giọng đã tạo theo nội dung chữ và giọng đọc, và trả lại từ cache khi được hỏi lại. Trong cùng một video, với cùng nội dung và giọng đọc, server MUST NOT gọi dịch vụ quá một lần thành công, kể cả khi có nhiều request cùng lúc. Tạo giọng MUST NOT làm phụ đề bị báo là cũ.

#### Scenario: Nghe lại
- **WHEN** người dùng nghe lại một đoạn đã nghe hôm trước, sau khi server khởi động lại
- **THEN** mọi câu của đoạn đó lấy từ cache và không có request nào tới dịch vụ đọc

#### Scenario: Dịch lại một câu
- **WHEN** câu 152 được dịch lại thành chữ khác và người dùng nghe đoạn có câu 152
- **THEN** chỉ câu 152 được tạo giọng mới, các câu khác lấy từ cache

#### Scenario: Hai request cùng lúc
- **WHEN** hai request cho cùng một câu chưa có cache tới server cùng lúc
- **THEN** dịch vụ đọc (mock) được gọi đúng một lần và cả hai request nhận được giọng

### Requirement: Chỉ đọc lời nói
Trước khi tạo giọng, server SHALL bỏ khỏi chữ được đọc phần mô tả âm thanh trong ngoặc vuông và nhãn người nói đứng ở đầu một lượt nói (đầu câu, sau mô tả âm thanh, sau dấu kết câu hoặc gạch ngang). Khi không phân biệt chắc chắn được nhãn hay mô tả âm thanh với lời nói, server SHALL giữ nguyên chữ. Câu không còn chữ nào SHALL được coi là không có lời: không gọi dịch vụ đọc, không tính phí, tiếng gốc giữ âm lượng bình thường. Phụ đề hiển thị MUST NOT đổi.

#### Scenario: Nhãn và tiếng động
- **WHEN** bản dịch là "[CƯỜI] SARA BEERY: Được rồi." hoặc "(Sami) Tuyệt."
- **THEN** chữ gửi tới dịch vụ đọc là "Được rồi." và "Tuyệt."

#### Scenario: Chữ giống nhãn nhưng là lời nói
- **WHEN** bản dịch là "API: giao diện lập trình.", "(A) là đáp án." hoặc "Với mọi index [i] [j]"
- **THEN** chữ gửi tới dịch vụ đọc giữ nguyên như bản dịch

#### Scenario: Câu chỉ có tiếng động
- **WHEN** bản dịch là "[TIẾNG KÉT] [TIẾNG CLICK]"
- **THEN** không có request nào tới dịch vụ đọc và câu trước không bị tăng tốc hay dừng video vì câu này

### Requirement: Tạo giọng qua server local
Request tạo giọng SHALL đi từ extension tới server local, chỉ gồm ID video và số thứ tự câu; server tự lấy chữ từ phụ đề đã lưu và gọi dịch vụ đọc bằng key ở server. Endpoint này MUST chỉ nhận request từ extension đã cấu hình, theo yêu cầu "Chỉ extension được quản lý key" của capability `ai-providers`.

#### Scenario: Request không có chữ và key
- **WHEN** voice sub yêu cầu giọng cho câu 12
- **THEN** request tới server chỉ có ID video và số 12, không có chữ của câu và không có key

#### Scenario: Trang web khác gọi endpoint
- **WHEN** request tạo giọng có `Origin` là `https://example.com`
- **THEN** server trả 403 và không gọi dịch vụ đọc

#### Scenario: Câu không tồn tại
- **WHEN** request yêu cầu câu 9999 của video có 113 câu, hoặc video chưa dịch
- **THEN** server trả 404 và không gọi dịch vụ đọc

### Requirement: Hiện lượng đã dùng và chi phí
Server SHALL ghi số ký tự đã gửi thành công tới dịch vụ đọc cho từng video và tính chi phí ước tính theo bảng giá của dự án. Khi voice sub đã được bật trên video đang mở, thẻ trạng thái trong popup SHALL hiện trạng thái voice sub, số ký tự và chi phí đó; phát từ file giọng thì chỉ hiện trạng thái. Câu lấy từ cache MUST NOT làm tăng số này.

#### Scenario: Xem chi phí
- **WHEN** video đã tạo giọng 12.345 ký tự với giá 30 USD mỗi 1 triệu ký tự và người dùng mở popup lúc voice sub đang bật
- **THEN** thẻ hiện voice sub đang bật, "12.345 ký tự" và "≈ $0.37"

#### Scenario: Nghe lại không tăng
- **WHEN** người dùng nghe lại đoạn đã có trong cache
- **THEN** số ký tự và chi phí không đổi

#### Scenario: Phát từ file giọng
- **WHEN** voice sub đang phát từ file giọng đã áp dụng và người dùng mở popup
- **THEN** thẻ hiện voice sub đang bật, không kèm số ký tự hay chi phí

### Requirement: Báo lỗi voice sub
Khi không tạo được giọng vì chưa có key Google Cloud, key sai, API chưa bật, hết hạn mức thanh toán, server không chạy hoặc server từ chối extension, voice sub SHALL tắt và hiện thông báo tiếng Việt nêu đúng nguyên nhân cùng cách sửa. Lỗi tạm thời SHALL chỉ bỏ qua câu đó; ba câu liên tiếp lỗi thì voice sub tắt kèm thông báo. Thông báo MUST NOT chứa key.

#### Scenario: Chưa có key
- **WHEN** chưa có key Google Cloud ở đâu cả và người dùng bấm "Voice sub"
- **THEN** voice sub tắt, thông báo hướng dẫn nhập key Google Cloud ở tab "Dịch vụ AI" hoặc đặt `GOOGLE_TTS_API_KEY` trong `server/.env`, không có request nào tới Google

#### Scenario: Lỗi tạm thời một câu
- **WHEN** dịch vụ đọc (mock) quá thời gian chờ ở câu 20 rồi bình thường trở lại
- **THEN** câu 20 không được đọc, voice sub vẫn bật và câu 21 được đọc

#### Scenario: Server tắt giữa chừng
- **WHEN** server local dừng lúc voice sub đang bật
- **THEN** voice sub tắt kèm hướng dẫn khởi động server, tiếng gốc trở lại âm lượng bình thường, video vẫn phát

#### Scenario: Cảnh báo khi khởi động server
- **WHEN** chạy `vietsub serve` mà kho key và `server/.env` đều không có key Google Cloud
- **THEN** log có một dòng nói Voice sub chưa dùng được và cách thêm key; các tính năng khác chạy bình thường
