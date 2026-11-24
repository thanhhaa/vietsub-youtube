# Tasks

Các nhóm làm theo thứ tự phụ thuộc: tham số prompt của `stale_from`, rồi `library.py`, rồi `/videos`, rồi trang dashboard, cuối cùng là nghiệm thu.

Task có bước kiểm tra thủ công trên trình duyệt chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test: `cd server && uv run pytest`

## 1. `stale_from` nhận prompt đọc sẵn (D81)

- [x] 1.1 `cache.py`: `VideoCache.stale_from(settings, *, glossary_prompt=None, translate_prompt=None)` chuyển hai tham số này cho `StepKeys`. Mặc định `None`, giữ nguyên hành vi hiện tại.

  Xác minh: thêm vào `test_cache.py` một ca truyền prompt khác prompt thật, và kết quả phải khác so với khi không truyền. Các test `stale_from` hiện có vẫn qua, và toàn bộ `uv run pytest` qua.

## 2. Quét cache thành danh sách video (D78, D79, D80)

- [x] 2.1 Tạo `server/vietsub/library.py` gồm:
  - model pydantic `VideoSummary` (các trường theo spec "Thông tin từng video"), `VideoTotals` (`count`, `duration`, `cost_usd`) và `VideoLibrary` (`videos`, `totals`);
  - hàm `list_videos(settings, *, active: Callable[[str], bool]) -> VideoLibrary`.

  Hàm làm các việc sau:
  - bỏ qua tên thư mục không hợp lệ theo `is_valid_video_id` và bỏ qua file;
  - đọc meta qua `Meta`, gặp lỗi thì `log.warning` rồi dùng meta rỗng;
  - tính `status`: `running`, rồi `done`, rồi `incomplete`;
  - tính `updated_at`: mtime của `cues.json`, nếu không có thì `meta.json`, cuối cùng là thư mục, kèm múi giờ;
  - chỉ tính `review_open`/`stale_from` khi có `cues.json`, prompt đọc một lần;
  - xếp theo `updated_at` giảm dần;
  - `cache_dir` chưa tồn tại thì trả danh sách rỗng.

  Xác minh: `tests/test_library.py` có các ca:
  - thư mục hợp lệ và không hợp lệ (`.tmp`, file lẻ) → chỉ thư mục hợp lệ được liệt kê;
  - video xong có đủ trường và `url` đúng;
  - video thiếu `meta.json` → các trường meta `null`, `cost_usd` 0, `incomplete`;
  - `meta.json` hỏng → không ném lỗi, video khác vẫn đúng;
  - `active` trả `True` → `running`, kể cả khi đã có `cues.json`;
  - video dở dang có `review_open` trong meta → `review_open`/`stale_from` là `null`;
  - đặt mtime bằng `os.utime` → thứ tự mới nhất trước và `updated_at` có tzinfo;
  - totals của ba video theo scenario trong spec;
  - `cache_dir` không tồn tại → rỗng;
  - chụp tên, nội dung, mtime mọi file trước và sau khi gọi → không đổi.

- [x] 2.2 Cũng trong `tests/test_library.py`: dựng cache bằng pipeline giả (như `test_api.py` đang làm), đổi một cấu hình ảnh hưởng bước `sentences`. Kiểm tra `stale_from` trong `list_videos` bằng đúng `VideoCache.stale_from(settings)`.

  Xác minh: test qua, và toàn bộ `uv run pytest` qua.

## 3. Endpoint `GET /videos` (D77, D78)

- [x] 3.1 `api.py`: thêm `GET /videos` với `response_model=VideoLibrary`, gọi `list_videos(settings, active=lambda v: jobs.active_job(v) is not None)`. Cập nhật bảng endpoint trong docstring đầu file.

  Xác minh: `test_api.py` có các ca:
  - cache rỗng → 200, `videos` rỗng, totals bằng 0;
  - một video xong → JSON có đủ trường, `updated_at` là chuỗi ISO 8601 có độ lệch múi giờ;
  - trong lúc `ControlledRunner` đang giữ job của video → `status` là `"running"`, và sau khi `release` → `"done"`;
  - `stale_from` trong `/videos` bằng `stale_from` trong `/subs/{id}` của cùng video;
  - gọi `/videos` không tạo job: `jobs.jobs` vẫn rỗng.

## 4. Trang dashboard (D82)

