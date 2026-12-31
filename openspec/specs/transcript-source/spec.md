# transcript-source Specification

## Purpose

Cung cấp transcript tiếng Anh có timestamp chính xác cho một video YouTube, làm đầu vào duy nhất cho bước dịch, theo thứ tự ưu tiên nguồn rõ ràng.

## Requirements

### Requirement: Ưu tiên phụ đề do tác giả upload
Hệ thống SHALL dùng phụ đề tiếng Anh do tác giả video upload (mọi biến thể `en`, ví dụ `en`, `en-US`, `en-GB`) làm nguồn transcript khi phụ đề đó tồn tại.

#### Scenario: Video có phụ đề tiếng Anh do tác giả upload
- **WHEN** một video có phụ đề tiếng Anh do tác giả upload được yêu cầu xử lý
- **THEN** transcript được tạo từ phụ đề đó
- **AND** không có lần gọi transcription API nào
- **AND** metadata kết quả ghi nguồn là `manual_subs`

#### Scenario: Có nhiều biến thể tiếng Anh
- **WHEN** video có cả phụ đề `en-US` và `en-GB` do tác giả upload
- **THEN** hệ thống chọn đúng một biến thể theo thứ tự ưu tiên cấu hình và ghi biến thể đã chọn vào metadata

### Requirement: Transcription khi không có phụ đề tác giả
Khi video không có phụ đề tiếng Anh do tác giả upload, hệ thống SHALL tải audio và tạo transcript bằng dịch vụ transcription, với timestamp tính theo thời gian của toàn video.

#### Scenario: Video không có phụ đề tác giả
- **WHEN** một video không có phụ đề tiếng Anh do tác giả upload được yêu cầu xử lý
- **THEN** transcript được tạo bằng dịch vụ transcription
- **AND** metadata kết quả ghi nguồn là `transcribed`

#### Scenario: Audio dài vượt giới hạn kích thước của dịch vụ
- **WHEN** dịch vụ được chọn là Whisper và audio của video vượt giới hạn kích thước một request của Whisper
- **THEN** audio được chia thành nhiều đoạn, mỗi đoạn nằm dưới giới hạn
- **AND** timestamp của mỗi đoạn được cộng offset để transcript ghép lại liên tục và tăng dần theo thời gian video

#### Scenario: Dịch vụ không giới hạn kích thước gửi nguyên file
- **WHEN** dịch vụ được chọn là Deepgram, Rev.ai hoặc AssemblyAI và audio của video dài 80 phút
- **THEN** audio được gửi trong đúng một request, không chia đoạn

### Requirement: Không dùng phụ đề tự động mặc định
Hệ thống MUST NOT dùng phụ đề tự sinh của YouTube làm nguồn transcript, trừ khi người dùng bật rõ ràng tuỳ chọn cho phép.

#### Scenario: Chỉ có phụ đề tự sinh, tuỳ chọn tắt
- **WHEN** video chỉ có phụ đề tự sinh và tuỳ chọn cho phép phụ đề tự sinh đang tắt
- **THEN** hệ thống dùng nhánh transcription thay vì phụ đề tự sinh

#### Scenario: Chỉ có phụ đề tự sinh, tuỳ chọn bật
- **WHEN** video chỉ có phụ đề tự sinh và tuỳ chọn cho phép phụ đề tự sinh đang bật
- **THEN** transcript được tạo từ phụ đề tự sinh và metadata ghi nguồn là `auto_captions`

### Requirement: Gợi ý ngữ cảnh cho transcription
Khi gọi Whisper, hệ thống SHALL gửi kèm gợi ý ngữ cảnh gồm tiêu đề video, để tăng độ chính xác khi nhận dạng thuật ngữ. Gợi ý ngữ cảnh SHALL mở đầu bằng một câu mẫu tiếng Anh có dấu câu và chữ hoa đầu câu, để dịch vụ giữ dấu câu trong transcript. Tổng độ dài gợi ý MUST nằm trong giới hạn của dịch vụ. Các dịch vụ khác không nhận gợi ý ngữ cảnh.

