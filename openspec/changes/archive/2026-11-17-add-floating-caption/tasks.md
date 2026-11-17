# Tasks

Thứ tự theo phụ thuộc: kiểm chứng Document PiP → logic chọn câu → nội dung hộp → tích hợp `content.js` → popup → tài liệu → nghiệm thu.

Task có bước kiểm tra thủ công trong Chrome chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test: `cd extension && node --test tests/`.

Kiểm extension thật: Chromium của Playwright chạy với `--load-extension` và kết nối qua `connectOverCDP`. Video thử là video có `cues.json` nạp tay từ `extension/tests/fixtures/pipeline_cues.json`, hoặc video đã dịch trong cache server. Bước nào ghi `~/.vietsub` thì sao lưu trước và khôi phục sau.

## 1. Kiểm chứng Document PiP trên Chromium thật (D57, D58, D61)

- [x] 1.1 Tạo `extension/floating.js` tối thiểu:
  - `self.VietsubFloating.create(...)` có `supported`, `open()`, `close()`, `isOpen()`;
  - `open()` gọi `documentPictureInPicture.requestWindow({ width: 640, height: 120, disallowReturnToOpener: true })` và gắn `pagehide`.

  Thêm `floating.js` vào `content_scripts` của `manifest.json`, trước `content.js`. Thêm tạm nút "Hộp nổi" trong `ensureButton()`.

  Xác minh bằng Playwright, click thật vào nút:
  - `documentPictureInPicture.window` (đọc từ main world) khác `null`;
  - đóng cửa sổ thì `isOpen()` thành `false`.

  Nếu isolated world bị từ chối: dừng lại, chuyển sang phương án main world (D57), cập nhật design rồi mới làm tiếp.
- [x] 1.2 Đo vòng `pipWindow.requestAnimationFrame` khi tab YouTube bị ẩn (mở tab khác cùng cửa sổ) và khi cửa sổ Chrome mất focus. Ghi lại:
  - khoảng cách lớn nhất giữa hai khung hình;
  - độ lệch giữa `currentTime` lúc đổi câu và `cue.start`, trên khoảng 30 lần đổi câu, ở tốc độ 1x và 2x.

  Cùng lúc thử `pipWindow.resizeBy(0, 100)` trong click bên trong hộp, ghi lại `innerHeight` có đổi không.

  Xác minh: ghi số đo vào design.md, mục "Kết quả kiểm chứng" dưới D58 và D61. Độ lệch ≤ 100 ms và `resizeBy` có hiệu lực thì làm tiếp. Nếu không, dừng lại xem phương án khác.

## 2. Logic chọn câu (D59)

Ngày 2026-11-17 bố cục đổi hai lần: từ cuộn liên tục sang ba line câu trước/đang nói/sắp nói, rồi sang chỉ câu đang nói (ba line khó đọc). Nút mở rộng/thu gọn bị bỏ. Các task 2.1, 3.1, 3.3, 4.2 và 6.1 được viết lại và làm lại.

- [x] 2.1 `cues.js`: thay `rollCaptions` bằng `captionWindow(cues, t)` và export cho `node --test`.

  Xác minh: `tests/cues.test.js` có các ca:
  - đang trong câu 12: `items = [12]`, `current = 12` (scenario "Đang nói giữa video");
  - khoảng lặng sau câu 12: `items = [12]`, `current = -1` (scenario "Khoảng lặng");
  - sau câu cuối: `items = [n − 1]`, `current = -1`;
  - trước câu đầu, mảng rỗng, `t` là `NaN`: `items = []`;
  - nhảy thẳng tới câu 400: `items = [400]` (scenario "Tua tới"); khoảng lặng giữa 399 và 400: `items = [399]`, `current = -1` (scenario "Tua vào khoảng lặng").

  Toàn bộ `node --test tests/` qua.

## 3. Nội dung hộp nổi (D58, D60, D61, D62)

- [x] 3.1 `floating.js`: dựng DOM và CSS trong document PiP (D60):
  - khung thuật ngữ ở trên cùng;
  - vùng chữ chỉ có câu theo `captionWindow`, sáng khi đang nói, nhạt trong khoảng lặng;
  - chế độ EN/VI/song ngữ và cỡ chữ đọc từ `getView().settings`.

  Vòng `pipWindow.requestAnimationFrame` chỉ vẽ lại khi chỉ số, trạng thái hoặc cài đặt đổi. Không gắn listener lên `<video>`.

  Xác minh bằng Playwright, video có `cues.json` nạp tay:
  - giữa video → chỉ một câu, có class đang phát (scenario "Đang nói giữa video");
  - khối thuật ngữ + câu nằm chính giữa hộp theo cả hai chiều, có hay không có khung thuật ngữ, cả khi `fontScale` 200;
  - phát qua ranh giới câu → câu mới thay câu cũ, vẫn một câu (scenario "Chuyển câu");
  - khoảng lặng → vẫn câu vừa nói, không có class đang phát, khung thuật ngữ ẩn (scenario "Khoảng lặng");
  - tua tới 30:00 → ngay lập tức chỉ câu tại 30:00 (scenario "Tua tới");
  - đổi `mode` trong `storage.sync` sang `vi` → không còn dòng EN, không phải mở lại hộp (scenario "Đổi chế độ khi hộp đang mở");
  - cue có `terms` → khung thuật ngữ hiện đúng dạng `<thuật ngữ> — <nghĩa>`, nằm trên câu; tắt `showTerms` → khung ẩn;
  - document PiP không có lỗi Trusted Types trong console.
