# Design

## Context

Dự án mới, chưa có code. Động cơ: xem `proposal.md` — Why. Ràng buộc kỹ thuật chính:

- Máy chạy không có GPU rời → không chạy ASR local; mọi bước nặng dùng OpenAI API.
- Video thường 50–80 phút → transcript ~10–16k từ, ~16–20k token tiếng Anh; bản dịch tiếng Việt tốn khoảng gấp đôi token.
- OpenAI transcription API giới hạn 25 MB mỗi file.
- YouTube là single-page app: chuyển video không tải lại trang; DOM player có thể thay đổi bất kỳ lúc nào.
- Chỉ một người dùng, chạy local; không cần xác thực, không cần nhiều worker.

## Goals / Non-Goals

**Goals:**
- Pipeline xác định (deterministic) ở mọi bước không phải LLM, để test được bằng fixture.
- Mỗi bước pipeline có đầu vào/đầu ra là file JSON trong cache → chạy lại, debug, so sánh được.
- Tách phần đắt (gọi LLM) khỏi phần rẻ, hay chỉnh (glossary ghi đè, chia cue, render).
- Extension mỏng: chỉ hiển thị và gọi server; không chứa logic dịch.

**Non-Goals:**
- Không tối ưu thời gian xử lý bằng chạy song song nhiều cụm dịch trong MVP (có thể thêm sau).
- Không đóng gói server thành app; chạy bằng `uv run`.
- Không hỗ trợ trình duyệt khác Chrome.

## Decisions

### D1. Tách server Python local + extension, thay vì extension gọi thẳng OpenAI
Server giữ API key, chạy yt-dlp/ffmpeg, lưu cache. Extension chỉ là UI.
- Thay thế đã cân nhắc: extension gọi OpenAI trực tiếp — loại vì lộ key trong trình duyệt và không chạy được yt-dlp/ffmpeg.
- Thay thế: userscript (Tampermonkey) — loại vì vẫn cần server cho yt-dlp, mà MV3 extension có service worker gọi localhost gọn hơn.

### D2. Thứ tự nguồn transcript: phụ đề tác giả → transcription API → (tuỳ chọn) phụ đề tự sinh
- Phụ đề tác giả: miễn phí, chính xác nhất. Lấy bằng `yt-dlp --skip-download --write-subs --sub-langs "en,en-US,en-GB,en.*" --sub-format json3/vtt`. Chọn biến thể theo `sub_lang_priority`; nếu không biến thể nào trong danh sách tồn tại, lấy biến thể `en-*` đầu tiên theo thứ tự chữ cái (vd. `en-AU`) để kết quả xác định.
- Transcription: `gpt-transcribe` (cấu hình qua `VIETSUB_TRANSCRIBE_MODEL`).
- Thay thế: Whisper local (faster-whisper) — loại vì CPU phổ thông chạy model large chậm hơn thời lượng video nhiều lần.

**Spike bắt buộc trước khi code bước transcription (task 6.1):** xác minh model transcription hiện hành có trả timestamp theo segment/từ không. Quyết định theo kết quả:
- Có timestamp → dùng `gpt-transcribe`.
- Không có → dùng `whisper-1` với `response_format=verbose_json`, `timestamp_granularities=["segment"]`. Lưu ý whisper-1 ngừng ngày 2027-02-26; ghi việc chuyển đổi vào backlog.
Cả hai nhánh đều cho ra cùng cấu trúc `Segment(start, end, text)` nên các bước sau không đổi.

**Kết quả spike (task 6.1, 2026-11-11) → chọn nhánh `whisper-1`.** Gọi thật với 93 s audio của video 6FkRvTtUc-o (SDK `openai` 3.49):
- `gpt-transcribe` (server báo tên `gpt-transcribe-api-ev3`): `verbose_json` và `vtt` bị từ chối — "response_format … is not compatible … Use 'json' or 'text' instead"; `json` chỉ có `text`, `languages`, `logprobs`, `usage` — **không có timestamp**. `include` chỉ có `logprobs`. Có tham số `keywords` (gợi ý thuật ngữ) — ghi nhận cho sau này.
- `whisper-1` + `response_format="verbose_json"`, `timestamp_granularities=["segment"]`: 13 segment dài 5–11 s, `start`/`end` tương đối so với file gửi, kèm `duration`; câu bị cắt ngang giữa segment (bước ghép câu D4 xử lý). Văn bản giữ từ đệm ("you know") và viết "Nerf" (glossary so khớp không phân biệt hoa thường).
- Cả hai tính phí theo `usage = {type: "duration", seconds}`.
- Mặc định `VIETSUB_TRANSCRIBE_MODEL` đổi thành `whisper-1`; `prompt` của whisper-1 giới hạn ~224 token (tiêu đề video đủ ngắn).
- **Backlog:** `whisper-1` ngừng ngày **2027-02-26** (~3.5 tháng sau spike). Trước hạn đó cần kiểm tra lại `gpt-transcribe` có thêm timestamp chưa; nếu chưa, cân nhắc model thay thế được OpenAI khuyến nghị trên trang deprecations, hoặc căn thời gian văn bản `gpt-transcribe` theo segment của bước VAD — cần design riêng.

