# Proposal

## Why

CI chạy test và lưu key giả vào Credential Manager thật trên Windows, nhưng chưa ai mở popup, chạy Chrome thật hay tạo phụ đề trên
Windows. Chưa thử thì README không được ghi Windows là đã hỗ trợ. Phần này tách từ `add-security-scanning` ngày 2026-12-30 vì chưa có
máy Windows để thử.

## What Changes

- Chạy hết danh sách thử trong `docs/windows-vm-test.md` trên Windows 11 với Chrome thật và ghi kết quả.
- README: cập nhật trạng thái Windows theo kết quả; bổ sung cách cài Git và tạo `server/.env` trên Windows.

## Capabilities

### New Capabilities

Không có.

### Modified Capabilities
- `security-assurance`: thêm yêu cầu thử tay trên Windows thật trước khi README ghi Windows là đã hỗ trợ.

## Ngoài phạm vi

- Sửa lỗi tìm thấy khi thử: mỗi lỗi lập change riêng.
- Thử tay trên Linux desktop.

## Impact

- **Tài liệu:** `docs/windows-vm-test.md`, `README.md`. Không đổi mã chạy.
- **Chi phí:** phí gọi API cho hai video ngắn, bằng key thử riêng.
