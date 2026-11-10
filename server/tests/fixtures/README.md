# Fixtures

Dữ liệu thật lấy bằng yt-dlp, dùng cho unit test parse và ghép câu. Không chứa key hay dữ liệu cá nhân.

| File | Video | Biến thể phụ đề | Loại | Ngày lấy |
|---|---|---|---|---|
| `manual_6FkRvTtUc-o.json3` | [Lec 01. Introduction to Deep Learning](https://www.youtube.com/watch?v=6FkRvTtUc-o) — MIT OpenCourseWare, 1:00:51 | `en-j3PyPqV-e1s` | phụ đề tác giả (`subtitles`), json3 | 2026-11-11 |
| `manual_6FkRvTtUc-o.vtt` | như trên | `en-j3PyPqV-e1s` | phụ đề tác giả, vtt | 2026-11-11 |

Ghi chú (task 1.4):
- Video chỉ có một track phụ đề tác giả, YouTube đặt tên `en-j3PyPqV-e1s` (dạng `en-<id>`), không có
  `en`/`en-US`/`en-GB` → được chọn theo quy tắc "biến thể `en-*` đầu tiên theo chữ cái" (design D2).
  `automatic_captions` có `en`, `en-orig` (không dùng).
- 1342 mảnh; json3 và vtt cho cùng text và thời gian. Ghép theo D4 (mặc định) → 623 câu, ~9.9k từ.
- Có tag âm thanh (`[SQUEAKING]`, `[RUSTLING]`) và nhãn người nói (`SARA BEERY: ...`).
- Lệnh lấy lại:
  `uv run yt-dlp --skip-download --no-playlist --write-subs --sub-langs "en-j3PyPqV-e1s" --sub-format json3 -o 6FkRvTtUc-o "https://www.youtube.com/watch?v=6FkRvTtUc-o"`
