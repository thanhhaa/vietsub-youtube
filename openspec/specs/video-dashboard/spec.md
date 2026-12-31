# video-dashboard Specification

## Purpose

Cho người dùng xem nhanh mọi video đã vietsub trong cache của server: tiêu đề, trạng thái, nguồn transcript, chi phí, mục kiểm tra còn mở và kết quả cũ. Xem qua một endpoint JSON và một trang dashboard chỉ đọc chạy trên server local.

## Requirements

### Requirement: Danh sách video trong cache
`GET /videos` SHALL trả JSON gồm `videos` và `totals`. `videos` có đúng một mục cho mỗi thư mục con của thư mục cache có tên là ID video YouTube hợp lệ; thư mục khác và file bị bỏ qua. Danh sách xếp theo thời điểm cập nhật, mới nhất trước. Thư mục cache chưa tồn tại thì trả danh sách rỗng, không lỗi.

#### Scenario: Cache có nhiều video
- **WHEN** thư mục cache có các thư mục `abc123def45`, `xyz987uvw65` và một thư mục `.tmp`
- **THEN** `GET /videos` trả 200 với `videos` có đúng hai mục `abc123def45` và `xyz987uvw65`

#### Scenario: Thứ tự mới nhất trước
- **WHEN** video `abc123def45` cập nhật ngày 20/11 và `xyz987uvw65` cập nhật ngày 22/11
- **THEN** mục `xyz987uvw65` đứng trước `abc123def45` trong `videos`

#### Scenario: Chưa có cache
- **WHEN** thư mục cache chưa tồn tại
- **THEN** `GET /videos` trả 200 với `videos` rỗng, `totals.count` bằng 0, tổng thời lượng và tổng chi phí bằng 0

### Requirement: Thông tin từng video
Mỗi mục trong `videos` SHALL có: `video_id`; `url` (`https://www.youtube.com/watch?v=<video_id>`); `title`; `duration` (giây); `updated_at` (ISO 8601 có múi giờ); `status`; `source`; `cost_usd`; `review_open`; `stale_from`; `files` (tên các file tải được qua `GET /videos/{video_id}/files/{name}`: `["en.srt", "vi.srt", "cues.json"]` khi có `cues.json`, thêm `"vi.ogg"` khi có file giọng còn khớp bản dịch, ngược lại rỗng). Trường không có dữ liệu thì là `null`, riêng `cost_usd` mặc định 0.

#### Scenario: Video đã dịch xong
- **WHEN** video `abc123def45` có `meta.json` với tiêu đề "Intro to LLMs", thời lượng 3588 giây, nguồn `transcribed`, chi phí 0.546765, 95 mục kiểm tra còn mở, và có `cues.json`
- **THEN** mục của video có `title` "Intro to LLMs", `duration` 3588, `source` "transcribed", `cost_usd` 0.546765, `review_open` 95, `status` "done", `url` "https://www.youtube.com/watch?v=abc123def45"

#### Scenario: Video thiếu meta.json
- **WHEN** thư mục `abc123def45` chỉ có thư mục `audio/`
- **THEN** mục của video có `title`, `duration`, `source` là `null`, `cost_usd` là 0 và `status` là "incomplete"

#### Scenario: meta.json hỏng
- **WHEN** `meta.json` của `abc123def45` không phải JSON hợp lệ
- **THEN** `GET /videos` vẫn trả 200; mục của video có các trường lấy từ meta là `null`, và các video khác không bị ảnh hưởng

#### Scenario: Có file giọng
- **WHEN** video `abc123def45` có `cues.json` và file giọng còn khớp bản dịch
- **THEN** mục của video có `files` là `["en.srt", "vi.srt", "cues.json", "vi.ogg"]`

### Requirement: Trạng thái video
`status` SHALL là `"running"` khi server đang có job dịch hoặc dịch lại chưa xong (đang chờ hoặc đang chạy) cho video đó. Job tạo file giọng không tính. Nếu không có job như vậy, `status` là `"done"` khi cache có `cues.json`, ngược lại là `"incomplete"`.

#### Scenario: Job đang chạy
- **WHEN** video `abc123def45` đã có `cues.json` và đang có job dịch lại chưa xong
- **THEN** `status` của video là "running"

#### Scenario: Dịch dở rồi dừng
- **WHEN** video `abc123def45` có `meta.json` và `source.json` nhưng không có `cues.json`, và không có job nào
- **THEN** `status` của video là "incomplete"

#### Scenario: Đang tạo file giọng
- **WHEN** video `abc123def45` có `cues.json` và đang tạo file giọng
- **THEN** `status` của video là "done"