#### Scenario: Gửi tiêu đề làm gợi ý
- **WHEN** hệ thống gọi Whisper cho một đoạn audio
- **THEN** request chứa tiêu đề video trong phần gợi ý ngữ cảnh

#### Scenario: Gợi ý có câu mẫu có dấu câu
- **WHEN** hệ thống gọi Whisper cho đoạn audio đầu tiên của một video
- **THEN** phần gợi ý ngữ cảnh bắt đầu bằng một câu mẫu có dấu phẩy, dấu chấm và chữ hoa đầu câu, tiếp theo là tiêu đề video

#### Scenario: Đoạn sau mang đuôi transcript không dấu câu
- **WHEN** hệ thống gọi Whisper cho đoạn audio thứ hai, và transcript của đoạn trước là chữ thường không dấu câu
- **THEN** phần gợi ý ngữ cảnh vẫn bắt đầu bằng câu mẫu có dấu câu, sau đó mới đến tiêu đề và đuôi transcript đoạn trước
- **AND** tổng độ dài gợi ý không vượt giới hạn cấu hình cho gợi ý

#### Scenario: Dịch vụ khác không nhận gợi ý
- **WHEN** hệ thống gọi Deepgram, Rev.ai hoặc AssemblyAI
- **THEN** request không chứa câu mẫu, tiêu đề video hay danh sách thuật ngữ

### Requirement: Báo lỗi nguồn rõ ràng
Khi không lấy được transcript từ bất kỳ nguồn nào, hệ thống SHALL kết thúc với lỗi có thông điệp nêu nguyên nhân. Khi YouTube tạm chặn (HTTP 429 hoặc đòi xác nhận không phải bot), thông điệp SHALL nói đúng điều đó và hướng dẫn chờ hoặc đổi mạng, không hướng dẫn nâng cấp công cụ.

#### Scenario: Video không tồn tại hoặc riêng tư
- **WHEN** ID video không tồn tại hoặc video ở chế độ riêng tư
- **THEN** quá trình kết thúc với lỗi nêu rằng không truy cập được video
- **AND** không có lần gọi dịch vụ trả phí nào

#### Scenario: YouTube tạm chặn mạng
- **WHEN** YouTube đòi xác nhận không phải bot khi lấy thông tin video, hoặc trả 429 khi tải phụ đề hay audio
- **THEN** thông điệp nói YouTube đang tạm chặn mạng này, khuyên chờ rồi thử lại hoặc đổi mạng, và không nhắc nâng cấp `yt-dlp`
- **AND** không có lần gọi dịch vụ trả phí nào

### Requirement: Thời gian từng từ trong transcript
Khi transcript được tạo bằng dịch vụ transcription, mỗi mảnh SHALL kèm danh sách từ, mỗi từ có thời điểm bắt đầu và kết thúc tính theo toàn video, nếu dịch vụ trả được. Thời gian từ MUST tăng dần, nằm trong khoảng thời gian của video và được cộng offset như mảnh. Transcript lấy từ phụ đề YouTube SHALL không có danh sách từ.

#### Scenario: Video được chép lời
- **WHEN** một video không có phụ đề tác giả được chép lời bằng dịch vụ có hỗ trợ thời gian từ
- **THEN** `source.json` của video có danh sách từ kèm thời gian cho từng mảnh
- **AND** từ đầu tiên của mảnh không bắt đầu trước mảnh quá 0,5 giây, và từ cuối cùng không kết thúc sau mảnh quá 0,5 giây

#### Scenario: Audio chia nhiều đoạn
- **WHEN** audio được chia thành hai đoạn, đoạn đầu dài 600 giây
- **THEN** thời gian của mọi từ trong đoạn thứ hai lớn hơn hoặc bằng 600 giây

#### Scenario: Cache chép lời cũ không có thời gian từ
- **WHEN** video đã được chép lời trước thay đổi này (`source.json` không có danh sách từ) và job chạy lại mà không chỉ định làm lại từ `source`
- **THEN** hệ thống không gọi lại dịch vụ transcription
- **AND** các bước sau vẫn chạy được, dùng thời gian ước lượng

