# Design

## Context

Lý do và phạm vi: xem `proposal.md`. Hành vi cần đạt: xem các spec delta.

Hiện trạng code liên quan (sau khi `add-translation-review` được archive):

**Popup** (`popup.html`/`popup.js`)

- Rộng 300px, gồm ba fieldset: "Hiển thị", "Kiểm tra bản dịch", "Server".
- Lấy tab đang mở bằng `chrome.tabs.query` và đếm vấn đề qua `getReview` (D35).
- Không biết trạng thái overlay trong tab: bật/tắt, đang xử lý, nguồn.

**Content script** (`content.js`)

- Giữ trạng thái `checking | no_subs | processing | on | off | error | unreachable` cùng `stage`, `progress`, `cues`.
- Mỗi video gọi `getSubs` một lần.
- Kết quả `getSubs` có `source` (tên nguồn đọc). Hiện `source` chỉ dùng để quyết định có bật bảng Kiểm tra hay không.

**`api.js`**

- `readSubs(sources, videoId)` thử các nguồn theo thứ tự.
- `createClient` dựng danh sách `[local, ...extraReadSources]`.
- Background (`background.js`) là nơi duy nhất gọi `fetch`. Background đọc được `chrome.storage`.

**Overlay** (`overlay.css`)

- `.vietsub-stack { bottom: max(13%, 64px) }`; khi player có class `ytp-autohide` thì `bottom: 4%`. Quy tắc thứ hai được `content.js` sinh từ `selectors.js`.
- Nền chữ là `rgba(8,8,8,.75)`, khung thuật ngữ là `rgba(8,8,8,.78)`.
- Cài đặt hiển thị nằm trong `chrome.storage.sync` và được chuẩn hoá bằng `normalizeSettings` (`cues.js`).

**Allowlist và file ghi đè** (server)

- `allowed_words` = `BUILTIN_ALLOW` ∪ file người dùng.
- `load_overrides` trả `excluded` (các mục `từ: ~`).
- `overrides_writer.py` có `apply_override_edits` (D30) và `add_allowed_word` (D29). Chưa có hàm gỡ.
- So khớp dạng số nhiều dùng `validate._forms`.
- File thật hiện có một xung đột: `data set` (kiểm tra ngày 2026-11-14).

## Goals / Non-Goals

**Goals:**

- Popup phản ánh đúng trạng thái mà content script đang giữ, không tự suy luận lại từ server.
- Phụ đề nạp tay đi qua đúng con đường hiển thị sẵn có (cue → `findCueIndex` → overlay). Không thêm renderer thứ hai.
- Nguồn "file" cắm vào danh sách nguồn đọc của `api.js` giống cách `add-cloud-sync` sẽ cắm nguồn "cloud".
- Mọi hàm xử lý dữ liệu mới là hàm thuần có test: đọc `.srt`, ghép track, chuẩn hoá cài đặt, so khớp xung đột, ghi file.

**Non-Goals:**

- Không thêm quyền mới vào `manifest.json`.
- Không đổi quy tắc phát hiện D21: danh sách cho phép (kể cả `BUILTIN_ALLOW`) vẫn thắng khi xung đột còn tồn tại.
- Không đổi `cues.json` hay API `/subs/{id}`.

## Decisions

Đánh số tiếp theo `add-translation-review` (D20–D37).

### D38. Thẻ trạng thái: popup hỏi content script, poll 1 giây khi popup mở

- Content script nghe thêm message `getStatus`. Phản hồi gồm:
  - `{videoId, status, stage, progress, message, serverUrl, source, cueCount, files}`;
  - `files` là `{en, vi}`, tên file đã nạp, chỉ có khi `source === "file"`.
- Popup gửi `chrome.tabs.sendMessage(tab.id, {type: "getStatus"})` khi mở, rồi lặp lại mỗi 1 giây cho tới khi popup đóng.
- Nhãn hiển thị lấy từ bảng trong `popup.js`:
  - `SOURCE_LABELS = {local: "Server local", file: "File .srt"}`. `add-cloud-sync` thêm `cloud: "Cloud"`.
  - Tên bước dùng chung `STAGE_LABELS`. Bảng này chuyển từ `content.js` sang `cues.js`.
