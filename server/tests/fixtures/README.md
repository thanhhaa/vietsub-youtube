# Fixtures

Dữ liệu thật lấy bằng yt-dlp, dùng cho unit test parse và ghép câu. Không chứa key hay dữ liệu cá nhân.

| File | Video | Biến thể phụ đề | Loại | Ngày lấy |
|---|---|---|---|---|
| `manual_6FkRvTtUc-o.json3` | [Lec 01. Introduction to Deep Learning](https://www.youtube.com/watch?v=6FkRvTtUc-o) — MIT OpenCourseWare, 1:00:51 | `en-j3PyPqV-e1s` | phụ đề tác giả (`subtitles`), json3 | 2026-11-11 |
| `manual_6FkRvTtUc-o.vtt` | như trên | `en-j3PyPqV-e1s` | phụ đề tác giả, vtt | 2026-11-11 |
| `auto_zjkBMFhNj_g.json3` | [[1hr Talk] Intro to Large Language Models](https://www.youtube.com/watch?v=zjkBMFhNj_g) — Andrej Karpathy, 59:48 | `en-orig` | phụ đề tự sinh (`automatic_captions`), json3, **cắt còn 10 phút đầu** (564/3408 event) | 2026-11-11 |
| `info_no_subs.json` | **TỰ DỰNG, không phải video thật** — ID `noSubsVid01` không tồn tại | — | metadata với `subtitles` và `automatic_captions` đều rỗng | 2026-11-11 |
| `info_zjkBMFhNj_g.json` | như trên | — | metadata rút gọn: `subtitles` rỗng, `automatic_captions` có `en-orig`/`en` (url thay bằng `fixture://…`) | 2026-11-11 |

Ghi chú (task 1.4):
- Video chỉ có một track phụ đề tác giả, YouTube đặt tên `en-j3PyPqV-e1s` (dạng `en-<id>`), không có
  `en`/`en-US`/`en-GB` → được chọn theo quy tắc "biến thể `en-*` đầu tiên theo chữ cái" (design D2).
  `automatic_captions` có `en`, `en-orig` (không dùng).
- 1342 mảnh; json3 và vtt cho cùng text và thời gian. Ghép theo D4 (mặc định) → 623 câu, ~9.9k từ.
- Có tag âm thanh (`[SQUEAKING]`, `[RUSTLING]`) và nhãn người nói (`SARA BEERY: ...`).
- Lệnh lấy lại:
  `uv run yt-dlp --skip-download --no-playlist --write-subs --sub-langs "en-j3PyPqV-e1s" --sub-format json3 -o 6FkRvTtUc-o "https://www.youtube.com/watch?v=6FkRvTtUc-o"`

Ghi chú (task 6.2) — phụ đề tự sinh khác phụ đề tác giả:
- Event chồng thời gian (hiển thị cuộn 2 dòng): `end` của mảnh k vượt `start` của mảnh k+1 ở hầu hết mảnh;
  xen kẽ event `aAppend` chỉ chứa `"\n"`. Mỗi `seg` có `tOffsetMs` (thời điểm từng từ) và `acAsrConf`.
- Không có dấu câu, chữ thường, có từ đệm ("um") → ghép câu chỉ còn dựa vào giới hạn độ dài.
- Lệnh lấy lại (rồi cắt event có `tStartMs < 600000`):
  `uv run yt-dlp --skip-download --no-playlist --write-auto-subs --sub-langs "en-orig" --sub-format json3 -o auto_zjkBMFhNj_g "https://www.youtube.com/watch?v=zjkBMFhNj_g"`

Ghi chú `info_no_subs.json` (task 6.2): không tìm được video thật nào không có cả phụ đề tự sinh (đã thử ~16 video,
gồm `knb0zqjDeNE` — có phụ đề tự sinh). Với pipeline, trường hợp này chỉ khác ở hai trường phụ đề
rỗng → luôn đi nhánh transcription, kể cả khi `allow_auto_captions` bật; nên fixture tự dựng là đủ cho việc chọn nguồn.

## Dịch vụ transcription (add-transcribe-providers)

`deepgram_29RNfxge9ws_short.json`, `revai_29RNfxge9ws_short.json`, `assemblyai_29RNfxge9ws_short.json`: phản hồi
thật của Deepgram nova-3, Rev.ai machine (verbatim) và AssemblyAI stt-3-7 cho 29RNfxge9ws, lấy từ benchmark
2026-11-26 (`~/.vietsub/benchmark-asr-2026-11-26/`) và cắt còn các từ bắt đầu trong 240–262 s và 312–320 s. Đoạn này
có "kinda", "wanna" (Deepgram, Rev.ai) và từ đệm "Um," (Rev.ai, AssemblyAI). Trường thời lượng giữ nguyên giá trị
gốc của cả video.
