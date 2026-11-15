# Tasks

Thứ tự theo phụ thuộc: cấu hình → ghi bản xuất → lệnh `export` → `/health` → popup → tài liệu → nghiệm thu.

Task có bước kiểm tra thủ công trong Chrome chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test: `cd server && uv run pytest`, `cd extension && node --test tests/`

## 1. Cấu hình thư mục xuất (D52)

- [x] 1.1 `config.py`:
  - thêm `export_dir: Path | None = Path("~/Documents/Vietsub")` ở mục "Đường dẫn";
  - validator `mode="before"` đổi chuỗi rỗng hoặc chỉ khoảng trắng thành `None`;
  - `_expand_user` áp cho `export_dir` khi khác `None`.

  `.env.example` thêm `VIETSUB_EXPORT_DIR=~/Documents/Vietsub` kèm chú thích "để trống để tắt". `conftest.py` đặt mặc định `export_dir = tmp_path / "export"`.

  Xác minh: `test_config.py` có các ca:
  - mặc định expand thành `~/Documents/Vietsub` tuyệt đối;
  - `VIETSUB_EXPORT_DIR=""` và `"  "` → `None`;
  - đường dẫn `~/x` được expand.

  `test_env_example_*` vẫn qua (sửa phần so sánh đường dẫn đã expand như `cache_dir`). Toàn bộ `uv run pytest` qua.

## 2. Ghi bản xuất (D53)

- [x] 2.1 Tạo `server/vietsub/export.py` với `export_video(cache, export_dir) -> bool`:
  - ghi nguyên tử `cues.json`, `en.srt`, `vi.srt` từ cache vào `<export_dir>/<video_id>/`;
  - thiếu `.srt` thì sinh lại từ `cues.json` bằng `to_srt`;
  - bắt `OSError` → `log.warning` nêu đường dẫn và lý do, trả `False`.

  Xác minh: `tests/test_export.py` có các ca:
  - ba file giống từng byte bản trong cache;
  - file lạ có sẵn trong thư mục đích còn nguyên (scenario "File khác trong thư mục");
  - đích là một file thường, hoặc thư mục không có quyền ghi → trả `False`, có cảnh báo trong `caplog` nêu đường dẫn, không ném lỗi (scenario "Thư mục xuất không ghi được");
  - cache thiếu `en.srt` → vẫn xuất đủ ba file;
  - không để lại file tạm `.*.tmp` trong thư mục đích.
- [x] 2.2 `write_outputs` nhận `export_dir`, gọi `export_video` sau khi ghi cache xong. Ba nơi gọi (`pipeline.py` ×2, `review_actions.py`) truyền `settings.export_dir`.

  Xác minh: test với pipeline giả có sẵn trong `test_pipeline.py`, reglossary và dịch lại trong `test_review_actions.py`:
  - sau khi chạy xong, `tmp_path/export/<id>/cues.json` bằng bản trong cache (các scenario "Cấu hình mặc định", "Sửa glossary sau khi dịch", "Dịch lại câu");
  - `export_dir=None` → không có thư mục `export` (scenario "Tắt xuất");
  - `export_dir` không ghi được → job/pipeline vẫn trả kết quả và cache đủ file.

  Toàn bộ `uv run pytest` qua.

## 3. Lệnh `vietsub export` (D54)

- [x] 3.1 `cli.py` thêm lệnh con `export` (`video_ids` nhiều giá trị, `--all`, loại trừ nhau). In "Đã xuất n video vào <đường dẫn>". Trả mã 1 khi việc xuất tắt hoặc có ID lỗi.

  Xác minh: `test_cli.py` có các ca:
  - `--all` với 3 video trong cache → 3 thư mục, in đã xuất 3 video, mã 0 (scenario "Xuất toàn bộ");
  - ID không có trong cache → báo lỗi nêu ID, mã 1, không tạo thư mục (scenario "ID chưa dịch");
  - `export_dir=None` → báo đang tắt kèm tên biến, mã 1, không ghi gì (scenario "Xuất đang tắt");
  - không truyền gì, hoặc vừa ID vừa `--all` → argparse báo lỗi;
  - không có lời gọi mạng (fixture `no_network`).

