# Design

## Context

Voice sub tạo giọng từng câu, lưu ở `<cache_dir>/<video_id>/voice/<sha256>.ogg` (D153–D156). Extension phát từng câu, tăng tốc tối đa 1,3× và
dừng video khi trễ quá 1 giây (D157, D158). Phụ đề nạp tay nằm trong `chrome.storage.local`, giới hạn khoảng 10 MB.

Số đo ngày 2026-12-31, dùng giọng có sẵn của một video 17,5 phút (227 câu, 19,3 phút giọng), không gọi Google:

- Ghép track với trần 1,3×: 7 câu trễ quá 1 giây, nhiều nhất 2,02 giây. Trần 1,2×: 47 câu, nhiều nhất 5,34 giây.
- Điểm PESQ (tối đa khoảng 4,6; 10 đoạn 10 giây) và dung lượng: Opus 24k 4,45 / 3,1 MB; **Opus 32k 4,52 / 4,1 MB**; Opus 48k 4,58 / 6,1 MB;
  AAC 32k 3,54 / 4,2 MB; AAC 48k 4,27 / 6,2 MB; AAC 64k 4,47 / 8,2 MB.
- Mã hoá mất 14–17 giây cho cả hai định dạng. Trên Chrome, tua mất vài ms và vị trí phát đúng như nhau.
- Tag Ogg 19 KB (950 câu) nằm trên hai trang Ogg: đọc lại đúng bằng JavaScript, Chrome phát và tua bình thường.

Số quyết định của change này: D188–D207 (đã dùng tới D203).

## Goals / Non-Goals

**Goals:**
- Server và extension chỉ phụ thuộc nhau qua định dạng file (D188) và hai endpoint (D192), để làm song song được.
- Không đổi cách Voice sub từ server đang chạy.

**Non-Goals:**
- Chất lượng khớp ngang bản phát từ server: file liền không dừng video được.

## Decisions

### D188: Một file Ogg Opus 32k, mốc câu nằm trong tag
Một kênh, 48 kHz, `libopus` 32k. Tag `VIETSUB` của stream chứa JSON gọn:
`{"v":1,"video_id":"…","segments":[[sid,start,end],…]}`, thời gian tính bằng giây, hai chữ số thập phân, là khoảng có giọng **trong file**, tăng dần,
không chồng nhau. `v` khác 1 → extension báo file do phiên bản khác tạo.
- **Phương án khác: `.m4a` (AAC).** Cần 64k, tức gấp đôi dung lượng, mới gần bằng điểm của Opus 32k. Lợi thế là mở được trên nhiều thiết bị hơn,
  nhưng file này để nạp vào Chrome.
- **Phương án khác: gói zip gồm từng câu.** Giữ được cách dừng video chờ, nhưng không nghe được bằng trình phát thường và phải thêm mã giải nén.
- **Phương án khác: file JSON mốc câu đi kèm.** Người dùng phải tải và nạp hai file cho khớp nhau.

### D189: Lịch đọc tính ở server, trần 1,3×
Đi lần lượt các câu có lời: bắt đầu ở `max(đầu câu, lúc câu trước đọc xong)`; tốc độ là `thời lượng / khoảng trống tới đầu câu có lời kế tiếp`,
kẹp trong 1–1,3; câu cuối đọc ở 1×. Cùng hằng số với `MAX_CATCH_UP` của extension. Hàm thuần, test không cần ffmpeg.
- **Phương án khác: trần 1,5×.** Trễ ít hơn (nhiều nhất 1,2 giây) nhưng nghe nhanh hơn mức đang dùng.
- **Phương án khác: bỏ câu trễ quá 1,5 giây như khi phát từ server.** Mất nội dung trong khi độ trễ đo được chỉ khoảng 2 giây.

### D190: Ghép bằng cách ghi PCM tuần tự vào ffmpeg
Các câu không chồng nhau nên chỉ cần ghi nối tiếp im lặng và giọng (đã qua `atempo` khi tốc độ lớn hơn 1) vào stdin của một tiến trình `ffmpeg`
mã hoá. Vị trí tính bằng số mẫu để không cộng dồn sai số. Ghi ra tệp tạm rồi đổi tên.
- **Phương án khác: trộn cả track trong bộ nhớ.** Video 72 phút cần khoảng 400 MB PCM và thêm thư viện số học.
- **Phương án khác: một lệnh ffmpeg với `adelay`/`amix` cho mọi câu.** Gần 1.000 đầu vào trong một lệnh.

