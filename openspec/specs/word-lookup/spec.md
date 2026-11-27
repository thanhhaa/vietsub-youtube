# word-lookup Specification

## Purpose
Cho người xem chọn một từ hoặc cụm từ trên dòng phụ đề tiếng Anh của overlay, rồi chọn: dịch nghĩa (cách đọc và nghĩa theo ngữ cảnh câu bằng ngôn ngữ đích, qua server local bằng key của người dùng), thêm vào glossary, hoặc nghe phát âm.

## Requirements

### Requirement: Chọn từ trên dòng EN
Khi overlay đang hiện dòng tiếng Anh (chế độ EN hoặc song ngữ), mỗi từ của dòng EN SHALL bấm được. Bấm một từ SHALL chọn từ đó; kéo chuột qua nhiều từ liên tiếp của cùng một cue SHALL chọn cả cụm. Bấm vào từ MUST NOT làm player YouTube phát/dừng theo cú bấm đó, và dòng VI MUST NOT bấm được.

#### Scenario: Bấm một từ
- **WHEN** dòng EN đang hiện "We minimize the loss with gradient descent." và người dùng bấm vào "loss"
- **THEN** từ "loss" được tô sáng là đang chọn và một hộp tra từ mở ngay cạnh dòng phụ đề, có ba nút "Thêm vào glossary", "Dịch nghĩa", "Phát âm"

#### Scenario: Kéo chọn một cụm
- **WHEN** người dùng kéo chuột từ "gradient" tới "descent" trên cùng dòng EN
- **THEN** cụm "gradient descent" được chọn và hộp tra từ hiện cụm đó

#### Scenario: Chế độ chỉ VI
- **WHEN** chế độ hiển thị là VI
- **THEN** không có từ nào trên overlay bấm được và không có hộp tra từ

#### Scenario: Bấm từ không bật/tắt video
- **WHEN** video đang phát và người dùng bấm vào một từ trên dòng EN
- **THEN** player không nhận cú bấm đó như một lần bấm vào video

### Requirement: Tạm dừng video khi tra từ
Khi hộp tra từ mở trong lúc video đang phát, extension SHALL tạm dừng video để dòng phụ đề không đổi. Khi hộp đóng (bấm ra ngoài, nhấn Esc, hoặc nút đóng), extension SHALL phát tiếp nếu video đang phát trước khi hộp mở, và MUST NOT tự phát nếu video đã dừng từ trước.

#### Scenario: Đang phát rồi tra từ
- **WHEN** video đang phát, người dùng bấm vào một từ rồi nhấn Esc
- **THEN** video dừng khi hộp mở và phát tiếp khi hộp đóng

#### Scenario: Đang dừng rồi tra từ
- **WHEN** video đang dừng, người dùng bấm vào một từ rồi đóng hộp
- **THEN** video vẫn dừng sau khi hộp đóng

### Requirement: Dịch nghĩa chỉ để xem
Extension SHALL gọi dịch vụ AI để tra từ chỉ khi người dùng bấm "Dịch nghĩa" hoặc "Thêm vào glossary", mỗi lần bấm tối đa một request. Chọn từ hay mở hộp MUST NOT gửi request nào. Kết quả của "Dịch nghĩa" SHALL hiện trong hộp kèm nút "Thêm vào glossary", và MUST NOT được ghi vào glossary khi người dùng chưa bấm nút đó.

#### Scenario: Chọn từ chưa tra
- **WHEN** người dùng bấm vào "loss" nhưng chưa bấm nút nào trong hộp
- **THEN** không có request nào tới dịch vụ AI (kiểm bằng mock `fetch` của service worker: không có request tới server)

#### Scenario: Dịch nghĩa không lưu
- **WHEN** người dùng bấm "Dịch nghĩa" cho "loss" và tra thành công, rồi đóng hộp
- **THEN** hộp đã hiện cách đọc và nghĩa của "loss", và glossary của người dùng không có "loss"

#### Scenario: Từ đã có trong glossary
- **WHEN** glossary của người dùng đã có "loss" (`en→vi`) và người dùng bấm vào "Loss" ở một video khác
- **THEN** hộp hiện ngay cách đọc và nghĩa đã lưu của "loss", ghi rõ đã có trong glossary, kèm nút "Tra lại" và "Phát âm", không có request nào tới dịch vụ AI

#### Scenario: Tra lại
- **WHEN** hộp đang hiện kết quả đã lưu của "loss" và người dùng bấm "Tra lại"
- **THEN** extension gửi đúng một request tra từ và glossary lưu kết quả mới thay cho kết quả cũ

### Requirement: Nội dung kết quả tra từ
Kết quả tra từ SHALL gồm: từ/cụm đã chọn, dạng gốc (lemma), cách đọc theo hệ phiên âm của ngôn ngữ nguồn (IPA với tiếng Anh), từ loại, và nghĩa theo ngữ cảnh của câu chứa từ, viết bằng ngôn ngữ đích theo requirement "Phong cách nghĩa và cách đọc". Request tra từ MUST gửi kèm câu EN đầy đủ chứa từ làm ngữ cảnh. Kết quả hiển thị chỉ qua văn bản thuần, không chèn HTML từ phản hồi.