#### Scenario: Phụ đề tác giả
- **WHEN** transcript được lấy từ phụ đề tiếng Anh do tác giả upload
- **THEN** các mảnh trong `source.json` không có danh sách từ

### Requirement: Chọn dịch vụ transcription theo thứ tự ưu tiên
Hệ thống SHALL thử các dịch vụ transcription theo thứ tự cấu hình, mặc định là Deepgram → Rev.ai → AssemblyAI → Whisper, và dùng dịch vụ đầu tiên chép lời thành công. Khi người dùng đã chọn dịch vụ ưu tiên, dịch vụ đó SHALL được thử đầu tiên, các dịch vụ còn lại giữ thứ tự cấu hình. Dịch vụ chưa có key trong cấu hình SHALL bị bỏ qua mà không gửi request nào.

#### Scenario: Có đủ key, Deepgram chạy được
- **WHEN** cả bốn dịch vụ đều có key, và một video không có phụ đề tác giả được xử lý
- **THEN** transcript được tạo bằng Deepgram
- **AND** không có request nào gửi tới Rev.ai, AssemblyAI hay Whisper

#### Scenario: Thiếu key của dịch vụ đầu
- **WHEN** chưa cấu hình key Deepgram, còn key Rev.ai thì có
- **THEN** transcript được tạo bằng Rev.ai
- **AND** không có request nào gửi tới Deepgram

#### Scenario: Đổi thứ tự qua cấu hình
- **WHEN** thứ tự dịch vụ được cấu hình là `assemblyai,deepgram` và cả hai đều có key
- **THEN** transcript được tạo bằng AssemblyAI

#### Scenario: Dịch vụ ưu tiên hết credit
- **WHEN** người dùng chọn AssemblyAI, dịch vụ này trả lỗi hết credit, và các dịch vụ khác đều có key
- **THEN** transcript được tạo bằng Deepgram, dịch vụ đầu tiên trong phần còn lại của thứ tự cấu hình

#### Scenario: Dịch vụ ưu tiên không còn key
- **WHEN** người dùng đã chọn Rev.ai rồi xoá key Rev.ai, và Deepgram có key
- **THEN** transcript được tạo bằng Deepgram
- **AND** không có request nào gửi tới Rev.ai

#### Scenario: Không dịch vụ nào có key
- **WHEN** không dịch vụ nào trong thứ tự cấu hình có key
- **THEN** job kết thúc với lỗi nêu rằng chưa cấu hình key cho dịch vụ transcription nào, kèm tên các biến cần đặt
- **AND** không có request transcription nào được gửi

### Requirement: Tự chuyển dịch vụ khi sai key hoặc hết credit
Khi dịch vụ đang dùng từ chối vì key sai hoặc bị thu hồi, hoặc vì tài khoản hết credit/quota, hệ thống SHALL chuyển sang dịch vụ kế tiếp trong thứ tự và chép lại toàn bộ video bằng dịch vụ đó. Transcript của một video MUST đến từ đúng một dịch vụ. Hết dịch vụ để thử thì job SHALL báo lỗi liệt kê lý do của từng dịch vụ.

#### Scenario: Deepgram hết credit
- **WHEN** Deepgram trả lỗi hết credit cho một video và Rev.ai có key
- **THEN** transcript được tạo bằng Rev.ai từ toàn bộ audio
- **AND** metadata ghi dịch vụ đã dùng là Rev.ai và lý do bỏ qua Deepgram là hết credit

#### Scenario: Key sai
- **WHEN** Deepgram trả lỗi xác thực vì key sai
- **THEN** hệ thống chuyển sang dịch vụ kế tiếp có key mà không thử lại Deepgram

#### Scenario: Rev.ai báo hết số dư sau khi nhận job
- **WHEN** job gửi lên Rev.ai kết thúc ở trạng thái thất bại với lý do hết số dư
- **THEN** hệ thống chuyển sang dịch vụ kế tiếp trong thứ tự

