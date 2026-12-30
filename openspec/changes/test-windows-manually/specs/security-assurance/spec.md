# Spec Delta

## ADDED Requirements

### Requirement: Xác nhận trên Windows thật
Trước khi README ghi Windows là đã hỗ trợ, luồng cài đặt, lưu key, tạo phụ đề và xoá key SHALL được thử tay trên Windows 11 với Chrome thật và kết quả được ghi lại. Trước đó README SHALL ghi Windows mới qua kiểm tra tự động.

#### Scenario: Thử tay đạt
- **WHEN** người bảo trì chạy hết danh sách thử trên Windows 11 và mọi mục đạt
- **THEN** tài liệu ghi ngày, bản Windows, bản Chrome, commit và README ghi Windows đã thử

#### Scenario: Thử tay có mục hỏng
- **WHEN** một mục trong danh sách thử hỏng
- **THEN** mục đó được ghi lại và README vẫn ghi Windows chưa thử tay xong
