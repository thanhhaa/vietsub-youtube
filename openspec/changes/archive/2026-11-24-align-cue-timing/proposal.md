# Proposal

## Why

Ở video 29RNfxge9ws, tại 6:27, người nói đã nói xong một câu ngắn nhưng đuôi câu tiếng Việt "gì cả." lại hiện chung cue với câu sau. Có ba nguyên nhân chồng nhau:

1. `whisper-1` cắt audio thành các mảnh khoảng 5 giây, cắt ngang câu. Ranh giới câu và thời gian bên trong mảnh hiện chỉ được ước lượng theo tỉ lệ số ký tự. So với khoảng lặng thật trong audio, mốc ước lượng lệch tới khoảng 1 giây.
2. Khi whisper trả chữ thường không có dấu câu (video eOyrkSMsEas: 99% câu bị cắt giữa chừng), bước tách câu D25 không có gì để dựa vào, nên câu bị cắt ở ranh giới mảnh.
3. `GET /subs/{id}` trả thẳng `cues.json` mà không kiểm tra cache có cũ hay không. Video tạo trước D25 vẫn hiển thị kết quả lỗi mà không có thông báo nào.

Việc này cần làm ngay, vì đây là lỗi người xem thấy trực tiếp. Ngoài ra, `whisper-1` sẽ ngừng hoạt động ngày 26/02/2027, nên phần lấy thời gian phải được tách khỏi một model cụ thể ngay từ đầu.

## What Changes

- Transcription xin thêm timestamp theo từng từ (`timestamp_granularities=["word","segment"]`) và lưu từng từ kèm thời gian vào `source.json`.
- Thêm một lớp căn thời gian dùng chung, không phụ thuộc dịch vụ transcription: mỗi mảnh có danh sách từ kèm thời gian. Nguồn thời gian theo thứ tự ưu tiên:
  - timestamp từ của dịch vụ;
  - nếu không có: ước lượng theo tỉ lệ ký tự, sau đó bám ranh giới câu vào khoảng lặng trong audio (ffmpeg, miễn phí, chỉ cho nhánh transcription còn audio trong cache).
- Tách và ghép câu dựa trên thời gian từ: điểm tách bên trong mảnh lấy theo thời gian từ thật. Transcript thiếu dấu câu được ngắt ở khoảng lặng giữa các từ thay vì ở ranh giới mảnh.
- Mốc thời gian của cue lấy theo thời gian của từ tiếng Anh tại điểm chia cue, thay cho chia theo tỉ lệ độ dài tiếng Việt. Khi không có thời gian từ thì giữ cách cũ.
- Prompt gửi whisper có thêm một câu mẫu có dấu câu, để giảm khả năng whisper trả chữ không dấu câu.
- `GET /subs/{id}` trả thêm `stale_from`: bước sớm nhất có kết quả cũ so với code và cấu hình hiện tại, hoặc `null`. Thẻ trạng thái trong popup báo phụ đề cũ, kèm nút "Làm mới" để chạy lại từ bước đó.
- Phiên bản cache được tính riêng cho từng bước: đổi thuật toán ghép câu hoặc chia cue không làm bước `source` bị coi là cũ, nên không tự chép lời lại (tốn phí).

## Capabilities

### New Capabilities

(không có)

### Modified Capabilities

- `transcript-source`: transcription trả thời gian từng từ; gợi ý ngữ cảnh có thêm câu mẫu có dấu câu.
- `subtitle-translation`: ghép và tách câu theo thời gian từ, ngắt câu ở khoảng lặng khi thiếu dấu câu; mốc thời gian cue theo từ tiếng Anh.
- `translation-jobs`: phản hồi "Lấy phụ đề" có `stale_from`; khoá cache có phiên bản riêng theo bước.
- `youtube-overlay`: thẻ trạng thái video trong popup báo phụ đề cũ và có nút làm mới.

## Impact

- Server: `transcribe.py` (tham số API, prompt, lưu từ), `models.py` (`Word`, trường `words` tuỳ chọn trên `Segment`/`Sentence`), module mới `align.py` (lớp căn thời gian), `segment.py`, `resegment.py`, `cache.py` (phiên bản theo bước, tính `stale_from`), `pipeline.py`, `api.py`.
- Extension: `popup.js`/`popup.html` (dòng báo phụ đề cũ và nút "Làm mới"), `api.js` (truyền `stale_from`).
- Dữ liệu: `source.json` và `sentences.json` có thêm trường `words` khi có thời gian từ. Cache cũ vẫn đọc được; video chép lời trước đây không tự chép lại.
- Chi phí: timestamp từ không tốn thêm tiền nhưng chậm hơn (theo tài liệu OpenAI). Video đã chép lời mà ranh giới câu thay đổi sẽ phải dịch lại khi người dùng bấm "Làm mới" (khoảng vài cent mỗi video ngắn).

## Out of scope

- Chuyển sang Deepgram hoặc `gpt-transcribe`. Lớp căn thời gian được thiết kế để thay nguồn sau này; việc chuyển nằm ở change riêng, trước 26/02/2027.
- Forced alignment chạy local.
- Bước LLM chấm câu lại cho transcript thiếu dấu câu.
- Bộ kiểm tra chất lượng phụ đề SQC: CPS, cảnh báo cue quá dài/ngắn, cảnh báo câu bị cắt (để Phase 2).
- Phụ đề tác giả (`manual_subs`) và phụ đề tự sinh: không có audio hay thời gian từ, nên giữ nguyên cách xử lý hiện tại.
- Tự động chép lời lại các video cũ để lấy thời gian từ. Người dùng tự chạy `--force=source` khi muốn.
