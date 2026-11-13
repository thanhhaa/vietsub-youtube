# Proposal

## Why

Đánh giá task 8.3 của `add-vietsub-mvp` (`docs/eval-notes.md`) tìm ra 4 nhóm lỗi mà pipeline hiện tại không bắt được hoặc không sửa được:

1. Câu VI giữ từ tiếng Anh ngoài glossary: 3.7% câu ở Lec 01, 10% ở Lec 02, 2% ở Karpathy. Prompt đã dặn đúng các từ này mà mô hình vẫn vi phạm.
2. Chữ của ngôn ngữ khác lọt vào câu VI, ví dụ "منط", "предназнач".
3. Nhánh transcription ghép câu sai: 61/622 câu Karpathy chứa ranh giới câu ở giữa, 5 câu vượt 40 từ.
4. Nghĩa glossary chứa từ tiếng Anh trái spec.

Ngoài ra còn hai loại lỗi chưa có cách xử lý:

- Câu mất nhãn người nói ("SARA BEERY:").
- Cảnh báo thiếu thuật ngữ và tỉ lệ độ dài chỉ nằm trong `meta.json`/`review.md`. Ngưỡng 0.6 báo nhầm ~60%.

Đã chốt cách xử lý (2026-11-13):

- Phát hiện bằng code, không tốn phí.
- Xem và sửa ngay trên trang YouTube.
- Mọi thao tác tốn phí hoặc sửa dữ liệu chỉ chạy khi bấm **Accept**.
- Ngoại lệ là lỗi chữ ngôn ngữ khác: rẻ và khách quan, nên job được tự dịch lại một lần.

## What Changes

**Phát hiện**

- Server phát hiện bằng code ($0) các vấn đề của bản dịch:
  - câu VI giữ từ hoặc cụm tiếng Anh ngoài glossary;
  - câu VI có chữ thuộc hệ chữ khác (Arabic, Cyrillic, CJK…) mà câu EN không có;
  - câu VI mất nhãn người nói mà câu EN có;
  - nghĩa glossary chứa từ tiếng Anh không được phép, hoặc mở đầu bằng tiếng Anh.
- Hai cảnh báo sẵn có (thiếu thuật ngữ, tỉ lệ độ dài) được đưa vào cùng luồng. Ngưỡng 0.6 giữ nguyên.
- Kết quả phát hiện được lưu vào `meta.warnings` khi job xong và khi áp dụng lại glossary, rồi tính lại theo glossary hiện hành mỗi lần mở bảng Kiểm tra.

**Sửa tự động trong job**

- Câu có chữ ngôn ngữ khác được tự dịch lại riêng một lần. Vẫn lỗi thì thành cảnh báo trong bảng Kiểm tra.
- Với video từ nhánh transcription: trước khi ghép câu, segment được tách tại `. ? !` nằm bên trong segment. Thời gian chia theo tỉ lệ ký tự. Bước này không tốn phí và không gọi lại transcription.

**Sửa có kiểm soát (API server, tất cả cần Accept)**

- Dịch lại các câu đã chọn: tốn phí, chạy dưới dạng job.
- Gọi LLM gợi ý nghĩa cho cụm muốn thêm vào glossary: tốn phí, chạy dưới dạng job.
- Ghi nghĩa (đã sửa) vào file glossary ghi đè, hoặc khai báo loại trừ (`từ: ~`), giữ nguyên comment và bố cục file. Sau đó glossary được áp dụng lại cho video mà không tốn phí.
- Bỏ qua một mục cho riêng video; mục đã bỏ qua khôi phục được.
- "Luôn cho phép" một từ tiếng Anh cho mọi video, ghi vào file danh sách cho phép dùng chung.

**Giao diện (extension)**

- Bảng **Kiểm tra bản dịch** dạng side panel bên phải trang xem video, tham khảo bố cục side panel của extension Subtitle Overlay:
  - mép phải có vùng trigger; panel cố định, cao tối đa ~72% màn hình;
  - tab theo nhóm vấn đề; mỗi mục có mốc thời gian, bấm vào thì tua video tới câu đó;
  - chọn nhiều câu; ô sửa nghĩa; nút Accept nêu rõ thao tác và chi phí ước tính.
