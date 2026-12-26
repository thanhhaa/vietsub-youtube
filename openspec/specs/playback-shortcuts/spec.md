# playback-shortcuts Specification

## Purpose

Cho phép người xem điều khiển phát video YouTube theo từng câu của phụ đề Vietsub bằng bàn phím (câu trước, nghe lại, câu
sau) mà không làm mất phím tắt sẵn có của YouTube.

## Requirements

### Requirement: Tua theo câu bằng A/S/D
Khi phụ đề Vietsub đang bật trên trang xem video, phím A SHALL tua tới đầu câu hiện tại nếu thời điểm phát đã quá đầu câu
đó hơn 3 giây, ngược lại tới đầu câu trước; phím S SHALL tua tới đầu câu hiện tại; phím D SHALL tua tới đầu câu sau. "Câu hiện
tại" là câu chứa cue cuối cùng đã bắt đầu; trong khoảng lặng, đó là câu vừa nói. Khi Voice sub đang đọc (kể cả lúc giọng trễ hoặc
video đang dừng chờ), phím S SHALL tua tới đầu câu giọng đang đọc.

#### Scenario: Nghe lại câu đang nói
- **WHEN** video đang phát ở giây thứ 4 của câu 12 (câu 12 gồm ba cue) và người dùng nhấn S
- **THEN** video tua tới thời điểm bắt đầu cue đầu tiên của câu 12

#### Scenario: Lùi một câu
- **WHEN** video đang ở giây thứ 2 của câu 12 và người dùng nhấn A
- **THEN** video tua tới đầu câu 11

#### Scenario: Đã vào câu quá 3 giây
- **WHEN** video đang ở giây thứ 8 của câu 12 (câu dài 12 giây) và người dùng nhấn A
- **THEN** video tua tới đầu câu 12; nhấn A lần nữa ngay sau đó thì tua tới đầu câu 11

#### Scenario: Sang câu sau
- **WHEN** video đang ở giữa câu 12 và người dùng nhấn D
- **THEN** video tua tới đầu câu 13

#### Scenario: Nhấn A liên tiếp
- **WHEN** video đang ở giây thứ 2 của câu 12 và người dùng nhấn A ba lần liền nhau
- **THEN** video lần lượt tới đầu câu 11, 10 rồi 9

#### Scenario: Khoảng lặng sau câu
- **WHEN** câu 12 vừa nói xong, video đang ở khoảng lặng trước câu 13 và người dùng nhấn S
- **THEN** video tua tới đầu câu 12; nhấn A khi đã quá đầu câu 12 hơn 3 giây cũng tua tới đầu câu 12

#### Scenario: Câu đầu và câu cuối
- **WHEN** video đang ở câu đầu tiên và người dùng nhấn A, hoặc đang ở câu cuối cùng và người dùng nhấn D
- **THEN** nhấn A tua tới đầu câu đầu tiên; nhấn D không làm gì

#### Scenario: Trước câu đầu tiên
- **WHEN** video đang ở thời điểm trước cue đầu tiên
- **THEN** nhấn D tua tới đầu câu đầu tiên; nhấn A hoặc S không làm gì

#### Scenario: Nghe lại câu giọng đang đọc
- **WHEN** Voice sub đang đọc câu 12 nhưng video đã sang giây đầu của câu 13, và người dùng nhấn S
- **THEN** video tua tới đầu câu 12, không phải đầu câu 13; nhấn A hoặc D vẫn tính theo vị trí của video

### Requirement: Luôn phát sau khi tua theo câu
Sau khi tua bằng A, S hoặc D, video SHALL phát từ đầu câu đích, kể cả khi trước đó đang dừng, và SHALL phát tiếp bình
thường qua cuối câu, không tự dừng.

#### Scenario: Đang dừng rồi nghe lại
- **WHEN** video đang dừng ở giữa câu 12 và người dùng nhấn S
- **THEN** video phát từ đầu câu 12 và tiếp tục sang câu 13 mà không dừng

### Requirement: Đơn vị là câu hoàn chỉnh
Một bước của A/S/D SHALL là một câu hoàn chỉnh, không phải một cue. Với phụ đề từ server local, câu là câu do pipeline ghép
(kể cả câu bị cắt vì quá dài mà không có dấu chấm), áp dụng cả cho video dịch trước change này.

