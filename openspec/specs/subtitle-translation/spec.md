# subtitle-translation Specification

## Purpose

Biến transcript tiếng Anh thành phụ đề tiếng Việt sát nghĩa, giữ thuật ngữ học thuật bằng tiếng Anh, được kiểm tra tự động và chia thành các cue dễ đọc, khớp thời gian video.

## Requirements

### Requirement: Ghép mảnh transcript thành câu
Trước khi dịch, hệ thống SHALL ghép các mảnh transcript liên tiếp thành câu hoàn chỉnh, mỗi câu giữ thời điểm bắt đầu và kết thúc lấy từ các mảnh tạo nên nó. Với transcript từ dịch vụ transcription, trước khi ghép, mỗi mảnh chứa dấu kết thúc câu ở giữa SHALL được tách tại đó (trừ viết tắt và số thập phân). Thời điểm tách lấy theo thời gian từ khi mảnh có danh sách từ; nếu không có thì chia theo tỉ lệ số ký tự. Việc này MUST NOT gọi lại dịch vụ transcription.

#### Scenario: Câu bị cắt qua nhiều mảnh
- **WHEN** transcript có các mảnh "We minimize the" (1.0–2.0s) và "loss with gradient descent." (2.0–3.5s)
- **THEN** kết quả có một câu "We minimize the loss with gradient descent." với thời gian 1.0–3.5s

#### Scenario: Transcript thiếu dấu câu
- **WHEN** một chuỗi mảnh liên tiếp không có dấu kết thúc câu, vượt độ dài câu tối đa cấu hình, và các mảnh không có danh sách từ
- **THEN** câu được ngắt tại ranh giới mảnh gần nhất trước giới hạn, ưu tiên chỗ có khoảng lặng dài nhất

#### Scenario: Mảnh transcription chứa ranh giới câu
- **WHEN** transcript có nguồn transcription, không có danh sách từ, gồm mảnh "a conventional warehouse. So on wet days, we" (10.0–14.0s) rồi mảnh "store the bikes there." (14.0–16.0s)
- **THEN** một câu kết thúc bằng "a conventional warehouse." và kết thúc trong khoảng 10.0–14.0s theo tỉ lệ ký tự
- **AND** câu kế tiếp là "So on wet days, we store the bikes there." bắt đầu đúng tại điểm tách và kết thúc lúc 16.0s

#### Scenario: Ranh giới câu theo thời gian từ
- **WHEN** transcript có nguồn transcription, gồm mảnh "tickets. I just calmly waited near them" (387.5–391.9s) với từ "tickets" kết thúc lúc 387.9s và từ "I" bắt đầu lúc 388.3s
- **THEN** câu chứa "tickets." kết thúc lúc 387.9s
- **AND** câu "I just calmly waited near them…" bắt đầu lúc 388.3s

#### Scenario: Viết tắt và số thập phân bên trong mảnh
- **WHEN** transcript có nguồn transcription, gồm mảnh "e.g. a value of 3.5 is fine" không có dấu kết thúc câu nào khác
- **THEN** mảnh không bị tách

#### Scenario: Phụ đề tác giả không bị tách bên trong mảnh
- **WHEN** transcript có nguồn phụ đề tác giả, gồm mảnh "Right. So let's begin" (5.0–7.0s)
- **THEN** mảnh không bị tách bên trong và các câu được ghép như trước thay đổi này

### Requirement: Dịch sát nghĩa
Mỗi câu tiếng Việt MUST truyền đạt đầy đủ ý của câu tiếng Anh tương ứng: không tóm tắt, không thêm ý, không bỏ ý; giữ nguyên tên riêng, số liệu, đơn vị, code và công thức. Từ đệm của văn nói không mang nội dung (ví dụ "so", "basically", "actually", "you know") MAY được lược hoặc diễn đạt lại để câu tiếng Việt tự nhiên; điều này không áp dụng cho từ mang nội dung (ví dụ "so" chỉ quan hệ nhân quả).

#### Scenario: Câu chứa số liệu và tên riêng
- **WHEN** câu gốc là "GPT-2 has 1.5 billion parameters."
- **THEN** câu tiếng Việt chứa nguyên văn "GPT-2" và giá trị "1.5" (hoặc "1,5") tỉ tham số

#### Scenario: Câu có từ đệm văn nói
- **WHEN** câu gốc là "And then very straightforward, actually, to turn that into a linear classifier, because all you're doing is taking some threshold on that plane."
- **THEN** câu tiếng Việt truyền đạt đủ các ý "rất đơn giản", "biến thành linear classifier", "chỉ cần đặt một ngưỡng trên mặt phẳng đó"
- **AND** câu tiếng Việt không bắt buộc có từ tương ứng với "actually" hay "all you're doing is"