### D3. Chuẩn hoá audio và chia đoạn
`ffmpeg` → mono, 16 kHz, Opus bitrate thấp **đóng trong container `.ogg`** (spike 6.1: API từ chối đuôi `.opus` — "Unsupported file format opus"; định dạng nhận: flac, mp3, mp4, mpeg, mpga, m4a, ogg, wav, webm); cắt đoạn ~10 phút (cấu hình `VIETSUB_AUDIO_CHUNK_SECONDS`) bằng `-f segment`. Mỗi đoạn gửi riêng. Offset của đoạn thứ k = **tổng độ dài thực** của các đoạn 0…k−1, đo bằng ffprobe trên từng file đoạn — không dùng `k × độ dài danh nghĩa`, vì `-f segment` cắt tại ranh giới packet nên độ dài thực lệch so với danh nghĩa và sai số cộng dồn theo số đoạn.
- Kết quả transcription của từng đoạn được cache riêng (xem D12) → lỗi ở đoạn k chỉ gửi lại từ đoạn k, không trả phí lại các đoạn đã xong.
- Test thủ công (task 6.4, 93 s audio, đoạn 40 s): độ dài thực mỗi đoạn 40.007 s (không phải 40) → offset theo ffprobe là cần thiết. whisper-1 có thể trả `end` vượt độ dài đoạn (39.88–40.08 với đoạn 40.007 s) → kẹp `start`/`end` theo độ dài đoạn trước khi cộng offset.
- Cắt cứng giữa lời nói làm whisper bịa chữ ở ranh giới đoạn ("…3D reconstruction, things like **that.**" | "Things like NERF…" — câu thật là "things like NeRF"). Video 60 phút với đoạn 600 s có ~6 ranh giới.

**Chọn điểm cắt (chốt sau test 6.4, phương án 2 + 5, dự phòng 1):**
1. Video ≤ `audio_chunk_seconds` → một đoạn, không cắt.
2. Tìm khoảng lặng trên `full.ogg` bằng `ffmpeg -af silencedetect` (ngưỡng −30 dB, dài ≥ 0.5 s). Với mỗi mốc danh nghĩa k × `audio_chunk_seconds`, chọn khoảng lặng **dài nhất** có điểm giữa nằm trong cửa sổ ±60 s quanh mốc; cắt tại điểm giữa khoảng lặng (`-f segment -segment_times`). Mỗi đoạn dài ít nhất ½ `audio_chunk_seconds`; mốc mà phần đuôi phía sau ngắn hơn ½ đoạn thì bỏ (đuôi gộp vào đoạn trước).
3. Có mốc không tìm được khoảng lặng → **không cắt**, gửi nguyên file (phương án 1) nếu file ≤ 24 MB (chừa biên dưới giới hạn 25 MB của API; Opus 24 kbps ≈ 10.8 MB/giờ → video tới ~2.2 giờ). File lớn hơn → cắt cứng tại các mốc thiếu khoảng lặng, ghi cảnh báo.
4. `prompt` của đoạn k = tiêu đề video + phần cuối transcript của đoạn k−1 (cắt theo từ, tổng ≤ ~800 ký tự ≈ dưới giới hạn 224 token của whisper-1) — theo hướng dẫn OpenAI "carrying context from a previous chunk". Đoạn đầu chỉ có tiêu đề.
5. Kế hoạch cắt (tham số + điểm cắt) lưu trong `audio/manifest.json`; đổi tham số → bỏ các đoạn cũ, cắt lại (giữ `full.ogg`).
- Kiểm thử thật (93 s, đoạn 40 s, cửa sổ ±6 s): cắt tại 41.09 s trong khoảng lặng 40.79–41.39 s giữa "things like Nerf," và "things like AlphaGo" — hết chữ bịa ở ranh giới.
- Ngưỡng dB, độ dài khoảng lặng tối thiểu và cửa sổ tìm là hằng số trong `transcribe.py` (chưa đưa ra biến môi trường); hiệu chỉnh ở task 11.1.
- Thay thế đã cân nhắc (nghiên cứu 2026-11-11): cắt chồng 3–5 s + khử trùng — loại vì segment whisper dài 5–11 s, ghép theo timestamp dễ lặp/mất từ; `chunking_strategy="auto"` — chỉ có tài liệu cho `gpt-4o-transcribe-diarize`, không nâng giới hạn 25 MB; VAD cut & merge kiểu WhisperX (Silero VAD) — bền nhất và mốc VAD có thể làm khung timestamp cho `gpt-transcribe`, **để dành cho design chuyển khỏi whisper-1** (backlog ở D2).
- Thay thế: gửi một file nén mạnh dưới 25 MB — loại vì retry tốn kém và vẫn có thể vượt giới hạn với video dài.

### D4. Ghép câu bằng quy tắc, không dùng LLM
Ghép mảnh đến khi gặp `. ? !` ở cuối mảnh (bỏ qua viết tắt phổ biến như "e.g.", "Dr.", số thập phân), hoặc khoảng lặng > 1.2 s, hoặc vượt độ dài tối đa (mặc định 40 từ / 15 s) — khi vượt thì ngắt tại khoảng lặng dài nhất trong cửa sổ.
- Thay thế: nhờ LLM ghép câu — loại vì tốn tiền, không xác định, khó test.

### D5. Dịch hai lượt (two-pass)
- **Lượt 1 – glossary:** một lần gọi với toàn bộ transcript (+ glossary ghi đè hiện có làm "đã chốt") → `{summary, terms:[{en, vi, aliases}]}`.
- **Lượt 2 – dịch:** cụm 40 câu (cấu hình `VIETSUB_CHUNK_SIZE`), kèm 5 câu trước / 3 câu sau làm ngữ cảnh chỉ đọc.
- Thay thế: dịch một lượt không glossary — loại vì thuật ngữ thiếu nhất quán giữa các cụm (chính là lỗi cần sửa).
- Thay thế: dịch cả video trong một request — loại vì output dài dễ bị cắt/bỏ câu và một lỗi phải làm lại toàn bộ.

