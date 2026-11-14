# Proposal

## Why

Extension "Subtitle Overlay" có cách trình bày khoa học, dễ hiểu. Extension Vietsub thì còn ba chỗ yếu:

- **Popup không cho biết video đang mở ở trạng thái nào.** Không thấy có phụ đề chưa, đang dịch tới đâu, lấy từ nguồn nào. Muốn biết phải nhìn nút trên player.
- **Không có server thì không xem được gì.** Trên máy khác, server không chạy. Hiện phải dùng Subtitle Overlay kèm file `vi.srt`/`en.srt` do pipeline xuất ra.
- **Không chỉnh được vị trí phụ đề và độ mờ nền.** Phụ đề có thể che slide hoặc code ở đáy video.

Ngoài ra còn một vấn đề mở từ `add-translation-review` (Open Questions của design đã archive), được xử lý ở change này. Một từ có thể vừa nằm trong danh sách cho phép vừa có `từ: ~` trong file ghi đè. Khi đó danh sách cho phép thắng (D21 quy tắc 7) và bảng Kiểm tra không cảnh báo gì. Hiện file của người dùng vẫn còn một xung đột như vậy: `data set`.

Thứ tự đã chốt (2026-11-13) là add-translation-review → improve-extension-ux → add-cloud-sync. Làm change này trước cloud-sync để thẻ trạng thái chừa sẵn chỗ cho nguồn "cloud".

## What Changes

**Thẻ trạng thái video trong popup**

- Thay fieldset "Kiểm tra bản dịch" bằng một thẻ trạng thái của video trong tab đang mở. Thẻ gồm:
  - ID video;
  - trạng thái: đang kiểm tra / chưa có phụ đề / đang xử lý (bước, %) / đang bật / đang tắt / lỗi / server không kết nối được;
  - nguồn phụ đề (server local, file `.srt`) và số cue;
  - số mục cần xem kèm nút **Kiểm tra** (giữ hành vi cũ);
  - nút **Bật/Tắt** phụ đề;
  - ngay dưới thẻ: mục chọn file `.srt` (EN/VI) và nút **Gỡ .srt**.
- Trường "nguồn phụ đề" nhận giá trị từ danh sách nguồn đọc. Change add-cloud-sync chỉ cần thêm giá trị "cloud".
- Popup rộng 760px, hai cột, hiện đủ nội dung không phải cuộn, phong cách macOS (sửa 2026-11-14, trước là 380px một cột), theo nguyên tắc thị giác:
  - một màu nhấn;
  - nút chính đặc màu, nút phụ có viền, nút gỡ/xoá nền đỏ nhạt;
  - mỗi tuỳ chọn có một dòng mô tả.

**Nạp `.srt` thủ công**

- Popup có sẵn mục chọn file gồm hai dòng **Tiếng Anh** và **Tiếng Việt**, ngay dưới thẻ video (sửa 2026-11-14; các bản trước mở cửa sổ/tab riêng). Nạp một hoặc cả hai file đều được, bấm **Áp dụng** mới hiện lên video. File đã chọn được lưu ngay, nên popup có đóng giữa chừng cũng không mất.
- Phụ đề nạp tay được lưu theo ID video. Video đã có phụ đề nạp tay thì dùng bản nạp tay thay cho server, kể cả khi server đang chạy, cho tới khi bấm **Gỡ .srt**.
- Phụ đề nạp tay hiển thị theo chế độ EN/VI/song ngữ như thường nhưng không có khung thuật ngữ (file `.srt` không có glossary). Bảng Kiểm tra không áp dụng cho nguồn này.

**Vị trí và độ mờ nền của overlay**

- Thanh kéo **Khoảng cách đáy** (% chiều cao player) và **Độ mờ nền** (%), có hiện giá trị và áp ngay khi kéo. Hai giá trị được ghi nhớ như các cài đặt hiển thị khác.
- Khung thuật ngữ đi theo vị trí phụ đề. Khi thanh điều khiển của YouTube đang hiện, phụ đề vẫn không bị nó che.

**Cảnh báo xung đột danh sách cho phép và `từ: ~`**

