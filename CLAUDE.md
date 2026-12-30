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

## Quy trình làm việc (chi tiết: `docs/parallel-work.md`)

- Một phiên một việc: propose, 1–2 nhóm task, hoặc review/archive. Xong thì cập nhật `tasks.md` và nhắc người dùng `/clear`.
  Giới hạn này áp dụng kể cả khi skill apply bảo làm tới hết task.
  Context quá khoảng 150K token thì dừng ở ranh giới task gần nhất.
- Đọc code: `rg -n` rồi đọc đúng đoạn. Không `cat` nhiều file lớn trong một lệnh; cần khảo sát rộng thì giao `Explore`.
- Được tự gọi agent khi apply/review change: `change-implementer` cho nhóm từ khoảng 3 task trở lên,
  `spec-reviewer` trước khi mở PR. Việc nhỏ thì tự làm. Chỉ phiên chính sửa `tasks.md`, commit và hỏi người dùng.
- Chạy toàn bộ test bằng `scripts/test-all.sh` (chia phần chạy cùng lúc).
- Mở worktree mới hoặc làm hai change cùng lúc: đọc `docs/parallel-work.md` trước.

## Bài học đã gặp (đọc trước khi làm phần liên quan)

### Header do trình duyệt tự đặt (`Origin`, `Referer`, `Sec-Fetch-*`, cookie)
- Không giả định trình duyệt gửi header nào. Đã đo trên máy thật: request từ service worker của extension có
  `host_permissions` **chỉ có `Origin` khi method là POST**; GET/PUT/DELETE không có `Origin`.
- Mọi kiểm tra phía server dựa vào header do trình duyệt đặt MUST có test hợp đồng chạy đúng request mà
  `extension/api.js` tạo ra, thêm header theo hành vi Chrome thật, rồi gửi vào server
  (`server/tests/test_extension_contract.py`). Thêm endpoint chỉ dành cho extension → thêm thao tác vào test đó.
- Test đơn vị tự đặt `Origin` không thay được test hợp đồng. Task chưa được đánh dấu xong trước khi thử trên Chrome thật.

### Sự kiện chuột trên overlay YouTube
- `.ytp-chrome-bottom` (z-index 59) vẫn nhận chuột khi trong suốt lúc tự ẩn; phần tử bấm được của overlay phải nằm
  trên nó (`.vietsub-root` z-index > 59, bản thân overlay `pointer-events: none`).
- `preventDefault()` trên `pointerdown` làm trình duyệt không phát `mousedown`/`mouseup`: chặn bằng pointer events
  thì cũng phải lắng nghe bằng pointer events. Test DOM giả không bắt được lỗi này — phải thử bấm thật trên Chrome
  (có thể dùng Claude in Chrome: `document.elementsFromPoint` để xem phần tử nào nằm trên cùng).

### Worktree
- `server/.env` bị gitignore nên worktree mới **không có**. Server của worktree đọc `server/.env` nằm cạnh code
  của nó (`config.ENV_FILE`), không đọc của repo chính. `vietsub serve` cảnh báo khi thiếu file.
- Trước khi nhờ chạy thử server trong worktree: hướng dẫn tạo `server/.env` (symlink hoặc chép từ repo chính),
  kèm đường dẫn tuyệt đối của worktree.
- Câu gợi ý trong UI và tài liệu không ghi cứng thư mục repo (`cd vietsub-youtube/server`); test
  `manifest.test.js` kiểm tra điều này.

### Biến cấu hình mà tính năng cần
- Tính năng mới cần biến cấu hình thì README ghi rõ "cần cho …", `vietsub serve` cảnh báo khi biến trống, và lỗi
  trả về có mã riêng để UI chỉ đúng dòng cần thêm (vd. `extension_id_missing`).
- Claude không đọc/sửa `.env*`. Khi người dùng phải sửa, ghi đường dẫn tuyệt đối và phân biệt rõ `.env` (giá trị
  thật, server đọc) với `.env.example` (chỉ giá trị mặc định, có test bắt buộc).
