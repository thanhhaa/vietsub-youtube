# Spec Delta

## ADDED Requirements

### Requirement: Dịch và tạo file giọng không chạy cùng lúc trên một video
Yêu cầu tạo phụ đề cho video đang tạo file giọng MUST bị từ chối kèm lý do. Việc tạo file giọng của một video MUST NOT làm video khác phải chờ dịch.

#### Scenario: Gửi yêu cầu khi đang tạo file giọng
- **WHEN** client gửi yêu cầu cho một video đang tạo file giọng
- **THEN** phản hồi là lỗi 409 nêu video đang có việc khác chưa xong, và không job nào được tạo

#### Scenario: Dịch video khác khi đang tạo file giọng
- **WHEN** video A đang tạo file giọng và client gửi yêu cầu cho video B chưa có trong cache
- **THEN** job của video B chạy ngay, không chờ file giọng của video A

## MODIFIED Requirements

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
