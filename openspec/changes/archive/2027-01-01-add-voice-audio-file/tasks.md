# Tasks

Quy ước: test không gọi Google, R2 hay YouTube thật; key giả không có tiền tố giống key thật. Nhóm 1 xong trước. Sau đó nhóm 2 (server, cloud) và nhóm 3–4
(extension) làm song song được vì không chung file.

## 1. Định dạng file và ghép track

- [x] 1.1 `voice_track.py`: lịch đọc (D189) và khoá nội dung (D191), hàm thuần. Xác minh: test cho câu đủ chỗ, tăng tốc 1,2×, vượt trần, câu không lời, câu cuối; khoá đổi khi đổi chữ hoặc thời gian, không đổi khi đổi trường khác.
- [x] 1.2 Ghép và mã hoá bằng ffmpeg (D188, D190), ghi tệp tạm rồi đổi tên. Xác minh: test với giọng tổng hợp đo độ dài file, đọc lại tag bằng `ffprobe`, đo khoảng lặng đúng mốc (sai số dưới 0,05 giây); ffmpeg lỗi thì không để lại `track.ogg`.
- [x] 1.3 Tạo file mẫu `extension/tests/fixtures/voice-track.ogg` bằng hàm ở 1.2. Xác minh: file dưới 50 KB, `ffprobe` thấy tag có ba câu và ID `abc123def45`.

Bàn giao từ nhóm 1 (`server/vietsub/voice_track.py`):

- Dùng `build_track(cache, on_progress)`, `fresh_track(cache)`, `track_sentences(cache)`, `track_path(cache)`. Module không tự khoá.
- Tag được gắn sau khi mã hoá, bằng `-c copy`, vì mốc lấy từ số mẫu đã ghi thật.
- Thiếu ffmpeg chỉ lộ ra ở bước ghép: job 2.1 cần kiểm tra trước khi gọi dịch vụ đọc.
- Video giả lập 950 câu, 72 phút mất 137 giây để ghép, nên phần 90–100% của thanh tiến độ (D194) có thể đứng lâu.
- File kết thúc khi câu cuối đọc xong, không kéo tới hết video: bộ phát ở 4.1 phải chịu được việc audio hết trước video.
- Tạo lại file mẫu: `cd server && uv run --frozen python -m tests.test_voice_track`.

## 2. Server, dashboard và cloud

- [x] 2.1 Job `voice_track` với worker riêng, thử lại và mã lỗi (D193, D194). Xác minh: test tạo đủ câu, chỉ gửi câu thiếu, hết hạn mức giữa chừng rồi tạo lại, lỗi tạm thời được thử lại, video khác vẫn dịch trong lúc tạo giọng, dịch cùng video trả 409.
- [x] 2.2 `GET`/`POST /subs/{video_id}/voice-track` (D192). Xác minh: test cho mọi `state`, `chars_changed`, `busy`, 404, origin lạ bị 403; log và phản hồi không có key (`test_key_leaks.py`).
- [x] 2.3 `vi.ogg` trong `GET /videos`, endpoint tải file và link `Audio` ở dashboard, sau khi lấy `main` có thumbnail. Xác minh: test cho file còn khớp, đã cũ, chưa có; `GET /videos` không ghi gì vào cache; ảnh chụp dashboard ở 1280, 760, 390px không cuộn ngang.
- [x] 2.4 Đẩy `vi.ogg` lên R2 sau job và trong `vietsub push`; Worker nhận `vi.ogg` (D195). Xác minh: `test_cloud.py`, `cloud/tests` cho thứ tự ghi, lỗi mạng chỉ cảnh báo, file cũ không vào danh sách. Đẩy thử file khoảng 17 MB lên R2 thật cần người dùng đồng ý trước.
- [x] 2.5 `server/README.md`, `cloud/README.md`: tạo, tải, chi phí, dung lượng, "cần cho file giọng: `GOOGLE_TTS_API_KEY`". Xác minh: đọc lại, không có đường dẫn máy.

Bàn giao từ nhóm 2:

