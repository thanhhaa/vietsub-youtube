# Tasks

Thứ tự làm theo phụ thuộc: phiên bản cache và `stale_from` → dữ liệu từ và transcription → lớp căn thời gian → ghép câu → thời gian cue → popup → nghiệm thu.

Lệnh test:
- Server: `cd server && uv run pytest`
- Extension: `cd extension && node --test tests/`

Unit test không gọi mạng thật: OpenAI và ffmpeg được mock tại ranh giới `Transcriber`/`AudioTools`. Task nào gọi API thật (tốn phí) hoặc cần kiểm tra thủ công chỉ được đánh dấu xong sau khi thử tay đạt.

## 1. Phiên bản cache theo bước và cờ `stale_from` (D68, D75)

- [x] 1.1 Thêm `STEP_VERSIONS` vào `cache.py`; `step_key` chỉ thêm `step_version` vào blob cho bước có trong dict.
  Xác minh bằng test mới trong `tests/test_cache.py`:
  - khoá của `source`, `glossary_llm`, `translation` giống hệt khoá tính bằng công thức cũ (so với giá trị cố định chép từ một `meta.json` thật);
  - khoá của `sentences`, `cues` khác.
- [x] 1.2 Thêm `VideoCache.stale_from(settings) -> str | None`: chỉ đọc, đổi tên bước sang tên bên ngoài, lỗi thì trả `null` kèm log.
  Xác minh bằng test cho 4 trường hợp: cache khớp → `null`; tăng phiên bản `sentences` → `"sentences"`; `sentences.json` mới nhưng `translation` cũ (mô phỏng lần chạy lỗi) → `"glossary"`; `meta.json` hỏng → `null`.
- [x] 1.3 `GET /subs/{id}` trả thêm `stale_from`; `cues.json` trên đĩa và bản xuất (`export.py`) không có trường này.
  Xác minh bằng test trong `tests/test_api.py` và `tests/test_export.py` theo các scenario của "Lấy phụ đề của video".
- [x] 1.4 Kiểm tra `POST /jobs` không kèm `force` trên cache có `stale_from = "sentences"`: chạy lại từ `sentences`, không gọi transcription.
  Xác minh bằng test pipeline với fake transcriber đếm số lần gọi (scenario "Đổi thuật toán ghép câu").

## 2. Dữ liệu từ và transcription (D66, D67, D69, D74)

- [x] 2.1 Thêm `Word` (`text`, `start`, `end`, `timed`) và trường tuỳ chọn `words` cho `Segment`, `Sentence` trong `models.py`. Khi ghi cache thì bỏ trường `None`.
  Xác minh bằng test: ghi lại `source.json`/`sentences.json` từ fixture thật `manual_6FkRvTtUc-o` cho ra nội dung giống hệt từng byte so với trước.
- [x] 2.2 `OpenAITranscriber` xin `timestamp_granularities=["word","segment"]`; viết hàm ghép từ vào mảnh (D66), `part_NN.json` lưu `words`; thêm `WORD_TIMESTAMPS` vào `params` của manifest; offset và kẹp thời gian áp cho từ như cho mảnh.
  Xác minh bằng test với response giả gồm: khớp hết; lệch số lượng → mảnh không có `words`; token có dấu câu và "don't"; hai đoạn audio cộng offset 600 s (scenario "Audio chia nhiều đoạn").
- [x] 2.3 Đo tỉ lệ mảnh ghép khớp trên một video thật ngắn (vd. 29RNfxge9ws, khoảng 10 phút, khoảng $0.06) bằng `uv run vietsub run 29RNfxge9ws --force=source`. **Tốn phí: cần xác nhận trước.**
  Xác minh: ghi tỉ lệ khớp và các kiểu token không khớp vào `docs/eval-notes.md`. Dưới 95% thì bổ sung quy tắc chuẩn hoá ở 2.2 trước khi làm tiếp.
- [x] 2.4 `build_prompt` thêm `PUNCTUATION_PRIMER` ở đầu, cắt đuôi transcript trước khi cắt câu mẫu.
  Xác minh bằng test trong `tests/test_transcribe.py` theo 3 scenario của "Gợi ý ngữ cảnh cho transcription", kể cả trường hợp tiêu đề dài sát `PROMPT_MAX_CHARS`.

## 3. Lớp căn thời gian (D65, D70)

- [x] 3.1 Tạo `server/vietsub/align.py` với `segment_words(seg)`: mảnh có `words` thì trả `words`, không có thì ước lượng từng từ theo tỉ lệ ký tự (`timed=False`), cùng công thức D25.
  Xác minh bằng test: ước lượng cho mảnh "a conventional warehouse. So on wet days, we" (10.0–14.0s) ra cùng điểm tách như `split_segments` hiện nay.
- [x] 3.2 Lấy khoảng lặng: `silencedetect` trên `audio/full.ogg` qua `AudioTools.silences`, cache vào `audio/silences.json` theo ngưỡng; không có audio thì trả rỗng, không tải lại.
  Xác minh bằng test với fake `AudioTools`: gọi ffmpeg đúng một lần qua hai lần chạy; xoá thư mục audio → không gọi `download`.
- [x] 3.3 Hàm bám ranh giới vào khoảng lặng (cửa sổ `snap_window_seconds`, tối thiểu `snap_min_silence_seconds`, cả hai thêm vào `config.py` và khoá bước `sentences`); co giãn lại thời gian từ ước lượng hai bên.
  Xác minh bằng test theo 3 scenario của "Bám ranh giới câu vào khoảng lặng khi không có thời gian từ" (384.1 → 384.845; không có khoảng lặng → giữ; không có audio → giữ).

