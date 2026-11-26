# Design

## Context

- Nhánh transcription hiện nằm trong `transcribe.py`: chuẩn hoá audio về `audio/full.ogg` (mono 16 kHz Opus), cắt mảnh tại khoảng lặng gần mốc 10 phút, gọi `whisper-1` từng mảnh với gợi ý ngữ cảnh (D74), rồi ghép thời gian từng từ vào mảnh (D66, D69). Kết quả từng mảnh lưu ở `audio/part_NN.json`.
- `Pipeline._transcribe` gắn cứng `OpenAITranscriber`. Chi phí audio tính bằng `settings.transcribe_model` (`cost.py`).
- Khoá bước `source` gồm `transcribe_model` và `audio_chunk_seconds` (`cache.step_configs`). Đổi giá trị trong khoá thì **mọi** video có cache sẽ bị báo kết quả cũ.
- Ghép câu (`segment.build_sentences`) chạy trên `Segment` kèm `words`. Mảnh đã có thời gian từ thì không cần bám khoảng lặng (D70).
- Benchmark và mã lỗi chính thức của 4 dịch vụ: xem `docs/eval-notes.md` (task 6.3) và bảng ở D97.
- Môi trường venv của server không có `httpx`. Lần benchmark đã gọi cả 3 API bằng `urllib` thành công.

## Goals / Non-Goals

**Goals:**
- Một lớp trừu tượng "dịch vụ transcription" nhận nguyên file audio và trả `list[Segment]` có thời gian từ, để pipeline không cần biết đang dùng dịch vụ nào.
- Phân loại lỗi rõ ràng: lỗi làm chuyển dịch vụ, lỗi tạm thời phải gọi lại, và lỗi khác phải dừng hẳn.
- Không làm thay đổi kết quả hay trạng thái "cũ/mới" của video đã có cache.

**Non-Goals:**
- Không đổi thuật toán ghép câu, bám khoảng lặng hay chia cue.
- Không dùng SDK riêng của từng hãng.
- Không chạy song song nhiều dịch vụ để so kết quả.

## Decisions

### D96. Dịch vụ nhận nguyên file, Whisper bọc lại luồng cắt mảnh cũ
Giao diện `TranscribeProvider.transcribe(full_audio, ctx) -> ProviderResult` (`segments` có `words` theo thời gian toàn video, `billed_seconds`, `name`). `WhisperProvider` gọi lại `transcribe_audio` hiện có (cắt mảnh, gợi ý ngữ cảnh, `part_NN.json`), nên hành vi Whisper giữ nguyên. Ba dịch vụ mới gửi nguyên `full.ogg`: file Opus 16 kHz của video 80 phút chỉ khoảng 15 MB, dưới giới hạn 2 GB của cả ba.
- *Phương án khác:* mở rộng giao diện `Transcriber` theo mảnh cho mọi dịch vụ. Loại vì dịch vụ mới không cần cắt mảnh, và cắt mảnh làm lệch văn phong/dấu câu ở mép mảnh.

### D97. Phân loại lỗi theo mã chính thức của từng hãng
Mỗi client đổi phản hồi lỗi thành một trong ba loại:
- `ProviderUnavailable(reason)`: thiếu key, sai key, hết credit → chuyển dịch vụ kế tiếp.
- `TransientError(retry_after)`: quá thời gian chờ, lỗi mạng, 5xx, 429 do gọi quá nhanh → gọi lại (D98).
- `TranscriptionError`: mọi lỗi khác, ví dụ 400 hoặc 413 → dừng job, không chuyển dịch vụ, vì lỗi này do request sai, đổi dịch vụ cũng không chắc khắc phục được.

| Dịch vụ | Sai key | Hết credit | Tạm thời |
|---|---|---|---|
| Deepgram | 401 `INVALID_AUTH` / `INSUFFICIENT_PERMISSIONS` | 402 `ASR_PAYMENT_REQUIRED` | 429 `TOO_MANY_REQUESTS`, 5xx |
| Rev.ai | 401 | job `failed` với `failure` = `insufficient_balance` / `invoicing_limit_exceeded` | 429, 5xx (docs không liệt kê, xử lý mặc định) |
| AssemblyAI | 401 | thông báo chứa "account balance is negative" (docs không ghi mã HTTP), hoặc 402 | 429, 500/503/504 |
| OpenAI (Whisper) | 401 | 429 với code `credit_balance_exhausted` hoặc type `insufficient_quota` | 429 do gọi quá nhanh (`rate_limit_error`, `slow_down`), 5xx |

Nguồn: developers.deepgram.com/docs/errors · docs.rev.ai/api/asynchronous/reference/jobs/submittranscriptionjob.md · assemblyai.com/docs/errors.md · developers.openai.com/api/docs/guides/error-codes.
- *Phương án khác:* chuyển dịch vụ với **mọi** lỗi. Loại theo quyết định ngày 2026-11-26 (lỗi tạm thời thì chờ rồi gọi lại).

