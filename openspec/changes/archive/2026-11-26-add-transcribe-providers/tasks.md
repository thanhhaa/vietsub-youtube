# Tasks

> Dữ liệu benchmark (phản hồi thô của 4 dịch vụ trên 3 video, phụ đề chuẩn của Hot Ones, script chạy thử) đã chép vào `~/.vietsub/benchmark-asr-2026-11-26/`. Dùng nó để cắt fixture nhỏ cho test và để ghi `docs/eval-notes.md`. Không commit nguyên file thô.

## 1. Cấu hình, bảng giá và metadata

- [x] 1.1 Thêm vào `config.py` các field `deepgram_api_key`, `revai_access_token`, `assemblyai_api_key` (`SecretStr | None`, alias không tiền tố, rỗng/khoảng trắng → `None`), `transcribe_providers` (mặc định `deepgram,revai,assemblyai,whisper`, tách dấu phẩy, rỗng → dùng mặc định, tên lạ/trùng → lỗi), `transcribe_max_attempts` (5) và `transcribe_timeout_seconds` (600) theo D98, D106. Xác minh: test trong `test_config.py` cho mặc định, thứ tự tuỳ chỉnh, tên lạ, key rỗng, và `repr` không lộ key.
- [x] 1.2 Thêm `Meta.transcriber` và `Meta.transcriber_skipped` (model `SkippedTranscriber` với `reason` thuộc `missing_key | auth | no_credit`), mặc định rỗng để đọc được `meta.json` cũ (D103). Xác minh: test đọc một `meta.json` cũ không có field mới vẫn hợp lệ, và test ghi/đọc lại field mới.
- [x] 1.3 Thêm giá `deepgram/nova-3`, `revai/machine`, `assemblyai/assemblyai-stt-3-7` vào `pricing.yaml`, kèm nguồn và ngày cập nhật. Cho `CostTracker` tính chi phí audio theo `meta.transcriber`, không có thì theo `settings.transcribe_model`. Xác minh: test trong `test_cost.py` cho scenario "Chi phí audio theo dịch vụ đã dùng" (10 phút Deepgram → 0,043 USD) và "Video chép lời trước thay đổi này".
- [x] 1.4 Chứng minh khoá bước `source` không đổi (D102): thêm test khẳng định `step_key("source", …)` với cấu hình mặc định mới bằng đúng giá trị tính theo cấu hình trước thay đổi, và đổi `transcribe_providers` không làm khoá đổi. Xác minh: `uv run pytest tests/test_cache.py` qua.

## 2. Phân loại lỗi và gọi lại

- [x] 2.1 Tạo module lỗi chung: `ProviderUnavailable(provider, reason, detail)`, `TransientError(retry_after)`, dùng lại `TranscriptionError` cho lỗi dừng hẳn (D97). Thêm hàm `http_request` dùng `urllib` (D104): lỗi mạng và timeout → `TransientError`; trả status, header và body cho client tự phân loại. Xác minh: unit test với opener giả cho timeout, `URLError`, và status 200/4xx/5xx.
- [x] 2.2 Viết hàm `with_retries(call, *, max_attempts, sleep)`: backoff 5 s ×3, tôn trọng `Retry-After`, chỉ bắt `TransientError`, vượt giới hạn thì ném `TranscriptionError` nêu dịch vụ và lỗi cuối (D98). Xác minh: test với `sleep` giả kiểm dãy thời gian chờ, `Retry-After` lớn hơn backoff, thành công ở lần 2, và vượt giới hạn.

## 3. Chuẩn hoá transcript

- [x] 3.1 Viết hàm lọc từ đệm theo D101 (`{um, umm, uh, uhh, uhm, erm}`, bỏ dấu câu dính theo, viết hoa từ kế tiếp khi từ đệm đứng đầu câu, giữ "uh-huh"/"oh"/"hmm"). Xác minh: test cho 2 scenario của requirement "Lọc từ đệm, giữ nguyên dạng nói tắt" và trường hợp từ đệm đứng cuối transcript.
- [x] 3.2 Viết hàm `words_to_segments(words, max_words)`: cắt mảnh tại từ kết thúc câu (`align.ends_sentence`) hoặc khi vượt `max_words`; mọi `Word` có `timed=True`; thời gian tăng dần (D100). Xác minh: test với chuỗi từ có dấu chấm, chấm hỏi, viết tắt "e.g.", và câu dài vượt giới hạn; qua `build_sentences` ra câu đúng ranh giới.

## 4. Client ba dịch vụ mới

- [x] 4.1 `DeepgramProvider` theo D105: gửi `full.ogg`, đọc `punctuated_word` và `metadata.duration`, lưu `audio/deepgram.json` và dùng lại nếu đã có, phân loại 401/402/429/5xx theo D97. Xác minh: test với fixture cắt ngắn từ `benchmark-asr-2026-11-26/29RNfxge9ws/deepgram_nova3.json` (giữ dạng nói tắt "wanna"), cùng các phản hồi lỗi mẫu trong docs.
- [x] 4.2 `RevAiProvider` theo D105 và D99: gửi multipart rồi lưu `audio/revai.job.json` ngay; hỏi trạng thái mỗi 5 s; lấy transcript JSON; nối `text` với `punct`; job `failed` với `insufficient_balance` / `invoicing_limit_exceeded` → `ProviderUnavailable(no_credit)`; job cũ thất bại hoặc 404 → xoá file job rồi gửi lại. Xác minh: test cho scenario "Mất kết nối khi đang chờ kết quả" (chạy lại chỉ gọi `GET /jobs/{id}`, không `POST /jobs`) và "Rev.ai báo hết số dư sau khi nhận job".
- [x] 4.3 `AssemblyAIProvider` theo D105 và D99: `/v2/upload`, `/v2/transcript`, lưu `audio/assemblyai.job.json`, hỏi trạng thái mỗi 3 s, đổi `words` từ ms sang s; thông báo "account balance is negative" hoặc 402 → `no_credit`. Xác minh: test với fixture cắt ngắn từ benchmark, cùng các phản hồi lỗi và chạy lại khi đã có mã job.
- [x] 4.4 Mở rộng `reset_audio_cache` để xoá `audio/*.job.json` và kết quả theo dịch vụ, vẫn giữ `full.ogg`. Xác minh: test trong `test_transcribe.py`.

