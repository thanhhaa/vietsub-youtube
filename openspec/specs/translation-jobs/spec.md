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
Hệ thống SHALL nhận yêu cầu tạo phụ đề với ID video và trả về định danh job. Yêu cầu MUST NOT mang key (server lấy key theo requirement "Nguồn key của server" của capability `ai-providers`). Video đã có kết quả hoàn chỉnh trong cache mà không yêu cầu làm lại thì job MUST xong ngay, không gọi dịch vụ trả phí. Yêu cầu làm lại SHALL chỉ định được bước bắt đầu (`source`, `translation`, `cues`; mặc định `translation`): các bước trước đó tái dùng cache, từ bước đó trở đi chạy lại.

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
- **WHEN** client gửi yêu cầu cho một video đang có job dịch hoặc dịch lại chạy dở
- **THEN** phản hồi trả về định danh của job đang chạy đó, không tạo job mới

#### Scenario: Làm lại không chỉ định bước
- **WHEN** client gửi yêu cầu làm lại không chỉ định bước cho một video đã có kết quả hoàn chỉnh trong cache
- **THEN** job không gọi dịch vụ transcription
- **AND** bản dịch của video được tạo lại

#### Scenario: Bước làm lại không hợp lệ
- **WHEN** client gửi yêu cầu làm lại với tên bước không thuộc `source`, `translation`, `cues` (kể cả `glossary`)
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ và không job nào được tạo

#### Scenario: Yêu cầu có trường key
- **WHEN** client gửi yêu cầu tạo phụ đề có thêm trường `keys`
- **THEN** phản hồi là lỗi yêu cầu không hợp lệ, không job nào được tạo và phản hồi không lặp lại giá trị của trường đó

### Requirement: Theo dõi tiến độ job
Hệ thống SHALL cho phép truy vấn trạng thái job gồm: trạng thái (`queued`, `running`, `done`, `error`), loại job (`translate` — tạo phụ đề, `retranslate` — dịch lại câu đã chọn, `voice_track` — tạo file giọng Việt), tên bước hiện tại, tiến độ từ 0 đến 1, thông điệp lỗi nếu có, mã lỗi của dịch vụ đọc nếu có và chi phí tích luỹ. Bước tóm tắt chủ đề và chọn thuật ngữ giữ nguyên (`summary`) SHALL hiện thành bước riêng, trước bước dịch (`translation`), không gộp vào bước dịch.

#### Scenario: Job đang dịch
- **WHEN** client truy vấn một job đang ở bước dịch
- **THEN** phản hồi có trạng thái `running`, tên bước dịch và tiến độ tăng dần qua các lần truy vấn

#### Scenario: Job đang tóm tắt
- **WHEN** client truy vấn một job đã ghép câu xong và đang chờ mô hình đọc toàn bộ transcript để tóm tắt
- **THEN** phản hồi có tên bước `summary`, không phải `translation`
- **AND** popup và nút Vietsub hiện nhãn bước "tóm tắt chủ đề"

#### Scenario: Job lỗi
- **WHEN** một job thất bại
- **THEN** phản hồi có trạng thái `error` và thông điệp nêu bước thất bại cùng nguyên nhân

#### Scenario: Job lỗi ở bước tóm tắt
- **WHEN** lời gọi mô hình ở bước tóm tắt thất bại
- **THEN** thông điệp lỗi nêu bước `summary`, không phải bước dịch

#### Scenario: Job gợi ý nghĩa hoàn tất
- **WHEN** client gọi endpoint gợi ý nghĩa của phiên bản cũ (`POST /subs/{id}/review/suggest`)
- **THEN** server trả 404, không tạo job loại `suggest` và không gọi dịch vụ trả phí

#### Scenario: Job tạo file giọng
- **WHEN** client truy vấn một job tạo file giọng đang chạy
- **THEN** phản hồi có loại `voice_track` và tên bước `voice` (tạo giọng từng câu) hoặc `track` (ghép file)