### D191: File cũ nhận ra bằng khoá nội dung
`voice/track.json` ghi `{v, key, bytes, duration}`; `key` là sha256 của phiên bản định dạng, phiên bản
cache giọng từng câu (`CACHE_VERSION` của `voice.py`), giọng, và danh sách `(sid, đầu câu, cuối câu, chữ được đọc)`.
File còn khớp khi `key` tính lại từ `cues.json` bằng `key` đã ghi và `track.ogg` tồn tại. `GET /videos` chỉ tính lại khi có `track.json`.
- **Phương án khác: so thời điểm sửa của `cues.json`.** Bỏ qua một mục kiểm tra hay đồng bộ lại cũng có thể làm file bị coi là cũ.
- **Phương án khác: thêm bước vào pipeline.** Chạy lại từ bước cũ sẽ tự tốn phí tạo giọng.

### D192: Hai endpoint, xác nhận bằng số ký tự
Cả hai chỉ nhận extension (`require_extension_origin`, D125):
- `GET /subs/{video_id}/voice-track` → `{state: "none"|"stale"|"ready", missing_chars, cost_usd, sentences, job, last_error}`; `job` là việc tạo file chưa xong của
  video hoặc `null`, `last_error` theo D201. Không gọi mạng.
- `POST /subs/{video_id}/voice-track` `{confirmed_chars}` → `{job_id}`. 409 `chars_changed` khi số ký tự còn thiếu lớn hơn `confirmed_chars`; 409 `busy` khi
  video có việc chưa xong; 404 khi chưa có phụ đề. Thiếu key và lỗi Google báo qua job.

Chrome gửi `Origin` với `POST` nhưng không gửi với `GET` từ service worker của extension, nên `GET` dựa vào header `X-Vietsub-Extension`. Cả hai được thêm
vào test hợp đồng `test_extension_contract.py`.
- **Phương án khác: `POST` không tham số.** Bản dịch đổi giữa lúc xem giá và lúc bấm thì người dùng trả nhiều hơn số đã thấy.

### D193: Job loại `voice_track`, hàng đợi riêng
Dùng `JobStatus` và `GET /jobs/{id}` sẵn có, thêm trường `code` cho mã lỗi của `VoiceError`. Job giọng có worker riêng, để video khác vẫn dịch được trong lúc
tạo giọng. Khoá "mỗi video một việc chưa xong" dùng chung cho mọi loại. Yêu cầu dịch khi video đang tạo file giọng trả 409 `busy`; `GET /videos` không coi
job giọng là "Đang dịch".
- **Phương án khác: chung một hàng đợi.** Video gần 1.000 câu giữ hàng đợi nhiều phút.

### D194: Dùng lại `VoiceService`, ba câu cùng lúc
Job gọi `VoiceService.speak` với tối đa ba luồng, nên dùng chung khoá, cache và cách đếm ký tự với Voice sub đang nghe. `no_key`, `invalid_key`, `api_disabled`,
`no_credit` dừng job ngay. `rate_limit`, `timeout`, `bad_response` được thử lại ba lần, chờ 5, 15 rồi 45 giây; vẫn lỗi thì dừng job. Câu đã tạo vẫn nằm trong
cache. Tiến độ: 0–90% theo số câu, phần còn lại cho ghép và mã hoá.
- **Phương án khác: bỏ câu lỗi và vẫn xuất file.** Người dùng nghe thiếu câu mà không biết.

### D195: Đẩy lên R2 sau khi file xong
Job xong thì đẩy `vi.ogg` rồi ghi lại `index.json`, theo cùng quy tắc "lỗi chỉ ghi cảnh báo" (D88). Đồng bộ sau khi dịch chỉ đẩy ba file phụ đề như trước; danh sách tự
bỏ `vi.ogg` khi file đã cũ hoặc chưa đẩy được (D202). `vietsub push` đẩy thêm file còn khớp. Worker thêm `vi.ogg` vào danh sách tên cố định.
- **Phương án khác: không đưa lên cloud.** Máy không chạy server là nơi cần file này nhất.