### D98. Gọi lại theo backoff có giới hạn
Chờ 5 s, 15 s, 45 s, 135 s… (nhân 3 mỗi lần). Có `Retry-After` thì chờ ít nhất bằng giá trị đó. Số lần gọi tối đa `VIETSUB_TRANSCRIBE_MAX_ATTEMPTS` (mặc định 5, tổng chờ khoảng 3,3 phút). Thời gian chờ mỗi request `VIETSUB_TRANSCRIBE_TIMEOUT_SECONDS` (mặc định 600). Hàm `sleep` được truyền vào, để test không phải chờ thật.
- *Phương án khác:* gọi lại vô hạn. Loại vì job sẽ treo mãi khi dịch vụ sập lâu và người dùng không biết. Vượt giới hạn thì job báo lỗi, người dùng tự bấm chạy lại.

### D99. Lưu mã job và kết quả theo dịch vụ trong `audio/`
- `audio/<provider>.job.json` (`{"job_id", "submitted_at"}`) được ghi ngay khi gửi thành công (Rev.ai, AssemblyAI). Lần chạy sau có file này thì chỉ hỏi trạng thái.
- `audio/<provider>.json` lưu phản hồi thô khi thành công. Có file này thì không gọi mạng.
- `reset_audio_cache` (dùng khi `--force=source`) xoá thêm hai loại file này, giữ `full.ogg`.
- Job cũ bị hãng báo thất bại hoặc không còn tồn tại thì xoá `*.job.json` rồi gửi lại.
- *Phương án khác:* webhook (Rev.ai `notification_config`, AssemblyAI webhooks). Loại vì server chạy ở `127.0.0.1`, Internet không gọi vào được.

### D100. Chuẩn hoá từ của dịch vụ thành mảnh
Mỗi client trả danh sách `(text_có_dấu_câu, start, end)`:
- Deepgram lấy `punctuated_word`.
- Rev.ai lấy phần tử `text`, nối thêm các phần tử `punct` liền sau (trừ khoảng trắng).
- AssemblyAI lấy `words[].text` (ms → s).

Một hàm chung bỏ từ đệm (D101), rồi cắt thành `Segment` tại từ kết thúc câu (`align.ends_sentence`) hoặc khi mảnh vượt `sentence_max_words`. Mọi từ có `timed=True`. Từ đó các bước sau đi đúng nhánh "có thời gian từ" hiện có.
- *Phương án khác:* dùng cấu trúc câu riêng của từng hãng (Deepgram `paragraphs`, AssemblyAI `GET /sentences`). Loại vì mỗi hãng một kiểu, và AssemblyAI tốn thêm một request.

### D101. Lọc từ đệm tại máy, không dùng tuỳ chọn của hãng
Bỏ token mà dạng chuẩn hoá (chữ thường, bỏ dấu câu) thuộc tập `{um, umm, uh, uhh, uhm, erm}`. Nếu token bị bỏ là đầu câu (viết hoa và đứng sau dấu kết thúc câu hoặc đầu transcript) thì viết hoa chữ đầu của token kế tiếp. Dấu câu dính theo token bị bỏ cũng bị bỏ. Giữ nguyên "uh-huh", "oh", "hmm", vì các từ này mang nghĩa.
- *Phương án khác:* tuỳ chọn của hãng (Rev.ai `remove_disfluencies`, AssemblyAI `disfluencies=false`). Loại vì theo docs, AssemblyAI tắt `disfluencies` thì cũng mất dạng nói tắt; lọc tại máy cho kết quả giống nhau với mọi dịch vụ.

### D102. Khoá bước `source` giữ nguyên
- `step_configs()["source"]` giữ đúng bốn khoá hiện có. `transcribe_model` vẫn là tên model Whisper.
- Thứ tự dịch vụ và key **không** nằm trong khoá, theo tiền lệ D69 (`WORD_TIMESTAMPS` nằm ngoài khoá).
- Video cũ không bị báo là có kết quả cũ. Muốn chép lại thì `--force=source`.
- *Phương án khác:* đưa thứ tự dịch vụ vào khoá. Loại vì mọi video có cache sẽ bị đánh dấu cũ (trái quyết định ở trên), và đổi thứ tự cũng không có nghĩa transcript cũ sai.

### D103. Ghi dịch vụ đã dùng vào `Meta`, tính giá theo dịch vụ
- `Meta.transcriber: str | None` lưu `"<provider>/<model>"`, ví dụ `deepgram/nova-3`. `Meta.transcriber_skipped: list[SkippedTranscriber]` lưu `{provider, reason}` với `reason` thuộc `missing_key | auth | no_credit`.
- `pricing.yaml` mục `transcription` thêm `deepgram/nova-3: 0.0043`, `revai/machine: 0.00333`, `assemblyai/assemblyai-stt-3-7: 0.0035` (theo trang giá ngày 2026-11-26), giữ `whisper-1`.
- `CostTracker` dùng `meta.transcriber`. Không có thì rơi về `settings.transcribe_model` (video cũ).
- `review.md` hiện dòng "Dịch vụ transcription".
- *Phương án khác:* ghi vào `source.json`. Loại vì `source.json` là danh sách mảnh, đổi định dạng sẽ ảnh hưởng mọi chỗ đọc file này.