#### Scenario: Job tạo file giọng hết hạn mức
- **WHEN** dịch vụ đọc báo hết hạn mức trong lúc tạo file giọng
- **THEN** phản hồi có trạng thái `error`, mã lỗi `no_credit` và thông điệp nêu nguyên nhân

### Requirement: Lấy phụ đề của video
Hệ thống SHALL trả về phụ đề hoàn chỉnh của một video gồm danh sách cue (thời gian, câu tiếng Anh, câu tiếng Việt), metadata và trường `stale_from`; trả lỗi không tìm thấy nếu video chưa có kết quả. `stale_from` là tên bước sớm nhất (`source`, `sentences`, `translation`, `cues`) có kết quả trong cache không còn khớp với code và cấu hình hiện tại, hoặc `null` nếu mọi bước đều khớp. Việc tính `stale_from` MUST NOT gọi dịch vụ trả phí hay sửa cache.

#### Scenario: Video chưa dịch
- **WHEN** client yêu cầu phụ đề của video chưa có kết quả
- **THEN** phản hồi là lỗi không tìm thấy

#### Scenario: Kết quả khớp code hiện tại
- **WHEN** client yêu cầu phụ đề của video vừa được dịch xong bằng code và cấu hình hiện tại
- **THEN** phản hồi có `stale_from` là `null`
- **AND** phản hồi không có trường `glossary` và cue không có trường `terms`

#### Scenario: Kết quả tạo bằng thuật toán ghép câu cũ
- **WHEN** client yêu cầu phụ đề của video có `sentences.json` tạo bằng phiên bản thuật toán ghép câu cũ hơn phiên bản hiện tại
- **THEN** phản hồi vẫn chứa cue hiện có trong cache
- **AND** `stale_from` là `sentences`

#### Scenario: Cache tạo trước khi bỏ glossary
- **WHEN** client yêu cầu phụ đề của video có cache tạo bằng phiên bản còn bước glossary
- **THEN** phản hồi chứa cue cũ trong cache (chỉ thời gian, EN, VI) và `stale_from` là `translation`

#### Scenario: Cache dở dang sau lần chạy lỗi
- **WHEN** lần chạy trước đã ghi lại `sentences.json` rồi lỗi ở bước dịch, và client yêu cầu phụ đề của video
- **THEN** phản hồi chứa cue cũ trong cache và `stale_from` là `translation`

#### Scenario: File cues.json xuất ra không chứa cờ
- **WHEN** video có `stale_from` khác `null` được xuất ra thư mục xuất
- **THEN** `cues.json` trong thư mục xuất không có trường `stale_from`

### Requirement: Cache theo từng bước và tiếp tục khi lỗi
Kết quả của mỗi bước pipeline SHALL được lưu bền vững theo video. Khi chạy lại một job từng thất bại, các bước đã hoàn tất MUST được tái sử dụng thay vì gọi lại dịch vụ trả phí. Khi dịch lại một video đã có bản dịch, bản dịch cũ MUST được giữ nguyên cho tới khi bản mới có đủ mọi câu; phần mới dịch dở SHALL được dùng tiếp ở lần chạy sau nếu câu nguồn, tóm tắt, prompt và cấu hình dịch không đổi.

#### Scenario: Job lỗi giữa bước dịch rồi chạy lại
- **WHEN** một job đã hoàn tất bước transcript và tóm tắt chủ đề nhưng lỗi ở bước dịch, sau đó được chạy lại
- **THEN** lần chạy lại không gọi lại transcription hay tạo lại tóm tắt chủ đề

#### Scenario: Dịch lại thất bại
- **WHEN** video có bản dịch đủ 113 câu, prompt dịch đã đổi, và job làm mới lỗi ở cụm đầu tiên vì key hết hạn
- **THEN** bản dịch 113 câu và phụ đề của video không đổi, video vẫn được báo là có kết quả cũ