- Đẩy file giả 17 MB lên R2 thật bằng `R2Store` ngày 2026-12-31: 3,1 giây (5,4 MB/s), không chạm giới hạn chờ 10 giây. Object thử:
  `test/voice-upload-17mb.ogg`, Worker không đọc được, cần xoá tay trong trang quản lý R2.
- `stage` của job: `voice` (0–90%), `track` (90–100%), `done`. `code` là `null` khi lỗi không đến từ dịch vụ đọc (ffmpeg, phụ đề).
- `POST /subs/{id}/voice-track` trả `{job_id, status}`; 409 trả `{error: "chars_changed" | "busy", message}`; 404 trả `{detail}`, server cũ có
  `detail` là "Not Found".
- Mọi 409 do video đang bận (`/jobs`, `retranslate`, `review/ignore`) giờ cùng dạng `{error: "busy", message}`.
- Job kiểm lại `confirmed_chars` lúc bắt đầu chạy; vượt thì job lỗi với `code` là `null` và không gửi gì.

## 3. Extension: nạp và lưu file

- [x] 3.1 `voice-file.js`: đọc tag từ Ogg, kể cả tag nằm trên nhiều trang, và kiểm ID video, phiên bản, mốc câu. Xác minh: test với file mẫu của 1.3, file cắt cụt, `.ogg` không có tag, video khác, `v` khác 1.
- [x] 3.2 Lưu IndexedDB và chuyển mảnh qua service worker (D196, D197); sửa `manifest.test.js` chỉ cho phép module này. Xác minh: test ghép mảnh đúng từng byte với kho giả, hết chỗ thì bản cũ còn nguyên.
- [x] 3.3 Dòng "Giọng Việt" trong popup (D200). Xác minh: chạy extension trong Chromium: chọn, đóng mở popup, áp dụng cùng `cues.json`, từ chối file video khác, gỡ riêng.
- [x] 3.4 Tạo file từ popup: chi phí, xác nhận, tiến độ, lỗi; thêm hai hàm vào `api.js`. Xác minh: `test_extension_contract.py` có hai request mới; thử popup với server giả cho mọi trạng thái, và server cũ trả 404.

Bàn giao từ nhóm 3 (`extension/voice-file.js`, `extension/popup-voice.js`):

- Content script gọi `VietsubVoiceFile.receiveVoiceFile({send, videoId, signal})` → `{blob, segments, duration, savedAt}`. Mã lỗi:
  `voice_file_missing`, `voice_file_unreadable`, `voice_file_changed` (file bị thay giữa chừng), `aborted`, `extension`.
- Còn phải thêm `voice-file.js` vào `manifest.json`. Không gọi `createVoiceStore` trong content script: ở đó là IndexedDB của trang YouTube.
- Nghe `storage.onChanged` của `voice:<id>` để biết file vừa được áp dụng, thay hoặc gỡ; metadata luôn được ghi sau file và xoá trước file.
- Đã chạy popup thật trên Chromium: file 14 MB, 950 câu còn nguyên sau khi khởi động lại, chuyển qua service worker đúng từng byte trong 0,7 giây.
- Tab "Phụ đề" cuộn được trong khung 600px của Chrome (trước đây phần cuối cột phải bị cắt), và tự cuộn tới nút "Áp dụng" khi vừa có nháp.
- `voice-sub.js` export thêm `describeError` để popup dùng chung câu lỗi.
- Câu `#card-voice-note` trong popup vẫn là câu cũ, sửa ở 4.2.

## 4. Extension: phát từ file

- [x] 4.1 Tách phần âm lượng dùng chung và viết `voice-track.js` (D198). Xác minh: `voice-sub.test.js` xanh mà không sửa kỳ vọng; test mới cho phát, dừng, tua giữa câu, đổi tốc độ, lệch quá 0,25 giây, quảng cáo, khoảng lặng dài và ngắn, tắt giữa câu.
- [x] 4.2 `content.js` chọn bộ phát (D199), nút "Voice sub" khi có file giọng, phím S dùng mốc câu trong file, popup đổi câu giải thích. Xác minh: test, và chạy trên YouTube thật với server tắt: nghe được, tua, 1,5×, gỡ file giữa chừng.
- [x] 4.3 `extension/README.md` và `README.md`: cách nạp file giọng, giới hạn so với phát từ server. Xác minh: làm theo từng bước trong README trên một profile Chrome mới.

