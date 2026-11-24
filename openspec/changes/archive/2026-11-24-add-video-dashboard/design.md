# Design

## Context

Lý do thay đổi xem ở proposal.md, mục Why. Hiện trạng code liên quan:

- `cache.py`: mỗi video là một thư mục `<cache_dir>/<video_id>/` gồm `meta.json` (model `Meta`: `title`, `duration`, `source`, `cost_usd`, `review_open`…), các file của từng bước và `cues.json` khi đã dịch xong. `VideoCache.stale_from(settings)` tính bước cũ (D75). Hàm này chỉ đọc file và trả `None` khi gặp lỗi.
- `jobs.py`: `JobManager.active_job(video_id)` trả job chưa xong của video, thuộc bất kỳ loại job nào.
- `api.py`: FastAPI chạy trên loopback. CORS chỉ cho origin của extension, các endpoint hiện có đều trả JSON, và server chưa phục vụ trang HTML nào.
- `ids.py`: `is_valid_video_id` kiểm tra ID video YouTube.
- `pyproject.toml`: hatchling đóng gói cả thư mục `vietsub/`, kể cả file không phải `.py` (`prompts/`, `pricing.yaml` đang được đóng gói theo cách này).

Cache thật hiện có 12 video. Trong đó `pz74r-4dGfQ` có `meta.json` nhưng chưa có `cues.json`, tức là đang dở dang.

## Goals / Non-Goals

**Goals:**

- Mỗi giá trị trên dashboard đều lấy từ nơi phần còn lại của server đang dùng: `meta.json`, `VideoCache.stale_from`, `JobManager`. Không tạo nguồn dữ liệu thứ hai có thể lệch.
- Một video có dữ liệu hỏng không làm hỏng cả danh sách.
- Không thêm phụ thuộc Python hay JS.

**Non-Goals:**

- Phân trang hoặc tối ưu cho hàng nghìn video. Số video thực tế chỉ vài chục.
- Ghi thêm trường mới vào `meta.json`. Change này không đổi cấu trúc cache.

## Decisions

### D77. Server tự phục vụ trang dashboard; trang gọi `GET /videos` cùng origin

`GET /dashboard` trả một file HTML tĩnh. JS trong trang gọi `fetch("/videos")`. Vì trang và API cùng origin `http://127.0.0.1:8765`, không cần sửa CORS. Phương án này được chọn ngày 23/11/2026.

- Phương án thay thế: lệnh CLI sinh file HTML tĩnh. Bị loại vì đó chỉ là ảnh chụp tại lúc chạy lệnh, và không biết job nào đang chạy.
- Phương án thay thế: thêm trang vào extension. Bị loại vì phải sửa manifest và popup, và vẫn cần server.

### D78. Module `library.py` quét cache và dựng model `VideoSummary` / `VideoLibrary`

`list_videos(settings, active=...) -> VideoLibrary` làm các bước sau:

1. Duyệt các thư mục con của `cache_dir` có tên hợp lệ theo `is_valid_video_id`.
2. Với mỗi thư mục, đọc `meta.json` bằng `Meta.model_validate`. Nếu file không tồn tại, không phải JSON hoặc sai schema, coi như không có meta, ghi một dòng `log.warning`, rồi đi tiếp.
3. Dựng `VideoSummary`, tính `totals`, rồi xếp theo `updated_at` giảm dần.

`active` là hàm `video_id -> bool`. API truyền vào `lambda v: jobs.active_job(v) is not None`. Nhờ vậy `library.py` không phụ thuộc `JobManager`, và test truyền hàm giả được.

- Phương án thay thế: viết thẳng vào handler trong `api.py`. Bị loại vì logic quét khó test riêng và làm `api.py` dài thêm.
- Phương án thay thế: đọc `meta.json` dạng dict thô, không qua `Meta`. Bị loại vì hai nơi sẽ hiểu meta theo hai cách. `Meta` có giá trị mặc định cho mọi trường, nên meta cũ thiếu trường vẫn đọc được.

### D79. Trạng thái `running` lấy từ `JobManager`, không đoán từ file

Có job chưa xong thì trạng thái là `running`. Nếu không, có `cues.json` thì là `done`, còn lại là `incomplete`. Ưu tiên `running` trước `done`, vì một video đã có kết quả vẫn có thể đang được dịch lại.

- Phương án thay thế: suy trạng thái chỉ từ file, ví dụ "có `source.json` mà chưa có `cues.json`" thì coi là đang chạy. Bị loại vì không phân biệt được job đang chạy với job đã lỗi hoặc server đã tắt giữa chừng.

