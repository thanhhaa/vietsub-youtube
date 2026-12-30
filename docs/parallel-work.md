# Làm nhiều change song song và giữ context gọn

Đọc file này khi mở worktree mới hoặc khi apply một change lớn. Bản tóm tắt nằm ở `CLAUDE.md`.

## Vì sao (đo ngày 2026-12-23 trên transcript các phiên của dự án)

| Số đo | Kết quả |
|---|---|
| Lượt gọi mô hình khi context trên 200K token | 32% số lượt, nhưng 52% lượng token đọc lại từ cache |
| Output của Bash do đọc file (`cat`, `sed`, `head`) | 64%; `pytest` chỉ 4% |
| Lần ghi lại cache trên 60K token (thường do mở lại phiên cũ sau khi nghỉ, hoặc nén) | 14 lần, 2,6 triệu token |
| Agent đã dùng | 12 lần, đều để đọc trang web; chưa lần nào để viết code hay review |

Vậy thứ cần giảm là phiên dài và việc đọc nguyên file vào phiên chính, không phải log test.

## Một phiên làm một việc

1. **Propose** một phiên. Xong artifact thì kết thúc phiên.
2. **Apply**: mỗi phiên 1–2 nhóm task. Hết nhóm: cập nhật `tasks.md`, commit nếu đã được phép, rồi `/clear`.
   `tasks.md` và `design.md` là nơi bàn giao, không dùng lại phiên cũ để nhớ.
3. **Review và archive** một phiên mới, để đọc diff bằng con mắt mới.
4. Context quá khoảng 150K token (xem bằng `/context`) thì dừng ở ranh giới task gần nhất rồi `/clear`.
5. Nghỉ quá một giờ thì mở phiên mới và `/openspec-apply-change <change>`, đừng `--resume` phiên dài.

## Dùng agent nào

| Việc | Agent |
|---|---|
| Tìm hiểu code trải trên nhiều file, chỉ cần kết luận | `Explore` |
| Đọc tài liệu web | `web-fetch` |
| Làm trọn một nhóm task | `change-implementer` |
| Đối chiếu diff với spec trước khi mở PR | `spec-reviewer` |
| Tìm lỗi code nói chung | `/code-review` |

- Task nhỏ (1–2 file, đã biết sửa chỗ nào): phiên chính tự làm. Agent phải đọc lại từ đầu nên tốn hơn.
- Hai `change-implementer` cùng lúc trong một worktree chỉ khi danh sách file không giao nhau, thường là `server/` và
  `extension/`. Chốt hợp đồng API trong `design.md` trước. Khi cả hai xong, phiên chính chạy lại `scripts/test-all.sh`.
- Không dùng `isolation: worktree` cho agent làm change: mặc định nó tách từ nhánh mặc định của remote, không thấy
  commit trên nhánh change.
- Chỉ phiên chính sửa `tasks.md`, commit, push và hỏi người dùng. Phiên chính đọc diff trước khi đánh `[x]`.

## Khi nào chạy song song hai change

Được khi cả ba điều đúng:
- Không change nào chờ kết quả của change kia.
- Phần `Impact` của hai proposal không cùng sửa mạnh một file nóng: `server/vietsub/api.py`, `models.py`,
  `server/tests/conftest.py`, `test_api.py`, `test_pipeline.py`, `openspec/config.yaml`. Các file này bị sửa ở 3 trong 4
  change gần nhất. Hai `README.md` cũng vậy, nhưng xung đột ở đó dễ gộp.
- Người dùng còn thời gian thử tay: phần này không song song được. Tối đa hai change đang code cùng lúc.

Mở worktree (chạy từ một worktree bất kỳ của repo; `<thư mục>` là đường dẫn tuyệt đối):

    git fetch origin
    git worktree add -b <change> <thư mục>/vietsub-youtube-worktrees/<change> origin/main

Những thứ các worktree dùng chung, cần tách hoặc giữ chỗ trước:

| Thứ dùng chung | Cách xử lý |
|---|---|
| Cổng 8765 | Hai server cùng chạy thì đặt `VIETSUB_PORT` khác nhau trong `server/.env` của từng worktree và sửa địa chỉ server trong popup |
| Cache `~/.vietsub/cache` | Change đổi định dạng cache thì đặt `VIETSUB_CACHE_DIR` riêng |
| Kho key của hệ điều hành | Dùng chung; test luôn dùng `MemoryKeyStore` |
| Số quyết định D… | Giữ trước một khoảng 20 số cho mỗi change ngay khi mở worktree, ghi vào memory |
| Memory của Claude | Mỗi change một file; chỉ thêm dòng của mình vào `MEMORY.md` |
| `git stash` | Không dùng; tạo commit tạm trên nhánh của mình |

Hai quy tắc giữ cho các luồng không phá nhau:

- Checkout chính luôn ở `main`, chỉ dùng để chạy server và thử tay. Mọi change, kể cả change chỉ có tài liệu, làm ở
  worktree riêng, nên đổi nhánh không làm hỏng server đang chạy.
- Việc tác động cả repo (viết lại lịch sử, tạo lại repo, chuyển public) phải chốt trước khi nhánh khác có commit. Viết
  lại lịch sử đổi hash của mọi nhánh, còn GitHub vẫn giữ `refs/pull/*` của PR cũ, kể cả PR đã đóng.

Gộp: change nào xong trước thì merge trước; change còn lại lấy `main` mới về ngay, chạy `scripts/test-all.sh`, rồi mới
làm tiếp. Archive (sync spec chính) làm lần lượt, không làm song song.
