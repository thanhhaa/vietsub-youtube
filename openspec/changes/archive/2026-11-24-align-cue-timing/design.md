# Design

## Context

Lý do thay đổi xem ở proposal.md, mục Why. Hiện trạng code liên quan:

- `transcribe.py` gọi `whisper-1` với `response_format="verbose_json"` và `timestamp_granularities=["segment"]`. Kết quả từng đoạn audio cache ở `audio/part_NN.json`; `manifest.json` lưu `params`, và khi `params` đổi thì các đoạn bị xoá để chép lại. `build_prompt` dựng prompt từ tiêu đề và đuôi transcript đoạn trước, tối đa 800 ký tự.
- `segment.py`: `split_segments` (D25) tách mảnh tại dấu kết thúc câu, chia thời gian theo tỉ lệ ký tự. `build_sentences` chỉ ngắt ở ranh giới mảnh.
- `resegment.py`: `sentence_to_cues` chia tiếng Việt bằng `split_vi`, chia tiếng Anh theo cùng tỉ lệ bằng `split_en`, rồi chia thời gian theo tỉ lệ độ dài tiếng Việt (`allocate_durations`).
- `cache.py`: `step_key` = sha256(`PIPELINE_VERSION` toàn cục + cấu hình bước + hash file đầu vào). Tăng `PIPELINE_VERSION` làm cả bước `source` bị coi là cũ, nên phải chép lời lại (tốn phí).
- `api.py`: `GET /subs/{id}` đọc thẳng `cues.json`.

Đo đạc trên video 29RNfxge9ws, đoạn 370–410s, so với khoảng lặng thật (ffmpeg `silencedetect`, -32 dB, ≥ 0,25 s): mốc ước lượng theo tỉ lệ ký tự lệch tới khoảng 1 giây. Đoạn 385–390,5s là lời nói liên tục, không có khoảng lặng nào.

Tài liệu đã kiểm tra (ngày 22/11/2026):

- OpenAI (developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create):
  - `timestamp_granularities` nhận "Either or both" `word`, `segment`, và cần `verbose_json`.
  - "generating word timestamps incurs additional latency"; tài liệu không nói gì về phụ phí.
  - Object từ chỉ có `word`, `start`, `end`. Ví dụ duy nhất của tài liệu cho thấy `word` không kèm dấu câu.
- OpenAI guide (developers.openai.com/api/docs/guides/speech-to-text):
  - `whisper-1` "deprecated and will shut down on February 26, 2027".
  - Prompt `whisper-1` giới hạn 224 token.
  - Prompt giúp "Preserving punctuation, capitalization".
- Deepgram (developers.deepgram.com/docs/pre-recorded-audio, deepgram.com/pricing):
  - `nova-3` với `smart_format` trả từng từ có `start`, `end`, `punctuated_word`.
  - Request quá 10 phút có thể bị 504.
  - Giá $0.0043/phút, có $200 tín dụng miễn phí.

## Goals / Non-Goals

**Goals:**

- Mọi bước sau `source` làm việc trên một danh sách từ có thời gian, bất kể thời gian đó đến từ dịch vụ hay được ước lượng. Nhờ vậy thay dịch vụ chỉ cần sửa ranh giới transcription.
- Video dùng phụ đề tác giả cho ra `sentences.json` giống hệt từng byte so với hiện nay, để không phải dịch lại.
- Không tự gọi lại dịch vụ trả phí cho cache cũ. Người dùng thấy cờ `stale_from` và tự quyết định có làm mới hay không.

**Non-Goals:**

- Căn từ tiếng Việt với tiếng Anh. Ranh giới cue vẫn do `split_vi`/`split_en` quyết định, chỉ thời gian là lấy theo từ.
- Kiểm tra CPS hay chất lượng cue (thuộc Phase 2, SQC).

## Decisions

### D65. Lớp căn thời gian dùng chung: mọi mảnh đều quy về danh sách từ có thời gian

Thêm `Word(text, start, end)` và `align.py` với hàm `segment_words(seg) -> list[Word]`:

- mảnh có `words` thì trả `words`;
- không có thì ước lượng từng từ theo tỉ lệ ký tự trong mảnh, cùng công thức D25 để kết quả không đổi.

Mỗi từ mang cờ `timed` (thời gian thật hay ước lượng). `split_segments`, `build_sentences` và `sentence_to_cues` chỉ làm việc với danh sách từ này.