### D80. `updated_at` là mtime của `cues.json`, nếu không có thì của `meta.json`, cuối cùng là của thư mục

`cues.json` được ghi lại mỗi khi kết quả đổi (dịch, dịch lại câu, reglossary), nên mtime của nó đúng nghĩa "kết quả cập nhật lần cuối". Giá trị trả về là `datetime` có múi giờ máy (`datetime.fromtimestamp(ts).astimezone()`). Pydantic tuần tự hoá thành ISO 8601 kèm độ lệch.

- Phương án thay thế: thêm trường `created_at`/`translated_at` vào `meta.json`. Bị loại vì phải đổi cấu trúc cache, và 12 video cũ không có giá trị này.
- Phương án thay thế: dùng mtime của `meta.json`. Bị loại vì `meta.json` còn được ghi khi bỏ qua mục kiểm tra, nên ngày sẽ nhảy dù bản dịch không đổi.

### D81. `stale_from` dùng lại `VideoCache.stale_from`, đọc prompt một lần cho cả request

Chỉ tính cho video có `cues.json`. Để không đọc lại hai file prompt cho từng video, `library.py` đọc `glossary_prompt_text()` và `translate_prompt_text()` một lần. Muốn vậy, `VideoCache.stale_from` nhận thêm hai tham số tuỳ chọn `glossary_prompt` và `translate_prompt`, rồi chuyển chúng cho `StepKeys`. Mặc định `None`, giữ đúng hành vi hiện tại cho `/subs` và `jobs.py`.

Chi phí mỗi video là băm SHA-256 vài file JSON, cỡ vài trăm KB. Với vài chục video, tổng chỉ vài chục ms, nên không cần cache kết quả.

- Phương án thay thế: không tính `stale_from` trên dashboard. Bị loại vì đã chọn hiển thị cột kết quả cũ.
- Phương án thay thế: lưu `stale_from` vào `meta.json`. Bị loại vì giá trị đổi theo code và cấu hình, nên lưu lại sẽ sai.

### D82. Trang là một file HTML với CSS/JS nội tuyến; lọc và sắp xếp chạy ở trình duyệt

File nằm ở `server/vietsub/static/dashboard.html`. `GET /dashboard` trả nó bằng `FileResponse`, đường dẫn tính từ `Path(__file__).parent`.

- Lọc, sắp xếp và tính dòng tổng khi lọc đều chạy bằng JS trên dữ liệu của một lần gọi `/videos`.
- Mọi chữ lấy từ dữ liệu được gán bằng `textContent` (link thì dùng `href` và `textContent`), không bao giờ dùng `innerHTML`. Như vậy tiêu đề có ký tự HTML vẫn hiện nguyên văn.
- Phản hồi `/dashboard` có header `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self'`. Header này để trình duyệt chặn mọi tài nguyên ngoài (spec "Trang dashboard"), và test tự động kiểm tra được.
- Phản hồi `/dashboard` có thêm `Cache-Control: no-cache`, vì thiếu header này thì trình duyệt tự cache theo `last-modified` và vẫn hiện trang cũ sau khi cập nhật server (gặp khi đo D83). Trình duyệt hỏi lại bằng ETag, nên file không đổi thì server chỉ trả 304.
- Giao diện có màu sáng/tối theo `prefers-color-scheme`. Nhãn nguồn: `manual_subs` → "Tác giả", `auto_captions` → "Tự động", `transcribed` → "Whisper" (rút gọn theo D83; bản đầu là "Phụ đề tác giả"/"Phụ đề tự động").

- Phương án thay thế: sinh HTML phía server bằng chuỗi Python hoặc Jinja2. Bị loại vì phải tự escape (dễ lọt XSS) hoặc phải thêm phụ thuộc Jinja2.
- Phương án thay thế: `app.mount("/static", StaticFiles(...))`. Bị loại vì chỉ có một file, mount cả thư mục là thừa.
- Phương án thay thế: lọc và sắp xếp phía server bằng query param. Bị loại vì với vài chục dòng, làm ở client đơn giản hơn và không cần gọi lại server.

### D83. Bố cục theo độ rộng cửa sổ: bảng đủ cột, bảng gọn, dạng thẻ

Đo ngày 24/11/2026 trên cache thật (13 video), với bản đầu của D82:

