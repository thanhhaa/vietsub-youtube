# Design

## Context

`_step_translation` ghi `translation.json` là `{}` và lưu khoá mới trước khi gọi mô hình, để `translation.json` vừa là kết quả vừa là chỗ
lưu tiến độ. Cách này đúng cho lần dịch đầu, nhưng khi dịch lại thì lỗi ở cụm đầu tiên làm mất cả bản dịch cũ. `cues.json` không bị ảnh
hưởng vì chỉ ghi ở bước cuối.

## Goals / Non-Goals

**Goals:** lỗi giữa chừng không làm mất dữ liệu đã có; vẫn làm tiếp được phần đã trả tiền; thông báo lỗi nói đúng việc cần làm.

**Non-Goals:** đổi khoá cache hay API; phiên bản hoá bản dịch.

## Decisions

### D165. Dịch lại ghi vào file riêng, xong mới thay
Khi bước dịch phải chạy lại mà `translation.json` đã có câu, tiến độ ghi vào `translation.next.json` dạng `{key, items}`. Đủ mọi câu thì ghi
`translation.json`, lưu khoá bước, rồi xoá file tạm. Lần chạy sau chỉ dùng tiếp file tạm khi `key` trùng khoá hiện tại; khác thì bỏ. Lần
dịch đầu và việc chạy tiếp bản dịch dở giữ nguyên cách cũ.

Token của phần đang dịch ghi ở `step_usage["translation_next"]`, xong mới thay `step_usage["translation"]`; nhờ vậy chi phí của video luôn
gồm đúng những bản còn nằm trong cache. Token của tóm tắt cũ cũng chỉ bỏ sau khi có tóm tắt mới.

Câu nguồn đổi thì số thứ tự câu không còn khớp bản dịch cũ, nên `translation.json` được đổi tên thành `translation.old.json` và không
dùng lại tự động. Phụ đề đang hiện (`cues.json`) vẫn giữ nguyên.
- *Phương án khác:* sao lưu `translation.json` rồi khôi phục khi lỗi. Server bị tắt giữa chừng thì không khôi phục được. Bị loại.
- *Phương án khác:* chỉ dời việc ghi rỗng tới sau cụm đầu tiên thành công. Lỗi ở cụm thứ hai vẫn mất bản cũ. Bị loại.

### D166. Không dịch lại từng câu khi bản dịch thiếu câu
`review_actions.retranslate` dựng lại toàn bộ `cues.json` từ `translation.json`. Bản dịch thiếu câu thì các câu thiếu thành trống, nên thao tác
này báo lỗi và yêu cầu làm mới trước. Kiểm trước khi gọi mô hình nên không tốn phí.

### D167. Đổi lỗi thành thông báo ở ranh giới, giữ nguyên loại lỗi
- `fetch.py` nhận lỗi chặn theo chữ trong thông báo của `yt-dlp` ("not a bot", "HTTP Error 429", "Too Many Requests"), vì `yt-dlp` không có lớp lỗi
  riêng. Áp cho lấy thông tin, tải phụ đề và tải audio.
- `llm.py` có hàm đổi lỗi của SDK OpenAI thành câu tiếng Việt, dùng ở `PipelineError` và ở lỗi job dịch lại câu. Lỗi khác giữ nguyên chữ gốc.
  Log ghi thêm tên lớp lỗi để còn tra được.
- *Phương án khác:* bọc lỗi ngay trong `OpenAILLM.parse`. Tra từ và Whisper đang phân loại theo lớp lỗi của SDK. Bị loại.

## Risks / Trade-offs

- [YouTube hay `yt-dlp` đổi câu chữ] → rơi về thông báo cũ, không sai.
- [`translation.old.json` chiếm chỗ] → vài chục KB mỗi video, chỉ giữ một bản gần nhất.
- [Bản cũ còn hiện là bản dịch đang dùng dù `summary.json` đã mới] → chỉ ảnh hưởng danh sách thuật ngữ khi kiểm tra, hết khi làm mới xong.