#### Scenario: Câu dài chia nhiều cue
- **WHEN** câu 12 gồm ba cue, video đang ở cue thứ ba của câu 12 (đã quá đầu câu hơn 3 giây) và người dùng nhấn A rồi nhấn A lần nữa
- **THEN** lần đầu video tua tới đầu câu 12 (không dừng ở đầu cue thứ ba hay cue thứ hai), lần sau tua tới đầu câu 11

#### Scenario: Video dịch trước change này
- **WHEN** video đã dịch từ trước (cache không có số thứ tự câu trong cue) và người dùng nhấn A
- **THEN** video tua tới đầu câu trước theo đúng ranh giới câu của pipeline, video không bị báo là phụ đề cũ

### Requirement: Ranh giới câu với phụ đề nạp tay
Với phụ đề nạp tay có số thứ tự câu (`cues.json` do pipeline xuất ra), ranh giới câu SHALL theo số thứ tự đó. Không có số
thứ tự câu (`.srt`, `cues.json` cũ), một câu SHALL kết thúc ở cue có chữ (EN, hoặc VI khi không có EN) tận cùng bằng dấu
kết thúc câu (`.`, `?`, `!`, `…`, kể cả khi theo sau là dấu ngoặc hay ngoặc kép), hoặc trước khoảng lặng từ 2 giây.

#### Scenario: Nạp en.srt và vi.srt
- **WHEN** video dùng phụ đề nạp từ `.srt`, cue "We minimize the loss" và "with gradient descent." liền nhau, video đang ở cue thứ hai và người dùng nhấn S
- **THEN** video tua tới đầu cue "We minimize the loss"

#### Scenario: Khoảng lặng dài không có dấu chấm
- **WHEN** `.srt` có cue "so the idea is" kết thúc ở giây 10 và cue kế tiếp bắt đầu ở giây 13, video đang ở cue kế tiếp và người dùng nhấn S
- **THEN** video tua tới giây 13

### Requirement: Điều kiện bắt phím tắt
A/S/D SHALL chỉ có tác dụng khi phụ đề Vietsub đang bật cho video (kể cả khi hộp nổi đang mở). Phím MUST NOT bị bắt — để
trang và YouTube xử lý như bình thường — khi: Vietsub tắt hoặc video chưa có phụ đề; hộp tra từ đang mở; focus ở ô nhập
chữ, vùng soạn thảo hoặc bảng Kiểm tra; bộ gõ đang ghép chữ; có Ctrl, ⌘, Alt hoặc Shift; đang chiếu quảng cáo.

#### Scenario: Gõ bình luận
- **WHEN** phụ đề Vietsub đang bật và người dùng gõ "das" trong ô bình luận YouTube
- **THEN** chữ "das" vào ô bình luận và video không tua

#### Scenario: Hộp tra từ đang mở
- **WHEN** hộp tra từ đang mở và người dùng nhấn S
- **THEN** video không tua

#### Scenario: Vietsub tắt
- **WHEN** video có phụ đề nhưng người dùng đã tắt Vietsub, rồi nhấn D
- **THEN** video không tua

#### Scenario: Có phím bổ trợ
- **WHEN** phụ đề Vietsub đang bật và người dùng nhấn ⌘+A hoặc Shift+D
- **THEN** video không tua và tổ hợp phím hoạt động như khi không có extension

#### Scenario: Quảng cáo
- **WHEN** quảng cáo đang chiếu và người dùng nhấn A
- **THEN** video không tua

### Requirement: Không ảnh hưởng phím tắt của YouTube
Extension MUST NOT đổi hành vi các phím tắt mặc định của YouTube (J, K, L, ←, →, Space, F, M…), kể cả khi phụ đề Vietsub
đang bật.

#### Scenario: Phím J khi Vietsub bật
- **WHEN** phụ đề Vietsub đang bật và người dùng nhấn J
- **THEN** YouTube lùi 10 giây như mặc định

#### Scenario: Thử trên Chrome thật
- **WHEN** người dùng mở một video đã dịch trên Chrome thật, bật Vietsub, nhấn A, S, D rồi ←, J, Space, kể cả ở chế độ toàn màn hình
- **THEN** A/S/D tua theo câu như các yêu cầu trên, còn ←, J, Space hoạt động như mặc định của YouTube