- Phương án thay thế: giữ hai nhánh code riêng cho "có từ" và "không có từ". Bị loại vì logic ngắt câu bị nhân đôi, và mỗi lần thêm nguồn (Deepgram) lại phải thêm nhánh.
- Phương án thay thế: luôn tạo từ ước lượng rồi "sửa" bằng thời gian thật. Bị loại vì khó kiểm thử, mà thời gian thật vốn đã đủ.

### D66. Ghép từ của whisper vào mảnh theo thứ tự token, chữ lấy từ text của mảnh

`whisper-1` trả `words` (không có dấu câu) tách riêng khỏi `segments`. Với mỗi mảnh, lấy các từ có điểm giữa nằm trong `[start, end]` của mảnh. Sau đó ghép tuần tự với token của `segment.text` (tách theo khoảng trắng), so sánh sau khi chuẩn hoá: chữ thường, bỏ dấu câu, bỏ dấu nháy.

- Ghép khớp hết: `Word.text` lấy token của mảnh (giữ dấu câu và chữ hoa), thời gian lấy từ whisper.
- Lệch số lượng hoặc không khớp: mảnh đó không có `words`, quay về ước lượng, và ghi log cảnh báo kèm id mảnh.

Phương án thay thế: dùng thẳng chữ của `words`. Bị loại vì mất dấu câu, mà `ends_sentence` cần dấu câu. Deepgram sau này dùng `punctuated_word`, không cần bước ghép này.

### D67. Lưu `words` tuỳ chọn, không ghi trường rỗng

`Segment.words` và `Sentence.words` có kiểu `list[Word] | None`. Khi ghi cache, các trường `None` bị bỏ qua (`exclude_none`), nên `source.json`/`sentences.json` không có từ vẫn giống hệt từng byte so với hiện nay. `Sentence.words` chứa từ của câu, để bước `cues` không phải đọc lại `source.json`.

Phương án thay thế: lưu từ vào file riêng `words.json`. Bị loại vì phải thêm một bước cache và một đầu vào nữa cho bước `cues`, trong khi lợi ích duy nhất (đổi thời gian không làm dịch lại) không đáng: với video chép lời, đổi ranh giới câu vốn đã làm đổi chữ của câu.

### D68. Phiên bản riêng theo bước, giữ nguyên khoá của bước không đổi

Thêm `STEP_VERSIONS = {"sentences": 1, "cues": 1}`. `step_key` chỉ thêm `"step_version": n` vào blob khi bước có trong `STEP_VERSIONS`. Bước không có trong dict vẫn ra blob cũ, nên khoá cũ còn hợp lệ. `PIPELINE_VERSION` giữ là 2 và chỉ tăng khi muốn làm mới mọi bước.

Phương án thay thế: tăng `PIPELINE_VERSION`. Bị loại vì mọi video chép lời sẽ phải chép lại (tốn phí, mất thời gian). Phương án thay thế: tách hẳn version ra khỏi key và so sánh riêng. Bị loại vì phải đổi format `meta.json`.

### D69. Xin timestamp từ, nhưng không đưa vào khoá của bước `source`

`OpenAITranscriber` gọi API với `timestamp_granularities=["word", "segment"]`. Hằng số `WORD_TIMESTAMPS = True` được thêm vào `params` của audio manifest. Nhờ vậy khi người dùng chạy `--force=source`, các đoạn cũ bị xoá và chép lại kèm thời gian từ. `step_configs["source"]` không đổi, nên cache cũ không bị coi là cũ.

Phương án thay thế: đưa vào khoá `source` để mọi video tự chép lại. Bị loại vì tốn phí mà không cần thiết; video cũ đã có D70 (bám khoảng lặng) để cải thiện miễn phí.

### D70. Bám ranh giới ước lượng vào khoảng lặng (nhánh transcription, không có từ)

Khi mảnh không có `words` mà `audio/full.ogg` còn trong cache: chạy `silencedetect` một lần trên toàn file, cùng ngưỡng `SILENCE_DB` (-30 dB) như khi cắt audio, khoảng lặng tối thiểu 0,25 s. Kết quả lưu ở `audio/silences.json` (khoá theo ngưỡng). Mỗi ranh giới câu nằm bên trong mảnh được dời vào điểm giữa của khoảng lặng gần nhất có tâm nằm trong ±`snap_window_seconds` (mặc định 1,0) quanh mốc ước lượng.