- [x] 4.1 Tạo `server/vietsub/static/dashboard.html`: một file có CSS/JS nội tuyến, không tải tài nguyên ngoài. Trang gồm:
  - dòng tổng;
  - ô tìm kiếm (không phân biệt hoa thường, theo tiêu đề hoặc ID);
  - bảng gồm các cột cập nhật, tiêu đề, thời lượng, trạng thái, nguồn, kiểm tra, kết quả cũ, chi phí.

  Hiển thị như sau:
  - tiêu đề là link YouTube mở tab mới (`rel="noopener"`), không có tiêu đề thì hiện ID;
  - mọi chữ gán bằng `textContent`;
  - định dạng `m:ss`/`h:mm:ss`, `$0.00`, ngày `dd/mm/yyyy HH:MM`;
  - nhãn nguồn tiếng Việt;
  - nhãn nổi bật cho "Dở dang", "Đang dịch", bước cũ, mục kiểm tra > 0;
  - bấm tiêu đề cột để sắp xếp, bấm lần nữa thì đảo chiều, cột đang xếp có dấu ▲/▼;
  - khi lọc, dòng tổng ghi "x/y video";
  - cache rỗng thì hiện thông báo trống, `/videos` lỗi thì hiện thông báo lỗi;
  - màu sáng/tối theo `prefers-color-scheme`.

- [x] 4.2 `api.py`: thêm `GET /dashboard` trả `FileResponse` của file trên, kèm header `Content-Security-Policy` theo D82. Cập nhật docstring.

  Xác minh: `test_api.py` có các ca:
  - `/dashboard` → 200, `text/html`, có header CSP chứa `default-src 'self'`;
  - nội dung không chứa `http://` hay `https://` ngoài link `https://www.youtube.com/watch?v=`;
  - nội dung không dùng `innerHTML`.

  Thêm một test đóng gói: `uv build` ra wheel có `vietsub/static/dashboard.html`. Cách kiểm: liệt kê wheel bằng `python -m zipfile -l`, hoặc test kiểm tra file tồn tại qua `importlib.resources`.

- [x] 4.3 `server/README.md`: thêm mục "Dashboard" ghi URL `http://127.0.0.1:8765/dashboard`, nêu trang chỉ đọc và cần server đang chạy.

  Xác minh: URL trong README khớp với route và cổng mặc định trong `config.py`.

- [x] 4.4 Bố cục theo độ rộng cửa sổ (D83), sửa `dashboard.html`:
  - thu gọn: ngày `dd/mm HH:MM` trong năm hiện tại, `dd/mm/yyyy HH:MM` cho năm khác, tooltip đầy đủ; nhãn nguồn "Tác giả"/"Tự động"/"Whisper"; "Xong" hiện chữ nhạt; đệm ô 10px;
  - bỏ `overflow-x` trên `.card` để hàng tiêu đề cột dính khi cuộn trang;
  - 720–1023px: ẩn cột Nguồn, hiện `ID · nguồn` dưới tiêu đề, ngày/giờ hai dòng, nhãn tiêu đề cột được xuống dòng;
  - < 720px: dạng thẻ bằng CSS trên cùng DOM, ẩn ô trống, ô chọn sắp xếp + nút đảo chiều dùng chung trạng thái với bảng; ô tìm kiếm rộng hết dòng.

  Xác minh: chạy server với cache giả và cache thật (chỉ đọc), đo bằng Playwright ở 1440, 1280, 1024, 900, 768, 720, 640, 480, 390, 360px:
  - `document.documentElement.scrollWidth` không vượt `innerWidth`, và bảng/thẻ không rộng hơn khung chứa;
  - ở 760px, cột kiểm tra và chi phí nằm trong viewport;
  - ở 1024px, cột tiêu đề rộng hơn bản cũ (328px);
  - cuộn trang 400px ở 1280px thì `th` vẫn có `top` ≥ 0;
  - ở 480px, đổi sắp xếp bằng ô chọn rồi nới ra 1280px thì dấu ▲/▼ đúng cột;
  - các test trong `test_api.py` cho `/dashboard` vẫn qua (không `innerHTML`, không URL ngoài).

  Chụp màn hình ở 1280, 760 và 390px để soát.

