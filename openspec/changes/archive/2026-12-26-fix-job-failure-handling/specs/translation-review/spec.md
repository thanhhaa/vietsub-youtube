# Spec Delta

## ADDED Requirements

### Requirement: Không dịch lại từng câu khi bản dịch thiếu câu
Khi bản dịch của video chưa có đủ mọi câu (lần làm mới trước bị lỗi), yêu cầu dịch lại từng câu SHALL kết thúc với lỗi hướng dẫn làm mới phụ đề trước. Phụ đề đang dùng MUST NOT đổi và MUST NOT có lần gọi dịch vụ trả phí nào.

#### Scenario: Bản dịch đang trống
- **WHEN** video có phụ đề nhưng bản dịch trong cache trống, và người dùng dịch lại câu 5 trong bảng Kiểm tra
- **THEN** job lỗi với hướng dẫn làm mới phụ đề, phụ đề giữ nguyên và mô hình không được gọi