- Tab không có content script trả lỗi `lastError`. Đó là trang không phải YouTube, hoặc tab mở trước khi extension được tải lại.
  - URL là trang xem video: thẻ báo "Tải lại trang video để dùng Vietsub".
  - Trường hợp khác: dòng nhắc mở video.
- **Bật/Tắt:** message `{type: "setEnabled", on}` tới content script. Content gọi `setStatus("on" | "off")` như khi bấm nút player, rồi trả trạng thái mới.
- Số mục cần xem vẫn lấy qua `getReview` như D35, chỉ khi `source === "local"`.

- *Thay thế đã cân nhắc:* popup tự gọi `getSubs`/`getJob` qua background.
  - Bị loại vì popup không biết bật/tắt, job đang poll hay lỗi trong tab, và việc đọc cue chỉ để đếm sẽ bị lặp lại.
- *Thay thế đã cân nhắc:* content script đẩy trạng thái qua `chrome.runtime.connect` (port).
  - Cập nhật tức thì hơn, nhưng phải quản lý vòng đời port khi popup đóng hoặc service worker dừng.
  - Poll 1 giây bằng message nội bộ đủ nhanh cho tiến độ job (bản thân job được poll 2 giây) và đơn giản hơn.

### D39. Bố cục và nguyên tắc thị giác của popup

*Sửa ngày 2026-11-14 theo kết quả dùng thử bản 380px một cột: popup hẹp, phải cuộn mới thấy hết, giao diện đơn điệu.*

- **Kích thước:** rộng 760px, hai cột, cao không quá 600px (giới hạn popup của Chrome là 800×600). Mọi nội dung hiện đủ, không phải cuộn dọc lẫn ngang.
  - Cột trái: thẻ video (D38), bên dưới là "Server" thu gọn bằng `<details>` khi đã kết nối.
  - Cột phải: "Hiển thị".
  - Mở rộng khu Server (khi lỗi kết nối) vẫn nằm gọn trong 600px.
- **Phong cách macOS** (theo System Settings):
  - Font hệ thống (`-apple-system`, SF Pro). Nền cửa sổ xám nhạt; các nhóm tuỳ chọn là khối bo góc 10px nền trắng ("grouped inset"), mỗi dòng có nhãn bên trái, điều khiển bên phải, ngăn bằng đường kẻ mảnh thụt lề.
  - Màu nhấn duy nhất là xanh hệ thống `#007AFF` (dark: `#0A84FF`).
  - Checkbox hiển thị thành công tắc (switch); vẫn là `<input type="checkbox">` để giữ truy cập bàn phím.
  - Segmented control kiểu macOS: rãnh xám, mục đang chọn là "viên" nền trắng có bóng nhẹ, không tô màu nhấn.
  - Nút kiểu macOS: bo 6px, bóng mảnh; nút chính là gradient xanh nhẹ.
  - Bản tối theo bảng màu tối của macOS (`#1E1E1E` nền, `#2C2C2E` khối).
- **Token CSS** trên `:root`, có bản cho `prefers-color-scheme: dark`:
  - `--accent` là màu nhấn duy nhất;
  - `--danger-bg`/`--danger-fg` dùng cho nút gỡ;
  - thêm `--muted`, `--border`, `--ok`, `--bad`, `--group` (nền khối), `--separator`.
- **Nút:**
  - `.btn-primary`: nền `--accent`, chữ trắng. Một nút chính mỗi khu: Kiểm tra / Bật / Áp dụng / Lưu.
  - `.btn-secondary`: nền khối, viền mảnh, bóng nhẹ.
  - `.btn-danger`: nền đỏ nhạt, chữ đỏ (Gỡ .srt).
