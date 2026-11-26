# Proposal

## Why

Nhánh transcription hiện chỉ dùng `whisper-1`. Benchmark 2026-11-26 trên 3 video cho thấy whisper gần như không giữ dạng nói tắt: bắt đúng 9% số gonna/wanna/gotta so với phụ đề do người làm của video Hot Ones, trong khi Deepgram nova-3 và Rev.ai bắt 94%. Ngoài ra OpenAI sẽ ngừng `whisper-1` ngày 2027-02-26, và model thay thế `gpt-transcribe` không trả thời gian từng từ. Dòng EN cần giữ đúng lời người nói, nên từ nay dùng Deepgram trước và tự chuyển sang dịch vụ khác khi một dịch vụ không dùng được.

## What Changes

- Thêm 3 dịch vụ transcription: **Deepgram** (nova-3), **Rev.ai** (`machine` + `verbatim`), **AssemblyAI** (`assemblyai-stt-3-7` + `disfluencies`). Whisper vẫn giữ nhưng xếp cuối.
- Thứ tự mặc định là Deepgram → Rev.ai → AssemblyAI → Whisper, cấu hình được qua `VIETSUB_TRANSCRIBE_PROVIDERS`.
- **Tự chuyển nguyên video** sang dịch vụ kế tiếp khi dịch vụ hiện tại thiếu key, sai key, hoặc hết credit/quota. Không chuyển giữa chừng theo từng mảnh.
- **Lỗi tạm thời** (quá thời gian chờ, lỗi mạng, 5xx, 429 do gọi quá nhanh) KHÔNG làm chuyển dịch vụ: hệ thống chờ rồi gọi lại theo backoff, tới số lần tối đa thì job báo lỗi.
- Job đã gửi lên dịch vụ bất đồng bộ (Rev.ai, AssemblyAI) được lưu mã job. Chạy lại thì tiếp tục hỏi trạng thái job cũ, không gửi lại audio, để tránh trả phí hai lần.
- Chỉ Whisper cắt audio thành mảnh dưới 25 MB và dùng gợi ý ngữ cảnh (câu mẫu + tiêu đề). Ba dịch vụ mới gửi nguyên file.
- Transcript từ dịch vụ mới giữ dấu câu, chữ hoa và dạng nói tắt như dịch vụ trả về. Hệ thống **lọc từ đệm um/uh** trước khi ghép câu.
- `meta.json` ghi dịch vụ đã dùng và lý do từng dịch vụ bị bỏ qua. Chi phí audio tính theo bảng giá của dịch vụ đã dùng.
- Video đã chép lời bằng whisper **không bị đánh dấu "cũ"**: khoá bước `source` giữ nguyên cách tính. Muốn chép lại video nào thì chạy lại từ `source` cho riêng video đó.

## Capabilities

### New Capabilities
<!-- không có -->

### Modified Capabilities
- `transcript-source`: chọn dịch vụ transcription theo thứ tự và tự chuyển khi thiếu key / sai key / hết credit; chờ và gọi lại khi gặp lỗi tạm thời; chỉ chia đoạn với dịch vụ có giới hạn kích thước (Whisper); gợi ý ngữ cảnh chỉ áp cho Whisper; lọc từ đệm; giữ dạng nói tắt.
- `translation-jobs`: metadata chi phí ghi thêm dịch vụ transcription đã dùng và tính chi phí audio theo giá của dịch vụ đó.

## Impact

- **Code:** `server/vietsub/transcribe.py` (tách điều phối theo dịch vụ, thêm 3 client HTTP), module mới cho bộ chọn dịch vụ và phân loại lỗi, `pipeline.py` (`_transcribe`), `config.py` (key và thứ tự dịch vụ), `cost.py` + `pricing.yaml` (giá theo phút của từng dịch vụ), `models.py` (`Meta`), `review.py` (hiện dịch vụ đã dùng).
- **Phụ thuộc:** không thêm thư viện. Gọi REST bằng `urllib` của thư viện chuẩn, như lần test benchmark.
- **Cấu hình:** thêm `DEEPGRAM_API_KEY`, `REVAI_ACCESS_TOKEN`, `ASSEMBLYAI_API_KEY` (không tiền tố `VIETSUB_`, như `OPENAI_API_KEY`) và `VIETSUB_TRANSCRIBE_PROVIDERS`. Người dùng tự cập nhật `server/.env.example` (Claude không được đọc/sửa file `.env*`).
- **Dữ liệu:** cache `audio/` thêm file kết quả theo dịch vụ. Cache cũ của whisper vẫn đọc được, không bị chép lại.
- **Tài liệu:** `server/README.md`, bối cảnh trong `openspec/config.yaml` ("transcription dùng OpenAI API"), và `docs/eval-notes.md` (ghi kết quả benchmark).

## Out of scope

- Gợi ý thuật ngữ cho dịch vụ transcription (`keyterm` của Deepgram, custom vocabulary của Rev.ai, `keyterms_prompt` của AssemblyAI).
- Đọc số dư credit trước khi gọi (Deepgram `/balances`, Rev.ai `/account`): chỉ chuyển dịch vụ dựa vào lỗi trả về.
- Chép lại hàng loạt video cũ, hoặc tự chép lại video cũ khi đổi thứ tự dịch vụ.
- Hiện tên dịch vụ trên extension hay dashboard (chỉ ghi vào `meta.json` và `review.md`).
- Chọn dịch vụ theo từng video trên giao diện.
- Transcription thời gian thực (streaming) và các ngôn ngữ ngoài tiếng Anh.