### Requirement: Chỉ giữ tiếng Anh cho thuật ngữ và tên riêng
Ngoài thuật ngữ trong danh sách thuật ngữ giữ nguyên của video, tên riêng (người, tổ chức, sản phẩm, model, dataset, sách, hội nghị), từ viết tắt toàn chữ hoa, code, tên biến/hàm, công thức và ký hiệu, câu tiếng Việt MUST NOT giữ từ tiếng Anh nào khác. Người xem tra từ gốc bằng cách bấm từ trên dòng EN (capability `word-lookup`).

#### Scenario: Từ tiếng Anh ngoài glossary
- **WHEN** câu gốc là "35% of the grade will be a final project." và danh sách giữ nguyên của video không có "final project"
- **THEN** câu tiếng Việt dịch "final project" sang tiếng Việt (ví dụ "đồ án cuối kỳ")

#### Scenario: Tên riêng và từ viết tắt
- **WHEN** câu gốc là "Llama 2 was trained on GPUs."
- **THEN** câu tiếng Việt giữ nguyên "Llama 2" và "GPU"

### Requirement: Dịch có ngữ cảnh
Mỗi câu SHALL được dịch khi mô hình được cung cấp tóm tắt chủ đề video và các câu lân cận trước và sau nó. Tóm tắt chủ đề SHALL được tạo một lần cho mỗi video từ transcript và tái sử dụng cho mọi cụm dịch của video đó.

#### Scenario: Câu đầu một cụm dịch
- **WHEN** một câu là câu đầu tiên của một cụm dịch nhưng không phải câu đầu của video
- **THEN** request dịch cụm đó chứa các câu ngay trước nó làm ngữ cảnh chỉ đọc, không yêu cầu dịch lại

#### Scenario: Tóm tắt dùng chung cho mọi cụm
- **WHEN** một video được dịch thành 5 cụm
- **THEN** cả 5 request dịch chứa cùng một tóm tắt chủ đề và tóm tắt chỉ được tạo một lần

#### Scenario: Request dịch không có nghĩa thuật ngữ
- **WHEN** kiểm tra request dịch gửi tới mô hình (mock) cho cụm có câu chứa "gradient descent" thuộc danh sách giữ nguyên
- **THEN** câu đó trong request có "gradient descent" ở danh sách thuật ngữ giữ nguyên, và request không chứa nghĩa tiếng Việt của thuật ngữ nào

### Requirement: Kiểm tra tính toàn vẹn kết quả dịch
Hệ thống MUST xác minh mỗi cụm dịch trả về đúng một bản dịch không rỗng cho mỗi câu đã gửi, không thừa và không thiếu, trước khi chấp nhận cụm đó.

#### Scenario: Mô hình bỏ sót một câu
- **WHEN** một cụm gửi 40 câu nhưng kết quả chỉ có 39 bản dịch
- **THEN** cụm đó bị từ chối và được dịch lại

#### Scenario: Thử lại thất bại nhiều lần
- **WHEN** một cụm vẫn không hợp lệ sau số lần thử lại tối đa
- **THEN** cụm được chia nhỏ hơn và dịch lại từng phần
- **AND** nếu phần nhỏ nhất vẫn thất bại, job kết thúc với lỗi nêu khoảng thời gian video bị ảnh hưởng

### Requirement: Chia cue hiển thị theo thời gian
Hệ thống SHALL chia mỗi câu thành các cue hiển thị tối đa 2 dòng và không vượt số ký tự mỗi dòng cấu hình; cue tiếng Anh và tiếng Việt dùng chung mốc thời gian. Khi câu có thời gian từ, ranh giới giữa hai cue liên tiếp của câu SHALL là thời điểm bắt đầu của từ tiếng Anh đầu tiên thuộc cue sau, trừ khi phải dời để mỗi cue đạt thời lượng tối thiểu cấu hình (nếu thời lượng câu cho phép). Khi câu không có thời gian từ, thời gian của câu SHALL được phân bổ theo tỉ lệ độ dài.

#### Scenario: Câu tiếng Việt dài
- **WHEN** một câu tiếng Việt dài hơn sức chứa của một cue
- **THEN** câu được chia thành nhiều cue liên tiếp không chồng thời gian, nằm trọn trong khoảng thời gian của câu gốc