#### Scenario: Tra "loss" trong câu máy học
- **WHEN** người dùng tra "loss" trong câu "We minimize the loss with gradient descent." với ngôn ngữ đích Tiếng Việt
- **THEN** hộp hiện "loss", cách đọc dạng IPA (ví dụ "/lɒs/"), từ loại và một nghĩa tiếng Việt không rỗng hợp với ngữ cảnh học máy
- **AND** request gửi tới dịch vụ AI chứa nguyên câu "We minimize the loss with gradient descent."

#### Scenario: Phản hồi chứa thẻ HTML
- **WHEN** dịch vụ AI (mock) trả nghĩa là `<img src=x onerror=alert(1)>`
- **THEN** hộp hiện đúng chuỗi đó dạng chữ và không có phần tử `img` nào được tạo

### Requirement: Phong cách nghĩa và cách đọc
Nghĩa SHALL ngắn gọn: ưu tiên tên tiếng Việt quen dùng của từ hoặc khái niệm (thường 1–6 từ, MUST NOT quá 12 từ), viết hoa chữ cái đầu, có thể ghi hai cách dịch cách nhau bằng ` / `, và chỉ thêm chú thích rất ngắn trong ngoặc khi tên dịch chưa đủ hiểu. Nghĩa SHALL chọn theo ngữ cảnh câu và MUST NOT chứa chi tiết chỉ đúng trong video đó. Cách đọc SHALL là IPA giọng Anh, tách âm tiết bằng dấu chấm; cụm từ phiên âm từng từ. Từ loại SHALL viết tắt tiếng Anh (`n`, `v`, `adj`, `adv`, `phr v`…).

#### Scenario: Từ thông dụng
- **WHEN** người dùng tra "habits" trong câu "Small habits compound over time." (gọi thật, kiểm tra bằng tay)
- **THEN** kết quả gần với `Habit /ˈhæb.ɪt/ (n): Thói quen`: dạng gốc số ít, IPA giọng Anh có dấu chấm tách âm tiết, nghĩa không quá 12 từ

#### Scenario: Cụm động từ
- **WHEN** người dùng kéo chọn "let go" trong câu "Maybe we should let go of the old plan." (gọi thật, kiểm tra bằng tay)
- **THEN** kết quả gần với `Let go /let ɡəʊ/ (phr v): Buông bỏ, từ bỏ`

#### Scenario: Nghĩa theo ngữ cảnh
- **WHEN** người dùng tra "question" trong câu "The interviewer gave the candidate a coding question." (gọi thật, kiểm tra bằng tay)
- **THEN** nghĩa có "Đề bài" (có thể kèm "Câu hỏi"), hợp với ngữ cảnh phỏng vấn lập trình

#### Scenario: Không đưa chi tiết riêng của video
- **WHEN** người dùng tra "problem sets" trong câu "Problem sets are worth 65% of your grade." (gọi thật, kiểm tra bằng tay)
- **THEN** nghĩa gần với "Bài tập về nhà" và không chứa "65%"

### Requirement: Thêm vào glossary
Bấm "Thêm vào glossary" SHALL thêm (hoặc cập nhật) mục của từ đang chọn trong glossary của người dùng theo capability `term-glossary`, gồm cách đọc và nghĩa. Nếu hộp đang hiện kết quả "Dịch nghĩa" của chính từ đó, extension SHALL dùng lại kết quả này và MUST NOT gửi request mới; nếu chưa, extension SHALL tra từ (một request) rồi mới lưu. Sau khi lưu, khung thuật ngữ SHALL hiện mục đó ngay ở cue đang hiển thị nếu khung đang bật. Tra lỗi MUST NOT thêm hay sửa mục nào.

#### Scenario: Thêm sau khi dịch nghĩa
- **WHEN** người dùng bấm "Dịch nghĩa" cho "gradient descent", tra thành công, rồi bấm "Thêm vào glossary" trong khi khung thuật ngữ đang bật
- **THEN** chỉ có một request tới dịch vụ AI, glossary có mục "gradient descent" với đúng nghĩa đã hiện, và khung thuật ngữ hiện mục đó ngay trên cue đang dừng

#### Scenario: Thêm thẳng không dịch trước
- **WHEN** người dùng bấm vào "overfitting" rồi bấm ngay "Thêm vào glossary"
- **THEN** extension gửi đúng một request tra từ, rồi glossary có mục "overfitting" với cách đọc và nghĩa

#### Scenario: Tra lỗi khi thêm
- **WHEN** người dùng bấm "Thêm vào glossary" và request tra từ trả lỗi
- **THEN** glossary của người dùng không đổi và hộp hiện lỗi theo requirement "Báo lỗi tra từ"

