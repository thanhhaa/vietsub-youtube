# Spec Delta

## MODIFIED Requirements

### Requirement: Khung thuật ngữ trong hộp nổi
Khi câu EN đang phát chứa từ có trong glossary của người dùng (theo capability `term-glossary`) và công tắc "Khung thuật ngữ" đang bật, hộp nổi SHALL hiện phía trên câu đang nói một khung liệt kê các mục đó, mỗi mục một dòng theo dạng `<Từ> /<IPA>/ (<từ loại>): <Nghĩa>` (ví dụ `Habit /ˈhæb.ɪt/ (n): Thói quen`). Khung MUST ẩn khi không có câu nào đang phát, khi câu đó không chứa từ nào của glossary, hoặc khi công tắc đang tắt.

#### Scenario: Câu có thuật ngữ
- **WHEN** glossary của người dùng có "gradient descent" và câu đang phát có câu EN chứa "gradient descent"
- **THEN** đầu hộp hiện dòng "gradient descent" kèm cách đọc và nghĩa đã lưu

#### Scenario: Câu sau không có thuật ngữ
- **WHEN** câu kế tiếp bắt đầu và câu EN của nó không chứa từ nào của glossary
- **THEN** khung thuật ngữ trong hộp ẩn

#### Scenario: Xoá mục glossary khi hộp nổi đang mở
- **WHEN** hộp nổi đang hiện dòng "loss" trong khung thuật ngữ và người dùng xoá "loss" trong tab "Glossary"
- **THEN** khung thuật ngữ trong hộp không còn dòng "loss" mà không cần đóng mở lại hộp