#### Scenario: Dịch lại lỗi giữa chừng rồi chạy lại
- **WHEN** job làm mới dịch xong cụm 1 trong 3 cụm rồi lỗi, sau đó được chạy lại
- **THEN** lần chạy lại chỉ gửi cụm 2 và 3, rồi thay bản dịch cũ bằng bản mới
- **AND** chi phí của video không còn tính bản dịch cũ

#### Scenario: Câu nguồn đã đổi
- **WHEN** bước ghép câu tạo ra các câu khác trước và bước dịch sau đó lỗi
- **THEN** bản dịch cũ còn trong cache ở file riêng, phụ đề đang hiện không đổi, và bản dịch cũ không bị ghép với câu mới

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
Hệ thống SHALL cung cấp lệnh dòng lệnh nhận URL hoặc ID video, chạy đủ pipeline, in tiến độ và chi phí, và để lại các file kết quả trong cache. Lệnh hay tuỳ chọn áp dụng lại glossary MUST NOT còn tồn tại.

#### Scenario: Chạy từ URL đầy đủ
- **WHEN** người dùng chạy lệnh với URL dạng `https://www.youtube.com/watch?v=<id>&t=30s`
- **THEN** hệ thống tách đúng ID video và xử lý video đó

#### Scenario: Lệnh áp lại glossary đã bỏ
- **WHEN** người dùng chạy lệnh áp dụng lại glossary của phiên bản cũ
- **THEN** CLI báo lệnh không tồn tại, không gọi dịch vụ trả phí và không sửa cache

### Requirement: Vấn đề kiểm tra trong bảng đối chiếu
Cột cảnh báo của `review.md` SHALL gồm mọi loại vấn đề của capability `translation-review`; vấn đề đã bỏ qua được ghi rõ "đã bỏ qua". Danh sách cho phép MUST được đọc tại thời điểm tạo file.

#### Scenario: Cảnh báo loại mới trong review
- **WHEN** câu 152 có vấn đề "từ tiếng Anh" với "parameters" và câu 153 có vấn đề mất nhãn người nói đã được bỏ qua
- **THEN** dòng câu 152 trong `review.md` có cảnh báo từ tiếng Anh "parameters"
- **AND** dòng câu 153 ghi vấn đề mất nhãn người nói kèm "đã bỏ qua"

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

### Requirement: Xuất bảng đối chiếu bản dịch không kèm glossary
Hệ thống SHALL cung cấp lệnh dòng lệnh tạo file `review.md` cho một video từ dữ liệu đã có trong cache, gồm: bảng theo câu (id, thời điểm bắt đầu, câu EN, câu VI, cảnh báo) và tóm tắt token cùng chi phí. Lệnh MUST NOT gọi bất kỳ dịch vụ trả phí nào. Câu chưa có bản dịch MUST được đánh dấu "chưa dịch".

#### Scenario: Tạo review không tốn phí
- **WHEN** người dùng chạy lệnh review cho video đã có bản dịch trong cache
- **THEN** `review.md` được tạo và không client OpenAI/YouTube (mock) nào bị gọi
- **AND** `review.md` không có cột thuật ngữ và không có danh sách glossary

#### Scenario: Bản dịch dở dang
- **WHEN** job lỗi sau khi dịch xong 2/5 cụm và người dùng chạy lệnh review
- **THEN** `review.md` có đủ mọi câu; các câu thuộc 3 cụm chưa dịch được đánh dấu "chưa dịch"

### Requirement: Xoá dữ liệu glossary cũ
Hệ thống SHALL cung cấp lệnh dòng lệnh xoá `glossary_llm.json` trong cache của mọi video và file glossary ghi đè. Lệnh MUST NOT xoá hay sửa file nào khác, MUST NOT gọi dịch vụ trả phí, và SHALL có chế độ chỉ liệt kê mà không xoá.