### Requirement: Thời điểm cập nhật
`updated_at` SHALL là thời điểm sửa đổi của `cues.json`. Nếu không có `cues.json` thì lấy của `meta.json`, nếu cũng không có thì lấy của thư mục video.

#### Scenario: Video đã dịch xong
- **WHEN** `cues.json` của video được ghi lúc 2026-11-22 00:48 giờ máy
- **THEN** `updated_at` biểu diễn đúng thời điểm đó, kèm độ lệch múi giờ

### Requirement: Mục kiểm tra và kết quả cũ
Với video có `cues.json`, `review_open` SHALL lấy từ meta. `stale_from` SHALL là bước sớm nhất có kết quả không còn khớp code và cấu hình hiện tại, cùng giá trị với `stale_from` của `GET /subs/{video_id}`; tất cả còn mới thì là `null`. Với video không có `cues.json`, cả hai trường đều là `null`.

#### Scenario: Kết quả cũ sau khi đổi thuật toán
- **WHEN** `GET /subs/abc123def45` trả `stale_from` là "sentences"
- **THEN** mục `abc123def45` trong `GET /videos` cũng có `stale_from` là "sentences"

#### Scenario: Video dở dang
- **WHEN** video `abc123def45` không có `cues.json` nhưng `meta.json` có `review_open` bằng 3
- **THEN** mục của video có `review_open` và `stale_from` đều là `null`

### Requirement: Số liệu tổng
`totals` SHALL có `count` (số video), `duration` (tổng `duration` đã biết, tính bằng giây) và `cost_usd` (tổng chi phí của mọi video, kể cả video dở dang).

#### Scenario: Tổng của ba video
- **WHEN** cache có ba video: thời lượng 600, 900 và không rõ; chi phí 0.1, 0.2 và 0.05
- **THEN** `totals` có `count` 3, `duration` 1500, `cost_usd` 0.35 (sai số làm tròn số thực không quá 1e-9)

### Requirement: Chỉ đọc
`GET /videos`, `GET /videos/{video_id}/files/{name}` và `GET /dashboard` MUST NOT tạo, sửa hay xoá file nào trong thư mục cache, MUST NOT tạo job và MUST NOT gọi dịch vụ bên ngoài nào.

#### Scenario: Gọi danh sách không đổi cache
- **WHEN** gọi `GET /videos` và tải cả ba file của mọi video, với một cache có video đã dịch, video dở dang và video thiếu `.srt`
- **THEN** tên, nội dung và thời điểm sửa đổi của mọi file trong thư mục cache giữ nguyên, và server không có job nào

### Requirement: Trang dashboard
`GET /dashboard` SHALL trả một trang HTML (`text/html`), lấy dữ liệu từ `GET /videos` cùng server. Trừ ảnh thumbnail, trang MUST NOT tải tài nguyên nào từ máy khác (script, font, ảnh, stylesheet). Mỗi video là một dòng của bảng, hoặc một thẻ khi cửa sổ hẹp, gồm: thời điểm cập nhật, trạng thái (chấm màu trước tiêu đề), tiêu đề, thời lượng, nguồn transcript, số mục kiểm tra còn mở, kết quả cũ, chi phí và link tải file phụ đề. Trang MUST NOT có cột trạng thái riêng.

#### Scenario: Mở dashboard
- **WHEN** server đang chạy và người dùng mở `http://127.0.0.1:8765/dashboard`
- **THEN** trang hiện một dòng cho mỗi video trong cache, video cập nhật mới nhất ở trên cùng

#### Scenario: Không tải tài nguyên ngoài
- **WHEN** mở dashboard với tab Network của DevTools
- **THEN** mọi request đều tới `127.0.0.1:8765`, trừ request ảnh thumbnail tới `https://i.ytimg.com`

#### Scenario: Cache rỗng
- **WHEN** cache chưa có video nào và người dùng mở dashboard
- **THEN** trang hiện thông báo chưa có video nào thay vì bảng rỗng

#### Scenario: Server không trả được danh sách
- **WHEN** trang đã tải nhưng request `GET /videos` thất bại
- **THEN** trang hiện thông báo lỗi kèm mã lỗi HTTP hoặc lý do, không để trống trang

### Requirement: Ảnh thumbnail của video
Mỗi video trên dashboard SHALL có ảnh thumbnail tỉ lệ 16:9 của YouTube đứng trước tiêu đề, ở mọi bố cục. Bấm ảnh mở video trên YouTube trong tab mới. Không có ảnh hoặc ảnh không tải được thì chỗ đó SHALL là khung trống cùng kích thước. Request ảnh MUST NOT kèm địa chỉ của dashboard, và ảnh ở xa vùng đang xem MUST NOT được tải trước khi người dùng cuộn tới gần.

