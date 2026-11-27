# term-glossary Specification

## Purpose

Quản lý glossary riêng của người dùng: các từ và cụm từ người dùng chủ động thêm khi tra từ trên phụ đề, lưu cục bộ trong extension và dùng chung cho mọi video; xác định từ nào của glossary xuất hiện trong câu EN của cue để hiện ở khung thuật ngữ; cho xem, lọc và xoá mục. Không còn glossary do mô hình tạo theo từng video.

## Requirements

### Requirement: Glossary của người dùng
Extension SHALL giữ một glossary của người dùng, dùng chung cho mọi video, lưu cục bộ trong extension. Mỗi mục gồm: từ/cụm (giữ cách viết lúc tra), cặp ngôn ngữ, cách đọc, từ loại, nghĩa, câu ngữ cảnh lúc tra, ID video lúc tra và thời điểm thêm/cập nhật. Hai mục trùng nhau khi cùng cặp ngôn ngữ và cùng từ/cụm sau khi bỏ khác biệt hoa thường và khoảng trắng thừa.

#### Scenario: Từ tra ở video A dùng được ở video B
- **WHEN** người dùng tra "loss" ở video A, rồi mở video B có câu EN chứa "loss"
- **THEN** glossary vẫn có mục "loss" và khung thuật ngữ của video B hiện mục đó

### Requirement: Chỉ thêm mục khi người dùng bấm Thêm vào glossary
Mục glossary SHALL chỉ được tạo khi người dùng bấm "Thêm vào glossary", và chỉ được cập nhật khi người dùng bấm "Thêm vào glossary" hoặc "Tra lại" (capability `word-lookup`), sau khi tra từ thành công. "Dịch nghĩa" MUST NOT tạo hay sửa mục. Hệ thống MUST NOT tự tạo mục glossary từ transcript, bản dịch, danh sách thuật ngữ giữ nguyên hay file nạp tay. Tra lại một từ đã có SHALL cập nhật mục đó tại chỗ, không tạo mục trùng.

#### Scenario: Dịch video mới
- **WHEN** một video mới được dịch xong
- **THEN** glossary của người dùng không có mục mới nào

#### Scenario: Chỉ dịch nghĩa
- **WHEN** người dùng bấm "Dịch nghĩa" cho "loss" và tra thành công
- **THEN** glossary của người dùng không có mục "loss"

#### Scenario: Tra lại từ đã có
- **WHEN** glossary có "Loss" và người dùng tra lại "loss" thành công
- **THEN** glossary vẫn chỉ có một mục cho "loss", với nghĩa và cách đọc mới

### Requirement: Xác định từ của glossary trong câu EN
Một mục glossary SHALL được coi là có trong cue khi từ/cụm của mục xuất hiện trong câu EN của cue như một từ trọn vẹn: không phân biệt hoa thường, khoảng trắng giữa các từ của cụm linh hoạt, và chấp nhận đuôi số nhiều tiếng Anh `s`/`es` ở từ cuối. Từ nằm bên trong một từ dài hơn MUST NOT được tính.

#### Scenario: Số nhiều
- **WHEN** glossary có "weight" và câu EN là "We update the weights."
- **THEN** cue đó có mục "weight"

#### Scenario: Từ nằm trong từ khác
- **WHEN** glossary có "loss" và câu EN là "That was a lossless compression."
- **THEN** cue đó không có mục "loss"

#### Scenario: Cụm nhiều từ
- **WHEN** glossary có "gradient descent" và câu EN là "Gradient  descent converges slowly."
- **THEN** cue đó có mục "gradient descent"

### Requirement: Xem và xoá mục glossary
Tab "Glossary" của popup SHALL liệt kê các mục glossary của cặp ngôn ngữ hiện hành, mới nhất trước, mỗi mục hiện từ/cụm, cách đọc và nghĩa, có nút xoá từng mục và ô lọc theo chữ. Xoá một mục SHALL gỡ nó khỏi glossary và khung thuật ngữ không còn hiện mục đó từ cue kế tiếp được vẽ.

#### Scenario: Xoá một mục
- **WHEN** người dùng xoá mục "loss" trong tab "Glossary"
- **THEN** glossary không còn "loss" và khung thuật ngữ không hiện "loss" ở các cue sau đó

#### Scenario: Lọc
- **WHEN** glossary có "loss", "gradient descent", "bias" và người dùng gõ "gra" vào ô lọc
- **THEN** danh sách chỉ còn "gradient descent"

### Requirement: Giới hạn kích thước glossary
Glossary SHALL giữ tối đa 5000 mục mỗi cặp ngôn ngữ. Khi thêm mục mới vượt giới hạn, mục cập nhật lâu nhất SHALL bị gỡ và tab "Glossary" báo đã gỡ mục cũ.

#### Scenario: Vượt giới hạn
- **WHEN** glossary `en→vi` đang có 5000 mục và người dùng tra thành công một từ mới
- **THEN** glossary vẫn có 5000 mục, có từ mới và không còn mục cập nhật lâu nhất