- Các cột ngoài tiêu đề chiếm cố định 682px. Ở 1024px, cột tiêu đề chỉ còn 328px và tiêu đề dài xuống 3 dòng.
- Năm cột rộng theo nhãn tiêu đề cột viết hoa chứ không theo dữ liệu. Ví dụ "THỜI LƯỢNG" rộng 75px nhưng "44:42" chỉ 49px.
- "Phụ đề tác giả" xuống 2 dòng khi cửa sổ hẹp hơn khoảng 1280px.
- Dưới 917px bảng phải cuộn ngang, và cột Kiểm tra, Chi phí khuất trước. macOS ẩn thanh cuộn nên người xem không biết còn cột.
- Tiêu đề cột không dính khi cuộn. `.card` có `overflow-x: auto` nên thành vùng cuộn riêng, và `position: sticky` bám theo vùng đó chứ không theo trang ([MDN `position: sticky`](https://developer.mozilla.org/en-US/docs/Web/CSS/position#sticky)).

Trường hợp hay gặp là chia đôi màn hình 13" cạnh YouTube, cửa sổ rộng khoảng 640–760px. Chọn bố cục ba mức ngày 24/11/2026:

| Độ rộng viewport | Bố cục |
|---|---|
| ≥ 1024px | Bảng đủ 8 cột, thu gọn như mô tả bên dưới. |
| 720–1023px | Bảng bỏ cột Nguồn (bố cục cột cuối cùng xem D84), nguồn hiện ở dòng phụ dưới tiêu đề (`<ID> · <nguồn>`). Ngày và giờ tách 2 dòng. Nhãn tiêu đề cột được xuống dòng. |
| < 720px | Mỗi video là một thẻ: tiêu đề (link), dòng phụ ID · nguồn, hàng nhãn (thời lượng, trạng thái, "N kiểm tra", "cũ: <bước>"), chi phí sát phải, thời điểm cập nhật ở cuối. Ô trống ("—", "0") không hiện. Thanh tiêu đề cột ẩn; sắp xếp bằng ô chọn cột cộng nút đảo chiều, dùng chung trạng thái với bảng. |

Thu gọn áp dụng ở mọi mức:

- Ngày trong năm hiện tại hiện `dd/mm HH:MM`, năm khác hiện `dd/mm/yyyy HH:MM`. Di chuột vào thì hiện đầy đủ `dd/mm/yyyy HH:MM`.
- Nhãn nguồn rút gọn: "Tác giả", "Tự động", "Whisper". Tiêu đề cột "Nguồn", hoặc vị trí ở dòng phụ, đã cho biết đây là nguồn.
- "Xong" hiện chữ nhạt, không dùng nhãn màu. Chỉ "Dở dang" và "Đang dịch" dùng nhãn màu, để video cần chú ý nổi lên.
- Đệm ô giảm từ 12px xuống 10px.

Bỏ `overflow-x` trên `.card` để tiêu đề cột dính theo trang. Không còn mức nào cần cuộn ngang: từ 360px trở lên, trang và bảng không được rộng hơn viewport.

Cài đặt: chỉ một DOM bảng. Dưới 720px, CSS chuyển `tr` thành thẻ bằng flex và `order`, nên không render hai lần. Phần chữ chỉ dùng ở dạng thẻ ("kiểm tra", "cũ:") là `span` ẩn ở dạng bảng. Breakpoint dùng `@media` theo viewport.

- Phương án thay thế: giữ bảng ở mọi độ rộng, cột tiêu đề dính bên trái khi cuộn ngang, có bóng mờ ở mép. Bị loại vì khi chia đôi màn hình vẫn phải cuộn ngang mới thấy Kiểm tra và Chi phí.
- Phương án thay thế: chỉ thu gọn cột và sửa lỗi tiêu đề dính. Bị loại vì dưới 900px vẫn phải cuộn ngang.
- Phương án thay thế: render riêng một danh sách thẻ bên cạnh bảng. Bị loại vì phải giữ hai DOM đồng bộ khi lọc và sắp xếp.

### D84. Cột "Tải về" thay chỗ cột trạng thái; trạng thái là chấm màu trước tiêu đề

Yêu cầu ngày 24/11/2026: tải được `.srt` và `.json` của từng video ngay từ dashboard; bỏ cột trạng thái để lấy chỗ cho cột "Tải về"; trạng thái thay bằng chấm tròn màu trước tiêu đề, trong cột tiêu đề.

**Endpoint.** `GET /videos/{video_id}/files/{name}`. `name` chỉ nhận `en.srt`, `vi.srt`, `cues.json` (đúng `EXPORT_FILES` của bản xuất), nên không đọc được file nào khác trong cache.
- Nội dung lấy bằng hàm đọc của bản xuất (`export.file_bytes`, trước là `_file_bytes`). Cache cũ thiếu `.srt` thì hàm sinh lại từ `cues.json` trong bộ nhớ, không ghi gì vào cache. Như vậy file tải về giống hệt file trong thư mục xuất.
- ID sai trả 422. `name` ngoài danh sách, hoặc video chưa có `cues.json`, trả 404. `cues.json` hỏng trả 500 kèm lý do.
- Header `Content-Disposition: attachment` để trình duyệt lưu file thay vì mở. Tên file là `<tiêu đề> [<id>].en.srt`, `… .vi.srt`, `… .cues.json`, với tiêu đề làm sạch bằng `yt_dlp.utils.sanitize_filename`, cùng cách yt-dlp đặt tên theo mẫu mặc định `%(title)s [%(id)s].%(ext)s`. Nhờ vậy, file phụ đề đặt cạnh video tải bằng yt-dlp có cùng phần tên, và VLC tự nhận. Không có tiêu đề thì tên là `<id>.vi.srt`. Tên có ký tự ngoài ASCII thì header gửi `filename*` theo RFC 5987/6266, kèm `filename` ASCII dự phòng.
- Endpoint chỉ đọc, giống `/videos`.
- Mỗi mục của `GET /videos` có thêm `files`: danh sách tên file tải được, bằng `EXPORT_FILES` khi có `cues.json`, ngược lại rỗng. Trang dựa vào trường này để hiện link. Không suy từ `status`, vì video đang dịch lại có thể đã có hoặc chưa có `cues.json`.

**Trang.**
- Bỏ cột "Trạng thái". Trạng thái thành chấm tròn 8px trước tiêu đề: "Xong" xanh lá, "Đang dịch" xanh dương, "Dở dang" đỏ. Chấm có `title` để di chuột hiện chữ, và `role="img"` kèm `aria-label` bằng đúng nhãn trạng thái để trình đọc màn hình đọc được.
- Cột "Tải về" là cột cuối, gồm ba link `EN`, `VI`, `JSON`. Mỗi link có `href` trỏ tới endpoint trên, kèm thuộc tính `download`, và `title` ghi tên file. Video chưa có `cues.json` thì hiện "—".
- Ở dạng thẻ (D83), chấm vẫn đứng trước tiêu đề. Link tải nằm ở hàng cuối của thẻ, dạng `EN.srt · VI.srt · JSON`. Video không có file thì ẩn hàng này.
- Không cần sửa CSP: link cùng origin.

- Phương án thay thế: link tải nằm ở dòng phụ dưới tiêu đề. Chọn cột riêng vì dễ thấy hơn.
- Phương án thay thế: nút ⤓ mở menu chọn file. Bị loại vì phải bấm thêm một lần.
- Phương án thay thế: tên file chỉ gồm ID (`<id>.vi.srt`). Bị loại vì không nhận ra video nếu chỉ nhìn tên, và không khớp tên video tải bằng yt-dlp.
- Phương án thay thế: đặt link tới thư mục xuất (`file://`). Bị loại vì trang `http://` không mở được `file://`, và bản xuất có thể đang tắt.

## Risks / Trade-offs

- [Trang web độc hại dùng DNS rebinding để đọc `/videos`] → Rủi ro này đã có với `/subs` và `/review` từ trước, không phải điểm mới. Dữ liệu lộ ra chỉ là tiêu đề, ID video và chi phí. Change này không giải quyết rủi ro đó; nếu cần thì làm trong một change riêng kiểm tra header `Host`.
- [Một `cues.json` hoặc `meta.json` hỏng làm `stale_from` hay việc đọc meta ném lỗi] → `stale_from` vốn đã nuốt lỗi và trả `None`. Phần đọc meta bọc `try/except` (D78). Có test với meta hỏng.
- [mtime đổi khi copy hoặc khôi phục cache từ bản sao lưu] → Chấp nhận: ngày hiển thị sẽ là ngày copy. Đây là công cụ theo dõi cá nhân, không phải nhật ký kiểm toán.
- [`/videos` chậm khi có nhiều video vì phải băm file] → Hiện có 12 video. Khi số video lên hàng trăm và thấy chậm thì mới thêm cache theo mtime.

## Migration Plan

Không có migration dữ liệu. Sau khi merge, khởi động lại server (`uv run vietsub serve`) rồi mở `http://127.0.0.1:8765/dashboard`. Muốn rollback thì revert commit. Cache không bị đổi nên không phải làm gì thêm.