#### Scenario: Video có ảnh
- **WHEN** mở dashboard có video `abc123def45` và YouTube có ảnh của video này
- **THEN** dòng của video có ảnh đứng trước tiêu đề, và bấm ảnh mở `https://www.youtube.com/watch?v=abc123def45` trong tab mới

#### Scenario: Video không còn ảnh
- **WHEN** YouTube không có ảnh cho video, hoặc máy không truy cập được máy chủ ảnh
- **THEN** dòng của video có khung trống cùng kích thước, tiêu đề và các cột khác hiện bình thường

#### Scenario: Danh sách dài
- **WHEN** dashboard có 200 video và người dùng chưa cuộn trang
- **THEN** ảnh của các video ở cuối danh sách chưa được tải

#### Scenario: Không lộ địa chỉ dashboard
- **WHEN** trình duyệt tải ảnh từ dashboard cloud
- **THEN** request ảnh không có header `Referer`

### Requirement: Hiển thị dữ liệu video
Tiêu đề SHALL là link mở video trên YouTube trong tab mới; video không có tiêu đề thì hiện ID. Tiêu đề MUST hiện đúng nguyên văn dưới dạng chữ, không được hiểu như HTML. Thời lượng hiện dạng `m:ss` hoặc `h:mm:ss`. Chi phí hiện dạng USD, hai chữ số thập phân; video có file giọng tải được thì ghi thêm chi phí tạo giọng sau dấu `+`. Nguồn transcript hiện bằng nhãn tiếng Việt. Thời điểm cập nhật hiện dạng `dd/mm HH:MM` nếu thuộc năm hiện tại, ngược lại `dd/mm/yyyy HH:MM`.

#### Scenario: Tiêu đề và link
- **WHEN** video `abc123def45` có tiêu đề "Intro to LLMs"
- **THEN** dòng của video có link "Intro to LLMs" trỏ tới `https://www.youtube.com/watch?v=abc123def45`, mở trong tab mới

#### Scenario: Tiêu đề chứa ký tự HTML
- **WHEN** tiêu đề video là `<b>Hi</b> & "you"`
- **THEN** trang hiện đúng chuỗi `<b>Hi</b> & "you"`, không có chữ in đậm

#### Scenario: Định dạng số
- **WHEN** video dài 4774 giây, chi phí 0.256697
- **THEN** dòng của video hiện thời lượng "1:19:34" và chi phí "$0.26"

#### Scenario: Ngày cập nhật
- **WHEN** năm hiện tại là 2026, một video cập nhật lúc 14/11/2026 01:46 và một video lúc 30/12/2025 09:05
- **THEN** hai dòng lần lượt hiện "14/11 01:46" và "30/12/2025 09:05"

#### Scenario: Chi phí của video có audio
- **WHEN** video chi phí dịch 0.15, có file giọng tải được và đã gửi 22.027 ký tự tới dịch vụ đọc với giá 30 USD mỗi 1 triệu ký tự
- **THEN** dòng của video hiện chi phí "$0.15 + $0.66"

#### Scenario: Đã nghe Voice sub nhưng chưa tạo file giọng
- **WHEN** video chi phí dịch 0.15, đã tốn phí nghe Voice sub nhưng chưa có file giọng
- **THEN** dòng của video hiện chi phí "$0.15"

### Requirement: Đánh dấu video cần chú ý
Trạng thái SHALL hiện bằng chấm tròn màu đứng trước tiêu đề, trong cùng ô tiêu đề: "done" màu xanh lá (nhãn "Xong"), "running" màu xanh dương (nhãn "Đang dịch"), "incomplete" màu đỏ (nhãn "Dở dang"). Chấm MUST có nhãn chữ tương ứng khi di chuột (`title`) và cho trình đọc màn hình (`aria-label`). Trang SHALL đánh dấu nổi bật thêm: video có `stale_from` khác `null` (nêu tên bước cũ) và video có `review_open` lớn hơn 0.

#### Scenario: Video có kết quả cũ
- **WHEN** video có `stale_from` là "sentences"
- **THEN** cột kết quả cũ của dòng đó hiện nhãn nổi bật có chữ "sentences"

#### Scenario: Video dở dang
- **WHEN** video có `status` "incomplete"
- **THEN** trước tiêu đề của video có chấm màu đỏ, khác màu chấm của video đã xong; di chuột vào chấm hiện "Dở dang"