### D6. Structured Outputs bằng JSON schema, đối chiếu theo `id`
Mỗi câu gửi đi có `id` số nguyên. Output schema: `{"items":[{"id":int,"vi":string}]}` (strict). Validate: tập `id` trả về == tập `id` gửi; `vi` không rỗng. Lỗi → retry tối đa 2 lần → chia đôi cụm (đệ quy, tối thiểu 5 câu).
- Thay thế: yêu cầu trả SRT dạng text — loại vì không phát hiện được câu gộp/bỏ một cách tin cậy.

**Kiểm tra thuật ngữ sau khi cụm hợp lệ (chốt OQ1):** với mỗi câu, tìm các thuật ngữ của câu gốc (D9) trong `vi` bằng cùng bộ so khớp. Các câu thiếu thuật ngữ của một cụm được gửi lại **chung trong một request** (giữ ngữ cảnh trước/sau, kèm danh sách thuật ngữ bắt buộc của từng câu), tối đa `term_retries` lần (mặc định 1). Hết lượt mà vẫn thiếu → giữ bản thiếu ít thuật ngữ nhất (hoà thì giữ bản sau), thêm cảnh báo `{type: "missing_term", id, terms}` vào `meta.warnings`; job không thất bại. Lần gửi lại ghi token như mọi lần gọi khác.
**Chỉ dịch lại thuật ngữ `override` (chốt sau task 5.6):** chỉ gửi lại câu thiếu thuật ngữ có nguồn `override`; thiếu thuật ngữ `llm` thì cảnh báo ngay, không dịch lại. Lý do: ở vòng 4 của 5.6, tỉ lệ thiếu thật ~0/352 lượt; các cảnh báo còn lại đến từ mục thừa do mô hình đưa vào glossary ("final project", "compute") hoặc từ dùng theo nghĩa đời thường ("light and dark gradients") — dịch lại sẽ ép giữ tiếng Anh từ lẽ ra phải dịch.
- Thay thế: dịch lại mọi thuật ngữ glossary (bản đầu của D6) — loại sau 5.6 vì lý do trên.
- Thay thế: chỉ cảnh báo, không dịch lại (hạ requirement xuống SHOULD) — loại vì bỏ lỡ phần lớn trường hợp sửa được với chi phí nhỏ.
- Thay thế: coi thiếu thuật ngữ là lỗi validate như thiếu `id` → có thể làm job thất bại — loại vì một lỗi diễn đạt không đáng làm hỏng cả video.

### D7. Thứ tự prompt để tận dụng prompt caching
Phần cố định đặt đầu: system prompt → tóm tắt → glossary; phần thay đổi đặt cuối: ngữ cảnh + câu cần dịch. OpenAI tự cache tiền tố ≥ 1024 token → giảm giá input cho ~30 request/video. Ghi `cached_tokens` từ `usage` vào metadata.
- Bổ sung sau 5.6: vòng 1 không cache được token nào dù tiền tố > 1024 token; thêm `prompt_cache_key = "vietsub-translate-<video_id>"` cho các request dịch → cache ăn ~34% input ở vòng 2–4.

### D8. Model và tham số
- Mặc định `gpt-5.4-mini` cho cả hai lượt, `reasoning.effort = "low"` (cấu hình được); dùng Responses API của SDK `openai`.
- Bảng giá đặt trong `server/vietsub/pricing.yaml` (model → giá input/cached/output mỗi 1M token, giá transcription mỗi phút) để tính `cost_usd`; không hard-code trong code. Giá phải được người dùng đối chiếu trang giá chính thức khi cập nhật.
- Thay thế: gpt-5.4-nano rẻ hơn — để làm phương án thử nghiệm qua cấu hình, không mặc định.

### D9. Thuật ngữ trong câu giữ tiếng Anh; nghĩa nằm ở glossary; gắn thuật ngữ cho cue bằng code
Câu tiếng Việt chứa thuật ngữ tiếng Anh nguyên văn → tập thuật ngữ của câu lấy từ câu tiếng Anh gốc (nguồn sự thật), rồi định vị trong phần tiếng Việt để gắn vào cue (D11). Một bộ so khớp duy nhất dùng cho cả EN và VI: regex `\b...\b` không phân biệt hoa thường; thêm biến thể `s`/`es` cho từ cuối; aliases do glossary khai báo.
- Hệ quả: sửa nghĩa thuật ngữ chỉ cần chạy lại bước gắn thuật ngữ + render, không gọi LLM (`vietsub reglossary`).
- Thay thế: để LLM tự đánh dấu thuật ngữ trong output — loại vì không xác định và tốn token.

### D10. Glossary ghi đè dạng YAML phẳng
`~/.vietsub/glossary_overrides.yaml`, dạng `term: nghĩa`. Cho phép dạng mở rộng `term: {vi: ..., aliases: [...]}`. Khoá được chuẩn hoá về chữ thường khi so khớp. Ghi đè được (1) đưa vào prompt lượt 1 như mục đã chốt, (2) áp sau cùng, thắng mục do LLM tạo.
- Mục loại trừ `term: ~` (hoặc `null`, phải tường minh — giá trị bỏ trống vẫn là lỗi để tránh loại nhầm): từ đó không phải thuật ngữ, bị loại khỏi glossary đã trộn (kể cả khi mô hình tạo ra) và được báo cho lượt 1 như mục "không chọn". Bổ sung sau vòng 3 của task 5.6: danh sách giữ/dịch được chốt cần cơ chế xác định, vì độ phủ glossary của mô hình dao động giữa các lần chạy.
- File ghi đè được đọc và kiểm tra cú pháp **ngay đầu** pipeline (trước bước `source`, vốn có thể gọi transcription trả phí) và đầu `reglossary`; sai cú pháp → dừng với lỗi nêu đường dẫn và dòng/cột, chưa gọi dịch vụ nào.