- **Tuỳ chọn:** mỗi tuỳ chọn có nhãn và một dòng mô tả `.hint` màu `--muted`. Ví dụ "Khung thuật ngữ — nghĩa tiếng Việt của thuật ngữ, góc trái phía trên phụ đề".
- **Chế độ hiển thị:** đổi từ 3 radio thành nhóm 3 nút kiểu segmented: `EN` / `VI` / `Song ngữ`. Bên dưới là một dòng mô tả chế độ đang chọn. Vẫn là `<input type="radio">` để giữ truy cập bàn phím.
- **Thanh kéo:** `<input type="range">` kèm `<output>` hiện giá trị (`30%`).
  - *Sửa 2026-11-15 sau kiểm thử:* bản đầu ghi `storage.sync` ở mỗi `input` với throttle 100ms (~10 lần/giây). Hạn mức của `storage.sync` là 120 lần/phút, nên kéo liên tục quá ~12 giây là bị từ chối. Đo thực tế: kéo 15 giây có 43/144 lần ghi lỗi, overlay khựng, và giá trị cuối có thể không được lưu.
  - Sự kiện `input` **không ghi storage**. Popup gửi `previewSettings {bottomOffset | bgOpacity}` tới content script của tab đang mở (`chrome.tabs.sendMessage`), content script áp ngay lên overlay. Không có content script thì bỏ qua.
  - Sự kiện `change` (thả chuột, hoặc mỗi lần bấm phím mũi tên) ghi `chrome.storage.sync`, debounce 300ms, nên giữ phím mũi tên chỉ ghi một lần sau khi nhả.
  - Ghi lỗi (vượt hạn mức) thì thử lại sau 5 giây, tối đa 12 lần, đủ phủ một cửa sổ hạn mức 1 phút, trong lúc popup còn mở. Popup đóng (`pagehide`) khi còn lần ghi đang chờ debounce thì ghi ngay.

- *Thay thế đã cân nhắc:* giữ fieldset và chỉ thêm thẻ trạng thái.
  - Bị loại vì cần học cách trình bày của Subtitle Overlay. Fieldset không có mô tả và không phân cấp nút.
- *Thay thế đã cân nhắc (2026-11-14):* giữ một cột và chỉ tăng chiều rộng.
  - Bị loại vì chiều cao một cột vượt 600px, vẫn phải cuộn.

### D40. Chọn file `.srt` ngay trong popup, lưu bản nháp ngay khi chọn

*Sửa ngày 2026-11-14 (lần 2). Bản đầu dùng cửa sổ popup 460×440 (`chrome.windows.create`), bản sửa lần 1 dùng tab riêng `srt.html`. Chốt: bỏ nút "Nạp .srt" và trang riêng, thay bằng mục chọn file EN/VI nằm luôn trong popup; giữ nút Áp dụng; bỏ bảng xem trước toàn bộ cue.*

**Bố cục** — khối "FILE .SRT" ở cột trái popup, ngay dưới thẻ video (D38), trên khối Server:

- Chỉ hiện khi tab là trang xem video và content script trả lời `getStatus`. Trang khác hoặc tab cần tải lại thì ẩn.
- Hai dòng **Tiếng Anh** / **Tiếng Việt**. Mỗi dòng có nhãn, nút "Chọn file…" (`<input type="file" accept=".srt">` ẩn) và một dòng thông tin:
  - chưa có gì: "Chưa chọn";
  - file trong bản nháp: tên file, "n cue · 00:00:01–01:12:30", nhãn "chưa áp dụng" và nút "×" bỏ file đó;
  - file đang dùng (nguồn `file`, lấy từ `files` của `getStatus`): tên file, nhãn "đang dùng";
  - file lỗi: tên file và thông báo lỗi màu đỏ.
- Dưới tên file là dòng chữ của cue đầu tiên, cắt một dòng (`title` chứa đủ 2 dòng đầu), để nhận ra chữ lỗi mã hoá.
- Hàng nút cuối khối:
  - có bản nháp: "Bỏ chọn" (`.btn-secondary`) và "Áp dụng" (`.btn-primary`);
  - không có bản nháp, video đang dùng nguồn `file`: "Gỡ .srt" (`.btn-danger`);
  - còn lại: không có nút.
- Không nhận kéo thả: muốn kéo file phải bấm sang Finder/Explorer, popup sẽ đóng trước khi thả.

**Bản nháp chống mất khi popup đóng**

