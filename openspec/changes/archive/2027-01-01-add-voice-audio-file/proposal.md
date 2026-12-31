# Proposal

## Why

Voice sub hiện chỉ nghe được trên máy đang chạy server. Phụ đề đã mang sang máy khác được bằng `cues.json`, còn giọng đọc thì chưa. File giọng
Việt trọn video cho phép tải về từ dashboard rồi nạp vào extension như nạp phụ đề, và nghe mà không cần server.

## What Changes

- **File giọng Việt** `vi.ogg` cho mỗi video: một track liền khớp thời gian video, đọc mọi câu bằng giọng Voice sub đang dùng. File tự mang ID
  video và mốc từng câu.
- **Tạo file từ popup:** nút "Tạo file giọng Việt" nêu số ký tự còn thiếu giọng và chi phí ước tính, chỉ tạo sau khi người dùng xác nhận.
  Câu đã nghe trước đó dùng lại, không trả tiền lần nữa.
- **Dashboard:** link "Audio" ở cột "Tải về" khi video có file còn khớp bản dịch. Cột chi phí ghi thêm tiền tạo giọng của video đó. Dashboard vẫn chỉ đọc.
- **Dashboard cloud:** file giọng được đẩy lên R2 cùng ba file phụ đề khi đồng bộ bật.
- **Extension:** dòng "Giọng Việt" trong khối FILE PHỤ ĐỀ của popup để chọn, áp dụng và gỡ file. File của video khác bị từ chối.
- **Phát từ file:** khi video có file giọng nạp tay, nút "Voice sub" phát file đó, theo đúng tua, dừng, tốc độ và mức giảm tiếng gốc. Không
  gửi request nào tới server.

## Capabilities

### New Capabilities
- `voice-audio-file`: file giọng Việt trọn video — tạo, chi phí, tải về, nạp vào extension và phát theo video.

### Modified Capabilities
- `voice-sub`: nút "Voice sub" có cả khi video dùng file giọng nạp tay; cách tua, dừng chờ và hiện chi phí của giọng từ server không áp cho file.
- `translation-jobs`: thêm loại job `voice_track` và mã lỗi; yêu cầu dịch bị từ chối khi video đang tạo file giọng.
- `video-dashboard`: `files`, endpoint tải file và cột "Tải về" có thêm file giọng; đang tạo file giọng không phải "Đang dịch".
- `cloud-dashboard`: đồng bộ, lệnh `vietsub push` và Worker có thêm file giọng.

## Ngoài phạm vi

- Tiếng gốc của video; trộn tiếng gốc với giọng Việt trong một file.
- Định dạng khác `.ogg`; chọn bitrate; chọn giọng.
- Tự tạo file giọng sau khi dịch xong, tạo hàng loạt, tạo từ dòng lệnh hoặc từ dashboard.
- Nạp file âm thanh không do vietsub tạo.
- Ghi file giọng vào thư mục xuất (`subtitle-export`).
- Dừng video chờ giọng khi phát từ file.

## Impact

- **Server:** module mới `voice_track.py`; sửa `voice.py`, `jobs.py`, `models.py`, `api.py`, `library.py`, `downloads.py`, `cloud.py`,
  `cli.py`, `static/dashboard.html`. Endpoint mới `GET` và `POST /subs/{video_id}/voice-track`, chỉ nhận extension.
- **Cloud:** `cloud/src/worker.js` nhận thêm một tên file. Phải deploy lại Worker.
- **Extension:** module mới `voice-file.js` (đọc file, lưu trữ) và `voice-track.js` (phát); sửa `manifest.json`, `api.js`, `background.js`,
  `content.js`, `popup.html`, `popup.js`. Không thêm quyền, không thêm host.
- **Chi phí:** 30 USD mỗi 1 triệu ký tự. Đo trên 18 video trong cache: 5–10 phút khoảng 0,17–0,32 USD, 60–80 phút khoảng 1,67–2,32 USD nếu
  chưa có câu nào được tạo giọng.
- **Dung lượng:** khoảng 14 MB mỗi giờ video, ở cache của server, trên R2 và trong trình duyệt của máy nạp file.
- **Tài liệu:** `README.md`, `server/README.md`, `extension/README.md`, `cloud/README.md`.
