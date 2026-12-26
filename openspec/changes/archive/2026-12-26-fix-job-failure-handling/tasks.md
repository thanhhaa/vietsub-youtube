# Tasks

## 1. Giữ bản dịch cũ khi dịch lại

- [x] 1.1 `pipeline.py`: dịch lại ghi `translation.next.json`, đủ câu mới thay `translation.json` (D165); token theo `translation_next`; token tóm tắt cũ chỉ bỏ khi có tóm tắt mới. Xác minh: `test_pipeline.py` — lỗi ở cụm đầu giữ nguyên bản dịch, phụ đề và chi phí cũ; lỗi giữa chừng rồi chạy lại chỉ gửi cụm còn thiếu; prompt đổi lần nữa thì bỏ phần dở; `force` lỗi không mất gì
- [x] 1.2 Câu nguồn đổi thì chuyển bản dịch cũ sang `translation.old.json`. Xác minh: test có câu đổi rồi bước dịch lỗi
- [x] 1.3 `review_actions.retranslate` từ chối khi bản dịch thiếu câu (D166). Xác minh: `test_review_actions.py` — `cues.json` không đổi, không gọi mô hình

## 2. Thông báo lỗi

- [x] 2.1 `fetch.py`: nhận lỗi YouTube tạm chặn ở lấy thông tin, tải phụ đề, tải audio (D167). Xác minh: `test_fetch.py` với đúng câu chữ `yt-dlp` trả về (dấu nháy cong), 429, và lỗi khác vẫn như cũ
- [x] 2.2 `llm.py`, `pipeline.py`, `jobs.py`: thông báo lỗi OpenAI (D167). Xác minh: test cho 401, 429 `insufficient_quota`, 429 thường, lỗi mạng ở cả hai loại job; thông điệp và log không chứa key
- [x] 2.3 Toàn bộ `scripts/test-all.sh` xanh; `server/README.md` ghi hai file mới trong cache và cách khôi phục
