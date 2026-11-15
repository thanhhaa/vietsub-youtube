# Spec Delta

## ADDED Requirements

### Requirement: Báo cáo kiểm tra nêu xung đột giữa cho phép và luôn dịch
Báo cáo kiểm tra của một video SHALL kèm danh sách từ cho phép của người dùng, danh sách từ luôn dịch (`từ: ~`) của file ghi đè và danh sách xung đột: từ có trong cả hai, so không phân biệt hoa thường và tính dạng số nhiều. Từ cho phép có sẵn của hệ thống không tính là xung đột. Xung đột không phải vấn đề và MUST NOT được tính vào số đếm.

#### Scenario: Có xung đột
- **WHEN** danh sách cho phép có "data set" và file ghi đè có `data set: ~`
- **THEN** báo cáo có "data set" trong danh sách xung đột và số mục cần xem không đổi so với khi không có xung đột

#### Scenario: Dạng số nhiều
- **WHEN** danh sách cho phép có "parameters" và file ghi đè có `parameter: ~`
- **THEN** báo cáo có một xung đột giữa "parameters" và "parameter"

#### Scenario: Không có xung đột
- **WHEN** hai danh sách không có từ chung
- **THEN** danh sách xung đột rỗng

## MODIFIED Requirements

### Requirement: Danh sách từ tiếng Anh được cho phép
Hệ thống SHALL đọc một file danh sách từ tiếng Anh được phép, dùng chung cho mọi video, thêm được một từ vào file và gỡ được một từ khỏi file theo yêu cầu. Từ trong danh sách MUST NOT bị báo là từ tiếng Anh trong câu hay trong nghĩa glossary. File không tồn tại được hiểu là danh sách rỗng; file sai cú pháp làm yêu cầu danh sách kiểm tra lỗi kèm đường dẫn và vị trí lỗi. Khi gỡ, mọi dòng khác và comment MUST giữ nguyên, bản trước khi ghi được lưu thành bản sao. Yêu cầu cho phép một từ kèm tuỳ chọn giải quyết xung đột SHALL đồng thời gỡ mục luôn dịch (`từ: ~`) của từ đó (kể cả dạng số ít/số nhiều) khỏi file ghi đè. Nếu yêu cầu nêu video, glossary của video đó được áp dụng lại không tốn phí.

#### Scenario: Luôn cho phép một từ
- **WHEN** người dùng cho phép "internet" và câu VI của hai video khác nhau chứa "internet"
- **THEN** danh sách kiểm tra của cả hai video không báo "internet"

#### Scenario: File danh sách chưa tồn tại
- **WHEN** file danh sách cho phép chưa được tạo
- **THEN** danh sách kiểm tra được trả về bình thường

#### Scenario: Cho phép kèm giải quyết xung đột
- **WHEN** file ghi đè có `layer: ~` với comment cuối dòng, và client gửi yêu cầu cho phép "layer" kèm tuỳ chọn giải quyết xung đột và ID video A
- **THEN** danh sách cho phép có "layer", file ghi đè không còn dòng `layer: ~`, mọi dòng khác (kể cả comment) giữ nguyên và có bản sao trước khi ghi
- **AND** glossary của video A được áp dụng lại

#### Scenario: Cho phép không kèm giải quyết xung đột
- **WHEN** file ghi đè có `layer: ~` và client gửi yêu cầu cho phép "layer" không kèm tuỳ chọn giải quyết xung đột
- **THEN** danh sách cho phép có "layer" và file ghi đè không đổi

#### Scenario: Gỡ từ khỏi danh sách cho phép
- **WHEN** danh sách cho phép có các dòng "- input", "- data set", "- cost" và một comment đầu file, và client yêu cầu gỡ "Data Set"
- **THEN** file còn "- input", "- cost" và comment đầu file, không còn "data set"

### Requirement: Ghi file glossary ghi đè theo yêu cầu
Theo yêu cầu kèm các mục (thuật ngữ, nghĩa) hoặc các từ loại trừ, hệ thống SHALL ghi chúng vào file ghi đè: mục đã có thì sửa tại chỗ, mục mới thì thêm cuối file. Mọi comment, thứ tự và mục khác MUST giữ nguyên, bản trước khi ghi được lưu thành bản sao. Sau khi ghi, glossary được áp dụng lại cho video không tốn phí. Yêu cầu SHALL nhận thêm danh sách từ cần gỡ khỏi danh sách cho phép (kể cả dạng số ít/số nhiều); hệ thống gỡ các từ đó trước khi ghi file ghi đè. Nếu một trong hai file lỗi thì không file nào bị đổi.

#### Scenario: Thêm thuật ngữ mới
- **WHEN** client gửi mục "linear layer" với nghĩa "lớp tuyến tính, phép nhân ma trận cộng hệ số chệch" cho một video
- **THEN** file ghi đè có thêm mục đó ở cuối, mọi dòng cũ (kể cả comment) giữ nguyên
- **AND** glossary của video có "linear layer" với nguồn `override` và cue chứa "linear layer" trong câu VI được gắn thuật ngữ đó

#### Scenario: Sửa nghĩa của mục đã có
- **WHEN** file ghi đè có mục "loss" dạng `{vi: ..., aliases: [loss function]}` và client gửi nghĩa mới cho "loss"
- **THEN** chỉ giá trị `vi` của "loss" đổi; aliases và mọi dòng khác giữ nguyên

#### Scenario: Chọn dịch thay vì thêm vào glossary
- **WHEN** client gửi từ loại trừ "jailbreak"
- **THEN** file ghi đè có `jailbreak: ~` và "jailbreak" không còn là thuật ngữ trong glossary của video

#### Scenario: Nghĩa rỗng
- **WHEN** client gửi mục có nghĩa rỗng
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và file ghi đè không đổi

#### Scenario: Luôn dịch kèm gỡ khỏi danh sách cho phép
- **WHEN** danh sách cho phép có "data set" và client gửi từ loại trừ "data set" kèm yêu cầu gỡ "data set" khỏi danh sách cho phép
- **THEN** file ghi đè có `data set: ~`, danh sách cho phép không còn "data set" và danh sách kiểm tra không còn xung đột "data set"

#### Scenario: File ghi đè hỏng khi có yêu cầu gỡ
- **WHEN** file ghi đè đang sai cú pháp và client gửi từ loại trừ kèm yêu cầu gỡ khỏi danh sách cho phép
- **THEN** phản hồi là lỗi kèm vị trí lỗi, và cả file ghi đè lẫn danh sách cho phép đều không đổi