- Báo cáo kiểm tra trả thêm danh sách từ cho phép của người dùng, danh sách từ loại trừ (`từ: ~`) và các xung đột hiện có.
- Bấm **Luôn cho phép** một từ đang có `từ: ~` (hoặc ngược lại, **Luôn dịch** / **Loại trừ** / **Loại trừ thuật ngữ** một từ đang được cho phép): thanh xác nhận nêu xung đột. Accept thì ghi bên mới và gỡ từ đó khỏi bên cũ.
- Xung đột đã có sẵn trong file (do sửa tay) hiện thành một dòng cảnh báo trong bảng, có hai lựa chọn "Giữ luôn dịch" / "Giữ cho phép". Cả hai đều qua Accept.
- Server có thêm thao tác gỡ một từ khỏi danh sách cho phép và gỡ mục `từ: ~` khỏi file ghi đè. Cả hai sửa văn bản tại chỗ, có `.bak`, giữ nguyên comment.

**Ngoài phạm vi (out of scope)**

- Phím tắt và bảng liệt kê phím tắt (đã bỏ).
- Preset kiểu chữ, màu chữ, màu nền, font chữ.
- Nguồn cloud, đồng bộ giữa các máy (change `add-cloud-sync`).
- Chỉnh lệch thời gian (offset) cho phụ đề nạp tay; đổi tên hoặc quản lý danh sách các video đã nạp `.srt` ngoài video đang mở.
- Nạp định dạng khác `.srt` (`.vtt`, `.ass`); nạp `cues.json` kèm glossary.
- Kéo thả `.srt` trực tiếp lên player.
- Đổi quy tắc phát hiện: danh sách cho phép (kể cả `BUILTIN_ALLOW`) vẫn thắng `từ: ~` khi xung đột còn tồn tại.

## Capabilities

### New Capabilities
- `subtitle-file-import`: nạp phụ đề từ file `.srt` (EN và/hoặc VI) cho một video, ghép thành cue, lưu theo video, ưu tiên hơn server và gỡ được.

### Modified Capabilities
- `youtube-overlay`:
  - thêm thẻ trạng thái video và nút bật/tắt trong popup. Requirement "Số vấn đề và nút Kiểm tra trong popup" giữ nguyên, phần này nằm trong thẻ;
  - thêm tuỳ chỉnh vị trí và độ mờ nền;
  - thêm cảnh báo và xử lý xung đột cho phép/luôn dịch trong bảng Kiểm tra.
- `translation-review`:
  - danh sách cho phép gỡ được từ;
  - file ghi đè gỡ được mục `từ: ~`;
  - báo cáo kiểm tra nêu xung đột giữa hai danh sách.

## Impact

- **extension/**
  - `popup.html`/`popup.js`: viết lại bố cục, thêm thẻ trạng thái và hai thanh kéo.
  - `cues.js`: thêm `parseSrt`, `mergeTracks` và cài đặt `bottomOffset`, `bgOpacity`.
  - `api.js`: thêm nguồn đọc "file" đứng đầu danh sách nguồn, cùng message gỡ/giải quyết xung đột.
  - `content.js`: trả trạng thái cho popup, nghe thay đổi phụ đề nạp tay.
  - `overlay.css`: biến CSS cho vị trí và độ mờ nền.
  - `panel.js`/`review.js`: cảnh báo xung đột.
  - `manifest.json`: không thêm quyền mới. chọn file ngay trong popup; phụ đề nạp tay nằm trong `chrome.storage.local`.
- **server/**
  - `overrides_writer.py`: thêm `remove_allowed_words`, `remove_excluded`.
  - `models.py`: `ReviewReport` thêm `allowlist`, `excluded`, `conflicts`.
  - `api.py`: `AllowRequest` thêm `resolve` và `video_id`; `GlossaryRequest` thêm `unallow`. Không thêm endpoint mới.
  - Test pytest tương ứng.
- **Tài liệu:** `extension/README.md` (thẻ trạng thái, nạp `.srt`, thanh kéo, xung đột).
- Không phụ thuộc mới, không gọi dịch vụ trả phí mới, không tăng `PIPELINE_VERSION`.
