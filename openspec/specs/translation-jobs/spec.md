# translation-jobs Specification

## Purpose

Cung cấp API cục bộ để khởi chạy và theo dõi việc tạo phụ đề cho một video, lấy kết quả từ cache, và minh bạch chi phí của mỗi lần xử lý.

## Requirements

### Requirement: Chỉ lắng nghe trên máy cục bộ
Server MUST chỉ nhận kết nối từ địa chỉ loopback của máy và MUST NOT trả về khoá API trong bất kỳ phản hồi nào.

#### Scenario: Truy cập từ máy khác trong mạng
- **WHEN** một máy khác trong mạng LAN gửi request tới cổng của server
- **THEN** kết nối không được chấp nhận

### Requirement: Khởi chạy job theo video
Hệ thống SHALL nhận yêu cầu tạo phụ đề với ID video và trả về định danh job. Nếu video đã có kết quả hoàn chỉnh trong cache và không yêu cầu làm lại, job MUST hoàn tất ngay mà không gọi dịch vụ trả phí. Yêu cầu làm lại SHALL có thể chỉ định bước bắt đầu (`source`, `glossary`, `translation`, `cues`): các bước trước bước đó được tái sử dụng từ cache, bước đó và mọi bước sau chạy lại; yêu cầu làm lại không chỉ định bước được hiểu là bắt đầu từ `glossary`.

#### Scenario: Video chưa từng xử lý
- **WHEN** client gửi yêu cầu cho một ID video chưa có trong cache
- **THEN** phản hồi chứa định danh job với trạng thái `queued` hoặc `running`

#### Scenario: Video đã có trong cache
- **WHEN** client gửi yêu cầu cho một ID video đã có kết quả hoàn chỉnh và không bật cờ làm lại
- **THEN** job có trạng thái `done` ngay trong phản hồi đầu tiên

#### Scenario: ID video không hợp lệ
- **WHEN** client gửi ID không đúng định dạng ID video YouTube
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và không job nào được tạo

#### Scenario: Gửi trùng khi job đang chạy
- **WHEN** client gửi yêu cầu cho một video đang có job chạy dở
- **THEN** phản hồi trả về định danh của job đang chạy đó, không tạo job mới

#### Scenario: Làm lại không chỉ định bước
- **WHEN** client gửi yêu cầu làm lại không chỉ định bước cho một video đã có kết quả hoàn chỉnh trong cache
- **THEN** job không gọi dịch vụ transcription
- **AND** glossary và bản dịch của video được tạo lại

#### Scenario: Bước làm lại không hợp lệ
- **WHEN** client gửi yêu cầu làm lại với tên bước không thuộc `source`, `glossary`, `translation`, `cues`
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và không job nào được tạo

### Requirement: Theo dõi tiến độ job
Hệ thống SHALL cho phép truy vấn trạng thái job gồm: trạng thái (`queued`, `running`, `done`, `error`), loại job (`translate` — tạo phụ đề, `retranslate` — dịch lại câu đã chọn, `suggest` — gợi ý nghĩa), tên bước hiện tại, tiến độ từ 0 đến 1, thông điệp lỗi nếu có, chi phí tích luỹ, và kết quả của job khi loại job có kết quả trả về (gợi ý nghĩa).

#### Scenario: Job đang dịch
- **WHEN** client truy vấn một job đang ở bước dịch
- **THEN** phản hồi có trạng thái `running`, tên bước dịch và tiến độ tăng dần qua các lần truy vấn

#### Scenario: Job lỗi
- **WHEN** một job thất bại
- **THEN** phản hồi có trạng thái `error` và thông điệp nêu bước thất bại cùng nguyên nhân

#### Scenario: Job gợi ý nghĩa hoàn tất
- **WHEN** client truy vấn một job loại `suggest` đã xong
- **THEN** phản hồi có trạng thái `done`, loại `suggest` và kết quả gồm từng cụm kèm nghĩa gợi ý