### D11. Chia cue hiển thị
Tối đa 2 dòng × 42 ký tự (cấu hình). Ưu tiên điểm ngắt: dấu câu > dấu phẩy > liên từ ("và", "nhưng", "vì", "nên", "rằng", "để") > khoảng trắng gần giữa. Thời gian câu chia cho các cue theo tỉ lệ ký tự tiếng Việt, mỗi cue tối thiểu 1.0 s (nếu tổng cho phép). Câu tiếng Anh chia thành cùng số cue theo tỉ lệ ký tự tương ứng → song ngữ dùng chung mốc thời gian.
- Điểm cắt câu tiếng Anh là **ranh giới từ** gần nhất với vị trí theo tỉ lệ; không bao giờ cắt giữa một từ hay giữa một thuật ngữ glossary nhiều từ (nếu điểm gần nhất rơi vào trong thuật ngữ thì dời ra trước hoặc sau thuật ngữ, chọn phía gần hơn).
- **Gắn thuật ngữ cho cue (chốt OQ2):** lấy tập thuật ngữ của câu từ câu EN (D9); gắn mỗi thuật ngữ vào mọi cue của câu có phần **VI** chứa nó (VI giữ nguyên thuật ngữ tiếng Anh nên khớp được); thuật ngữ không tìm thấy trong VI của cue nào → gắn vào cue đầu của câu. Thứ tự trong cue theo vị trí xuất hiện ở phần VI, thuật ngữ gắn dự phòng đứng cuối. Cài đặt là hàm thuần `assign_terms(sentence, cues, glossary)`, nên `reglossary` chỉ cần chạy lại hàm này + render.
  - Thay thế: khớp trên phần EN của từng cue — loại vì trật tự từ EN/VI khác nhau, khung thuật ngữ có thể lệch với dòng tiếng Việt đang đọc.
  - Thay thế: gắn toàn bộ thuật ngữ của câu cho mọi cue của câu — loại vì khung hiện lâu hơn cần thiết và lẫn thuật ngữ chưa được nói tới.
- Thay thế: căn thời gian theo timestamp từng từ — để sau, vì phụ đề tác giả không có timestamp mức từ.

### D12. Cache theo bước
```
~/.vietsub/cache/<video_id>/
  meta.json            # nguồn, biến thể phụ đề, model, token, chi phí, cảnh báo,
                       # pipeline_version, step_keys
  audio/               # chỉ khi transcription
    full.ogg           # audio đã chuẩn hoá (Opus trong ogg)
    part_NN.ogg        # các đoạn sau khi cắt
    part_NN.json       # Segment[] của từng đoạn (timestamp tương đối) + độ dài thực + usage
  source.json          # Segment[] sau bước 1–2 (timestamp tuyệt đối)
  sentences.json       # Sentence[] sau bước 3
  glossary_llm.json    # kết quả lượt 1 (chưa trộn ghi đè)
  translation.json     # {id: vi} — ghi dần theo từng cụm thành công
  cues.json            # kết quả cuối cho extension
  en.srt, vi.srt
```
**Khoá bước (`step_key`, sửa sau Phase 1):** mỗi bước có `step_key = sha256(pipeline_version + cấu hình ảnh hưởng tới bước đó + sha256 nội dung các file đầu vào của bước)`, lưu trong `meta.json → step_keys`. Một bước bị bỏ qua khi file đầu ra tồn tại **và** `step_key` khớp. Bước chạy lại mà cho **đầu ra khác** thì các bước dùng đầu ra đó lệch khoá và chạy lại; cho **đầu ra y hệt** thì các bước sau vẫn dùng cache.

| Bước | File đầu vào đưa vào khoá |
|---|---|
| source | (không có — chỉ cấu hình) |
| sentences | `source.json` |
| glossary_llm | `sentences.json` |
| translation | `sentences.json`, `glossary_llm.json` |
| cues | `sentences.json`, `glossary_llm.json`, `translation.json` |

- Lý do đổi (bản đầu nối `step_key` của bước trước): đổi một cấu hình của bước `source` không làm đổi transcript (vd. đổi `VIETSUB_TRANSCRIBE_MODEL` với video có phụ đề tác giả) vẫn kéo theo tạo lại glossary và dịch lại (~$0.16/video). Phát hiện khi đổi model transcription mặc định sau spike 6.1.
- Thay thế: nối `step_key` bước trước (bản đầu) — loại vì lý do trên.

| Bước | Cấu hình đưa vào khoá |
|---|---|
| source | allow_auto_captions, thứ tự ưu tiên `en-*`, model transcription, độ dài đoạn audio |
| sentences | ngưỡng khoảng lặng, số từ / số giây tối đa của câu |
| glossary_llm | model dịch, reasoning effort, hash nội dung `prompts/glossary.md` |
| translation | model dịch, reasoning effort, chunk size, số câu ngữ cảnh trước/sau, `term_retries`, hash `prompts/translate.md` |
| cues | số dòng, số ký tự/dòng, thời lượng cue tối thiểu |