Ranh giới trùng ranh giới mảnh của dịch vụ thì giữ nguyên. Thời gian các từ ước lượng hai bên được co giãn lại cho khớp mốc mới. Cấu hình `snap_window_seconds` và `snap_min_silence_seconds` nằm trong khoá bước `sentences`.

- Phương án thay thế: bám cả ranh giới cue. Để sau, vì lỗi người xem thấy là ở ranh giới câu.
- Phương án thay thế: dùng VAD (webrtcvad, silero). Bị loại vì thêm dependency, trong khi ffmpeg đã có sẵn.

### D71. Ngắt câu trên luồng từ

`build_sentences` duyệt các từ liên tiếp của mọi mảnh:

- **Kết thúc câu:** khi từ thoả `ends_sentence`, hoặc khi khoảng trống tới từ sau (chỉ tính khi cả hai từ có thời gian thật, hoặc tại ranh giới mảnh) lớn hơn `silence_gap_seconds`.
- **Vượt giới hạn:** cắt tại khoảng trống dài nhất trong phần đã gom. Ứng viên là ranh giới mảnh và ranh giới giữa hai từ có thời gian thật. Hoà thì chọn chỗ muộn nhất, như `_best_cut` hiện nay.
- Với từ ước lượng, khoảng trống giữa các từ bằng 0, nên ứng viên thực tế chỉ còn ranh giới mảnh. Kết quả của phụ đề tác giả vì thế không đổi; có test hồi quy trên fixture thật để bảo đảm `sentences.json` giống hệt.
- Thời gian câu = `start` của từ đầu đến `end` của từ cuối.

`split_segments` (D25) được gộp vào luồng này: tách tại dấu câu giữa mảnh chính là "kết thúc câu tại từ". Hàm cũ giữ lại làm wrapper cho test cũ.

Phương án thay thế: giữ `split_segments` riêng, sau đó mới ngắt theo từ. Bị loại vì làm hai lượt trên cùng dữ liệu, dễ lệch nhau.

### D72. Thời gian cue theo từ tiếng Anh

`split_en` trả thêm chỉ số từ bắt đầu của mỗi phần tiếng Anh. Với câu có `words`, ranh giới giữa cue k và k+1 là `words[i_{k+1}].start`. Sau đó áp `min_seconds`: nếu cue nào ngắn hơn và thời lượng câu cho phép, dời ranh giới ít nhất có thể, ưu tiên dời về sau. Câu không có `words`, hoặc chỉ có từ ước lượng (`timed=False`), giữ `allocate_durations` như cũ.

Phương án thay thế: chọn điểm cắt tiếng Anh theo khoảng lặng rồi mới chia tiếng Việt theo. Bị loại vì đảo thứ tự ưu tiên (độ dài dòng tiếng Việt là ràng buộc cứng) và vượt phạm vi.

### D73. Kéo dài cue cuối của câu vào khoảng lặng

Sau khi dựng toàn bộ cue, cue cuối của mỗi câu được kéo `end = min(end + 0.5, start của cue kế tiếp)`. Khi câu bắt đầu đúng tại từ đầu tiên, giữa hai câu sẽ có khoảng trống, và nếu không kéo thì phụ đề trên video sẽ nhấp nháy ở mỗi khoảng ngừng ngắn (`youtube-overlay`: khoảng lặng giữa các cue thì không hiện phụ đề). 0,5 s là giá trị khởi đầu theo kinh nghiệm, cấu hình bằng `cue_linger_seconds` trong khoá bước `cues`.

Phương án thay thế: nối liền mọi cue (end = start của cue sau). Bị loại vì phụ đề treo suốt khoảng lặng dài, đúng kiểu "nói xong rồi chữ vẫn còn".

### D74. Prompt có câu mẫu có dấu câu

`build_prompt` đặt trước một hằng số `PUNCTUATION_PRIMER` (ví dụ: "Hello, and welcome. Today, we'll talk about it."), sau đó mới đến tiêu đề và đuôi transcript đoạn trước, vẫn trong `PROMPT_MAX_CHARS`. Đuôi transcript bị cắt trước, câu mẫu luôn được giữ. Đổi prompt không làm chép lại các đoạn đã cache (prompt không nằm trong `params`); chỉ lần chép lời mới hoặc `--force=source` mới dùng prompt mới.

Phương án thay thế: thêm bước LLM chấm câu lại. Để sau, vì tốn phí và chưa biết prompt có đủ hay không. Cần đo trên eOyrkSMsEas (task 7.2).