- Popup hiện số vấn đề của video ở tab đang mở, kèm nút **Kiểm tra** để mở bảng.
- Sau thao tác làm đổi phụ đề, overlay tự tải lại phụ đề.
- `review.md` liệt kê thêm các loại cảnh báo mới.

**Ngoài phạm vi**

- Tự động dịch lại hoặc sửa glossary ngoài trường hợp chữ ngôn ngữ khác.
- Hiệu chỉnh ngưỡng tỉ lệ độ dài 0.6.
- Phát hiện dịch sai nghĩa (cần đọc hiểu, code không làm được).
- Sửa lỗi nhận dạng của whisper ("Llama270B").
- Timestamp mức từ của `whisper-1` (model ngừng 2027-02-26).
- Sửa tay câu phụ đề trên giao diện.
- Danh sách toàn bộ câu thoại hoặc tìm kiếm câu kiểu "Sync Timeline".
- Bảng Kiểm tra ở chế độ toàn màn hình.
- Kiểm tra qua nguồn cloud (thuộc `add-cloud-sync`).
- Tách câu bên trong mảnh của phụ đề tác giả.

## Capabilities

### New Capabilities

- `translation-review`: phát hiện vấn đề của bản dịch và glossary bằng code, tính lại theo glossary hiện hành. Gồm các thao tác sửa có Accept (dịch lại câu, gợi ý nghĩa, ghi file ghi đè, loại trừ), bỏ qua theo video, danh sách cho phép dùng chung, và API phục vụ các thao tác này.

### Modified Capabilities

- `subtitle-translation`:
  - ghép câu tách segment transcription tại dấu kết thúc câu nằm giữa segment;
  - thêm yêu cầu tự dịch lại câu có chữ ngôn ngữ khác một lần;
  - cảnh báo không chặn kết quả mở rộng thêm các loại mới.
- `translation-jobs`:
  - trạng thái job trả thêm loại job và kết quả của job gợi ý nghĩa;
  - `review.md` hiện các loại cảnh báo mới.
- `youtube-overlay`:
  - thêm side panel Kiểm tra bản dịch trên trang xem video;
  - popup có thêm số vấn đề và nút Kiểm tra;
  - overlay tự tải lại phụ đề sau khi bản dịch hoặc glossary đổi.

## Impact

**Server**

- File sửa: `validate.py` (các bộ phát hiện mới), `segment.py` (tách segment), `translate.py` (tự dịch lại câu chữ lạ, dịch lại theo yêu cầu), `pipeline.py`, `models.py` (kiểu cảnh báo mới), `jobs.py` (loại job), `api.py` (endpoint mới), `review.py`, `config.py`, `cache.py` (khoá bước `sentences`).
- Module mới: `review_actions.py`, `overrides_writer.py`.
- Prompt mới: `prompts/suggest_meaning.md`.

**Extension**

- File mới: `panel.js`, `panel.css` (side panel trong Shadow DOM), `review.js` (hàm thuần cho bảng, có unit test).
- File sửa: `api.js` (message mới, chỉ tới server local), `content.js`, `popup.html`/`popup.js`.
- Manifest không cần thêm quyền: popup lấy tab đang mở bằng `chrome.tabs.query` và đọc URL nhờ host permission `youtube.com` đã có.

**Dữ liệu cục bộ**

- Ghi vào `~/.vietsub/glossary_overrides.yaml` (trước đây chỉ người dùng sửa tay; có bản sao `.bak`).
- File mới `~/.vietsub/english_allowlist.yaml`.
- File mới trong cache video: `<cache>/<id>/review_state.json`.

**Chi phí**

- Phát hiện: $0.
- Tự dịch lại câu chữ lạ: ~$0.001/câu, khoảng 1–2 câu mỗi video.
- Dịch lại hoặc gợi ý nghĩa: chỉ khi bấm Accept; panel hiện chi phí ước tính trước khi chạy.
- Video transcription đã có trong cache: lần chạy lại kế tiếp ghép lại câu, tạo lại glossary và dịch lại cả video (~$0.15–0.2 với Karpathy). Không gọi lại transcription. Không chạy tự động.

**Liên quan `add-cloud-sync`**

- Popup và `api.js` dùng chung. Các thao tác trong change này chỉ đi tới server local.
- Nguồn cloud chỉ dùng được `meta.warnings` đã lưu.