File glossary ghi đè **không** nằm trong khoá của `glossary_llm` hay `translation` — sửa ghi đè chỉ chạy lại bước gắn thuật ngữ + render (D9, `reglossary`), không tốn phí. Đánh đổi: thuật ngữ mới thêm vào ghi đè sẽ không có trong prompt của các video đã dịch cho tới khi chạy lại với `force`.

**Làm lại (`force`, chốt OQ3):** `force=<stage>` với stage ∈ {`source`, `glossary`, `translation`, `cues`} — bước đó và mọi bước sau chạy lại bất kể `step_key`; các bước trước dùng cache như bình thường. `glossary` ứng với bước `glossary_llm`; `source` kéo theo `sentences`. `force` không kèm bước = `glossary` (giữ transcript, vì transcription là bước đắt và ít khi cần làm lại; cũng là cách đưa thuật ngữ ghi đè mới vào prompt). Khi làm lại từ `source`, các file `audio/part_NN.json` cũng bị bỏ qua.
- Thay thế: `force` luôn chạy lại mọi bước — loại vì tốn phí transcription không cần thiết.
- Thay thế: `force` cố định từ glossary trở đi — loại vì không có cách làm lại transcript hỏng hay chỉ chia lại cue.

**Quy ước `pipeline_version` (bổ sung sau 5.6):** `step_key` chỉ bắt cấu hình và nội dung prompt; khi đổi **code** làm thay đổi đầu ra (vd. cách dựng message gửi mô hình), tăng `PIPELINE_VERSION` trong `models.py`.

**Chi phí theo bước (bổ sung sau 5.6):** `meta.step_usage` ghi token theo bước; tổng `tokens_*`/`cost_usd` = chi phí tạo ra kết quả đang có trong cache. Bước trả phí chạy lại từ đầu → bỏ token cũ của bước đó; tiếp tục sau lỗi (cùng `step_key`) → cộng dồn. CLI in riêng chi phí của lần chạy. (Bản đầu cộng dồn mọi lần chạy lại, làm số liệu vòng 2–4 của 5.6 bị thổi phồng.)

`translation.json` ghi theo cụm → lỗi giữa chừng chỉ dịch lại phần còn thiếu. `audio/part_NN.json` ghi theo đoạn → lỗi giữa chừng chỉ transcription lại các đoạn còn thiếu. Ghi file nguyên tử (ghi file tạm rồi `os.replace`).
- Thay thế: chỉ so `pipeline_version` — loại vì đổi model/chunk size/prompt sẽ âm thầm dùng lại bản dịch cũ, và người dùng phải nhớ tăng version thủ công.
- Thay thế: một hash chung cho toàn bộ cấu hình — loại vì đổi số ký tự/dòng cũng làm dịch lại (tốn phí) không cần thiết.

### D13. Job chạy nền trong cùng process
FastAPI + một `asyncio` worker và hàng đợi; các lệnh blocking (yt-dlp, ffmpeg, gọi API đồng bộ) chạy qua `asyncio.to_thread`. Job registry trong bộ nhớ; trạng thái `done` suy ra từ cache khi server khởi động lại.
- Thay thế: Celery/RQ — loại, quá nặng cho một người dùng.

### D14. API server
| Method | Path | Mô tả |
|---|---|---|
| GET | `/health` | `{ok: true, version}` |
| POST | `/jobs` | body `{video_id, force?}` → `{job_id, status}`; `force`: `true` (= `"glossary"`) hoặc một trong `"source"`, `"glossary"`, `"translation"`, `"cues"`; giá trị khác → 422 |
| GET | `/jobs/{job_id}` | `{status, stage, progress, message, cost_usd}` |
| GET | `/subs/{video_id}` | `cues.json` hoặc 404 |
| POST | `/subs/{video_id}/reglossary` | áp lại glossary ghi đè, trả `cues.json` mới |

Bind `127.0.0.1:8765`. CORS chỉ cho origin `chrome-extension://<id>` (id cấu hình), không `*`.