#### Scenario: Video đang dịch
- **WHEN** video có `status` "running"
- **THEN** trước tiêu đề có chấm màu xanh dương với nhãn "Đang dịch"

### Requirement: Dòng tổng và tìm kiếm
Trang SHALL có dòng tổng (số video, tổng thời lượng, tổng chi phí) và ô tìm kiếm lọc dòng theo tiêu đề hoặc ID, không phân biệt hoa thường. Khi đang lọc, dòng tổng tính trên các video đang hiện và ghi rõ số video đang hiện trên tổng số video. Chi phí tạo giọng đang hiện ở các dòng được cộng riêng và ghi sau dấu `+`.

#### Scenario: Lọc theo từ khoá
- **WHEN** cache có 12 video, 2 video có "lec" trong tiêu đề (không phân biệt hoa thường), và người dùng gõ "lec"
- **THEN** bảng chỉ còn 2 dòng đó, dòng tổng ghi "2/12 video" cùng tổng thời lượng và chi phí của 2 video

#### Scenario: Lọc theo ID
- **WHEN** người dùng gõ "29RNfx"
- **THEN** bảng chỉ còn video `29RNfxge9ws`

### Requirement: Sắp xếp theo cột
Bấm vào tiêu đề cột thời điểm cập nhật, tiêu đề, thời lượng, mục kiểm tra hoặc chi phí SHALL xếp lại bảng theo cột đó. Bấm lần nữa vào cùng cột thì đảo chiều. Cột đang dùng để xếp có dấu chỉ chiều. Ở dạng thẻ, trang SHALL có ô chọn cột và nút đảo chiều với cùng năm cột, dùng chung trạng thái sắp xếp với bảng. Xếp theo chi phí tính cả chi phí tạo giọng đang hiện.

#### Scenario: Xếp theo chi phí
- **WHEN** người dùng bấm tiêu đề cột chi phí hai lần
- **THEN** lần thứ nhất bảng xếp theo một chiều chi phí, lần thứ hai đảo chiều, và tiêu đề cột chi phí có dấu chỉ chiều hiện tại

#### Scenario: Sắp xếp ở dạng thẻ
- **WHEN** cửa sổ rộng 480px và người dùng chọn "Chi phí" trong ô sắp xếp rồi bấm nút đảo chiều
- **THEN** các thẻ xếp theo chi phí, rồi đảo chiều; khi nới cửa sổ ra dạng bảng, cột chi phí đang có dấu chỉ chiều tương ứng

### Requirement: Bố cục theo độ rộng cửa sổ
Trang SHALL đổi bố cục theo độ rộng viewport. Từ 1024px trở lên là bảng đủ cột. Từ 720px đến dưới 1024px là bảng không có cột nguồn, nguồn hiện ở dòng phụ dưới tiêu đề. Dưới 720px mỗi video là một thẻ. Ở mọi độ rộng từ 360px trở lên, trang MUST NOT cuộn ngang và mọi thông tin của video MUST nhìn thấy được mà không cần cuộn ngang. Ở dạng bảng, hàng tiêu đề cột SHALL dính ở đầu màn hình khi cuộn trang.

#### Scenario: Chia đôi màn hình
- **WHEN** cửa sổ rộng 760px
- **THEN** trang là bảng không có cột nguồn, cột kiểm tra, chi phí và tải về nằm trong màn hình, nguồn hiện dưới tiêu đề, không có thanh cuộn ngang

#### Scenario: Cửa sổ hẹp
- **WHEN** cửa sổ rộng 390px
- **THEN** mỗi video là một thẻ có ảnh thumbnail, chấm trạng thái, tiêu đề, ID, nguồn, thời lượng, chi phí, thời điểm cập nhật và link tải (nếu có); video có mục kiểm tra hoặc kết quả cũ hiện thêm nhãn tương ứng; không có thanh cuộn ngang

#### Scenario: Tiêu đề cột dính
- **WHEN** cửa sổ rộng 1280px và người dùng cuộn trang xuống quá hàng tiêu đề cột
- **THEN** hàng tiêu đề cột vẫn hiện ở đầu màn hình

### Requirement: Tải file phụ đề
`GET /videos/{video_id}/files/{name}` SHALL trả nội dung file `name` của video, với `name` là một trong `en.srt`, `vi.srt`, `cues.json`, `vi.ogg`, kèm header `Content-Disposition: attachment`. Nội dung file phụ đề MUST giống file cùng tên mà chức năng xuất ghi ra thư mục xuất; cache thiếu `.srt` thì sinh từ `cues.json` mà không ghi vào cache. `video_id` không hợp lệ trả 422; `name` khác các giá trị trên, video chưa có `cues.json`, hoặc file giọng chưa có hay đã cũ, trả 404.