### D104. Gọi REST bằng `urllib` của thư viện chuẩn
Một hàm `http_request(method, url, headers, body, timeout)` dùng chung, được truyền vào client, để test thay bằng bản giả. Body multipart cho Rev.ai được tự dựng.
- *Phương án khác:* `httpx` hoặc SDK của hãng (`deepgram-sdk`, `assemblyai`, `rev_ai`). Loại vì thêm phụ thuộc chỉ để gọi 2–3 endpoint, và SDK của hãng có thể tự retry theo cách khác với D98.

### D105. Tham số gọi từng dịch vụ (theo cấu hình đã benchmark)
- Deepgram: `POST /v1/listen?model=nova-3&language=en&smart_format=true`, body là bytes `audio/ogg`.
- Rev.ai: `POST /speechtotext/v1/jobs` multipart với `options={"transcriber":"machine","verbatim":true,"language":"en"}`, hỏi trạng thái `GET /jobs/{id}` mỗi 5 s, xong thì `GET /jobs/{id}/transcript` với `Accept: application/vnd.rev.transcript.v1.0+json`.
- AssemblyAI: `POST /v2/upload` → `POST /v2/transcript` với `{"speech_models":["assemblyai-stt-3-7"],"disfluencies":true,"language_code":"en"}`, hỏi trạng thái mỗi 3 s (dưới giới hạn 60 lần/phút).
- Số giây tính phí lấy từ `metadata.duration` (Deepgram), `duration_seconds` của job (Rev.ai) và `audio_duration` (AssemblyAI).
- *Phương án khác:* tắt `smart_format` của Deepgram. Loại vì cần dấu câu để ghép câu.

### D106. Cấu hình key và thứ tự
- `DEEPGRAM_API_KEY`, `REVAI_ACCESS_TOKEN`, `ASSEMBLYAI_API_KEY` là `SecretStr | None`, không tiền tố, giống `OPENAI_API_KEY`. Whisper dùng chung `OPENAI_API_KEY` với bước dịch.
- `VIETSUB_TRANSCRIBE_PROVIDERS`: chuỗi phân tách bằng dấu phẩy, mặc định `deepgram,revai,assemblyai,whisper`. Giá trị rỗng → dùng mặc định. Tên lạ hoặc trùng lặp → lỗi cấu hình khi khởi động.
- Key rỗng hoặc chỉ có khoảng trắng coi như thiếu.
- *Phương án khác:* thứ tự cố định trong code. Loại vì cần cấu hình được để thử nghiệm và để quay về `whisper` khi cần.

## Risks / Trade-offs

- [Deepgram có lúc treo không phản hồi (gặp 2/4 lần trong benchmark)] → timeout mỗi request (D98) rồi gọi lại. Không chuyển dịch vụ, đúng quyết định ở trên.
- [Thông báo hết số dư của AssemblyAI không có mã HTTP trong docs] → nhận theo nội dung thông báo và cả mã 402. Có test với nội dung trích từ docs. Nếu hãng đổi câu chữ, lỗi rơi vào loại `TranscriptionError`: job dừng, không chuyển sai dịch vụ.
- [Rev.ai báo hết số dư dưới dạng job thất bại, sau khi đã nhận audio] → xử lý ở bước hỏi trạng thái (scenario "Rev.ai báo hết số dư sau khi nhận job").
- [Mỗi dịch vụ có văn phong khác nhau: dấu câu, chữ hoa, số] → một video chỉ dùng một dịch vụ (spec). Video mới mặc định dùng Deepgram nên phần lớn sẽ thống nhất.
- [Benchmark mới chạy trên 3 video] → nghiệm thu thật ở nhóm 7 trên m0WGNHWzhvU. Thứ tự có thể đổi qua cấu hình mà không cần sửa code.
- [Lưu phản hồi thô trong `audio/` làm cache lớn thêm khoảng 0,3–1 MB mỗi video] → chấp nhận được. File bị xoá cùng `reset_audio_cache`.

## Migration Plan

1. Người dùng thêm 3 key vào `server/.env` (đã làm) và tên biến vào `server/.env.example`.
2. Triển khai và chạy test. Video cũ không bị ảnh hưởng (D102).
3. Nghiệm thu: chép lại m0WGNHWzhvU bằng `--force=source`, tốn phí nên phải hỏi trước.
4. Quay lại cách cũ: đặt `VIETSUB_TRANSCRIBE_PROVIDERS=whisper`. Không cần sửa code hay cache.

## Open Questions

- Mặc định `VIETSUB_TRANSCRIBE_MAX_ATTEMPTS=5` có thể chỉnh sau nghiệm thu mà không đổi spec.