#### Scenario: Mọi dịch vụ đều không dùng được
- **WHEN** Deepgram hết credit, Rev.ai sai key, chưa có key AssemblyAI, và Whisper hết quota
- **THEN** job kết thúc với lỗi liệt kê từng dịch vụ kèm lý do không dùng được
- **AND** không có transcript nào được ghi vào cache

### Requirement: Chờ và gọi lại khi gặp lỗi tạm thời
Khi request tới dịch vụ đang dùng gặp lỗi tạm thời (quá thời gian chờ, lỗi mạng, lỗi máy chủ 5xx, hoặc bị giới hạn tần suất gọi), hệ thống SHALL chờ rồi gọi lại chính dịch vụ đó, thời gian chờ tăng dần, tới số lần tối đa cấu hình. Lỗi tạm thời MUST NOT làm chuyển sang dịch vụ khác. Vượt số lần tối đa thì job báo lỗi nêu dịch vụ và lỗi cuối cùng.

#### Scenario: Deepgram quá thời gian chờ một lần
- **WHEN** request đầu tiên tới Deepgram quá thời gian chờ và request thứ hai thành công
- **THEN** transcript được tạo bằng Deepgram
- **AND** không có request nào gửi tới dịch vụ khác

#### Scenario: Bị giới hạn tần suất gọi
- **WHEN** dịch vụ trả lỗi giới hạn tần suất kèm thời gian chờ đề nghị
- **THEN** hệ thống chờ ít nhất bằng thời gian đề nghị trước khi gọi lại

#### Scenario: Lỗi tạm thời kéo dài
- **WHEN** mọi lần gọi Deepgram đều gặp lỗi máy chủ cho tới số lần tối đa
- **THEN** job kết thúc với lỗi nêu Deepgram và lỗi cuối cùng
- **AND** không có request nào gửi tới Rev.ai, AssemblyAI hay Whisper

### Requirement: Không gửi lại job transcription đã gửi
Với dịch vụ xử lý bất đồng bộ (Rev.ai, AssemblyAI), hệ thống SHALL lưu mã job ngay sau khi gửi audio thành công. Khi chạy lại video mà job đó chưa có kết quả, hệ thống SHALL tiếp tục hỏi trạng thái job cũ thay vì gửi lại audio. Kết quả chép lời đã nhận SHALL được lưu để lần chạy lại không gọi dịch vụ.

#### Scenario: Mất kết nối khi đang chờ kết quả
- **WHEN** audio đã được gửi lên Rev.ai, rồi job bị dừng vì mất kết nối trong lúc hỏi trạng thái, và video được chạy lại
- **THEN** hệ thống hỏi trạng thái đúng mã job đã lưu
- **AND** không có request gửi audio mới nào tới Rev.ai

#### Scenario: Đã có kết quả chép lời trong cache
- **WHEN** kết quả chép lời của video đã được lưu và bước `source` được chạy lại vì một bước sau lỗi
- **THEN** không có request nào gửi tới dịch vụ transcription

### Requirement: Lọc từ đệm, giữ nguyên dạng nói tắt
Transcript từ dịch vụ transcription SHALL giữ nguyên dạng nói tắt và dấu câu như dịch vụ trả về (ví dụ "gonna", "wanna", "kinda"), MUST NOT đổi sang dạng đầy đủ. Trước khi ghép câu, hệ thống SHALL bỏ các từ đệm "um", "uh" và biến thể kéo dài của chúng, kèm dấu câu dính theo, và viết hoa từ kế tiếp nếu từ đệm đứng đầu câu.

#### Scenario: Dạng nói tắt được giữ
- **WHEN** dịch vụ trả về câu "I'm gonna be honest, I kinda wanna stop."
- **THEN** câu trong transcript vẫn chứa "gonna", "kinda" và "wanna"

