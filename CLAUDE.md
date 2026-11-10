# CLAUDE.md

## Ngôn ngữ giao tiếp

- Luôn trao đổi với người dùng bằng **tiếng Việt**: trả lời, đặt câu hỏi làm rõ, xin xác nhận
  trước khi làm, tóm tắt tiến độ, báo cáo kết quả, đề xuất phương án.
- Áp dụng cho cả các workflow OpenSpec (`/opsx:*`, các skill `openspec-*`) — kể cả khi
  hướng dẫn của skill viết bằng tiếng Anh.
- Thuật ngữ kỹ thuật, tên file, tên hàm, lệnh shell và code giữ nguyên tiếng Anh.
- Commit message: viết bằng tiếng Việt (trừ khi người dùng yêu cầu khác).

## OpenSpec

- Cấu hình dự án và ngữ cảnh nằm ở `openspec/config.yaml` — đọc file này để nắm
  kiến trúc, quy ước nội dung phụ đề và quy ước code.
- Artifact OpenSpec (proposal, design, specs, tasks) viết bằng tiếng Việt; giữ nguyên
  heading cấu trúc của OpenSpec và từ khoá SHALL/MUST bằng tiếng Anh.