### D75. Tính `stale_from` khi đọc phụ đề

`VideoCache.stale_from(settings) -> str | None` tính `StepKeys` từ cấu hình hiện tại và các file trong cache, so với `meta.step_keys` theo thứ tự `STEPS`. Hàm trả bước đầu tiên không khớp hoặc thiếu file. Tên bước đổi sang tên bên ngoài (`glossary_llm` → `glossary`). Hàm chỉ đọc. `GET /subs` thêm trường này vào JSON trả về, nhưng `cues.json` trên đĩa và bản xuất không có trường này.

Nếu tính lỗi (ví dụ file hỏng), hàm trả `null` và ghi log, không trả `"source"`, để người dùng không bị đẩy vào một lần chép lại tốn phí chỉ vì một lỗi đọc file.

Phương án thay thế: so `meta.pipeline_version` với hằng số. Bị loại vì không bắt được trường hợp đổi cấu hình hoặc cache dở dang (như 2 video vừa chạy lỗi với key hết hạn).

### D76. Popup: dòng báo phụ đề cũ và nút "Làm mới"

Bố cục thẻ trạng thái khi `stale_from` khác `null`:

```
┌───────────────────────────────────────────┐
│ 29RNfxge9ws                    ● Đang bật │
│ Server local · 104 cue                    │
│ ⚠ Phụ đề tạo bằng phiên bản cũ            │
│   (từ bước "Ghép câu") — có thể tốn phí.  │
│ [ Làm mới ]                               │
└───────────────────────────────────────────┘
```

Nhãn bước dùng `STAGE_LABELS` sẵn có; `sentences` → "Ghép câu". Bấm nút gửi `createJob(videoId)` không kèm `force`, rồi đi theo luồng tiến độ job hiện có. Bấm nút được coi là thao tác Accept (giống quy ước "Accept trước thao tác tốn phí"). Nếu job lỗi, content script giữ `state.cues` cũ để phụ đề vẫn hiện (cần sửa nhánh lỗi, hiện nhánh này xoá cue).

Phương án thay thế: hiện thông báo trên player. Bị loại vì chiếm chỗ trên video, trong khi popup đã là nơi xem trạng thái.

## Risks / Trade-offs

- [Từ của whisper không khớp token của mảnh (số, từ ghép có gạch nối, "don't")] → Chuẩn hoá khi so sánh; mảnh không khớp thì quay về ước lượng và ghi log. Task 2.3 đo tỉ lệ khớp trên một video thật.
- [Timestamp từ của whisper-1 có thể lệch (đã biết whisper hay kéo `end` của từ cuối vào khoảng lặng)] → D73 chỉ kéo cue thêm tối đa 0,5 s. Kiểm thủ công ở mốc 6:27 của 29RNfxge9ws.
- [Đổi thời gian câu làm đổi `sentences.json`, nên video chép lời phải dịch lại khi làm mới (khoảng vài cent mỗi video)] → Chấp nhận (D67). Popup ghi rõ "có thể tốn phí".
- [`silencedetect` trên file dài 80 phút mất vài giây] → Cache `silences.json`, chỉ chạy một lần.
- [whisper-1 ngừng hoạt động ngày 26/02/2027] → D65 giới hạn phạm vi phụ thuộc trong `transcribe.py`. Change chuyển sang Deepgram (có `punctuated_word`, rẻ hơn) hoặc model khác cần xong trước ngày đó.
- [Câu mẫu trong prompt có thể bị whisper chép vào transcript] → Câu mẫu ngắn, trung tính. Task 7.2 kiểm tra transcript đầu video có lặp câu mẫu hay không.

## Migration Plan

1. Triển khai server. Cache cũ đọc được ngay: `source` vẫn khớp, còn `sentences` và `cues` có `stale_from` khác `null` do D68.
2. Mở video cũ, popup báo phụ đề cũ, người dùng tự bấm "Làm mới".
3. Muốn có thời gian từ cho video cũ thì chạy `uv run vietsub run <id> --force=source` (chép lại, tốn phí).
4. Quay lui: revert commit. Cache mới vẫn đọc được bằng code cũ vì pydantic bỏ qua trường thừa `words`, nhưng `step_key` sẽ lệch, nên lần chạy sau sẽ làm lại `sentences` trở đi.

## Open Questions

- Giá trị `snap_window_seconds` (1,0) và `cue_linger_seconds` (0,5) có thể cần chỉnh sau khi xem thực tế; không làm đổi spec hay task.