#### Scenario: Chế độ song ngữ khớp nhau
- **WHEN** một cue được hiển thị ở chế độ song ngữ
- **THEN** phần tiếng Anh và tiếng Việt của cue đó cùng bắt đầu và kết thúc tại một mốc thời gian

#### Scenario: Ranh giới cue theo từ tiếng Anh
- **WHEN** một câu có thời gian từ được chia thành hai cue, phần tiếng Anh của cue thứ hai bắt đầu bằng từ "walked", và từ này bắt đầu lúc 390.1s
- **THEN** cue thứ nhất kết thúc và cue thứ hai bắt đầu lúc 390.1s

#### Scenario: Cue quá ngắn theo thời gian từ
- **WHEN** thời lượng tối thiểu là 1,0 giây, một câu dài 3,0–6,0s có thời gian từ được chia thành hai cue, và từ đầu tiên của cue thứ hai bắt đầu lúc 3,4s
- **THEN** cue thứ nhất kéo dài ít nhất 1,0 giây, kết thúc lúc 4,0s, và cue thứ hai bắt đầu lúc 4,0s

#### Scenario: Câu không có thời gian từ
- **WHEN** một câu lấy từ phụ đề tác giả được chia thành nhiều cue
- **THEN** thời gian cue được phân bổ theo tỉ lệ độ dài phần tiếng Việt như trước thay đổi này

### Requirement: Xuất phụ đề dạng SRT
Hệ thống SHALL xuất được phụ đề tiếng Anh và tiếng Việt thành hai file SRT hợp lệ, mở được bằng trình phát video thông dụng.

#### Scenario: Xuất SRT sau khi dịch xong
- **WHEN** một video được dịch xong
- **THEN** cache của video có `en.srt` và `vi.srt` với số thứ tự cue tăng dần và timestamp định dạng `HH:MM:SS,mmm`

### Requirement: Tự dịch lại câu lẫn chữ ngôn ngữ khác
Trong job dịch, khi bản dịch đã hợp lệ của một câu chứa chữ ngôn ngữ khác (theo quy tắc của capability `translation-review`), hệ thống SHALL tự gửi dịch lại riêng các câu đó đúng một lần, kèm nhắc rõ đoạn chữ lạ. Bản không còn chữ lạ được dùng; nếu vẫn còn, giữ bản có ít chữ lạ hơn (hoà thì bản đầu) và ghi cảnh báo. Lần dịch lại lỗi không làm job thất bại.

#### Scenario: Dịch lại thành công
- **WHEN** bản dịch đầu của câu "Does that make sense?" là "Như vậy có منط?"
- **THEN** câu đó được gửi dịch lại một lần trong request có nhắc đoạn "منط"
- **AND** nếu bản sau không còn chữ lạ thì bản đó được dùng và metadata không có cảnh báo chữ ngôn ngữ khác cho câu đó

#### Scenario: Vẫn còn chữ lạ sau khi dịch lại
- **WHEN** bản dịch lại của câu vẫn chứa chữ Cyrillic không có trong câu gốc
- **THEN** không có lần dịch lại thứ hai cho câu đó
- **AND** job hoàn tất với trạng thái `done` và metadata có cảnh báo chữ ngôn ngữ khác kèm id câu

#### Scenario: Không có chữ lạ
- **WHEN** mọi bản dịch của một cụm chỉ chứa chữ Latin
- **THEN** không có request dịch lại nào vì chữ ngôn ngữ khác cho cụm đó

### Requirement: Ghi vấn đề kiểm tra bản dịch vào cảnh báo
Cùng cơ chế cảnh báo dịch (không chặn kết quả), hệ thống SHALL ghi các vấn đề do capability `translation-review` phát hiện: từ tiếng Anh còn sót trong câu VI, chữ ngôn ngữ khác còn sót sau khi tự dịch lại, mất nhãn người nói.

#### Scenario: Câu mất nhãn người nói
- **WHEN** câu gốc là "SARA BEERY: Yes, exactly." và bản dịch là "Đúng vậy."
- **THEN** job vẫn hoàn tất với trạng thái `done`
- **AND** metadata kết quả có cảnh báo mất nhãn người nói kèm id câu đó

### Requirement: Giữ cue thêm một chút sau khi câu kết thúc
Cue cuối của mỗi câu SHALL được kéo dài thêm tối đa 0,5 giây vào khoảng lặng sau câu, để người xem đọc kịp, nhưng MUST NOT vượt thời điểm bắt đầu của câu sau.

#### Scenario: Khoảng lặng sau câu
- **WHEN** từ cuối của một câu kết thúc lúc 390.5s và câu sau bắt đầu lúc 391.1s
- **THEN** cue cuối của câu trước kết thúc lúc 391.0s