## 4. Ghép câu trên luồng từ (D71)

- [x] 4.1 Viết lại `build_sentences` trên luồng từ: kết thúc câu theo `ends_sentence` hoặc theo khoảng trống lớn hơn `silence_gap_seconds`; vượt giới hạn thì cắt ở khoảng trống dài nhất (ranh giới mảnh hoặc giữa hai từ có thời gian thật); thời gian câu theo từ đầu và từ cuối; `Sentence.words` chỉ ghi khi có từ thật. Giữ `split_segments` làm wrapper.
  Xác minh: toàn bộ `tests/test_segment.py` cũ vẫn qua, cộng test mới cho các scenario "Ranh giới câu theo thời gian từ", "Transcript chữ thường không dấu câu", "Khoảng lặng dài giữa một mảnh".
- [x] 4.2 Nối lớp căn thời gian vào `Pipeline._step_sentences` (bám khoảng lặng chỉ cho nhánh transcription không có từ) và tăng `STEP_VERSIONS["sentences"]`.
  Xác minh bằng test hồi quy trên fixture thật:
  - `manual_6FkRvTtUc-o` cho ra `sentences.json` giống hệt bản tạo bằng code trước thay đổi (lưu bản cũ làm fixture trước khi sửa);
  - với `source.json` của 29RNfxge9ws (bản không có từ, chép thành fixture) và khoảng lặng giả theo số đo ở design, câu ngắn ở 6:27 là một câu riêng, không câu nào trong đoạn 377–398s kết thúc mà không có dấu câu, và ranh giới trước câu bắt đầu ở khoảng 384s bám vào khoảng lặng 384.61–385.08s.

## 5. Thời gian cue (D72, D73)

- [x] 5.1 `split_en` trả thêm chỉ số từ bắt đầu của mỗi phần; `sentence_to_cues` dùng thời gian từ cho ranh giới khi câu có từ thật, áp `min_seconds` bằng cách dời ranh giới ít nhất có thể.
  Xác minh bằng test theo các scenario "Ranh giới cue theo từ tiếng Anh", "Cue quá ngắn theo thời gian từ", "Câu không có thời gian từ".
- [x] 5.2 Kéo dài cue cuối của câu (`cue_linger_seconds` = 0,5, thêm vào `config.py` và khoá bước `cues`) và tăng `STEP_VERSIONS["cues"]`. `reassign_terms` vẫn chạy đúng.
  Xác minh bằng test cho 2 scenario của "Giữ cue thêm một chút sau khi câu kết thúc"; `tests/test_resegment.py` và `tests/test_glossary.py` (reglossary) cũ vẫn qua; không có cue nào chồng thời gian (kiểm trên toàn bộ fixture).

## 6. Popup: báo phụ đề cũ và làm mới (D76)

- [x] 6.1 `api.js` chuyển tiếp `stale_from` từ server; nguồn nạp tay luôn trả `null`. `content.js` đưa `staleFrom` vào trạng thái gửi popup.
  Xác minh bằng test trong `extension/tests/api.test.js`: server trả `stale_from` → có trong kết quả; nguồn file → không có.
- [x] 6.2 Popup hiện dòng báo phụ đề cũ, nhãn bước theo `STAGE_LABELS` kèm lưu ý tốn phí, và nút "Làm mới" gọi `createJob(videoId)` không kèm `force`; job xong thì tải lại phụ đề. Nhánh lỗi của `content.js` giữ cue cũ.
  Xác minh: test đơn vị cho hàm dựng nội dung thẻ (nếu tách được), cộng kiểm tra trên Chromium thật bằng Playwright (`--load-extension`, CDP) với server chạy trên cache có `stale_from = "glossary"`: thấy dòng báo và nút; khi key hết hạn, bấm nút ra lỗi mà phụ đề cũ vẫn hiện.
- [x] 6.3 Cập nhật `extension/README.md` và `server/README.md`: mô tả `stale_from`, nút "Làm mới", lệnh `--force=source` để lấy thời gian từ cho video cũ.
  Xác minh: đọc lại, lệnh trong README chạy đúng như ghi.

## 7. Nghiệm thu với video thật

- [x] 7.1 Sau khi thay API key mới: làm mới 29RNfxge9ws và m0WGNHWzhvU từ popup (khoảng $0.1–0.2 tổng). Kiểm tra 29RNfxge9ws ở 6:24–6:40: "gì cả." nằm cùng cue với "Tôi không nói", và cue đổi gần đúng lúc người nói chuyển câu (lệch ≤ 0,3 s khi so với audio). **Người dùng xác nhận bằng mắt.**
- [x] 7.2 Chép lời lại eOyrkSMsEas bằng `--force=source` (khoảng 10 phút audio, khoảng $0.06 cộng phí dịch). Ghi vào `docs/eval-notes.md`:
  - tỉ lệ câu bị cắt giữa chừng trước và sau (trước: 99%);
  - transcript có giữ dấu câu nhờ câu mẫu hay không;
  - câu mẫu có bị chép vào transcript hay không.

  Nếu vẫn thiếu dấu câu, ghi lại làm đầu vào cho change "LLM chấm câu". **Tốn phí: hỏi trước.**
- [x] 7.3 Chạy toàn bộ test server và extension, cộng `openspec validate align-cue-timing --strict`.
  Xác minh: tất cả qua.

## Workflow follow-up

- Archive change sau khi hoàn tất các task 7.1 và 7.2.
- Change tiếp theo: chọn nguồn thời gian từ thay whisper-1 (Deepgram `nova-3` hoặc model khác), xong trước 26/02/2027.
- Phase 2: SQC với các rule cố định.