### D15. Extension MV3
- `background.js` (service worker): mọi `fetch` tới server local; content script giao tiếp qua `chrome.runtime.sendMessage`. Lý do: content script chạy trong ngữ cảnh youtube.com, có thể bị CORS/Private Network Access chặn khi gọi localhost.
- **Gom lời gọi server vào một chỗ, địa chỉ server cấu hình được (bổ sung khi bắt đầu nhóm 10):**
  - `extension/api.js` là module **duy nhất** biết URL và gọi `fetch`; `background.js` nạp nó bằng `importScripts` và chỉ đăng ký listener. Content script và popup gửi message **theo ý nghĩa** — `health`, `getSubs {videoId}`, `createJob {videoId, force?}`, `getJob {jobId}`, `reglossary {videoId}` — không bao giờ gửi URL thô. Phản hồi có dạng `{ok: true, result}` hoặc `{ok: false, error: {kind, message, status?, serverUrl}}`, với `kind` ∈ `unreachable` (không kết nối được / quá thời gian), `http` (server trả lỗi), `invalid` (tham số sai).
  - `getSubs` đi qua một **danh sách nguồn đọc** theo thứ tự ưu tiên, mỗi nguồn trả `cues.json`, "không có" (404) hoặc lỗi kết nối. Nguồn đầu tiên có phụ đề thắng; không nguồn nào có → `not_found`, trừ khi **mọi** nguồn đều lỗi kết nối → `unreachable`. MVP chỉ có nguồn server local. Thao tác ghi (`createJob`, `getJob`, `reglossary`) chỉ đi tới server local. Change `add-cloud-sync` sau này chỉ cần thêm nguồn đọc cloud sau server local, content script/popup không đổi.
  - Địa chỉ server cấu hình trong popup, mặc định `http://127.0.0.1:8765` (khớp mặc định `VIETSUB_HOST`/`VIETSUB_PORT`). Chỉ chấp nhận **loopback**: `http://127.0.0.1:<cổng>` hoặc `http://localhost:<cổng>`, không path/query/user — kiểm tra bằng `normalizeServerUrl` trong `api.js`, dùng chung cho popup và background. Lưu ở `chrome.storage.local` (mỗi máy một giá trị — máy không có server local không nhận địa chỉ đồng bộ từ máy khác); các tuỳ chọn hiển thị vẫn ở `chrome.storage.sync`. Lý do: cổng server đổi được qua `VIETSUB_PORT`, extension cố định 8765 thì hai bên lệch nhau.
  - `host_permissions`: `http://127.0.0.1/*`, `http://localhost/*` (match pattern không ghi cổng khớp mọi cổng — tài liệu Chrome "Match patterns") và `https://www.youtube.com/*`; đổi cổng không cần sửa manifest hay xin quyền. Request từ service worker tới host có trong `host_permissions` không bị CORS chặn (tài liệu Chrome "Cross-origin network requests"); CORS của server (D14) vẫn giữ để chặn trang web thường đọc phản hồi. Đã xác minh (2026-11-12, Chromium của Playwright load unpacked): server chưa cấu hình ID của extension, từ chối preflight `OPTIONS /jobs` (400), không trả `Access-Control-Allow-Origin` — vậy mà `GET /subs` và `POST /jobs` từ service worker vẫn thành công. Vì vậy `VIETSUB_EXTENSION_ID` không bắt buộc; bỏ cảnh báo "extension sẽ bị CORS chặn" của `vietsub serve`.
  - Thay thế: cho nhập địa chỉ bất kỳ, xin quyền lúc chạy bằng `optional_host_permissions` + `chrome.permissions.request` — để dành cho địa chỉ cloud của `add-cloud-sync`; ở MVP thêm luồng xin quyền mà chưa dùng tới.
  - Thay thế: lưu địa chỉ ở `chrome.storage.sync` — loại vì địa chỉ là của từng máy.
- Hàm thuần dùng chung (tìm cue bằng binary search, tra nghĩa thuật ngữ, chuẩn hoá cài đặt, lấy ID video từ URL) nằm trong `extension/cues.js`, viết dạng script thường (không module) để vừa nạp làm content script vừa `require` được trong unit test chạy bằng `node --test` (thư mục `extension/tests/`).
- `content.js`: lấy `v` từ URL; nghe `yt-navigate-finish` để xử lý chuyển video; chèn nút vào `.ytp-right-controls`; chèn overlay vào trong `#movie_player` (để vẫn hiện khi toàn màn hình); vòng `requestAnimationFrame` đọc `video.currentTime` + tìm cue bằng binary search (không dùng `timeupdate` vì chỉ ~4 Hz); ẩn khi `#movie_player` có class `ad-showing`; poll `/jobs/{id}` mỗi 2 s khi đang xử lý.
- Mọi selector DOM của YouTube gom trong `extension/selectors.js`.
- `popup.html`: chế độ hiển thị, cỡ chữ, bật/tắt khung thuật ngữ, ẩn phụ đề gốc YouTube; lưu `chrome.storage.sync`; content script nghe `chrome.storage.onChanged` để áp ngay.
- Ẩn phụ đề gốc: khi Vietsub bật và tuỳ chọn bật (mặc định bật), thêm class `vietsub-hide-native` vào `#movie_player`; quy tắc CSS ẩn vùng phụ đề gốc (`.ytp-caption-window-container`, khai báo trong `selectors.js`) dưới class đó được `content.js` sinh từ `selectors.js` lúc chạy (CSS tĩnh không đọc được selector trong JS, sinh ra thì selector chỉ nằm một chỗ). Gỡ class khi tắt Vietsub/tuỳ chọn. Không bấm nút CC hay đổi cài đặt phụ đề của YouTube.
  - Thay thế: tắt CC qua API player/nút CC — loại vì thay đổi cài đặt của người dùng và phải khôi phục lại, dễ lệch trạng thái.

### D16. Cấu trúc dữ liệu `cues.json`
```json
{
  "video_id": "abc123",
  "glossary": [{"en": "gradient descent", "vi": "phương pháp giảm dần độ dốc",
                "aliases": ["gradient-descent"], "source": "override"}],
  "cues": [{"id": 17, "start": 83.42, "end": 87.10,
            "en": "We minimize the loss with gradient descent.",
            "vi": "Chúng ta tối thiểu hoá loss bằng gradient descent.",
            "terms": ["loss", "gradient descent"]}],
  "meta": {"model": "gpt-5.4-mini", "source": "manual_subs", "source_lang": "en-US",
           "tokens_in": 0, "tokens_cached": 0, "tokens_out": 0,
           "audio_minutes": 0, "cost_usd": 0.0, "warnings": [], "pipeline_version": 1}
}
```
`source_lang`: mã biến thể phụ đề đã chọn (`en`, `en-US`, `en-GB`, …) khi `source` là `manual_subs`/`auto_captions`; `null` khi `transcribed`.

### D17. Cấu trúc repo
```
server/
  pyproject.toml, .env.example
  vietsub/{config,models,ids,fetch,transcribe,segment,glossary,
           translate,validate,resegment,srt,cost,cache,pipeline,review,jobs,api,cli}.py
  vietsub/pricing.yaml, vietsub/prompts/{glossary,translate}.md
  tests/fixtures/, tests/test_*.py
extension/
  manifest.json, background.js, api.js, content.js, cues.js, selectors.js,
  overlay.css, popup.html, popup.js, tests/
```