#### Scenario: Khoảng lặng ngắn sau câu
- **WHEN** từ cuối của một câu kết thúc lúc 392.9s và câu sau bắt đầu lúc 393.2s
- **THEN** cue cuối của câu trước kết thúc lúc 393.2s, không chồng lên câu sau

### Requirement: Ngắt câu thiếu dấu câu tại khoảng lặng giữa các từ
Khi một chuỗi mảnh có danh sách từ không có dấu kết thúc câu và vượt độ dài câu tối đa cấu hình, hệ thống SHALL ngắt câu tại khoảng trống dài nhất giữa hai từ liên tiếp trong phần nằm trong giới hạn, thay vì tại ranh giới mảnh. Phần còn lại tiếp tục được ghép với các từ sau. Khoảng trống giữa hai từ dài hơn ngưỡng khoảng lặng cấu hình SHALL kết thúc câu, kể cả khi nằm giữa một mảnh.

#### Scenario: Transcript chữ thường không dấu câu
- **WHEN** các mảnh có danh sách từ, không có dấu câu, gom lại vượt 40 từ, và khoảng trống dài nhất giữa hai từ trong 40 từ đầu là 0,6 giây, nằm sau từ thứ 23 (giữa một mảnh)
- **THEN** câu thứ nhất gồm đúng 23 từ đầu và kết thúc tại thời điểm kết thúc của từ thứ 23
- **AND** câu thứ hai bắt đầu bằng từ thứ 24 tại thời điểm bắt đầu của từ đó

#### Scenario: Khoảng lặng dài giữa một mảnh
- **WHEN** ngưỡng khoảng lặng là 1,2 giây, và một mảnh có danh sách từ, không dấu câu, có khoảng trống 1,5 giây giữa từ thứ 8 và từ thứ 9
- **THEN** một câu kết thúc tại từ thứ 8 và câu sau bắt đầu từ từ thứ 9

### Requirement: Bám ranh giới câu vào khoảng lặng khi không có thời gian từ
Với transcript từ dịch vụ transcription không có danh sách từ, khi audio của video còn trong cache, mỗi ranh giới câu nằm bên trong một mảnh (ước lượng theo tỉ lệ ký tự) SHALL được dời vào giữa khoảng lặng gần nhất trong audio, nếu có khoảng lặng trong cửa sổ cấu hình quanh mốc ước lượng. Không có khoảng lặng phù hợp hoặc không còn audio thì giữ mốc ước lượng. Việc này MUST NOT gọi dịch vụ trả phí.

#### Scenario: Có khoảng lặng gần mốc ước lượng
- **WHEN** một ranh giới câu bên trong mảnh được ước lượng lúc 384.1s, và audio có khoảng lặng 384.61–385.08s nằm trong cửa sổ cấu hình
- **THEN** câu trước kết thúc và câu sau bắt đầu lúc 384.845s

#### Scenario: Không có khoảng lặng trong cửa sổ
- **WHEN** một ranh giới câu bên trong mảnh được ước lượng lúc 387.0s và không có khoảng lặng nào trong cửa sổ cấu hình quanh mốc đó
- **THEN** ranh giới giữ nguyên lúc 387.0s

#### Scenario: Audio không còn trong cache
- **WHEN** video có nguồn transcription, không có danh sách từ, và thư mục audio đã bị xoá
- **THEN** ranh giới câu được ước lượng theo tỉ lệ ký tự và job không tải lại audio

### Requirement: Danh sách thuật ngữ giữ nguyên của video
Mỗi video SHALL có danh sách thuật ngữ giữ nguyên tiếng Anh, gộp từ hai nguồn:
- **Tự động**: mô hình chọn một lần trên toàn transcript, cùng lượt tạo tóm tắt chủ đề. Mỗi mục gồm dạng chuẩn, cách viết khác và cách phát âm (IPA), MUST NOT có nghĩa tiếng Việt.
- **Người dùng**: từ trong danh sách cho phép (`translation-review`), không gồm danh sách có sẵn của hệ thống.

#### Scenario: Thuật ngữ tự động
- **WHEN** transcript nhắc "gradient descent" ở nhiều câu và mô hình (mock) chọn "gradient descent" vào danh sách tự động
- **THEN** mục "gradient descent" trong danh sách có cách viết khác (có thể rỗng) và cách phát âm IPA, không có nghĩa tiếng Việt
- **AND** mô hình được gọi đúng một lần cho cả tóm tắt chủ đề và danh sách tự động