- Thử thực tế (2026-11-14, Chrome trên Mac): mở hộp chọn file rồi **huỷ** thì popup đóng; **chọn file** thì popup không đóng. Subtitle Overlay lưu file đã chọn nên popup có đóng cũng không mất.
- Vì vậy mỗi file chọn xong được đọc (`File.text()` → `parseSrt`) và ghi ngay vào `chrome.storage.local["srtDraft"]`:

  ```
  {videoId, en?: {name, cues: [{start, end, text}], skipped}, vi?: {…}}
  ```

  - Chỉ một bản nháp tại một thời điểm. Chọn file cho video khác thì bản nháp cũ bị thay.
  - Mở lại popup trên cùng video thì bản nháp hiện lại đúng như trước khi đóng.
  - File lỗi không ghi vào bản nháp; bản nháp của ngôn ngữ đó giữ nguyên.
- **Áp dụng** (`planSrtApply` trong `cues.js`, hàm thuần):
  - Ngôn ngữ có trong bản nháp: dùng track của bản nháp.
  - Ngôn ngữ không có trong bản nháp nhưng video đang dùng nguồn `file` có ngôn ngữ đó: tách lại track từ cue đã lưu bằng `splitTrack(cues, lang)` (gộp các cue liền nhau cùng chữ), giữ tên file cũ. Nhờ vậy đổi riêng file VI không làm mất EN.
  - Ghép bằng `mergeTracks` (D41), ghi `srt:<id>` (D42), rồi xoá `srtDraft`. Content script tải lại phụ đề qua `storage.onChanged`.
  - Lỗi quota: báo trong khối theo requirement "Giới hạn lưu trữ", bản nháp giữ nguyên.
- **Bỏ chọn** xoá `srtDraft`. **Gỡ .srt** xoá `srt:<id>` (như trước).
- Không cần quyền mới: popup đã dùng `chrome.storage.local`.

- *Thay thế đã cân nhắc:* tab riêng `srt.html` có bảng xem trước toàn bộ cue (bản sửa lần 1).
  - Không chọn: muốn thao tác ngay trong popup, không mở thêm tab.
- *Thay thế đã cân nhắc:* cửa sổ popup nhỏ bằng `chrome.windows.create` (bản đầu).
  - Bị loại vì là một cửa sổ nổi thêm ngoài Chrome.
- *Thay thế đã cân nhắc:* chọn file xong là áp dụng luôn (như Subtitle Overlay).
  - Chọn giữ nút Áp dụng: tránh áp nhầm file, và đúng requirement "chỉ áp dụng khi bấm xác nhận".