- [x] 4.5 Endpoint tải file (D84):
  - `export.py`: đổi `_file_bytes` thành `file_bytes`, cập nhật nơi gọi;
  - `api.py`: `GET /videos/{video_id}/files/{name}` theo D84 (danh sách tên cố định, 422/404/500, `Content-Disposition` có `filename*` UTF-8, tên theo `sanitize_filename` của yt-dlp, `max_chars` lấy từ `settings.cue_max_chars_per_line`); cập nhật docstring.

  Xác minh: `test_api.py` có các ca:
  - tải `en.srt`, `vi.srt`, `cues.json` → 200, nội dung bằng file trong cache, header `attachment` có tên đúng (kể cả ký tự `:` → `：`);
  - video không có tiêu đề → tên `<id>.<name>`;
  - `meta.json`, `source.json`, `..%2Fmeta.json` → 404; ID sai → 422; video chưa có `cues.json` → 404;
  - xoá `en.srt` trong cache → vẫn 200, nội dung bằng bản `export_video` ghi ra, cache vẫn không có `en.srt`;
  - test chỉ đọc trong `test_api.py` (dùng `snapshot` của `test_library.py`): gọi `/videos`, tải mọi file của mọi video, mở `/dashboard`, rồi so tên, md5, mtime trong cache → không đổi, không có job.

- [x] 4.6 Trang dashboard (D84):
  - `library.py`: `VideoSummary.files` (`EXPORT_FILES` khi có `cues.json`, ngược lại rỗng); cập nhật test kiểm tập trường trong `test_library.py`/`test_api.py`;
  - bỏ cột "Trạng thái"; chấm tròn màu trước tiêu đề với `title`, `role="img"`, `aria-label`;
  - cột cuối "Tải về" gồm `EN`, `VI`, `JSON` (thuộc tính `download`, `title` là tên file), video không có `cues.json` hiện "—";
  - dạng thẻ: chấm trước tiêu đề, hàng link tải ở cuối thẻ, ẩn khi không có file.

  Xác minh: đo lại bằng Playwright như 4.4 (không cuộn ngang ở 360–1440px; ở 760px cột tải về nằm trong viewport); bấm link `VI` trên server thử → file tải về có tên và nội dung đúng; test `/dashboard` trong `test_api.py` vẫn qua. Chụp màn hình ở 1280, 760, 390px để soát.

## 5. Nghiệm thu với cache thật

- [x] 5.1 Chạy `uv run vietsub serve`, mở `http://127.0.0.1:8765/dashboard` trong Chrome, rồi kiểm tra. Số liệu dưới đây là của cache ngày 24/11/2026; nếu cache đổi thì tính lại từ `~/.vietsub/cache`.
  - số dòng bằng số thư mục video trong cache (24/11: 13), mới nhất ở trên theo mtime của `cues.json`;
  - thời lượng, chi phí, nguồn và số mục kiểm tra của từng dòng khớp `meta.json`; dòng tổng khớp tổng của mọi `meta.json` (24/11: 13 video, 6:40:34, $2.53);
  - cột kết quả cũ của từng video bằng `stale_from` của `GET /subs/{id}` (24/11: 6 video `sentences`, 7 video "—");
  - chấm trạng thái đúng màu, di chuột hiện nhãn (24/11: cả 13 video "Xong", chấm xanh lá; màu đỏ của "Dở dang" đã kiểm ở 4.6 bằng cache giả);
  - tải `EN`, `VI`, `JSON` của một video → tên `<tiêu đề> [<id>].<file>`, nội dung khớp file cùng tên trong thư mục xuất;
  - tìm "lec" → số dòng bằng số tiêu đề chứa "lec" (không phân biệt hoa thường), dòng tổng ghi "x/y video" (24/11: "3/13 video");
  - bấm cột chi phí hai lần thì đảo chiều;
  - thu cửa sổ xuống khoảng 760px rồi 400px: không có thanh cuộn ngang, ở 400px hiện dạng thẻ;
  - tab Network chỉ có request tới `127.0.0.1:8765`;
  - so `md5` và mtime các file trong `~/.vietsub/cache` trước và sau khi mở trang và tải file → không đổi.

  Chụp màn hình để soát. Chỉ đánh dấu xong sau khi thử tay đạt.

## Workflow follow-up

- Archive change sau khi hoàn tất task 5.1, tạo main spec `video-dashboard`.
- Change `align-cue-timing` (PR #5 đã merge) vẫn chưa archive; nên archive trước hoặc cùng đợt.
