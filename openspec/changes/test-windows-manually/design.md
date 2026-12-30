# Design

## Context

Xem proposal.md - Why. Danh sách thử đã viết xong (`docs/windows-vm-test.md`), chưa chạy bước nào. Máy phát triển chạy macOS trên Intel, chưa
có phần mềm VM. Chưa kiểm chứng VirtualBox trên macOS 26.

## Goals / Non-Goals

**Goals:** biết app chạy được hay không trên Windows 11 với Chrome thật, có kết quả ghi lại theo từng mục.

**Non-Goals:** sửa lỗi trong change này; thử nhiều bản Windows.

## Decisions

### D152. VM Windows bằng VirtualBox và bản thử 90 ngày
[Windows 11 Enterprise Evaluation](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise) x64, 6 GB RAM, 2 CPU,
đĩa 80 GB. Chụp snapshot sạch trước khi cài. Dùng key thử có giới hạn chi tiêu thấp, thu hồi sau khi xong. Chưa kiểm chứng
VirtualBox trên macOS 26 của máy này.
- *Phương án khác:* máy Windows mượn hoặc VM Windows trên cloud theo giờ. Dùng khi VirtualBox không chạy được.
- *Phương án khác:* chỉ dựa vào CI. CI không kiểm popup và Chrome thật.

## Risks / Trade-offs

- [Key thử còn trên đĩa của VM] → không chụp snapshot sau khi nhập key; thu hồi key khi xong.
- [VM chậm làm thử Voice sub sai lệch] → ghi loại máy vào kết quả; mục hỏng vì chậm thì thử lại trên máy thật.
