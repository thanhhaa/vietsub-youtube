# Proposal

## Why

Phụ đề tự động của YouTube dịch sai thuật ngữ chuyên ngành vì hai lỗi chồng nhau: nhận dạng giọng nói sai từ gốc, và máy dịch từng mảnh 2–5 giây không có ngữ cảnh hay bảng thuật ngữ. NotebookLM thì diễn giải lại thay vì dịch sát. Cần một công cụ cho ra phụ đề tiếng Việt bám sát nội dung gốc, giữ đúng thuật ngữ học thuật, và xem được ngay trên YouTube.

## What Changes

- Thêm server Python chạy local nhận ID video YouTube, tạo phụ đề tiếng Việt qua pipeline: lấy transcript chính xác → tạo glossary thuật ngữ → dịch theo cụm có ngữ cảnh → kiểm tra → chia lại theo thời gian.
- Nguồn transcript ưu tiên phụ đề tiếng Anh do tác giả upload; nếu không có thì dùng OpenAI transcription API. Không dùng phụ đề tự động của YouTube làm nguồn mặc định.
- Câu tiếng Việt giữ nguyên thuật ngữ tiếng Anh; nghĩa tiếng Việt (dạng diễn giải dễ hiểu) hiện trong khung thuật ngữ riêng.
- Glossary cá nhân dùng chung cho mọi video, ưu tiên cao nhất, áp dụng lại cho video đã dịch mà không gọi lại LLM.
- Cache kết quả theo video và theo từng bước pipeline; ghi lại token và chi phí thực tế.
- Thêm Chrome extension (MV3): nút "Vietsub" trên player, báo tiến độ, overlay phụ đề với 3 chế độ EN / VI / song ngữ, khung thuật ngữ góc trái phía trên phụ đề, tuỳ chọn ẩn phụ đề gốc của YouTube để không chồng lớp.
- Thêm CLI để chạy pipeline và xuất `.srt` không cần extension (phục vụ kiểm thử).
- Thêm lệnh CLI `review` xuất `review.md`: bảng đối chiếu EN/VI theo câu kèm thuật ngữ, cảnh báo, glossary và chi phí, chỉ đọc từ cache nên không tốn phí. Triển khai theo lát dọc: làm trước pipeline từ video có phụ đề tác giả tới `review.md` để đánh giá chất lượng dịch, rồi mới tới transcription, chia cue, server và extension (design D18).

Ngoài phạm vi MVP:
- Ngôn ngữ nguồn khác tiếng Anh; YouTube Shorts; livestream.
- Chạy model ASR trên máy local.
- Burn-in phụ đề vào file video; chia sẻ phụ đề cho người khác.
- Chạy song song nhiều job; triển khai server lên cloud.
- Chỉnh sửa câu phụ đề trực tiếp trên giao diện.

## Capabilities

### New Capabilities
- `transcript-source`: lấy transcript tiếng Anh có timestamp cho một video, theo thứ tự ưu tiên nguồn.
- `subtitle-translation`: dịch transcript sang tiếng Việt sát nghĩa, giữ thuật ngữ, kiểm tra kết quả và chia thành cue hiển thị theo thời gian.
- `term-glossary`: tạo, ghi đè và gắn thuật ngữ cho từng cue, kèm nghĩa tiếng Việt dạng diễn giải.
- `translation-jobs`: API local để khởi chạy, theo dõi job và lấy phụ đề; cache theo bước; theo dõi chi phí.
- `youtube-overlay`: hiển thị phụ đề và khung thuật ngữ trên player YouTube, đồng bộ theo thời gian video.

### Modified Capabilities
<!-- Không có: dự án mới. -->

## Impact

- Mã mới: `server/` (Python package `vietsub`), `extension/` (Chrome MV3).
- Phụ thuộc ngoài: OpenAI API (tốn phí theo token và theo phút audio, ước tính ~$0.3/video 80 phút khi có phụ đề gốc, cộng ~$0.36 nếu phải transcription), yt-dlp, ffmpeg.
- Dữ liệu cục bộ: `~/.vietsub/cache/`, `~/.vietsub/glossary_overrides.yaml`.
- Rủi ro bên ngoài: YouTube đổi cách hoạt động làm hỏng yt-dlp hoặc selector DOM; việc tải nội dung YouTube có thể trái điều khoản dịch vụ — chỉ dùng cá nhân.