### D196: Extension lưu file trong IndexedDB, chỉ ở một module
Popup và service worker cùng origin nên cùng đọc được IndexedDB. `voice-file.js` là nơi duy nhất dùng IndexedDB: kho `voice`, khoá `draft` (một bản nháp duy nhất,
như `srtDraft`) và `video:<id>`. `chrome.storage.local["voice:<id>"]` chỉ giữ `{name, sentences, duration, savedAt}` để content script nghe `storage.onChanged`.

`manifest.test.js` hiện cấm mọi file dùng `indexedDB` để bảo đảm không có key trong trình duyệt. Test đổi thành cho phép đúng `voice-file.js`, và thêm kiểm tra module này không
có chuỗi nào liên quan tới key. Yêu cầu "Không lộ khoá API" vẫn giữ nguyên.
- **Phương án khác: `chrome.storage.local` kèm quyền `unlimitedStorage`.** Thêm quyền, và 17 MB phải lưu dạng base64.
- **Phương án khác: IndexedDB của trang YouTube.** Trang web và extension khác chạy trên trang đọc được, và YouTube có thể xoá.

### D197: Chuyển file sang content script theo mảnh
Content script không đọc được IndexedDB của extension. Khi bật Voice sub, nó xin service worker từng mảnh 4 MB dạng base64, ghép thành `Blob` và tạo URL. Nút ở trạng thái
đang chuẩn bị trong lúc đó. Đổi video hay tắt thì bỏ kết quả và thu hồi URL.
- **Phương án khác: `web_accessible_resources` / iframe của extension.** Thêm bề mặt cho trang web truy cập, và phát trong iframe khó đồng bộ với video.

### D198: Bộ phát riêng, cùng giao diện với bộ điều khiển hiện tại
`voice-track.js` có `createTrackController` với các hàm mà `content.js` đang gọi (`setVideo`, `clearVideo`, `toggle`, `tick`, `isHolding`, `speakingStart`,
`pauseForLookup`, `settingsChanged`, `snapshot`). Một phần tử `Audio` chạy theo video: `playbackRate` bằng của video, lệch quá 0,25 giây thì đặt lại
`currentTime`. `isHolding` luôn `false`. Cách đặt và trả âm lượng (D159) tách thành hàm dùng chung thay vì chép lại.
- **Phương án khác: thêm nhánh vào `createController`.** Bộ đó xoay quanh tải từng câu và dừng chờ; hai chế độ trong một hàm khó kiểm thử hơn.

### D199: File giọng đã áp dụng luôn được ưu tiên
Có `voice:<id>` thì dùng bộ phát file, dù phụ đề đến từ đâu hoặc không có. Gỡ file thì quay về Voice sub từ server nếu dùng được.
- **Phương án khác: chỉ dùng file khi phụ đề nạp tay.** Trên máy có server, người dùng nạp file mà không thấy tác dụng gì.

### D200: Bố cục popup
Dòng thứ tư trong khối FILE PHỤ ĐỀ, dưới "Đầy đủ", không chịu quy tắc loại trừ giữa `.srt` và `cues.json`:

    Giọng Việt   Intro to LLMs [abc…].vi.ogg   [×] [Đổi file…]
                 (đang dùng) 227 câu · 00:17:32

"Áp dụng" và "Bỏ chọn" áp cho mọi file đang chờ. Nút × gỡ riêng file giọng, kể cả khi đang dùng; "Gỡ file" vẫn chỉ gỡ phụ đề. Phần tạo file nằm ở thẻ video:
nút "Tạo file giọng Việt" → dòng "10.000 ký tự · ≈ $0.30" với "Tạo" và "Huỷ" → tiến độ → "Đã có file giọng, tải ở dashboard".
- **Phương án khác: tab riêng cho file giọng.** Tách khỏi chỗ nạp phụ đề dù thao tác giống nhau.