### D18. Triển khai theo lát dọc: Phase 1 "lát chất lượng" trước
Rủi ro lớn nhất là chất lượng bản dịch (tóm tắt thay vì dịch sát, mất thuật ngữ, glossary dịch ghép chữ) chứ không phải hạ tầng. Vì vậy Phase 1 chỉ dựng đường ngắn nhất tới bản dịch thật: video có phụ đề tác giả → `source` → `sentences` → `glossary_llm` → `translation` → `review.md`. Transcription, chia cue, `.srt`, `force`, server và extension để Phase 2. Task 5.6 (đánh giá trên một video thật) là cổng chuyển phase; kết luận của nó có thể sửa D5/D6 và prompt trước khi xây tiếp.

- **`review.md` là renderer thuần đọc từ cache** (`review.py`, lệnh `vietsub review`), không phải một bước pipeline: không có `step_key`, không gọi dịch vụ nào. Nó trộn glossary ghi đè **tại thời điểm render** (theo tinh thần D9/D10), lấy thuật ngữ của câu bằng `find_terms` trên EN, và tính lại cảnh báo thiếu thuật ngữ/tỉ lệ độ dài bằng cùng hàm thuần của `validate.py`. Sửa nghĩa trong file ghi đè → chạy lại `review` là thấy ngay, $0. Dùng tiếp cho đánh giá Phase 2 (task 8.3, 11.1).
- **`step_key` (D12) làm ngay ở Phase 1**: hoạt động chính của Phase 1 là sửa prompt → chạy lại → đọc review. Hash prompt nằm trong khoá nên sửa prompt tự chạy lại đúng bước đó, không thể đọc nhầm bản dịch cũ.
- **D6 ở Phase 1 chỉ phát hiện, chưa dịch lại** câu thiếu thuật ngữ: để đo tỉ lệ thiếu gốc của prompt và tách được trường hợp "thiếu" do glossary rút ra từ quá phổ thông. Dịch lại (task 7.2) làm ở Phase 2; quyết định OQ1 giữ nguyên.
- **`force` để Phase 2**. Ở Phase 1, muốn đưa thuật ngữ ghi đè mới vào prompt lượt 1 thì xoá tay `glossary_llm.json` (các bước sau tự lệch khoá và chạy lại).
- Thay thế: lát "xem được" (thêm chia cue + `.srt`, xem bằng VLC) — loại cho Phase 1 vì chia cue là bài toán hiển thị độc lập với chất lượng dịch và là một trong các task khó nhất; phụ đề trôi theo thời gian cũng khó đối chiếu EN/VI và không hiện glossary/cảnh báo.
- Thay thế: cache "có file thì bỏ qua" + `--force=<stage>` cho Phase 1 — loại vì quên `--force` sau khi sửa prompt là đánh giá nhầm trên bản dịch cũ, đúng loại lỗi D12 sinh ra để chặn.
- Thay thế: làm đủ D6 (dịch lại thuật ngữ) ngay — loại vì retry che mất tỉ lệ thiếu gốc, khó biết prompt tốt hay retry đang gánh.
- Thay thế: tách lát mỏng thành change riêng — loại vì phải chia lại cả 5 delta spec, trong khi kết quả Phase 1 nhiều khả năng sẽ sửa design; giữ một change thì chỉ sửa một chỗ. Hai phase được thể hiện bằng thứ tự nhóm trong `tasks.md`.

**Kết quả cổng Phase 1 (task 5.6, 2026-11-11):** 4 vòng trên video MIT 6FkRvTtUc-o (61 phút) — chi tiết `docs/eval-notes.md`.
- Chất lượng câu dịch chấp nhận được; văn phong (từ đệm dịch sát) hiệu chỉnh tiếp ở task 8.3.
- Glossary do mô hình tạo không kiểm soát được bằng prompt (độ phủ dao động, chọn cả từ đời thường và tên riêng) → glossary ghi đè + mục loại trừ (D10) là cơ chế xác định; D5 giữ nguyên.
- D6: dịch lại chỉ áp cho thuật ngữ `override` (xem D6).
- Thay đổi phát sinh khác: spec cho lược từ đệm văn nói và cấm giữ tiếng Anh ngoài glossary/tên riêng; nghĩa glossary được chứa tên riêng ("hàm sigmoid"); bỏ kiểm tra tỉ lệ độ dài với câu EN < 25 ký tự; lọc alias trùng/chồng khi trộn glossary; D7 `prompt_cache_key`; D12 quy ước `pipeline_version` và `step_usage`.
- Chi phí thật ~$0.15–0.17, 150–190 s cho video 61 phút có phụ đề tác giả.

### D19. Quản lý OpenAI API key
Key chỉ tồn tại phía server (D1): file `server/.env`, biến `OPENAI_API_KEY` (không tiền tố), trường `SecretStr` trong `config.py`. `docs/api-key.md` là bản hướng dẫn thao tác rút từ mục này.