#### Scenario: Tải phụ đề tiếng Việt
- **WHEN** video `abc123def45` có tiêu đề "Intro to LLMs: Part 1" và có `cues.json`, người dùng bấm link `VI`
- **THEN** trình duyệt lưu file `Intro to LLMs： Part 1 [abc123def45].vi.srt` có nội dung giống `vi.srt` của video

#### Scenario: Không đọc được file khác trong cache
- **WHEN** gọi `GET /videos/abc123def45/files/meta.json` hoặc `GET /videos/abc123def45/files/..%2Fx`
- **THEN** server trả 404 và không đọc file đó

#### Scenario: Cache cũ thiếu srt
- **WHEN** video có `cues.json` nhưng không có `en.srt`
- **THEN** `GET /videos/{id}/files/en.srt` trả 200 với nội dung sinh từ `cues.json`, và cache vẫn không có `en.srt`

#### Scenario: Video chưa có phụ đề
- **WHEN** video chưa có `cues.json`
- **THEN** endpoint trả 404 cho cả bốn file

#### Scenario: Tải file giọng
- **WHEN** video `abc123def45` có tiêu đề "Intro to LLMs", có file giọng còn khớp và người dùng bấm link `Audio`
- **THEN** trình duyệt lưu file `Intro to LLMs [abc123def45].vi.ogg`

#### Scenario: File giọng đã cũ
- **WHEN** bản dịch của video đã đổi sau khi tạo file giọng
- **THEN** `GET /videos/{id}/files/vi.ogg` trả 404

### Requirement: Tên file tải về
Tên file trong `Content-Disposition` SHALL là `<tiêu đề> [<video_id>].<name>`, với tiêu đề làm sạch giống cách yt-dlp đặt tên file mặc định, hoặc `<video_id>.<name>` khi video không có tiêu đề. Tên có ký tự ngoài ASCII MUST được gửi bằng `filename*` UTF-8.

#### Scenario: Tiêu đề có ký tự cấm trong tên file
- **WHEN** tiêu đề là "Lec 1: Dot product | MIT" và tải `en.srt` của `PxCxlsl_YwY`
- **THEN** tên file là `Lec 1： Dot product ｜ MIT [PxCxlsl_YwY].en.srt`

#### Scenario: Không có tiêu đề
- **WHEN** video `abc123def45` không có tiêu đề và tải `cues.json`
- **THEN** tên file là `abc123def45.cues.json`

### Requirement: Cột tải về
Với mỗi video đã có `cues.json`, trang SHALL hiện ba link `EN`, `VI`, `JSON` tới `GET /videos/{video_id}/files/{name}` ở cột "Tải về" (dạng bảng) hoặc hàng cuối thẻ (dạng thẻ), và thêm link `Audio` khi video có file giọng còn khớp bản dịch. Video chưa có `cues.json` thì cột hiện "—" và thẻ không có hàng link.

#### Scenario: Video đã dịch
- **WHEN** video `abc123def45` có `cues.json`
- **THEN** dòng của video có link `EN`, `VI`, `JSON` lần lượt trỏ tới `/videos/abc123def45/files/en.srt`, `/videos/abc123def45/files/vi.srt`, `/videos/abc123def45/files/cues.json`

#### Scenario: Video dở dang
- **WHEN** video chưa có `cues.json`
- **THEN** cột "Tải về" của dòng đó hiện "—"

#### Scenario: Có file giọng
- **WHEN** video `abc123def45` có `cues.json` và file giọng còn khớp bản dịch
- **THEN** dòng của video có thêm link `Audio` trỏ tới `/videos/abc123def45/files/vi.ogg`

### Requirement: Chi phí tạo giọng trong danh sách
Mỗi mục trong `videos` SHALL có `voice_cost_usd`: chi phí ước tính của mọi ký tự đã gửi tới dịch vụ đọc cho video, mặc định 0. Số này MUST NOT nằm trong `cost_usd` của video hay của `totals`.

#### Scenario: Video đã tạo giọng
- **WHEN** video có chi phí dịch 0.1 và đã gửi 22.027 ký tự tới dịch vụ đọc với giá 30 USD mỗi 1 triệu ký tự
- **THEN** mục của video có `cost_usd` 0.1 và `voice_cost_usd` 0.66081