## 5. Bộ chọn dịch vụ và tích hợp pipeline

- [x] 5.1 `WhisperProvider` bọc `transcribe_audio` và `OpenAITranscriber` hiện có: giữ cắt mảnh và gợi ý ngữ cảnh; phân loại 401 / 429 `credit_balance_exhausted` hoặc `insufficient_quota` / 429 rate limit / 5xx theo D97. Xác minh: các test whisper hiện có vẫn qua, cộng test phân loại lỗi.
- [x] 5.2 Bộ chọn `transcribe_with_fallback(providers, …)`: bỏ qua dịch vụ thiếu key; `ProviderUnavailable` → ghi lý do rồi thử dịch vụ kế tiếp từ đầu video; `TranscriptionError` → dừng; hết dịch vụ → lỗi liệt kê lý do từng dịch vụ, không ghi `source.json`. Xác minh: test cho mọi scenario của "Chọn dịch vụ transcription theo thứ tự ưu tiên", "Tự chuyển dịch vụ khi sai key hoặc hết credit" và "Chờ và gọi lại khi gặp lỗi tạm thời", với provider giả.
- [x] 5.3 Nối bộ chọn vào `Pipeline._transcribe`: đọc thứ tự và key từ `Settings`, ghi `meta.transcriber` / `meta.transcriber_skipped`, đặt số phút audio theo `billed_seconds`. Transcript của dịch vụ mới đi thẳng vào `build_sentences` với thời gian từ. Xác minh: test trong `test_pipeline.py` với provider giả cho video mới, video cũ đã có `source.json` (không gọi dịch vụ), và `--force=source` dùng Deepgram.
- [x] 5.4 Thêm dòng "Dịch vụ transcription" (kèm dịch vụ bị bỏ qua và lý do) vào `review.md`. Xác minh: test của `review.py` cho video có và không có `meta.transcriber`.
- [x] 5.5 Chạy toàn bộ test server (`uv run pytest`) và test extension hiện có. Xác minh: tất cả qua, số test tăng đúng bằng số test đã thêm.

## 6. Tài liệu

- [x] 6.1 Cập nhật `server/README.md`: 3 biến key, `VIETSUB_TRANSCRIBE_PROVIDERS`, `VIETSUB_TRANSCRIBE_MAX_ATTEMPTS`, `VIETSUB_TRANSCRIBE_TIMEOUT_SECONDS`, quy tắc tự chuyển dịch vụ / gọi lại, và cách quay về `whisper`. Xác minh: đọc lại, mọi biến trong README đều có trong `config.py`.
- [x] 6.2 Sửa đoạn bối cảnh "transcription dùng OpenAI API" trong `openspec/config.yaml` cho đúng kiến trúc mới. Xác minh: `openspec validate add-transcribe-providers --strict` vẫn qua.
- [x] 6.3 Ghi kết quả benchmark 2026-11-26 vào `docs/eval-notes.md`: tỉ lệ bắt dạng nói tắt, WER, tốc độ, chi phí, cấu hình từng dịch vụ, cách chấm. Xác minh: các số khớp với dữ liệu trong `~/.vietsub/benchmark-asr-2026-11-26/`.
- [x] 6.4 (làm tay) Thêm `DEEPGRAM_API_KEY=`, `REVAI_ACCESS_TOKEN=`, `ASSEMBLYAI_API_KEY=` (giá trị rỗng) và `VIETSUB_TRANSCRIBE_PROVIDERS=deepgram,revai,assemblyai,whisper` (giá trị mặc định) vào `server/.env.example`, vì Claude không được đọc/sửa file `.env*`. Xác minh: thử tay đạt; `git diff --stat server/.env.example` có thay đổi.

## 7. Nghiệm thu với dịch vụ thật (tốn phí, cần xác nhận trước)

- [x] 7.1 Chép lại m0WGNHWzhvU bằng `uv run vietsub run m0WGNHWzhvU --force source` (khoảng 0,04 USD credit Deepgram, cộng tiền dịch lại khoảng 0,09 USD). Xác minh: `meta.transcriber` = `deepgram/nova-3`; câu có dạng nói tắt ở khoảng 1:54 có trong `sentences.json`; dòng EN có dấu câu; kiểm bằng mắt trên YouTube.
- [x] 7.2 Kiểm tự chuyển dịch vụ mà không đụng `.env`: chạy một video ngắn với `DEEPGRAM_API_KEY=invalid` đặt trong biến môi trường của lệnh (biến môi trường thắng `.env`). Xác minh: `meta.transcriber` = `revai/machine`, `transcriber_skipped` ghi `deepgram: auth`.
- [x] 7.3 Kiểm video cũ không bị ảnh hưởng: sau khi triển khai, `stale_from` của mọi video trong cache vẫn như trước (chạy `VideoCache.stale_from` cho từng video, so với danh sách trước khi triển khai). Xác minh: không video nào mới bị báo cũ ở bước `source`.

## Workflow follow-up

- Commit và mở PR sau nghiệm thu, gồm cả thay đổi `server/.env.example`.
- Archive change sau khi PR được merge, rồi sync delta vào main spec `transcript-source` và `translation-jobs`.