## 4. `/health` trả thư mục xuất (D55)

- [x] 4.1 `api.py`: `/health` trả `export_dir` (chuỗi tuyệt đối hoặc `null`); cập nhật bảng endpoint ở docstring.

  Xác minh: `test_api.py` có ca mặc định (đường dẫn trong `tmp_path`) và ca `export_dir=None` → `null`. Toàn bộ `uv run pytest` qua.

## 5. Popup (D55, D56)

- [x] 5.1 `popup.html`/`popup.js`: dòng `#export-dir` trong khu Kết nối:
  - "Thư mục xuất: <đường dẫn>" (ellipsis, `title` đầy đủ) hoặc "Thư mục xuất: tắt";
  - ẩn khi `health` lỗi hoặc thiếu trường.

  Xác minh: Chromium chạy `--load-extension` qua Playwright, popup thật:
  - server thật đang chạy → hiện đúng đường dẫn (scenario "Server đang chạy");
  - trỏ server sang cổng không có gì → không có dòng (scenario "Server không chạy").

  Thử tay đạt trên Chrome thật.
- [x] 5.2 `popup.js`: nút "Tải cues.json" trong `card-actions`, chỉ hiện khi `hasSubs && source === "local"`. Bấm thì gửi `getSubs` qua background rồi lưu bằng `<a download="<video_id>.cues.json">`; lỗi thì `setDetail` báo kèm lý do.

  Nếu `<a download>` không chạy được trong popup thì dừng lại xem lại phương án trước khi thêm quyền `downloads` (D56).

  Xác minh: Playwright (popup thật, server thật):
  - bấm nút → bắt được sự kiện download tên `<id>.cues.json`, nội dung `JSON.parse` bằng `GET /subs/<id>`;
  - nạp file đó ở dòng "Đầy đủ" khi server trỏ sang cổng chết → phụ đề và khung thuật ngữ hiện (scenario "Tải rồi nạp ở máy khác");
  - video dùng phụ đề nạp tay → không có nút (scenario "Video dùng phụ đề nạp tay");
  - đổi địa chỉ server sang cổng chết sau khi mở popup rồi bấm → báo lỗi, không có download (scenario "Tải thất bại").

  Thử tay đạt trên Chrome thật.

## 6. Tài liệu

- [x] 6.1 Cập nhật tài liệu:
  - `server/README.md`: bảng biến môi trường thêm `VIETSUB_EXPORT_DIR` (mặc định, cách tắt, gợi ý đặt trong Google Drive/OneDrive), mục lệnh thêm `vietsub export`;
  - `extension/README.md`, mục nạp file phụ đề thủ công: lấy file ở `~/Documents/Vietsub/<video_id>/` hoặc bấm "Tải cues.json", không cần mở `~/.vietsub/cache`; thêm dòng thư mục xuất ở khu Kết nối.

  Xác minh: đọc lại, tên biến, lệnh, nhãn nút khớp code; `rg -n 'EXPORT_DIR' server/README.md server/.env.example` có kết quả.

## 7. Nghiệm thu

- [x] 7.1 Chạy toàn bộ test.

  Xác minh: `cd server && uv run pytest` và `cd extension && node --test tests/` đều qua.
- [x] 7.2 Trên Mac thật:
  - chạy `uv run vietsub export --all` → `~/Documents/Vietsub` có thư mục cho mọi video đã dịch, mở được bằng Finder;
  - sửa một mục glossary từ bảng Kiểm tra → `cues.json` trong thư mục xuất đổi theo;
  - mang một `cues.json` từ thư mục xuất (hoặc tải bằng nút) sang máy Windows, nạp ở dòng "Đầy đủ" → có phụ đề và khung thuật ngữ.

  Xác minh: thử tay đạt.

## Workflow follow-up

- Archive change sau khi hoàn tất các task thủ công.