#### Scenario: Từ trong danh sách cho phép
- **WHEN** danh sách cho phép có "internet", danh sách tự động không có, và câu gốc là "The internet changed everything."
- **THEN** câu tiếng Việt chứa nguyên văn "internet"

#### Scenario: Hư từ trong danh sách cho phép
- **WHEN** danh sách cho phép có "of" và câu gốc là "A part of it has to wait."
- **THEN** request dịch không yêu cầu giữ "of" (hư từ một chữ không vào danh sách giữ nguyên)

#### Scenario: Video đời thường
- **WHEN** video là vlog chia sẻ cá nhân, có tiêu đề "Self improvement means letting go of yourself"
- **THEN** prompt chọn thuật ngữ cho phép danh sách tự động rỗng, và yêu cầu không coi chủ đề chính hay từ trong tiêu đề là thuật ngữ

### Requirement: Giữ thuật ngữ trong danh sách giữ nguyên
Với mỗi thuật ngữ trong danh sách giữ nguyên của video xuất hiện trong câu gốc, request dịch SHALL yêu cầu câu tiếng Việt chứa thuật ngữ đó nguyên văn bằng tiếng Anh, không dịch và không thêm nghĩa trong ngoặc. Khi bản dịch vẫn bỏ mất thuật ngữ, hệ thống MUST NOT dịch lại và MUST NOT ghi cảnh báo vì lý do đó.

#### Scenario: Câu chứa hai thuật ngữ
- **WHEN** câu gốc là "We minimize the loss with gradient descent." và danh sách giữ nguyên của video có "loss", "gradient descent"
- **THEN** câu đó trong request dịch (mock) được đánh dấu phải giữ "loss" và "gradient descent"

#### Scenario: Bản dịch bỏ mất thuật ngữ
- **WHEN** câu gốc chứa "gradient descent" thuộc danh sách giữ nguyên và bản dịch trả về không chứa "gradient descent"
- **THEN** bản dịch đó được dùng làm kết quả, câu không được gửi dịch lại và metadata không có cảnh báo thiếu thuật ngữ

### Requirement: Danh sách cho phép chỉ áp dụng cho lần dịch sau
Danh sách cho phép SHALL được đọc tại thời điểm dịch. Thêm hay gỡ một từ MUST NOT làm phụ đề đã có bị coi là cũ và MUST NOT tự dịch lại video nào.

#### Scenario: Thêm từ vào danh sách cho phép sau khi dịch
- **WHEN** video `abc123def45` đã dịch xong với `stale_from` là `null`, rồi người dùng thêm "dropout" vào danh sách cho phép
- **THEN** `stale_from` của video vẫn là `null` và không job nào được tạo
- **AND** lần dịch lại câu chứa "dropout" sau đó đánh dấu "dropout" phải giữ nguyên trong request dịch

### Requirement: Danh sách tự động không hiển thị
Danh sách tự động MUST NOT hiện cho người xem như glossary, MUST NOT có trong phản hồi phụ đề, `cues.json` hay bản xuất, và MUST NOT ghi vào glossary của người dùng.

#### Scenario: Không hiện như glossary
- **WHEN** danh sách tự động của video có "gradient descent" và glossary của người dùng không có "gradient descent"
- **THEN** khung thuật ngữ không có dòng "gradient descent" và phản hồi phụ đề không có trường nào chứa danh sách tự động

### Requirement: Video dịch trước thay đổi này tạo lại từ đầu
Khi một video dịch trước thay đổi này được làm mới, tóm tắt chủ đề và danh sách tự động SHALL được tạo mới bằng mô hình. Dữ liệu glossary cũ MUST NOT được dùng lại.

#### Scenario: Làm mới video cũ
- **WHEN** cache của video có `glossary_llm.json` cũ với tóm tắt và mục "loss", và người dùng bấm "Làm mới"
- **THEN** mô hình (mock) được gọi một lần để tạo tóm tắt và danh sách tự động mới, rồi bước dịch chạy lại
- **AND** tóm tắt và danh sách trong `glossary_llm.json` không xuất hiện trong request nào

### Requirement: Cảnh báo bản dịch rút gọn
Hệ thống SHALL ghi cảnh báo, không chặn kết quả, khi một câu tiếng Việt có độ dài bất thường so với câu gốc theo ngưỡng tỉ lệ cấu hình.

#### Scenario: Câu dịch quá ngắn
- **WHEN** độ dài câu tiếng Việt nhỏ hơn ngưỡng tỉ lệ tối thiểu so với câu gốc
- **THEN** job vẫn hoàn tất với trạng thái `done`
- **AND** metadata kết quả có cảnh báo kèm id câu đó