### Requirement: Lấy phụ đề của video
Hệ thống SHALL trả về phụ đề hoàn chỉnh của một video gồm glossary, danh sách cue (thời gian, câu tiếng Anh, câu tiếng Việt, thuật ngữ), metadata và trường `stale_from`; trả lỗi không tìm thấy nếu video chưa có kết quả. `stale_from` là tên bước sớm nhất (`source`, `sentences`, `glossary`, `translation`, `cues`) có kết quả trong cache không còn khớp với code và cấu hình hiện tại, hoặc `null` nếu mọi bước đều khớp. Việc tính `stale_from` MUST NOT gọi dịch vụ trả phí hay sửa cache.

#### Scenario: Video chưa dịch
- **WHEN** client yêu cầu phụ đề của video chưa có kết quả
- **THEN** phản hồi là lỗi không tìm thấy

#### Scenario: Kết quả khớp code hiện tại
- **WHEN** client yêu cầu phụ đề của video vừa được dịch xong bằng code và cấu hình hiện tại
- **THEN** phản hồi có `stale_from` là `null`

#### Scenario: Kết quả tạo bằng thuật toán ghép câu cũ
- **WHEN** client yêu cầu phụ đề của video có `sentences.json` tạo bằng phiên bản thuật toán ghép câu cũ hơn phiên bản hiện tại
- **THEN** phản hồi vẫn chứa cue hiện có trong cache
- **AND** `stale_from` là `sentences`

#### Scenario: Cache dở dang sau lần chạy lỗi
- **WHEN** lần chạy trước đã ghi lại `sentences.json` rồi lỗi ở bước glossary, và client yêu cầu phụ đề của video
- **THEN** phản hồi chứa cue cũ trong cache và `stale_from` là `glossary`

#### Scenario: File cues.json xuất ra không chứa cờ
- **WHEN** video có `stale_from` khác `null` được xuất ra thư mục xuất
- **THEN** `cues.json` trong thư mục xuất không có trường `stale_from`

### Requirement: Cache theo từng bước và tiếp tục khi lỗi
Kết quả của mỗi bước pipeline SHALL được lưu bền vững theo video. Khi chạy lại một job từng thất bại, các bước đã hoàn tất MUST được tái sử dụng thay vì gọi lại dịch vụ trả phí.

#### Scenario: Job lỗi giữa bước dịch rồi chạy lại
- **WHEN** một job đã hoàn tất bước transcript và glossary nhưng lỗi ở bước dịch, sau đó được chạy lại
- **THEN** lần chạy lại không gọi lại transcription hay tạo glossary

### Requirement: Ghi nhận chi phí
Hệ thống SHALL ghi vào metadata của mỗi video: model đã dùng, nguồn transcript, dịch vụ transcription đã dùng (nếu có) cùng lý do bỏ qua các dịch vụ đứng trước, tổng token đầu vào, token đầu vào được cache, token đầu ra, số phút audio đã transcription và chi phí ước tính bằng USD theo bảng giá cấu hình. Chi phí audio SHALL tính theo giá của dịch vụ transcription đã dùng.

#### Scenario: Xem chi phí sau khi dịch
- **WHEN** một video được dịch xong
- **THEN** metadata có chi phí ước tính lớn hơn 0 và các số token khớp tổng của mọi lần gọi mô hình trong job

#### Scenario: Chi phí audio theo dịch vụ đã dùng
- **WHEN** một video 10 phút được chép lời bằng Deepgram và bảng giá ghi Deepgram 0,0043 USD/phút
- **THEN** metadata ghi dịch vụ transcription là Deepgram và phần chi phí audio là 0,043 USD

#### Scenario: Video chép lời trước thay đổi này
- **WHEN** metadata của một video chép lời trước thay đổi này không có tên dịch vụ transcription
- **THEN** chi phí audio của video đó được tính theo giá Whisper như trước

### Requirement: Chạy pipeline qua dòng lệnh
Hệ thống SHALL cung cấp lệnh dòng lệnh nhận URL hoặc ID video, chạy đủ pipeline, in tiến độ và chi phí, và để lại các file kết quả trong cache; cùng lệnh áp dụng lại glossary cho video đã dịch.

#### Scenario: Chạy từ URL đầy đủ
- **WHEN** người dùng chạy lệnh với URL dạng `https://www.youtube.com/watch?v=<id>&t=30s`
- **THEN** hệ thống tách đúng ID video và xử lý video đó