#### Scenario: Xem trước
- **WHEN** cache có 3 video có `glossary_llm.json` và người dùng chạy lệnh dọn ở chế độ chỉ liệt kê
- **THEN** lệnh in 3 đường dẫn `glossary_llm.json` cùng file ghi đè, và không file nào bị xoá

#### Scenario: Xoá thật
- **WHEN** người dùng chạy lệnh dọn không ở chế độ chỉ liệt kê
- **THEN** không còn `glossary_llm.json` nào trong cache và file ghi đè không còn
- **AND** `meta.json`, bản dịch và `cues.json` của mọi video còn nguyên, phụ đề cũ vẫn lấy được với `stale_from` là `translation`

#### Scenario: Chạy lại
- **WHEN** người dùng chạy lệnh dọn lần thứ hai
- **THEN** lệnh báo 0 file đã xoá và kết thúc không lỗi

### Requirement: Làm mới hàng loạt video cũ
Hệ thống SHALL cung cấp lệnh dòng lệnh liệt kê mọi video có `stale_from` khác `null`, kèm bước cũ và chi phí ước tính của từng video cùng tổng chi phí, rồi làm mới lần lượt từng video như nút "Làm mới". Lệnh MUST NOT chạy job nào khi người dùng chưa xác nhận hoặc khi chạy ở chế độ chỉ liệt kê. Một video lỗi MUST NOT làm dừng các video còn lại.

#### Scenario: Xem trước chi phí
- **WHEN** cache có 3 video cũ và người dùng chạy lệnh ở chế độ chỉ liệt kê
- **THEN** lệnh in 3 video kèm bước cũ, chi phí ước tính và tổng, và không job nào chạy

#### Scenario: Không xác nhận
- **WHEN** người dùng chạy lệnh và trả lời khác "y" ở câu hỏi xác nhận
- **THEN** không job nào chạy và không dịch vụ trả phí (mock) nào bị gọi

#### Scenario: Một video lỗi
- **WHEN** người dùng xác nhận làm mới 3 video và video thứ hai lỗi
- **THEN** video thứ nhất và thứ ba được làm mới, và lệnh in 2 thành công, 1 lỗi kèm lý do

### Requirement: Thông báo lỗi OpenAI ở job dịch
Khi job dịch hoặc dịch lại câu thất bại vì key OpenAI sai hoặc hết hạn, hết credit, bị giới hạn tốc độ hay lỗi mạng, thông điệp lỗi SHALL là câu tiếng Việt nêu đúng nguyên nhân và việc cần làm. Thông điệp MUST NOT chứa key hay một phần của key.

#### Scenario: Key hết hạn
- **WHEN** OpenAI (mock) trả 401 với nội dung key đã hết hạn ở bước tóm tắt
- **THEN** thông điệp nêu bước tóm tắt, nói key sai, hết hạn hoặc bị thu hồi, và chỉ tới tab "Dịch vụ AI" cùng `OPENAI_API_KEY`

#### Scenario: Hết credit
- **WHEN** OpenAI (mock) trả 429 với mã `insufficient_quota`
- **THEN** thông điệp nói tài khoản hết credit hoặc vượt hạn mức, không nói là gọi quá nhanh

### Requirement: Dịch và tạo file giọng không chạy cùng lúc trên một video
Yêu cầu tạo phụ đề cho video đang tạo file giọng MUST bị từ chối kèm lý do. Việc tạo file giọng của một video MUST NOT làm video khác phải chờ dịch.

#### Scenario: Gửi yêu cầu khi đang tạo file giọng
- **WHEN** client gửi yêu cầu cho một video đang tạo file giọng
- **THEN** phản hồi là lỗi 409 nêu video đang có việc khác chưa xong, và không job nào được tạo

#### Scenario: Dịch video khác khi đang tạo file giọng
- **WHEN** video A đang tạo file giọng và client gửi yêu cầu cho video B chưa có trong cache
- **THEN** job của video B chạy ngay, không chờ file giọng của video A