- **Thời điểm cần key:** lần gọi trả phí đầu tiên là task 5.5. Trước đó mọi test dùng client mock và key giả (task 1.3). Không tạo `server/.env` trước task 1.1, vì khi đó chưa có `.gitignore` và key có thể lọt vào commit đầu tiên.
- **Tạo file:** quyền `600` ngay từ đầu bằng `(umask 077; touch server/.env)`; quyền `644` mặc định cho mọi tài khoản trên máy đọc được. Giới hạn: không chặn được chương trình chạy dưới chính tài khoản người dùng.
- **Nhập key không để lại dấu vết:** dùng editor, hoặc `read -rs` trong cửa sổ terminal riêng. Không dán key vào hội thoại Claude Code và không dùng tiền tố `!` (nội dung lệnh và output đi vào transcript `~/.claude/projects/...` và được gửi lên server); không gõ `echo 'OPENAI_API_KEY=...'` trong terminal (ghi vào `~/.zsh_history`).
- **Biến môi trường shell thắng `.env`** trong pydantic-settings: kiểm tra bằng `printenv OPENAI_API_KEY > /dev/null && echo có || echo không` (không in giá trị). Nếu có, gỡ `export` khỏi `~/.zshrc` để không âm thầm dùng key của project khác.
- **Giới hạn chi tiêu:** key riêng cho một project trên OpenAI dashboard, đặt budget theo tháng; `cost_warn_usd` (D8) chỉ cảnh báo, không chặn.
- **Claude Code:** `permissions.deny` cho `Read`/`Edit` mọi `.env` (task 1.1) — chỉ chống sơ suất, không chặn lệnh Bash; lớp bảo vệ chính là test cách ly key thật (task 1.3) và không in key trong log/lỗi.
- **Khi lộ key:** revoke trên dashboard và tạo key mới; xoá transcript hay lịch sử là không đủ vì nội dung đã được gửi đi.
- Thay thế: macOS Keychain (`security find-generic-password`) — loại cho MVP vì thêm bước phụ thuộc nền tảng khi khởi động, trong khi `.env` quyền `600` đủ cho máy cá nhân một người dùng; xem lại nếu máy dùng chung.
- Thay thế: `export OPENAI_API_KEY` trong `~/.zshrc` — loại vì key lộ cho mọi process của mọi shell và ghi đè `.env` gây nhầm project.
- Thay thế: 1Password CLI (`op run`) — loại vì thêm phụ thuộc dịch vụ ngoài cho một công cụ cá nhân.

## Risks / Trade-offs

- [yt-dlp hỏng khi YouTube thay đổi] → báo lỗi rõ ở bước fetch; hướng dẫn `uv lock --upgrade-package yt-dlp`.
- [DOM YouTube thay đổi làm mất nút/overlay] → gom selector một chỗ; overlay có fallback chèn vào `video.parentElement`.
- [Transcript thiếu dấu câu → câu ghép kém] → giới hạn độ dài câu + ngắt tại khoảng lặng (D4).
- [Mô hình dịch rút gọn câu] → cảnh báo tỉ lệ độ dài (spec subtitle-translation); người dùng xem `meta.warnings`.
- [Glossary do LLM tạo có nghĩa chưa chuẩn] → glossary ghi đè + `reglossary` không tốn phí (D9, D10).
- [Chi phí vượt dự kiến] → ghi token thực tế; ngưỡng cảnh báo `VIETSUB_COST_WARN_USD` (mặc định 2.0) in ra log và CLI.
- [Giá trong `pricing.yaml` lỗi thời] → chi phí chỉ là ước tính; ghi rõ ngày cập nhật bảng giá trong file.
- [Tải nội dung YouTube có thể trái điều khoản dịch vụ] → chỉ dùng cá nhân; không tính năng chia sẻ.

## Open Questions

OQ1–OQ3 đã chốt: OQ1 → dịch lại câu thiếu thuật ngữ rồi mới cảnh báo (D6); OQ2 → tập thuật ngữ theo câu EN, gắn theo phần VI của cue (D11); OQ3 → `force=<stage>`, mặc định `glossary` (D12).

**Hiệu chỉnh sau khi có kết quả thật (không đổi spec):**

- Danh sách liên từ tối ưu cho điểm ngắt cue tiếng Việt — chỉnh sau khi xem kết quả thật, không đổi spec.
  - **Hiệu chỉnh lần 1 (2026-11-11, cue thật của video 6FkRvTtUc-o, 623 câu → ~1067 cue):** chỉ dùng liên từ thì 113/447 ranh giới trong câu rơi vào khoảng trắng thường, một phần cắt đôi từ ghép ("quy tắc kinh | nghiệm", "điểm cực | tiểu", "tái | sử dụng"). Thêm hư từ mở đầu cụm (`FUNCTION_WORDS` trong `resegment.py`: của, các, những, một, cho, với, trong, theo, về, bằng, được, đã, sẽ, đang, như, từ…) làm điểm ngắt ưu tiên, kèm danh sách cụm không tách (`KEEP_TOGETHER`: thay vì, trở nên, có thể…) → còn 20 ranh giới khoảng trắng thường, không thấy từ ghép bị cắt trong mẫu. Tách từ tiếng Việt bằng thư viện (pyvi, underthesea) — chưa cần; xem lại ở task 8.3.
- Ngưỡng tỉ lệ độ dài VI/EN cho cảnh báo rút gọn (khởi điểm 0.6) — hiệu chỉnh sau khi chạy 3 video mẫu. Đã thêm: bỏ qua câu EN < 25 ký tự (task 5.6).
  - **Chốt sau task 8.3 (2026-11-13): giữ 0.6.** Trên 3 video không có câu bị rút gọn thật; ở MIT Lec 02, 2/5 cảnh báo là lỗi thật (mất nhãn người nói "SARA BEERY:"), 3/5 là câu gọn tự nhiên. Hạ ngưỡng sẽ bỏ lỡ loại lỗi này.