### Requirement: Phát âm
Bấm "Phát âm" SHALL đọc to từ hoặc cụm đang chọn bằng bộ đọc giọng nói có sẵn của trình duyệt (Web Speech API `speechSynthesis`) với giọng của ngôn ngữ nguồn (`en-GB` cho tiếng Anh, khớp IPA giọng Anh; máy không có `en-GB` thì dùng giọng `en-*` khác). Phát âm MUST NOT gửi request mạng nào, MUST NOT cần key hay server local, và MUST NOT làm video phát tiếp. Khi máy không có giọng của ngôn ngữ nguồn, hộp SHALL báo không phát âm được.

#### Scenario: Phát âm một từ
- **WHEN** người dùng bấm vào "descent" rồi bấm "Phát âm"
- **THEN** `speechSynthesis.speak` (mock) được gọi đúng một lần với văn bản "descent" và `lang` là `en-GB`
- **AND** không có request mạng nào và video vẫn dừng

#### Scenario: Không có giọng tiếng Anh
- **WHEN** `speechSynthesis.getVoices()` (mock) không có giọng nào có `lang` bắt đầu bằng `en`
- **THEN** hộp báo máy chưa có giọng đọc tiếng Anh và không gọi `speak`

#### Scenario: Server không chạy, chưa có key
- **WHEN** server local không chạy và chưa nhập key nào, người dùng bấm "Phát âm"
- **THEN** từ vẫn được đọc to

### Requirement: Báo lỗi tra từ
Khi không tra được (từ "Dịch nghĩa", "Thêm vào glossary" hay "Tra lại"), hộp tra từ SHALL hiện lỗi dễ hiểu, phân biệt: server local không chạy, chưa có key OpenAI (kèm hướng dẫn mở tab "Dịch vụ AI"), key sai, hết quota hoặc gọi quá nhanh, hết thời gian chờ hoặc lỗi mạng, và phản hồi không đúng định dạng. Lỗi MUST NOT hiện key hay bất kỳ phần nào của key.

#### Scenario: Chưa nhập key
- **WHEN** chưa có key OpenAI trong tab "Dịch vụ AI" và người dùng bấm "Dịch nghĩa" hoặc "Thêm vào glossary"
- **THEN** hộp báo chưa có key OpenAI và hướng dẫn mở tab "Dịch vụ AI" trong popup, không có request nào tới OpenAI

#### Scenario: Key sai
- **WHEN** dịch vụ AI (mock) trả HTTP 401
- **THEN** hộp báo key OpenAI không hợp lệ và hướng dẫn kiểm tra lại ở tab "Dịch vụ AI"

#### Scenario: Hết quota
- **WHEN** dịch vụ AI (mock) trả HTTP 429 với mã lỗi hết quota
- **THEN** hộp báo tài khoản OpenAI đã hết quota hoặc đang bị giới hạn tốc độ

### Requirement: Tra từ theo cặp ngôn ngữ
Mỗi request tra từ và mỗi kết quả SHALL mang cặp ngôn ngữ nguồn → đích (hiện chỉ `en→vi`), lấy ngôn ngữ đích từ cài đặt trong tab "Dịch vụ AI". Kết quả đã lưu của một cặp ngôn ngữ MUST NOT được dùng cho cặp khác.

#### Scenario: Cặp ngôn ngữ trong request
- **WHEN** ngôn ngữ đích là Tiếng Việt và người dùng tra "loss"
- **THEN** request tra từ yêu cầu nghĩa bằng tiếng Việt và kết quả lưu có cặp ngôn ngữ `en→vi`

### Requirement: Tra từ qua server local
Request tra từ SHALL đi từ service worker tới server local, kèm từ/cụm, câu ngữ cảnh, cặp ngôn ngữ và model tra từ, và MUST NOT kèm key. Server gọi OpenAI bằng key theo requirement "Nguồn key của server" của capability `ai-providers`. Khi server local không chạy, "Dịch nghĩa" và "Thêm vào glossary" SHALL báo cần chạy server; "Phát âm" và kết quả đã lưu trong glossary vẫn dùng được.

#### Scenario: Request tra từ không có key
- **WHEN** người dùng bấm "Dịch nghĩa" cho "loss"
- **THEN** request service worker gửi tới server local không chứa key nào, và server gọi OpenAI (mock) với key trong Keychain

#### Scenario: Server không chạy
- **WHEN** server local không chạy, video đang dùng phụ đề nạp từ `.srt`, và người dùng bấm "Dịch nghĩa" cho "loss"
- **THEN** hộp báo cần chạy server local để dịch nghĩa, không có request nào tới OpenAI

#### Scenario: Từ đã lưu khi server tắt
- **WHEN** server local không chạy và người dùng bấm vào "loss" đã có trong glossary
- **THEN** hộp vẫn hiện cách đọc và nghĩa đã lưu, nút "Phát âm" vẫn đọc được