- *Rủi ro đã biết khi chọn file trong popup:* popup có thể đóng khi hộp chọn file mở ra, làm mất sự kiện `change`. Có báo cáo trên Windows, macOS và Ubuntu:
  - Stack Overflow [25536011](https://stackoverflow.com/questions/25536011), [16257778](https://stackoverflow.com/questions/16257778);
  - Mozilla [bug 1292701](https://bugzilla.mozilla.org/show_bug.cgi?id=1292701).

  Thử thực tế trên Mac cho thấy chọn file thì popup không đóng. Máy Windows khác phải kiểm ở task 9.3. Nếu ở đó popup đóng trước khi nhận file, quay lại phương án tab riêng.
- *Thay thế đã cân nhắc:* kéo thả `.srt` lên player.
  - Không chọn: khó khám phá, và phải đoán EN/VI theo tên file.
- *Thay thế đã cân nhắc:* tạo `<input type="file">` trong content script rồi `click()` theo message từ popup.
  - Bị loại vì message từ popup không mang user activation của trang, nên trình duyệt chặn hộp chọn file.

### D41. `parseSrt` và `mergeTracks` là hàm thuần trong `cues.js`

**`parseSrt(text)`** trả `{cues: [{start, end, text}], skipped}`.

- Bỏ BOM, chuẩn hoá `\r\n` thành `\n`, tách khối theo dòng trống.
- Mỗi khối:
  - dòng số thứ tự là tuỳ chọn;
  - dòng thời gian khớp `HH:MM:SS[,.]mmm --> HH:MM:SS[,.]mmm`, cho phép phần đuôi vị trí kiểu VTT sau timestamp;
  - phần còn lại là chữ.
- Chữ: bỏ thẻ `<…>` và `{\…}`, nối các dòng bằng khoảng trắng, gộp khoảng trắng thừa.
- Khối hỏng (không có dòng thời gian, `end <= start`, chữ rỗng) thì `skipped += 1`.
- Kết quả sắp theo `start`.
- File không có cue hợp lệ nào thì ném lỗi có thông điệp tiếng Việt.

**`mergeTracks(en, vi)`** trả `[{start, end, en, vi, terms: []}]`.

- Quét ranh giới: lấy mọi mốc `start`/`end` của hai track, sắp tăng dần.
- Với mỗi khoảng `[t_i, t_{i+1})`, lấy chữ EN đang hiệu lực và chữ VI đang hiệu lực. Cue chồng nhau trong cùng track thì nối bằng khoảng trắng.
- Bỏ khoảng mà cả hai rỗng. Gộp các khoảng liền nhau có cùng cặp chữ.
- Kết quả thoả bất biến mà `findCueIndex` cần: sắp theo `start`, không chồng thời gian.
- Hai file cùng thời gian (trường hợp file do pipeline xuất) cho đúng các cue gốc.
- Thiếu một track thì track đó là chuỗi rỗng. `setLine` đã ẩn dòng rỗng (`.vietsub-empty`).

- *Thay thế đã cân nhắc:* ghép theo chỉ số cue.
  - Bị loại vì sai khi hai file có số cue khác nhau, ví dụ file `.srt` lấy từ nguồn khác.
- *Thay thế đã cân nhắc:* giữ hai track riêng và tìm cue cho từng track trong `frame()`.
  - Bị loại vì phải đổi renderer, `state.cues` và `getSubs`, trái mục tiêu "một con đường hiển thị".

### D42. Lưu trong `chrome.storage.local`, nguồn đọc "file" đứng đầu danh sách

**Khoá** `srt:<videoId>`. Giá trị:

```
{v: 1, files: {en?: "en.srt", vi?: "vi.srt"}, cues: [{start, end, en, vi}], savedAt}
```

- Chỉ lưu cue đã ghép, không lưu văn bản gốc.
- `popup.js` ghi bằng `chrome.storage.local.set` khi bấm Áp dụng (D40). Lỗi quota (thông điệp chứa `QUOTA`) thì hiện lỗi theo spec.
- Hạn mức của `storage.local` là 10 MB nếu không có `unlimitedStorage`.
  - Ước tính video 80 phút khoảng 1.500 cue × 2 ngôn ngữ, khoảng 0,3–0,5 MB JSON. Vậy chứa được khoảng 20 video.
  - Nguồn: [chrome.storage – QUOTA_BYTES](https://developer.chrome.com/docs/extensions/reference/api/storage#property-local-QUOTA_BYTES).

**Nguồn đọc**

- `api.js` thêm `createFileSource({getItem})`: `{name: "file", getSubs(id)}` đọc `srt:<id>`.
  - Có thì trả `{cues, glossary: [], files}`.
  - Không có thì trả `null`.
- `createClient` nhận `deps.firstReadSources` và dựng `[...firstReadSources, local, ...extraReadSources]`. Background truyền `createFileSource` với `chrome.storage.local.get`.
- `readSubs` dừng ở nguồn đầu tiên có phụ đề, nên server không bị gọi khi có bản nạp tay.
  - Trạng thái nút là `on`, nên không có `createJob`.
  - Cue không có `terms`, nên khung thuật ngữ tự ẩn.
  - `source !== "local"`, nên `panel.setVideo(null)`.

**Tải lại khi đổi**

- `content.js` nghe `chrome.storage.onChanged` (area `local`, khoá `srt:<videoId hiện tại>`) rồi gọi `loadSubs()`.
- Áp dụng cho cả nạp lẫn gỡ. "Gỡ .srt" trong popup chỉ cần `chrome.storage.local.remove`.

- *Thay thế đã cân nhắc:* thêm quyền `unlimitedStorage`.
  - Bị loại vì chưa cần: 20 video là đủ cho nhu cầu tạm trước `add-cloud-sync`, và không thêm quyền là một non-goal.
- *Thay thế đã cân nhắc:* content script tự đọc storage trước khi gọi `getSubs`.
  - Bị loại vì tách logic ưu tiên nguồn ra hai nơi. `add-cloud-sync` sẽ phải sửa cả hai.
- *Thay thế đã cân nhắc:* IndexedDB.
  - Bị loại vì mỗi origin (trang extension, background) phải mở DB riêng, và không có sự kiện thay đổi sẵn như `storage.onChanged`.

### D43. Vị trí và độ mờ nền là hai cài đặt mới trong `storage.sync`, áp bằng biến CSS

**Cài đặt mới**

- `bottomOffset`: số nguyên 2–40, đơn vị % chiều cao player, mặc định 4.
- `bgOpacity`: số nguyên 0–100, bước 5, mặc định 75.
- `normalizeSettings` kẹp giá trị vào khoảng cho phép. Giá trị không phải số thì dùng mặc định.

**Áp dụng**

- `applySettings` đặt hai biến trên `.vietsub-root`:
  - `--vietsub-bottom: <n>%`;
  - `--vietsub-bg: <n/100>`.
- `overlay.css`:
  - `.vietsub-stack { bottom: max(var(--vietsub-bottom), 13%, 64px) }`: thanh điều khiển đang hiện thì không che phụ đề.
  - Quy tắc autohide sinh trong `content.js` đổi thành `bottom: var(--vietsub-bottom)`.
  - `.vietsub-line span` và `.vietsub-terms` dùng `background: rgba(8, 8, 8, var(--vietsub-bg))`. Khung thuật ngữ đổi từ 0,78 thành dùng chung giá trị (mặc định 0,75), chênh lệch không thấy được.
  - Hộp thông báo (`.vietsub-notice`) giữ nền đặc để luôn đọc được.
- Giá trị mặc định 4% bằng vị trí hiện tại khi thanh điều khiển ẩn. Khi thanh điều khiển hiện, `max(...)` cho ra 13%/64px như cũ. Vậy người dùng chưa chỉnh gì thấy giống hệt trước.
- `%` của `bottom` tính theo chiều cao khối chứa (`.vietsub-root`, `inset: 0` trong player), nên đúng ở chế độ mặc định, chế độ rạp và toàn màn hình.

- *Thay thế đã cân nhắc:* khoảng cách theo px.
  - Bị loại vì đổi kích thước player (rạp, toàn màn hình) làm vị trí tương đối thay đổi.
- *Thay thế đã cân nhắc:* độ mờ riêng cho khung thuật ngữ.
  - Bị loại vì phạm vi chỉ gồm "vị trí, độ mờ". Một thanh kéo đủ dùng và giữ popup gọn.

### D44. Xung đột cho phép/luôn dịch: dữ liệu trong báo cáo, so khớp ở panel

**Báo cáo** `ReviewReport` thêm các trường (đều chữ thường, sắp xếp):

- `allowlist: list[str]`: file người dùng, không gồm `BUILTIN_ALLOW`.
- `builtin_allow: list[str]`: khoảng 50 từ, để panel nêu được trường hợp "từ có sẵn".
- `excluded: list[str]`.
- `conflicts: list[{allow: str, excluded: str}]`.

**So khớp:** hai từ xung đột khi `_forms(a) & _forms(b)` khác rỗng. Đây là cùng quy tắc số nhiều/sở hữu với D21 quy tắc 7.

- `review.js` có bản JS `wordForms`/`sameWord` của `_forms`.
- Test hai phía dùng chung một bảng ca (`parameters`/`parameter`, `classes`/`class`, `data set`/`Data Set`, `model's`/`model`, `as`/`a` không khớp vì `len ≤ 2`, `bus`/`bu` khớp theo đúng `_forms`…), chép thành fixture ở cả pytest và `node --test`.

**Panel**

- **`doAllow(word)`:**
  - Có `excluded` khớp: thanh xác nhận thêm dòng "“layer” đang được đánh dấu luôn dịch (`layer: ~`). Accept sẽ gỡ mục đó khỏi file ghi đè."
  - Gửi `allowWord {word, resolve: true, videoId}`.
- **"Luôn dịch" / "Loại trừ" / "Loại trừ thuật ngữ"** (cùng đi qua `doSaveGlossary` với `exclude`):
  - Có `allowlist` khớp: thanh xác nhận thêm dòng nêu xung đột. Gửi kèm `unallow: [các từ khớp trong allowlist]`.
  - Chỉ khớp `builtin_allow`: thêm dòng "“video” thuộc danh sách có sẵn — vẫn không bị báo dù đã luôn dịch". Không gửi `unallow`.
- **Xung đột có sẵn** (`conflicts` không rỗng):
  - Một dải cảnh báo dưới header, hiện ở mọi tab, mỗi xung đột một dòng có hai nút.
  - "Giữ luôn dịch" gửi `saveGlossary {exclude: [excluded], unallow: [allow]}`. `exclude` đã có thì là no-op theo D30.
  - "Giữ cho phép" gửi `allowWord {word: allow, resolve: true, videoId}`.
  - Cả hai qua thanh Accept.
  - Dải này không đổi `counts`/`open`.

- *Thay thế đã cân nhắc:* server tự kiểm tra xung đột ở mỗi thao tác và trả 409 kèm câu hỏi.
  - Bị loại vì thêm một vòng request trước Accept, và panel phải xử lý thêm một loại lỗi.
  - Có dữ liệu trong báo cáo thì thanh xác nhận nêu được xung đột ngay, không gọi mạng.
- *Thay thế đã cân nhắc:* tab riêng "Xung đột".
  - Bị loại vì xung đột hiếm (hiện có 1), mà tab riêng dễ bị bỏ qua.

### D45. Gỡ từ khỏi hai file: sửa văn bản theo vị trí node, `.bak`, đọc lại kiểm tra

**Hàm mới trong `overrides_writer.py`**

- `remove_allowed_words(path, words) -> list[str]`:
  - `yaml.compose` lấy `SequenceNode`. Với mỗi phần tử khớp `_forms`, xoá trọn dòng chứa nó (từ đầu dòng tới hết `\n`, gồm comment cuối dòng).
  - Trả các từ đã gỡ. Không có gì để gỡ thì không ghi.
- `remove_excluded(path, words) -> list[str]`:
  - Chỉ gỡ mục có value là `~`/null, khớp `_forms`. Mục có nghĩa thì không đụng tới.
  - Xoá trọn dòng của cặp key/value.
- Cả hai làm theo D30:
  - từ chối khi file sai cú pháp;
  - chép `.bak` (`english_allowlist.yaml.bak`, `glossary_overrides.yaml.bak`);
  - ghi nguyên tử;
  - đọc lại kiểm tra, lỗi thì khôi phục.

**API**

- `AllowRequest` thêm `resolve: bool = False`, `video_id: str | None = None`.
  - `resolve` thì gọi `add_allowed_word` rồi `remove_excluded`.
  - `remove_excluded` lỗi thì khôi phục allowlist từ `.bak` rồi trả lỗi.
  - Có `video_id` và có mục bị gỡ thì kiểm tra `_not_busy`, rồi `reglossary(video_id)`. Gỡ `từ: ~` có thể làm thuật ngữ trở lại glossary.
  - Trả `{ok, added, unexcluded}`.
- `GlossaryRequest` thêm `unallow: list[str] = []` (tối đa 20).
  - Kiểm tra cú pháp cả hai file trước, rồi chạy `remove_allowed_words` → `apply_override_edits` → `reglossary`.
  - `apply_override_edits` lỗi thì khôi phục allowlist từ `.bak`.
- `api.js` kiểm tra payload mới: `unallow` là danh sách chuỗi không rỗng, `resolve` là boolean.

- *Thay thế đã cân nhắc:* endpoint riêng `DELETE /review/allowlist/{word}` và `DELETE /review/excluded/{word}`.
  - Bị loại vì mỗi lựa chọn trong panel sẽ thành hai request không nguyên tử. Lỗi giữa chừng để lại trạng thái nửa vời mà client phải tự khôi phục.
- *Thay thế đã cân nhắc:* `yaml.safe_dump` lại allowlist.
  - Bị loại vì mất comment đầu file (lý do giống D30).

### D46. Không thêm quyền, không đổi `PIPELINE_VERSION`

- Quyền hiện có (`storage`, host loopback và youtube.com) đủ cho mọi thứ trên: `chrome.tabs.sendMessage`/`query` và `storage.local`.
- Server chỉ thêm trường vào báo cáo và thêm tham số tuỳ chọn có giá trị mặc định. Client cũ vẫn chạy.
- Không bước pipeline nào đổi đầu ra.

- *Thay thế đã cân nhắc:* quyền `tabs` để đọc tiêu đề video cho thẻ trạng thái.
  - Bị loại: thẻ dùng ID video. Nếu cần tiêu đề, content script đọc từ `document.title` và trả trong `getStatus`, không cần quyền. Đây là chi tiết tuỳ chọn khi làm task.

## Risks / Trade-offs

- [Quy tắc `_forms` ở JS và Python lệch nhau] → Dùng chung bảng ca test hai phía (D44). Server vẫn là nơi tính `conflicts` cho dải cảnh báo.
- [Hết hạn mức 10 MB khi nạp nhiều video] → Báo lỗi rõ theo spec. Gỡ từng video qua popup. `add-cloud-sync` sẽ thay phần lớn nhu cầu nạp tay.
- [File `.srt` không phải UTF-8 (UTF-16, Windows-1258)] → `File.text()` cho ra chữ lỗi. `parseSrt` vẫn đọc được timestamp nên khó phát hiện tự động. Popup hiện chữ của cue đầu tiên dưới tên file (đủ 2 dòng trong `title`) để người dùng tự nhận ra. File do pipeline xuất luôn là UTF-8.
- [Tab mở trước khi extension được tải lại không có content script] → Thẻ trạng thái báo "Tải lại trang video" thay vì im lặng (D38).
- [Ghi `storage.sync` liên tục khi kéo thanh trượt chạm hạn mức] → ~~Throttle 100ms~~ (kiểm thử 2026-11-15 cho thấy vẫn vượt hạn mức). Trong lúc kéo, popup chỉ gửi message xem trước tới content script. Chỉ `change` mới ghi storage (debounce 300ms, lỗi thì thử lại mỗi 5 giây, tối đa 12 lần), nên mỗi lần kéo chỉ tốn một lần ghi. Còn lại: nếu popup đóng trong lúc đang chờ thử lại thì overlay giữ giá trị xem trước, nhưng storage vẫn là giá trị cũ. Chỉ xảy ra khi đã có hơn 120 lần ghi trong phút đó.
- [Gỡ `từ: ~` làm thuật ngữ trở lại glossary của các video khác] → File ghi đè dùng chung cho mọi video. Thanh xác nhận nêu "áp dụng cho mọi video". Chỉ video đang xem được `reglossary` ngay; video khác lấy glossary mới ở lần `reglossary`/dịch sau (hành vi sẵn có của D10).
- [Phụ đề nạp tay của video A vẫn thắng sau khi server đã dịch xong A] → Đúng theo thiết kế. Thẻ trạng thái luôn ghi nguồn "File .srt" và có nút "Gỡ .srt" để quay về server.

## Migration Plan

- Không cần di trú dữ liệu.
  - Cài đặt mới thiếu trong `storage.sync` được `normalizeSettings` điền mặc định, nên giao diện giữ nguyên như trước.
  - Báo cáo thêm trường. Panel cũ (nếu chưa tải lại extension) bỏ qua trường lạ.
- Thứ tự triển khai: server trước (trường mới, tham số tuỳ chọn), rồi extension.
- Rollback:
  - Trả extension về commit trước. Khoá `srt:*` trong `storage.local` thừa nhưng vô hại; xoá bằng cách gỡ cài đặt extension, hoặc chạy `chrome.storage.local.clear()` trong DevTools của service worker.
  - Server cũ không hiểu `resolve`/`unallow` thì bỏ qua (pydantic mặc định bỏ trường lạ), nên không có ghi sai.
- Xung đột `data set` hiện có được xử lý bằng chính dải cảnh báo mới khi nghiệm thu.
