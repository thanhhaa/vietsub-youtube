# Design

## Context

Lý do và phạm vi: xem `proposal.md`. Hành vi cần đạt: xem spec delta `floating-caption`.

Hiện trạng extension (JavaScript thuần, MV3, không bundler):

- **`content.js`**:
  - Giữ `state`: `status`, `cues`, `glossaryMap`, `lastIdx`, `dirty`… và `settings`, được chuẩn hoá bằng `C.normalizeSettings`.
  - Vòng `frame()` chạy bằng `requestAnimationFrame` của trang YouTube. Mỗi khung hình vòng này:
    - đọc `video.currentTime`;
    - kiểm tra class quảng cáo `SEL.adShowingClass` trên player;
    - tìm cue bằng `C.findCueIndex`;
    - vẽ lại overlay khi chỉ số cue đổi.
  - `setStatus("on")` gọi `startLoop()`; các trạng thái khác gọi `stopLoop()`.
  - Nút Vietsub được chèn vào `SEL.rightControls`. `ensureUi()` chạy mỗi giây để dựng lại khi YouTube vẽ lại thanh điều khiển.
- **Popup**: hỏi `getStatus` mỗi 1 giây (`POLL_MS`). Thẻ video vẽ từ `statusSnapshot()`; nút hành động nằm trong `card-actions` (`makeButton`).
- **Cài đặt** nằm trong `chrome.storage.sync`. Content script nghe `storage.onChanged` và gọi `applySettings()`.
- **CSS trang**: `injectDynamicStyle()` đã chèn `<style>` bằng `textContent` vào trang YouTube và chạy được.
  - YouTube bật Trusted Types, nên không dùng `innerHTML`. Code hiện tại chỉ dùng `createElement` và `textContent`.
- **Test**: `cd extension && node --test tests/` cho hàm thuần trong `cues.js`. Kiểm extension thật bằng Chromium của Playwright, chạy với `--load-extension` và kết nối qua `connectOverCDP`.

