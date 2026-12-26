# Spec Delta

## MODIFIED Requirements

### Requirement: Tua theo câu bằng A/S/D
Khi phụ đề Vietsub đang bật trên trang xem video, phím A SHALL tua tới đầu câu hiện tại nếu thời điểm phát đã quá đầu câu
hiện tại hơn 3 giây, ngược lại SHALL tua tới đầu câu trước câu hiện tại; phím S SHALL tua tới đầu câu hiện tại; phím D SHALL
tua tới đầu câu sau. "Câu hiện tại" là câu chứa cue cuối cùng đã bắt đầu tại thời điểm phát; trong khoảng lặng sau một câu,
đó là câu vừa nói. Riêng phím S, khi Voice sub đang đọc một câu (kể cả lúc giọng trễ và video đã sang câu sau, hoặc video đang dừng
chờ giọng), SHALL tua tới đầu câu mà giọng đang đọc.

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