- [x] 3.2 `floating.js`: thông báo theo thứ tự ở D62:
  - quảng cáo;
  - Vietsub tắt;
  - không có video;
  - chưa có phụ đề hoặc lỗi.

  Xác minh bằng Playwright:
  - thêm class quảng cáo vào player → hộp không còn câu nào và hiện "Đang chiếu quảng cáo — phụ đề tạm ẩn"; bỏ class → chữ hiện lại (scenario "Quảng cáo chen giữa");
  - `getView()` trả `status: "off"` → hộp hiện "Phụ đề Vietsub đang tắt".
- [x] 3.3 `floating.js`: bỏ nút mở rộng/thu gọn và code `resizeBy` (D61 đã bỏ). Kích thước xin khi mở là padding cộng 3 dòng.

  Xác minh bằng Playwright: hộp không còn `.vf-toggle`; khung thuật ngữ nằm trên câu đang nói.

## 4. Tích hợp vào `content.js` (D62)

- [x] 4.1 `content.js` và `overlay.css`: nút "Hộp nổi" chính thức (thay nút tạm ở 1.1):
  - đặt sau nút Vietsub, có `aria-pressed`;
  - chỉ hiện khi `supported` và (`status` là `on`/`off`, hoặc hộp đang mở).

  Xác minh bằng Playwright:
  - video chưa dịch → không có nút (scenario "Video chưa có phụ đề");
  - xoá `documentPictureInPicture` bằng init script → không có nút, overlay vẫn chạy (scenario "Trình duyệt không hỗ trợ");
  - bấm hai lần → mở rồi đóng (scenario "Bấm lần nữa để đóng").
- [x] 4.2 `content.js`: khi hộp mở thì ẩn `ui.root` và dừng vòng của trang. `onClose` khôi phục bằng `setStatus(state.status)`. `teardown()`, `refreshSubs()` và `setStatus()` gọi `floating.refresh()`.

  Xác minh bằng Playwright:
  - mở hộp → `.vietsub-root` bị ẩn (scenario "Mở hộp");
  - đóng bằng `pipWindow.close()` → `.vietsub-root` hiện lại với cue đang phát, nút về trạng thái đóng (scenario "Đóng hộp", "Đóng bằng nút của cửa sổ");
  - bấm nút Vietsub để tắt → hộp báo đang tắt (scenario "Tắt Vietsub");
  - chuyển sang video chưa dịch → hộp không còn câu cũ và báo chưa có phụ đề (scenario "Chuyển sang video chưa dịch");
  - chuyển sang video đã dịch → hộp hiện câu của video mới (scenario "Chuyển sang video đã dịch");
  - mở/đóng 20 lần → số listener trên `<video>` không tăng (CDP `DOMDebugger.getEventListeners`).
- [x] 4.3 `content.js`: `statusSnapshot()` thêm `floating: { supported, open }`; thêm message `closeFloating`.

  Xác minh bằng Playwright: gửi `getStatus` qua `serviceWorker.evaluate(chrome.tabs.sendMessage)` khi hộp mở và khi đóng → `floating.open` đúng. Gửi `closeFloating` → hộp đóng, overlay hiện lại.

## 5. Popup (D63)

- [x] 5.1 `popup.html`/`popup.js`: trong thẻ video, khi `hasSubs && floating.supported`:
  - hộp mở → dòng "Hộp nổi: đang mở" và nút "Đóng hộp nổi" trong `card-actions`;
  - hộp đóng → dòng gợi ý bấm nút trên player.

  Xác minh bằng Playwright, popup thật trỏ vào tab video:
  - hộp mở → có dòng trạng thái và nút; bấm nút → hộp đóng, trong vòng 1 giây thẻ chuyển sang dòng gợi ý (scenario "Hộp đang mở");
  - hộp đóng → có dòng gợi ý, không có nút mở (scenario "Hộp đang đóng").

  Thử tay đạt trên Chrome thật.

## 6. Tài liệu

- [x] 6.1 `extension/README.md`:
  - thêm mục "Hộp phụ đề nổi": cách mở/đóng, chỉ hiện câu đang nói, cài đặt nào áp dụng và không áp dụng, yêu cầu Chrome 116+, các giới hạn (thanh tiêu đề, đóng theo tab, quảng cáo có thể trễ khoảng 1 giây khi tab ẩn);
  - thêm `floating.js` vào mục "Cấu trúc".

  Xác minh: đọc lại README, mọi tên nút và tên cài đặt khớp với UI thật.

## 7. Nghiệm thu trên Chrome thật

- [x] 7.1 Người dùng kiểm trên Chrome thật, video dài đã dịch:
  - mở hộp, chuyển sang VS Code và Terminal → hộp vẫn nằm trên, chữ chạy đúng nhịp nói (scenario "Chuyển sang app khác");
  - thu nhỏ cửa sổ Chrome vài phút → chữ vẫn khớp;
  - kéo và đổi cỡ hộp; đóng rồi mở lại → Chrome nhớ vị trí; ghi lại kích thước lúc mở;
  - bật toàn màn hình YouTube → hộp vẫn hiện, overlay trên video vẫn ẩn (D64);
  - bật PiP video hoặc miniplayer của YouTube khi hộp đang mở → ghi lại Chrome xử lý thế nào, nút "Hộp nổi" phải khớp trạng thái thật (D64);
  - đóng tab YouTube → hộp đóng (scenario "Đóng tab YouTube").

  Hành vi khác spec thì ghi vào design.md (Risks) và xem lại spec trước khi sửa.

## Workflow follow-up

- Archive change sau khi hoàn tất các task thủ công; tạo main spec `floating-caption`.