Bàn giao từ nhóm 4 (`extension/voice-track.js`, `extension/voice-duck.js`):

- Đo trên YouTube thật bằng Chrome for Testing, địa chỉ server không có ai nghe: lệch tối đa 0,068 giây ở 1×, 0,021 giây ở 1,5×; tua giữa câu, dừng,
  giảm tiếng gốc và gỡ file giữa chừng đều đúng.
- `GET /jobs/{id}` không trả `job_id`: popup phải giữ ID từ lần tạo. Test giả trong `popup-voice.test.js` trả đúng dạng này.
- Phím S vẫn cần phụ đề đang bật, theo spec `playback-shortcuts`; video chỉ có file giọng thì S không có tác dụng.
- Quảng cáo, mạng chậm và đổi phần tử video mới có test với media giả.

## 5. Kiểm tra chung

- [x] 5.1 `scripts/test-all.sh` và test trong `cloud/`. Xác minh: mọi phần xanh.
- [x] 5.2 Thử trọn luồng trên Chrome thật với video đã đủ giọng trong cache (không tốn phí): tạo file → tải từ dashboard → nạp trên profile không có server → nghe 5 phút. Xác minh: độ lệch đo được dưới 0,3 giây, không có request tới server.
- [x] 5.3 Tạo file cho một video còn thiếu giọng bằng Google thật. Cần người dùng đồng ý chi phí trước. Xác minh: số ký tự tăng đúng bằng số đã xác nhận.

Kết quả 5.2 đo ngày 2026-12-31 (Chrome for Testing, YouTube thật, đã tắt tiếng): tạo từ popup không tốn phí, tải ở dashboard, nạp trên profile mới,
phát 300 giây trong đó 60 giây tab ẩn: lệch tối đa 0,155 giây, không lần nào phải đặt lại vị trí, không có request tới server khi phát. Nghe
bằng tai trên Chrome thật cùng ngày: đạt.

Kết quả 5.3 ngày 2026-12-31 (`Ib5GBkD555M`, Google thật, đồng bộ R2 tắt): xác nhận 858 ký tự ($0.02574) cho 22/298 câu còn thiếu; `usage.json` tăng từ
21.169 lên 22.027, đúng 858; thêm đúng 22 file giọng, 276 file cũ không đổi. Đọc mất khoảng 6 giây, ghép 43 giây, file 4,4 MB dài 18:55. Lần chạy trước đó
khi chưa có key dừng ngay với `no_key`, không gửi gì và không để lại file.

Kết quả review ngày 2026-12-31:

- Sửa: job dịch và job giọng chạy song song có thể ghi đè `index.json` mới bằng bản cũ hơn; `sync_index` giờ có khoá, kèm test.
- Bổ sung delta cho `translation-jobs`, `video-dashboard` ("Trạng thái video") và `voice-sub` (tua, dừng chờ, hiện chi phí).
- Chromium headless, trang YouTube giả, server tắt: chọn và áp dụng `cues.json` cùng file giọng; nút "Voice sub" hiện mà không tải lại trang; tiếng gốc
  giảm đúng các đoạn có giọng; file của video khác bị từ chối; gỡ riêng file giọng thì phụ đề còn nguyên. Dashboard ở 1280, 760, 390px không cuộn ngang.
- Sửa: `GET /subs/{id}/voice-track` trả `last_error`, nên mở lại popup vẫn thấy lý do job lỗi (D201).
- Sửa: danh sách cloud chỉ nêu `vi.ogg` khi đã đẩy đúng bản hiện tại (D202). File đã đẩy trước thay đổi này cần chạy `vietsub push <id>` một lần.
- Sau merge: đổi nhãn link thành `Audio`; dashboard ghi thêm chi phí tạo giọng (D203).

## Workflow follow-up

- Deploy lại Worker, rồi tải `vi.ogg` từ dashboard cloud.
- Archive sau khi PR được merge.