Ràng buộc của Document Picture-in-Picture (DPiP), theo [Chrome for Developers](https://developer.chrome.com/docs/web-platform/document-picture-in-picture), [MDN `requestWindow()`](https://developer.mozilla.org/en-US/docs/Web/API/DocumentPictureInPicture/requestWindow) và [spec WICG](https://wicg.github.io/document-picture-in-picture):

- Có từ Chrome 116. `documentPictureInPicture.requestWindow({width, height})` mở một cửa sổ luôn nằm trên cùng, cùng origin với trang mở nó, và chứa HTML tuỳ ý.
- Lệnh mở cần *transient user activation* trên trang. Click trong popup extension không tạo activation cho trang.
- Trang đặt được kích thước ban đầu nhưng không đặt được vị trí. Theo [blink-dev](https://groups.google.com/a/chromium.org/g/blink-dev/c/1x4GZ_Rve1A), `resizeTo`/`resizeBy` trên cửa sổ PiP chỉ chạy khi có user gesture.
- Cửa sổ đóng khi trang mở nó bị huỷ. Có tuỳ chọn `disallowReturnToOpener` để bỏ nút "quay lại tab".

## Goals / Non-Goals

**Goals:**
- Hộp nổi dùng lại toàn bộ trạng thái phụ đề đang có trong `content.js`; không tải phụ đề lần thứ hai.
- Logic chọn câu hiển thị là hàm thuần, có unit test.
- Khi hộp đóng, phụ đề trên video hoạt động đúng như trước change này.
- Không thêm quyền, không thêm phụ thuộc, không đổi server.

**Non-Goals:**
- Hộp nổi chạy độc lập với tab YouTube, hoặc chạy cho nhiều tab cùng lúc. Mỗi tab có một hộp riêng.
- Nút mở rộng/thu gọn trong hộp (đã bỏ ngày 2026-11-17, xem D61).

## Decisions

### D57. Hộp nổi là cửa sổ Document PiP, mở từ content script trong click của nút player

- `floating.js` gọi `window.documentPictureInPicture.requestWindow(...)` ngay trong handler `click` của nút "Hộp nổi". Lệnh chạy từ isolated world của content script. Web API dùng chung đối tượng `window` với trang, và user activation tính theo frame, nên lệnh mở không cần chạy trong main world.
- Nhóm task 1 kiểm chứng điều này trước khi viết phần còn lại. Nếu isolated world bị từ chối, phương án dự phòng là một content script `world: "MAIN"` chỉ làm việc mở cửa sổ. Script đó trả `Window` cho isolated world qua một sự kiện DOM. Hai world dùng chung DOM, nên phần dựng nội dung vẫn ở `floating.js`. Nếu phải dùng dự phòng, cập nhật D57 trước khi code tiếp.
- Mở với `disallowReturnToOpener: true`. Nút "quay lại tab" không có ý nghĩa với hộp chữ.
- *Thay thế đã cân nhắc:* app macOS native (`NSPanel`) nhận cue qua server local.
  - Không chọn: đã chọn DPiP. Cách này thêm stack Swift, phải chạy thêm app và cần kênh đồng bộ thời gian.
- *Thay thế đã cân nhắc:* vẽ chữ lên `<canvas>`, đẩy qua `captureStream()` vào một `<video>` rồi gọi `requestPictureInPicture()` (video PiP).
  - Bị loại: chữ là ảnh nên mờ khi đổi cỡ, không có nút mở rộng trong hộp, và phải tự xuống dòng tiếng Việt trên canvas.
- *Thay thế đã cân nhắc:* `chrome.windows.create({type: "popup"})`.
  - Bị loại: cửa sổ popup của extension không luôn nằm trên cùng, nên bị app khác che.

### D58. Vòng đồng bộ chạy bằng `requestAnimationFrame` của cửa sổ PiP

- Khi hộp mở, `content.js` dừng vòng `frame()` của trang. `floating.js` chạy vòng riêng bằng `pipWindow.requestAnimationFrame`. Vòng này vẫn đọc `video.currentTime` và class quảng cáo của player trong document gốc, rồi tìm cue bằng `C.findCueIndex`.
- Cửa sổ PiP luôn hiển thị, nên `requestAnimationFrame` của nó không bị dừng khi tab YouTube bị ẩn. `requestAnimationFrame` của tab thì dừng hẳn khi tab ẩn.
- Không cần listener `seeking`: câu hiển thị tính lại từ `currentTime` mỗi khung hình (D59), nên tua tới đâu hộp đúng tới đó. (Bản đầu có listener này để xoá lịch sử cuộn; bỏ ngày 2026-11-17.)
- Nhóm task 1 đo trên Chromium thật: mở hộp, chuyển tab, rồi ghi khoảng cách giữa các khung hình và độ lệch giữa `currentTime` lúc đổi câu và `cue.start`. Ngưỡng chấp nhận là 100 ms. Nếu không đạt, dừng lại xem lại phương án trước khi chọn phương án khác.
- *Thay thế đã cân nhắc:* sự kiện `timeupdate`.
  - Bị loại: Chrome chỉ phát khoảng 4 lần mỗi giây (khoảng 250 ms), vượt ngưỡng 100 ms của spec.
- *Thay thế đã cân nhắc:* `setInterval` của trang.
  - Bị loại: khi tab ẩn, timer bị gom về 1 giây. Tab đang phát âm thanh chỉ được miễn throttling nặng, vẫn bị gom 1 giây.
- *Thay thế đã cân nhắc:* `video.requestVideoFrameCallback`.
  - Bị loại: callback đi theo khung hình được vẽ ra, nên không chắc chạy khi video không hiển thị.

**Kết quả kiểm chứng (task 1.1, 1.2 — 2026-11-16):**

- Môi trường: Chrome for Testing 156 (Playwright `chromium-1248`), macOS, nạp extension bằng `--load-extension`, điều khiển bằng CDP thô. Lúc đo, màn hình Mac đang khoá. Vì vậy Chromium chạy với `--disable-backgrounding-occluded-windows`; không có cờ này, cửa sổ bị coi là ẩn và bỏ qua click. Cờ này không đổi throttle của tab bị ẩn do chuyển sang tab khác.
- D57 đạt: click thật (`Input.dispatchMouseEvent`) vào nút trên player gọi được `requestWindow` từ isolated world, và `documentPictureInPicture.window` đọc từ main world khác `null`. Đóng cửa sổ thì `pagehide` chạy, `isOpen()` về `false`, và lần bấm sau mở cửa sổ mới. Không cần phương án main world.
- Cách đo: vòng `pipWindow.requestAnimationFrame` đọc `video.currentTime`, cue tổng hợp dài 2 s, cách nhau 0,5 s. Mỗi lần vào câu mới, ghi `currentTime − cue.start` (thời gian media).

  | Tình huống | Khoảng cách khung trung vị / lớn nhất | Số lần đổi câu | Độ lệch media trung vị / lớn nhất | Độ lệch thời gian thực lớn nhất |
  |---|---|---|---|---|
  | Tab hiện, 1x | 17 / 77 ms | 8 | 26 / 45 ms | 45 ms |
  | Tab bị ẩn (tab khác cùng cửa sổ), 1x | 72 / 95 ms | 31 | 46 / 70 ms | 70 ms |
  | Tab bị ẩn, 2x | 72 / 107 ms | 33 | 67 / 147 ms | 74 ms |
  | Cửa sổ Chrome mất focus (cửa sổ Chrome khác được focus), 1x | 72 / 87 ms | 31 | 29 / 72 ms | 72 ms |
  | Cửa sổ Chrome mất focus, 2x | 72 / 78 ms | 31 | 86 / 149 ms | 74 ms |

- Kết luận:
  - Vòng PiP không dừng khi tab ẩn hay cửa sổ mất focus.
  - Độ trễ hiện câu tính theo thời gian thực (độ lệch media chia tốc độ phát) không quá 75 ms, dưới ngưỡng 100 ms. Ở 2x, độ lệch tính theo thời gian media lên tới khoảng 150 ms. Ngưỡng 100 ms của spec được hiểu là độ trễ người xem cảm nhận, tức thời gian thực.
  - Không thấy trễ dồn: độ lệch ở cuối mỗi đợt đo không tăng so với đầu đợt.
  - Khung hình PiP thưa (khoảng 72 ms, tức 14 khung/giây) cả khi tab đang hiện. Nhiều khả năng do màn hình đang khoá. Task 7.1 kiểm lại khi người dùng thật đang nhìn màn hình.

### D59. Chọn câu hiển thị bằng hàm thuần `captionWindow` trong `cues.js`

Đổi hai lần ngày 2026-11-17 sau khi dùng thử:
1. Bản đầu `rollCaptions`: cuộn liên tục kiểu Live Caption, giữ tối đa 12 câu đã qua.
2. Bản ba line: câu trước / đang nói / sắp nói. Dùng thử thấy rất khó đọc, chữ "loạn" vì cả ba line cùng nhảy mỗi lần đổi câu.
3. Bản hiện tại: chỉ câu đang nói.

- `captionWindow(cues, t)` trả về `{items, current}`:
  - `anchor` là câu cuối cùng có `start ≤ t` (cùng binary search với `findCueIndex`);
  - `items = [anchor]`;
  - `current = anchor` nếu `t < cues[anchor].end`, ngược lại `-1`: khoảng lặng giữ câu vừa nói ở dạng nhạt, tránh chớp trống;
  - trước câu đầu tiên, không có cue, hoặc `t` không hợp lệ: `items = []`, `current = -1`.
- Hàm không cần trạng thái của lần vẽ trước, nên không cần cờ `reset` hay listener `seeking`. Tua tới đâu, khung hình kế tiếp hiện đúng câu ở đó.
- Phụ đề do pipeline tạo nối liền nhau (video `29RNfxge9ws`: 170 câu, không khoảng hở), nên khoảng lặng chủ yếu gặp ở phụ đề nạp tay.
- *Thay thế đã cân nhắc:* xoá chữ trong khoảng lặng, giống overlay trên video.
  - Không chọn: chữ chớp trống giữa hai câu có khoảng hở nhỏ. Trước đó chọn giữ chữ trong khoảng lặng.

### D60. Nội dung và CSS của hộp dựng trong `floating.js`

- DOM tạo bằng `pipWindow.document.createElement` và gán bằng `textContent`, không dùng `innerHTML`. Document của PiP cũng theo chính sách Trusted Types của YouTube.
- CSS là một chuỗi hằng trong `floating.js`, gắn vào `<style>` của document PiP, giống `injectDynamicStyle()`.
- Bố cục, từ trên xuống:
  - khung thuật ngữ, dùng viền vàng `#ffd54a` như overlay;
  - vùng chữ chỉ có câu đang nói, ngay dưới khung thuật ngữ.
  - Cả khối nằm chính giữa hộp (2026-11-17): `.vf-root` dùng `justify-content: safe center; align-items: center; text-align: center`. `safe` để khi chữ tràn hộp thì bám mép trên, không bị cắt cả hai đầu. Dòng thuật ngữ bên trong khung vẫn căn trái cạnh viền vàng. Khung thuật ngữ hiện/ẩn làm câu dịch lên/xuống nửa chiều cao khung.
  - Nền đen đặc, chữ trắng căn giữa. Câu không đang phát có `opacity: 0.6`. Ở chế độ song ngữ, dòng EN dùng `0.82em` và màu `#e0e0e0`, giống overlay.
- Cỡ chữ là `20px × fontScale / 100`. Cửa sổ do người dùng tự đổi cỡ, nên cỡ chữ không co giãn theo player như overlay.
- Kích thước xin khi mở: rộng 640px, cao bằng padding cộng 3 dòng (1 dòng thuật ngữ, 1 câu song ngữ × 2 dòng). Chiều cao một dòng là `1.45 × cỡ chữ`. Chrome có thể bỏ qua kích thước này (kết quả kiểm chứng dưới D61).
- Lần mở sau, Chrome có thể dùng vị trí và kích thước người dùng đã kéo. Không đặt `preferInitialWindowPlacement`.
- *Thay thế đã cân nhắc:* file `floating.css` riêng, nạp bằng `<link>` qua `web_accessible_resources`.
  - Bị loại: phải mở tài nguyên extension cho mọi trang YouTube, và có thể vướng CSP của document PiP. Chuỗi CSS ngắn, chưa tới 100 dòng.

### D61. Mở rộng/thu gọn bằng `resizeBy` trong click của nút trong hộp — đã bỏ

**Bỏ ngày 2026-11-17:** hộp chỉ hiện một câu (D59), nên nút mở rộng/thu gọn không còn ý nghĩa. Chọn bỏ nút; người dùng kéo mép cửa sổ để đổi cỡ. Phần dưới giữ lại làm lịch sử, vì kết quả kiểm chứng về kích thước cửa sổ PiP vẫn đúng.


- Thu gọn là khoảng 3 dòng; mở rộng là padding cộng 7 dòng (1 thuật ngữ, 6 chữ).
- Nút gọi `pipWindow.resizeBy(0, target − innerHeight)` ngay trong handler `click`. Click trong hộp là user gesture nên lệnh được phép.
- Biểu tượng nút (⌄ mở rộng, ⌃ thu gọn) tính lại từ `innerHeight` sau mỗi sự kiện `resize`. Người dùng kéo cao bằng tay thì nút tự chuyển sang "thu gọn".
- Nhóm task 1 kiểm `resizeBy` có hiệu lực không. Nếu Chrome từ chối, nút chuyển sang đổi số dòng hiển thị trong cùng chiều cao (cỡ chữ nhỏ lại). Cập nhật D61 trước khi code.
- *Thay thế đã cân nhắc:* đóng rồi mở lại cửa sổ với chiều cao mới.
  - Bị loại: hộp nháy, mất vị trí người dùng đã kéo, và cần activation trên trang chứ không phải trong hộp.

**Kết quả kiểm chứng (task 1.2 — 2026-11-16, cùng môi trường với D58):**

- Không có user activation, `pipWindow.resizeBy(0, 50)` ném lỗi `resizeBy() requires user activation in document picture-in-picture`. Vì vậy code MUST gọi trong `try/catch`, và chỉ gọi trong handler `click`.
- Gọi trong click bên trong hộp thì có hiệu lực, và sự kiện `resize` chạy sau đó.
  - `resizeBy(0, 120 − innerHeight)` đưa `innerHeight` về đúng 120.
  - Chrome giới hạn kích thước theo màn hình. Từ 630, `resizeBy(0, 100)` lại về 390; từ 390, cũng lệnh đó chỉ lên 438. Vì vậy nút chỉ dùng `target − innerHeight` và tính lại biểu tượng từ `innerHeight` sau `resize`, không giả định Chrome làm đúng số được xin.
- Chrome kẹp **diện tích** cửa sổ PiP khi resize, ở khoảng 323.000 px² (1063×304, 826×391, 817×396), tức khoảng 25% màn 1440×900.
  - Khi hộp rộng hơn 640 px, chiều cao không lên đủ mức xin; Chrome còn tự thu hẹp chiều rộng.
  - Khi hộp rộng 640 px, `resizeBy(0, target − innerHeight)` cho đúng 107 ↔ 223 (3 ↔ 7 dòng ở cỡ 20 px).
- Cần ghi nhận (task 3.3): trong môi trường này, `requestWindow` luôn mở cửa sổ 1152×630 (outer 1152×720, tức 80% màn hình).
  - Điều này xảy ra cả trên profile mới tinh, với mọi `width`/`height` đã thử (640×107, 640×200, 640×360, 400×300), có hay không có `preferInitialWindowPlacement`.
  - Chrome chỉ nhớ vị trí.
  - Gọi `resizeBy` ngay sau khi mở cũng không được. Lệnh cần activation trong chính document PiP, nên activation của click trên trang không đủ.
  - Hệ quả: hộp mở ra to. Lần bấm thu gọn đầu tiên đưa hộp về 3 dòng, nhưng chiều rộng vẫn khoảng 1092 px. Vì giới hạn diện tích, mở rộng sau đó chỉ cao tới khoảng 206 px (khoảng 6,4 dòng) thay vì 223. Nút vẫn đúng biểu tượng, vì tính theo `innerHeight` thực tế.
  - Nhiều khả năng do màn hình khoá hoặc do Chrome for Testing. Task 7.1 kiểm lại trên Chrome thật. Nếu Chrome thật cũng bỏ qua kích thước xin, ghi vào Risks và xem lại spec trước khi xử lý (ví dụ nút thu gọn đặt cả chiều rộng 640). Chưa thêm code chống.

### D62. `floating.js` là module nhận trạng thái từ `content.js` qua callback

- `self.VietsubFloating.create({ getPlayer, getVideo, getView, onClose })` trả về `{ supported, isOpen(), open(), close(), refresh() }`.
  - `getView()` trả `{ status, cues, glossaryMap, settings, videoId }` hiện tại của `content.js`. Vòng PiP gọi hàm này mỗi khung hình, nên đổi cài đặt, chuyển video hay tải lại phụ đề đều áp ngay mà không cần thêm message.
  - `refresh()` đặt cờ `reset` cho lần vẽ kế tiếp. `content.js` gọi hàm này trong `teardown()`, `refreshSubs()` và `setStatus()`.
- Thứ tự thông báo trong hộp:
  1. đang quảng cáo → "Đang chiếu quảng cáo — phụ đề tạm ẩn";
  2. `status === "off"` → "Phụ đề Vietsub đang tắt";
  3. không có `videoId` → "Không có video đang phát";
  4. `status` là `no_subs`, `processing`, `error` hoặc `unreachable` → "Video này chưa có phụ đề Vietsub", hoặc nội dung lỗi;
  5. còn lại → vẽ chữ.
- Trong `content.js`:
  - Khi hộp mở: `ui.root` bị ẩn bằng cờ riêng `floatingOpen` và `stopLoop()` dừng vòng của trang. `applyHideNative()` giữ nguyên quy tắc `status === "on" && hideNative`.
  - `onClose`, gọi từ `pagehide` của cửa sổ PiP, bỏ cờ và chạy lại `setStatus(state.status)` để phụ đề hiện lại.
- Nút "Hộp nổi" là `<button class="ytp-button vietsub-float-btn">`, đặt ngay sau nút Vietsub trong `ensureButton()`, có `aria-pressed` theo `isOpen()`.
  - Nút chỉ hiện khi `supported`, và `status` là `on` hoặc `off`.
  - Khi hộp đang mở mà video mới không có phụ đề, nút vẫn hiện để người dùng đóng được hộp từ player.
- `statusSnapshot()` thêm `floating: { supported, open }`. Message mới `closeFloating` gọi `close()` rồi trả snapshot.
- *Thay thế đã cân nhắc:* `content.js` đẩy từng thay đổi sang hộp bằng các hàm `setCues`, `setSettings`, `setStatus`.
  - Bị loại: nhiều điểm gọi dễ sót, ví dụ khi đổi video. Đọc trạng thái mỗi khung hình chỉ tốn vài phép so sánh, và vẫn chỉ vẽ lại khi có thay đổi.

### D63. Popup chỉ hiện trạng thái và đóng hộp

- `render(s)` trong `popup.js`, khi `hasSubs && s.floating && s.floating.supported`, hiện thêm:
  - khi `open`: dòng "Hộp nổi: đang mở" và nút "Đóng hộp nổi" trong `card-actions`. Nút gửi `closeFloating`;
  - khi đóng: dòng gợi ý "Bấm nút Hộp nổi trên player để xem phụ đề nổi trên mọi cửa sổ".
- Popup không có nút mở hộp. Click trong popup không tạo activation cho trang YouTube, nên `requestWindow` sẽ bị từ chối.
- *Thay thế đã cân nhắc:* nút "Mở hộp nổi" trong popup, bấm thì focus tab YouTube rồi nhờ người dùng bấm thêm một lần trên trang.
  - Bị loại: vẫn phải bấm trên trang, và chỉ thêm một bước gây khó hiểu.

### D64. Tương tác với PiP video của YouTube và toàn màn hình

- Cửa sổ PiP có thể bị đóng từ bên ngoài, ví dụ Chrome đóng hộp khi người dùng bật PiP video hay miniplayer của YouTube. Mọi đường đóng đều đi qua `pagehide` của cửa sổ PiP, nên trạng thái nút và overlay luôn khớp. Extension không cố mở lại hộp.
- Toàn màn hình của YouTube không đổi gì với hộp nổi. Hộp vẫn là cửa sổ riêng, và overlay trên video vẫn ẩn khi hộp mở.
- Hai điều trên được kiểm thủ công trong nhóm task cuối. Hành vi Chrome khác mô tả thì ghi vào Risks, không thêm code chống.

## Risks / Trade-offs

- [Isolated world không gọi được `requestWindow`] → nhóm task 1 kiểm trước. Nếu không gọi được, dùng phương án dự phòng main world ở D57.
- [Chrome throttle `requestAnimationFrame` của cửa sổ PiP khi cửa sổ không được focus] → nhóm task 1 đo. Nếu vượt 100 ms, dừng lại xem lại phương án trước khi đổi D58.
- [Khi tab ẩn, YouTube cập nhật class `ad-showing` trễ, vì timer của trang bị gom 1 giây] → hộp có thể hiện chữ thêm tối đa khoảng 1 giây khi quảng cáo bắt đầu. Chấp nhận được; ghi trong README.
- [Cửa sổ PiP có thanh tiêu đề của Chrome; người dùng thấy khác Live Caption] → đã nêu trong proposal (Out of scope) và README.
- [Chrome nhớ kích thước cửa sổ hoặc bỏ qua kích thước xin] → nội dung dồn lên trên, chỗ thừa nằm dưới đáy; người dùng kéo mép để đổi cỡ.
- [Câu song ngữ dài trong hộp quá thấp] → phần cuối câu bị cắt ở đáy; người dùng kéo cao hộp.
- [Đóng tab YouTube hoặc tải lại trang làm hộp đóng] → hành vi của DPiP, đã nêu trong spec.
- [Rò rỉ khi mở/đóng hộp nhiều lần] → `close()` huỷ `requestAnimationFrame` và bỏ tham chiếu `pipWindow`; hộp không gắn listener nào lên `<video>`. Kiểm bằng cách mở/đóng 20 lần rồi xem số listener trên `<video>` qua CDP `getEventListeners`.