### D201: Lỗi của lần tạo gần nhất nằm trong phản hồi `GET`
`last_error` là `{code, message}` khi job `voice_track` gần nhất của video đã lỗi, không thì `null`. Suy từ danh sách job trong bộ nhớ, nên hết khi tạo lại
hoặc khởi động lại server. Popup nêu lý do cạnh nút tạo khi mở lại; bấm nút thì chuyển sang hỏi giá như thường.
- **Phương án khác: trả job lỗi trong `job`.** `job` đang có nghĩa "chưa xong"; popup sẽ phải phân biệt để không theo dõi một job đã dừng.
- **Phương án khác: ghi lỗi xuống cache.** Lỗi cũ sống qua lần khởi động lại, dù nguyên nhân (thiếu key, thiếu ffmpeg) thường đã được sửa lúc đó.

### D202: Danh sách cloud chỉ nêu `vi.ogg` đã đẩy đúng bản
Đẩy xong thì ghi `voice/pushed.json` `{key, target}`: khoá nội dung của D191 và `<account id>/<bucket>`. Xoá file này trước khi gửi, vì lỗi giữa chừng thì không
biết R2 đang giữ bản nào. `index.json` bỏ `vi.ogg` khi khoá đã đẩy khác bản trên máy. File tạo lúc đồng bộ đang tắt cũng chỉ có link sau
`vietsub push <id>`. `GET /videos` không đổi.
- **Phương án khác: đẩy lại `vi.ogg` mỗi lần đồng bộ video.** Tải lên tới 17 MB mỗi lần, và danh sách vẫn sai khi video khác đồng bộ.
- **Phương án khác: hỏi R2 bằng `HEAD`.** Đồng bộ chỉ ghi, không đọc R2 (D87), và phải hỏi cho mọi video ở mỗi lần ghi danh sách.

### D203: Dashboard ghi riêng tiền tạo audio
`GET /videos` thêm `voice_cost_usd`, tính từ `voice/usage.json` theo bảng giá hiện tại; `cost_usd` và `totals` giữ nguyên nghĩa. Trang hiện `$0.15 + $0.66` ở
video có link `Audio` và ở dòng tổng; xếp theo chi phí dùng tổng hai số. Số tiền gồm cả giọng đã đọc khi nghe Voice sub, vì file được ghép từ chính các câu đó.
- **Phương án khác: cộng thẳng vào `cost_usd`.** Không còn thấy tiền dịch là bao nhiêu, và lệch với chi phí trong `meta.json`.
- **Phương án khác: chỉ tính tiền của lần bấm "Tạo".** Video đã nghe hết sẽ ghi $0 dù đã tốn phí đọc.

## Hợp đồng giữa server và extension

Hai phần làm song song dựa trên D188 và D192. File mẫu `extension/tests/fixtures/voice-track.ogg` (vài giây âm thanh tổng hợp, ba câu, ID `abc123def45`) được tạo bằng chính hàm
ghép của server ở nhóm 1 và dùng cho test của cả hai bên.

## Risks / Trade-offs

- [Người dùng tốn phí ngoài ý muốn] → Luôn hiện chi phí trước, server kiểm `confirmed_chars`, câu đã có giọng không gửi lại.
- [Một câu lỗi mãi làm không tạo được file] → Thông báo nêu số thứ tự câu; phần đã tạo không mất.
- [Tải lên R2 lâu với file 17 MB, trong khi thời gian chờ đang là 10 giây] → Thời gian chờ tính cho từng lần đọc/ghi socket chứ không cho cả file; task 2.4 đo với R2 thật.
- [Chrome dọn IndexedDB khi máy gần hết chỗ] → Voice sub báo cần nạp lại file; không ảnh hưởng phụ đề.
- [Giọng trễ tới khoảng 2 giây ở đoạn nói dày] → Nêu trong README; bản phát từ server vẫn có cách dừng chờ.
- [Hai change cùng sửa `dashboard.html`] → `add-dashboard-thumbnails` merge trước, change này lấy `main` mới rồi mới làm task 2.3.

## Migration Plan

Không đổi dữ liệu cũ. Server mới chạy được với extension cũ và ngược lại (extension mới gặp server cũ: `GET` trả 404 thì ẩn nút tạo file). Deploy lại Worker để tải được `vi.ogg` từ cloud. Quay
lại bản cũ thì `voice/track.*` chỉ là file thừa trong cache.