#### Scenario: Từ đệm bị bỏ
- **WHEN** dịch vụ trả về câu "Um, so I, uh, think it works."
- **THEN** câu trong transcript là "So I, think it works." hoặc tương đương, không còn "Um" và "uh"
- **AND** thời gian của các từ còn lại giữ nguyên

### Requirement: Không chép lại video cũ khi đổi dịch vụ
Việc thêm dịch vụ hoặc đổi thứ tự dịch vụ MUST NOT làm video đã chép lời bị coi là có kết quả cũ. Video đã chép lời bằng bất kỳ dịch vụ nào SHALL chỉ được chép lại khi người dùng yêu cầu làm lại từ bước `source` cho video đó.

#### Scenario: Video chép bằng whisper trước thay đổi này
- **WHEN** một video đã chép lời bằng whisper trước thay đổi này, và job chạy lại video đó mà không chỉ định làm lại từ `source`
- **THEN** video không bị báo là có kết quả cũ ở bước `source`
- **AND** không có request nào gửi tới dịch vụ transcription

#### Scenario: Làm lại từ source
- **WHEN** người dùng yêu cầu làm lại từ `source` cho một video đã chép bằng whisper, và Deepgram có key
- **THEN** video được chép lại bằng Deepgram

### Requirement: Lưu dịch vụ chép lời ưu tiên ở server
Server SHALL lưu dịch vụ chép lời ưu tiên của người dùng để dùng lại sau khi khởi động lại. Lựa chọn SHALL áp dụng cho mọi job bắt đầu sau lúc lưu và cho mọi lệnh dòng lệnh có chép lời, không cần khởi động lại server. Job đang chạy giữ thứ tự lúc nó bắt đầu. Server MUST từ chối lưu dịch vụ không có trong thứ tự cấu hình.

#### Scenario: Job kế tiếp dùng lựa chọn mới
- **WHEN** server đang chạy với thứ tự mặc định, người dùng chọn Rev.ai, rồi một video không có phụ đề tác giả được xử lý, và mọi dịch vụ đều có key
- **THEN** transcript được tạo bằng Rev.ai
- **AND** không có request nào gửi tới Deepgram

#### Scenario: Đổi lựa chọn khi job đang chạy
- **WHEN** một job đang chép lời theo thứ tự mặc định và người dùng chọn Rev.ai
- **THEN** job đó tiếp tục theo thứ tự lúc bắt đầu

#### Scenario: Lệnh dòng lệnh
- **WHEN** người dùng đã chọn AssemblyAI trong popup rồi chạy `vietsub run` cho một video không có phụ đề tác giả
- **THEN** transcript được tạo bằng AssemblyAI

#### Scenario: Khởi động lại server
- **WHEN** người dùng đã chọn Rev.ai và server được khởi động lại
- **THEN** lựa chọn vẫn là Rev.ai

#### Scenario: Dịch vụ không có trong cấu hình
- **WHEN** thứ tự cấu hình là `assemblyai,deepgram` và có yêu cầu lưu lựa chọn `whisper`
- **THEN** server từ chối và lựa chọn đã lưu không đổi

### Requirement: Lựa chọn không dùng được thì theo cấu hình
Khi lựa chọn đã lưu không đọc được, sai định dạng, hoặc là dịch vụ không còn trong thứ tự cấu hình, hệ thống SHALL bỏ qua lựa chọn, ghi cảnh báo nêu lý do và dùng thứ tự cấu hình. Job MUST NOT lỗi vì lựa chọn đã lưu.

#### Scenario: File cài đặt hỏng
- **WHEN** file cài đặt không phải JSON hợp lệ và một video không có phụ đề tác giả được xử lý
- **THEN** job chép lời theo thứ tự cấu hình, và log có cảnh báo kèm đường dẫn file

#### Scenario: Dịch vụ bị gỡ khỏi cấu hình
- **WHEN** lựa chọn đã lưu là Rev.ai, và thứ tự cấu hình đổi thành `deepgram,whisper`
- **THEN** job chép lời bằng Deepgram, không có request nào gửi tới Rev.ai