### Requirement: Xuất bảng đối chiếu để đánh giá bản dịch
Hệ thống SHALL cung cấp lệnh dòng lệnh tạo file `review.md` cho một video từ dữ liệu đã có trong cache, gồm: bảng theo câu (id, thời điểm bắt đầu, câu EN, câu VI, thuật ngữ của câu, cảnh báo), danh sách glossary kèm nguồn (`llm`/`override`), và tóm tắt token cùng chi phí. Glossary ghi đè MUST được trộn tại thời điểm tạo file. Lệnh MUST NOT gọi bất kỳ dịch vụ trả phí nào. Câu chưa có bản dịch MUST được đánh dấu "chưa dịch".

#### Scenario: Tạo review không tốn phí
- **WHEN** người dùng chạy lệnh review cho video đã có bản dịch trong cache
- **THEN** `review.md` được tạo và không client OpenAI/YouTube (mock) nào bị gọi

#### Scenario: Sửa glossary ghi đè thấy ngay trong review
- **WHEN** người dùng đổi nghĩa "loss" trong file ghi đè rồi chạy lại lệnh review
- **THEN** glossary trong `review.md` hiện nghĩa mới với nguồn `override`, không có lần gọi trả phí nào

#### Scenario: Câu thiếu thuật ngữ được đánh dấu
- **WHEN** câu EN chứa "gradient descent" nhưng câu VI không chứa
- **THEN** dòng của câu đó trong `review.md` có cảnh báo thiếu thuật ngữ "gradient descent"

#### Scenario: Bản dịch dở dang
- **WHEN** job lỗi sau khi dịch xong 2/5 cụm và người dùng chạy lệnh review
- **THEN** `review.md` có đủ mọi câu; các câu thuộc 3 cụm chưa dịch được đánh dấu "chưa dịch"

### Requirement: Vấn đề kiểm tra trong bảng đối chiếu
Cột cảnh báo của `review.md` SHALL gồm mọi loại vấn đề của capability `translation-review`, và danh sách glossary SHALL ghi vấn đề nghĩa glossary; vấn đề đã bỏ qua được ghi rõ "đã bỏ qua". Danh sách cho phép MUST được đọc tại thời điểm tạo file.

#### Scenario: Cảnh báo loại mới trong review
- **WHEN** câu 152 có vấn đề "từ tiếng Anh" với "parameters" và vấn đề "nghĩa glossary" của "sigmoid" đã được bỏ qua
- **THEN** dòng câu 152 trong `review.md` có cảnh báo từ tiếng Anh "parameters"
- **AND** mục "sigmoid" trong danh sách glossary ghi vấn đề nghĩa kèm "đã bỏ qua"

### Requirement: Phiên bản cache theo từng bước
Mỗi bước pipeline SHALL có phiên bản thuật toán riêng nằm trong khoá cache của chính bước đó. Tăng phiên bản của một bước MUST làm bước đó và các bước phụ thuộc đầu ra của nó bị coi là cũ, nhưng MUST NOT làm các bước trước nó bị coi là cũ. Khoá của bước chưa từng đổi phiên bản MUST giữ nguyên giá trị như trước thay đổi này.

#### Scenario: Đổi thuật toán ghép câu
- **WHEN** phiên bản bước ghép câu tăng lên, và job chạy lại cho một video đã chép lời trước đó mà không chỉ định bước làm lại
- **THEN** job không gọi lại dịch vụ transcription và không tải lại audio
- **AND** bước ghép câu chạy lại

#### Scenario: Ghép câu ra kết quả y hệt
- **WHEN** phiên bản bước ghép câu tăng lên, nhưng với một video dùng phụ đề tác giả, `sentences.json` tạo lại giống hệt bản cũ từng byte
- **THEN** job không gọi lại dịch vụ tạo glossary hay dịch

#### Scenario: Cache tạo trước thay đổi này
- **WHEN** server chạy code mới với cache tạo trước thay đổi này, của một video có bước `source` chưa đổi phiên bản
- **THEN** bước `source` được coi là khớp và không chạy lại
