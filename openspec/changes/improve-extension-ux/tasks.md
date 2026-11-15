# Tasks

Thứ tự theo phụ thuộc:

1. server (gỡ từ, báo cáo xung đột);
2. hàm thuần của extension;
3. overlay;
4. nguồn đọc "file";
5. chọn file `.srt` trong popup;
6. content script;
7. popup;
8. panel;
9. nghiệm thu.

Task có bước kiểm tra thủ công trong Chrome chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test:
- server: `cd server && uv run pytest`
- extension: `cd extension && node --test tests/`

## 1. Server: gỡ từ khỏi danh sách cho phép và file ghi đè (`translation-review`, D45)

- [x] 1.1 `overrides_writer.remove_allowed_words(path, words)`:
  - Xoá trọn dòng của phần tử khớp `_forms`, giữ comment và các dòng khác.
  - Chép `.bak`, ghi nguyên tử, đọc lại kiểm tra.
  - File sai cú pháp: `AllowlistError`, không ghi. Không có gì để gỡ: không ghi, không tạo `.bak`.

  Xác minh: `test_overrides_writer.py` có các ca:
  - scenario "Gỡ từ khỏi danh sách cho phép" (`Data Set`, comment đầu file còn);
  - dạng số nhiều;
  - comment cuối dòng của mục bị gỡ cũng mất;
  - file hỏng không đổi;
  - không khớp thì không có `.bak`.
- [x] 1.2 `overrides_writer.remove_excluded(path, words)`:
  - Chỉ gỡ mục có value `~`/null khớp `_forms`. Mục có nghĩa (chuỗi hoặc `{vi, aliases}`) không đổi.
  - Xoá trọn dòng, có `.bak` và đọc lại kiểm tra như D30.

  Xác minh: test với file mẫu giống `~/.vietsub/glossary_overrides.yaml`, gồm comment nhóm, `layer: ~ # lớp` và mục mapping block:
  - gỡ `layer` chỉ mất đúng một dòng;
  - gỡ `loss` (có nghĩa) không đổi gì;
  - file hỏng thì `OverridesError`.
- [x] 1.3 `models.ReviewReport` thêm `allowlist`, `builtin_allow`, `excluded` và `conflicts: list[ReviewConflict(allow, excluded)]`. `review_actions.build_report` điền các trường này (chữ thường, sắp xếp; xung đột so bằng `_forms`, không tính `BUILTIN_ALLOW`). `counts`/`open` không đổi.

  Xác minh: `test_review_actions.py` có đủ 3 scenario của requirement "Báo cáo kiểm tra nêu xung đột…", cộng một ca số đếm giống hệt khi thêm/bớt xung đột.
- [x] 1.4 `api.py`: `AllowRequest` thêm `resolve`, `video_id` và `GlossaryRequest` thêm `unallow` (≤ 20, chuỗi không rỗng), theo luồng D45:
  - kiểm tra cú pháp cả hai file trước khi ghi;
  - lỗi ở file thứ hai thì khôi phục file thứ nhất từ `.bak`;
  - có `video_id` thì kiểm tra `_not_busy` và `reglossary`.

  Xác minh: `test_api_review.py` có các ca:
  - scenario "Cho phép kèm giải quyết xung đột" và "Cho phép không kèm giải quyết xung đột";
  - "Luôn dịch kèm gỡ khỏi danh sách cho phép";
  - "File ghi đè hỏng khi có yêu cầu gỡ" (cả hai file giữ nguyên byte);
  - 409 khi video có job;
  - request cũ không có trường mới vẫn chạy như trước.

  Chạy `uv run pytest` xanh toàn bộ.
- [x] 1.5 Bảng ca so khớp dạng từ dùng chung: `server/tests/fixtures/word_forms_cases.json` gồm `[a, b, khớp?]`, ví dụ `parameters/parameter`, `classes/class`, `Data Set/data set`, `model's/model`, `bus/bu`, `layer/layers`, `cost/costs`, `as/a`.

  Xác minh: test pytest chạy mọi ca qua `_forms` và đạt. File này được dùng lại ở 2.4.

## 2. Extension: hàm thuần (`cues.js`, `review.js`)

- [x] 2.1 `cues.js`:
  - `DEFAULT_SETTINGS` thêm `bottomOffset: 4`, `bgOpacity: 75`.
  - `normalizeSettings` kẹp `bottomOffset` vào 2–40 (số nguyên) và `bgOpacity` vào 0–100 (làm tròn bội 5); giá trị không phải số thì dùng mặc định.
  - Chuyển `STAGE_LABELS` từ `content.js` sang `cues.js` để popup dùng chung.

  Xác minh: `tests/cues.test.js` có các ca:
  - thiếu khoá → mặc định;
  - `bottomOffset: 99` → 40, `-1` → 2, `"abc"` → 4;
  - `bgOpacity: 42` → 40;
  - `STAGE_LABELS.translation === "dịch"`.
- [x] 2.2 `cues.parseSrt(text)` theo D41:
  - BOM, `\r\n`;
  - dấu `,`/`.` ở phần mili giây;
  - cue nhiều dòng, bỏ thẻ;
  - khối hỏng đếm vào `skipped`;
  - sắp theo `start`;
  - không có cue hợp lệ thì ném lỗi tiếng Việt.

  Xác minh: test có ba scenario của requirement "Đọc file .srt", cộng thêm:
  - file `vi.srt` thật trong `server/tests/fixtures` (nếu có), hoặc một file do `srt.py` sinh trong fixture: số cue và thời gian khớp;
  - BOM + CRLF;
  - timestamp `00:01:02.345`.
- [x] 2.3 `cues.mergeTracks(en, vi)` theo D41 (quét ranh giới, gộp khoảng liền nhau trùng chữ, `terms: []`).

  Xác minh: test có các ca:
  - scenario "Hai file cùng thời gian" (kết quả bằng cue gốc);
  - scenario "Hai file lệch ranh giới" (các mốc 1,5 / 3 / 4,5 giây qua `findCueIndex`);
  - chỉ EN hoặc chỉ VI;
  - cue chồng nhau trong cùng một track;
  - kết quả luôn sắp theo `start` và không chồng thời gian.
- [x] 2.4 `review.js`: `wordForms(word)` và `sameWord(a, b)` là bản JS của `_forms`. `conflictFor(word, list)` trả các từ khớp trong danh sách.

  Xác minh: `tests/review.test.js` đọc `server/tests/fixtures/word_forms_cases.json` (từ 1.5) và mọi ca đạt.

## 3. Overlay: vị trí và độ mờ nền (`youtube-overlay`, D43)

- [x] 3.1 `overlay.css` và `content.js`:
  - `applySettings` đặt `--vietsub-bottom` và `--vietsub-bg`.
  - `.vietsub-stack` dùng `bottom: max(var(--vietsub-bottom), 13%, 64px)`.
  - Quy tắc autohide sinh trong `injectDynamicStyle` dùng `var(--vietsub-bottom)`.
  - Nền `.vietsub-line span` và `.vietsub-terms` dùng `rgba(8, 8, 8, var(--vietsub-bg))`.
  - `.vietsub-notice` giữ nguyên.

  Xác minh:
  - `node --test` xanh.
  - Thủ công: với cài đặt mặc định, vị trí phụ đề giống trước khi sửa (so ảnh chụp khi thanh điều khiển hiện và khi ẩn).
  - Thủ công: `chrome.storage.sync.set({bottomOffset: 30, bgOpacity: 0})` trong DevTools làm phụ đề dời lên và mất nền ngay.
- [x] 3.2 Cập nhật `extension/README.md`: mục "Tuỳ chọn hiển thị" mô tả hai thanh kéo, giá trị mặc định và quy tắc không bị thanh điều khiển che.

  Xác minh: đọc lại README khớp hành vi ở 3.1.

## 4. Nguồn đọc "file" trong `api.js` (`subtitle-file-import`, D42)

- [x] 4.1 `api.js`:
  - `createFileSource({getItem})` đọc khoá `srt:<id>` và trả `{cues, glossary: [], files}` hoặc `null`. Dữ liệu hỏng (không có mảng `cues`) thì coi như không có.
  - `createClient` nhận `firstReadSources` và dựng `[...firstReadSources, local, ...extraReadSources]`.
  - `background.js` truyền nguồn file với `chrome.storage.local.get`.

  Xác minh: `tests/api.test.js` có các ca:
  - có bản nạp tay thì `getSubs` trả `source: "file"` và `fetch` (mock) không được gọi;
  - không có bản nạp tay thì vẫn gọi server như cũ;
  - server không chạy nhưng có bản nạp tay thì trả `found`, không ném `unreachable`;
  - dữ liệu hỏng thì đi tiếp tới server.
- [x] 4.2 `api.js`:
  - `allowWord` nhận `{word, resolve, videoId}`; `saveGlossary` nhận `unallow`.
  - Kiểm tra payload: `resolve` là boolean; `unallow` là danh sách chuỗi không rỗng, tổng `exclude + terms` vẫn ≤ 20, `unallow` ≤ 20.
  - Body gửi server theo đúng tên trường ở 1.4.

  Xác minh: test payload hợp lệ và không hợp lệ, cùng body `fetch` mock nhận được.

## 5. Chọn file `.srt` trong popup (`subtitle-file-import`, D40)

*Sửa 2026-11-14 (lần 2): bỏ cửa sổ/tab riêng `srt.html`, chọn file ngay trong popup, lưu bản nháp ngay khi chọn.*

- [x] 5.1 `cues.js` — hàm thuần:
  - `splitTrack(cues, lang)`: tách track `[{start, end, text}]` của một ngôn ngữ từ cue đã ghép, bỏ khoảng chữ rỗng, gộp các cue liền nhau cùng chữ.
  - `planSrtApply(draft, applied)`: từ bản nháp `{videoId, en?, vi?}` và bản đang lưu `{files, cues}` (có thể `null`) trả `{files, cues}` để ghi `srt:<id>`. Ngôn ngữ có trong bản nháp lấy từ bản nháp; ngôn ngữ chỉ có trong bản đang lưu lấy bằng `splitTrack`, giữ tên file cũ. Bản nháp rỗng thì trả `null`.

  Xác minh: `tests/cues.test.js` có các ca:
  - `splitTrack(mergeTracks(en, vi), "en")` trả lại đúng `en` (cả ca hai file lệch ranh giới);
  - scenario "Đổi riêng một file": nháp chỉ có VI mới, bản đang lưu có EN + VI thì kết quả có EN cũ, VI mới, `files` đúng;
  - nháp rỗng thì `null`; chưa có bản đang lưu thì chỉ dùng bản nháp.
- [x] 5.2 `popup.html`/`popup.js` — khối "FILE .SRT" dưới thẻ video (D40):
  - Hai dòng Tiếng Anh / Tiếng Việt, mỗi dòng có "Chọn file…", tên file, "n cue · khoảng thời gian", chữ cue đầu (cắt một dòng, `title` đủ 2 dòng), nhãn "chưa áp dụng"/"đang dùng", nút "×" bỏ file nháp, hoặc lỗi.
  - Chọn file → `parseSrt` → ghi ngay `chrome.storage.local["srtDraft"]`; mở lại popup trên cùng video thì hiện lại bản nháp.
  - "Áp dụng" → `planSrtApply` → `mergeTracks` → ghi `srt:<id>` → xoá `srtDraft`. "Bỏ chọn" xoá `srtDraft`. "Gỡ .srt" khi không có nháp và nguồn là `file`.
  - Lỗi quota: thông báo theo requirement "Giới hạn lưu trữ", giữ bản nháp.
  - Khối chỉ hiện trên trang xem video có content script. Popup vẫn cao < 600px, không cuộn.
  - Gỡ `srt.html`, `srt.js` và nút "Nạp .srt".

  Xác minh (thủ công):
  - scenario "Nạp cả hai file", "Popup đóng giữa chừng" (bấm ra ngoài popup sau khi chọn `vi.srt`), "Đổi riêng một file", "Bỏ chọn", "Popup ngoài trang video";
  - chọn một file `.txt` thì dòng đó báo lỗi, bản nháp không đổi;
  - giả lập quota bằng cách tạm sửa `set` ném lỗi `QUOTA_BYTES` thì có thông báo lỗi và bản nháp còn.

## 6. Content script: trạng thái cho popup, bật/tắt, tải lại khi đổi `.srt`

- [x] 6.1 `content.js`:
  - Nghe `getStatus`, trả `{videoId, status, stage, progress, message, serverUrl, source, cueCount, files}` (D38).
  - Nghe `setEnabled {on}`: chỉ đổi khi đang `on`/`off`, trả trạng thái mới.
  - Lưu `state.source` và `state.files` khi `loadSubs` thành công.

  Xác minh (thủ công):
  - trong DevTools của popup, `chrome.tabs.sendMessage(<tab>, {type: "getStatus"})` trả đúng trạng thái ở ba tình huống: video đã dịch, video chưa dịch, server tắt;
  - `setEnabled` tắt và bật được phụ đề, nút player đổi theo.
- [x] 6.2 `content.js`: nghe `chrome.storage.onChanged` (area `local`, khoá `srt:<videoId hiện tại>`) và gọi `loadSubs()`. Video dùng nguồn `file` thì không bật bảng Kiểm tra (đã có sẵn nhờ `source !== "local"`; kiểm tra lại).

  Xác minh (thủ công), theo các scenario của `subtitle-file-import`:
  - "Nạp cả hai file";
  - "Chỉ nạp file tiếng Việt";
  - "Mở lại video đã nạp tay" (server tắt);
  - "Server cũng có phụ đề";
  - "Video khác không bị ảnh hưởng";
  - "Không có khung thuật ngữ";
  - "Không có bảng Kiểm tra".
- [x] 6.3 Cập nhật `extension/README.md`: mục "Nạp .srt thủ công" (cách nạp, ưu tiên hơn server, không có khung thuật ngữ và bảng Kiểm tra, hạn mức lưu trữ, cách gỡ).

  Xác minh: đọc lại README khớp hành vi ở 5.1–6.2.

## 7. Popup: bố cục mới và thẻ trạng thái (`youtube-overlay`, D38–D39)

- [x] 7.1 Viết lại `popup.html`:
  - Rộng 760px, hai cột, phong cách macOS, token CSS và bản dark (D39, sửa 2026-11-14).
  - Ba loại nút `.btn-primary` / `.btn-secondary` / `.btn-danger`; checkbox hiện thành công tắc.
  - Chế độ hiển thị dạng segmented (vẫn là radio).
  - Mỗi tuỳ chọn có dòng mô tả.
  - Hai thanh kéo "Khoảng cách đáy" / "Độ mờ nền" có `<output>`.
  - Khu Server thu gọn bằng `<details>` khi đã kết nối.
  - Fieldset "Kiểm tra bản dịch" cũ được gỡ, vì nội dung chuyển vào thẻ.

  Xác minh (thủ công): ảnh chụp popup ở chế độ sáng và tối để soát. Không có thanh cuộn ngang lẫn dọc, kể cả khi khu Server mở rộng.
- [x] 7.2 `popup.js` — thẻ trạng thái:
  - Gửi `getStatus` lúc mở và mỗi 1 giây.
  - Hiển thị trạng thái, bước và %, nguồn (`SOURCE_LABELS`), số cue, tên file.
  - Nút Bật/Tắt (`setEnabled`), nút "Gỡ .srt" (`chrome.storage.local.remove`, nằm trong khối FILE .SRT, D40).
  - Số mục cần xem kèm nút "Kiểm tra" chỉ khi `source === "local"`.
  - Không có content script: báo "Tải lại trang video" (trang `/watch`) hoặc nhắc mở video.

  Xác minh (thủ công): đủ 5 scenario của "Thẻ trạng thái video trong popup", 2 scenario của "Bật/tắt phụ đề từ popup", 2 scenario của "Gỡ phụ đề nạp tay", và 2 scenario của "Số vấn đề và nút Kiểm tra trong popup" (không hồi quy).
- [x] 7.3 `popup.js` — thanh kéo (D39, sửa 2026-11-15):
  - `input`: `<output>` cập nhật ngay; gửi `previewSettings` tới content script (không ghi storage).
  - `change`: ghi `storage.sync` với debounce 300ms; lỗi thì thử lại mỗi 5 giây, tối đa 12 lần (`saveWithRetry` trong `cues.js`, hàm thuần có test); `pagehide` ghi ngay lần đang chờ.
  - `content.js` nghe `previewSettings`, chỉ nhận `bottomOffset`/`bgOpacity`, chuẩn hoá bằng `normalizeSettings` rồi áp ngay.

  Xác minh:
  - `tests/cues.test.js`: `saveWithRetry` ghi được ngay; lỗi rồi thử lại thành công; hết lượt thì trả `false`.
  - Thủ công: scenario "Đẩy phụ đề lên cao", "Thanh điều khiển hiện ra", "Toàn màn hình", "Bỏ nền", "Ghi nhớ";
  - kéo qua lại liên tục 15 giây: overlay đổi theo suốt lúc kéo, chỉ 1 lần ghi `storage.sync` sau khi thả, giá trị lưu đúng giá trị cuối.
- [x] 7.4 Cập nhật `extension/README.md`: mục "Popup" (thẻ trạng thái, ý nghĩa nguồn, các nút) thay cho đoạn mô tả fieldset cũ.

  Xác minh: đọc lại README khớp 7.1–7.3.

## 8. Panel: cảnh báo xung đột (`youtube-overlay`, D44)

- [x] 8.1 `panel.js`:
  - `doAllow`: dùng `report.excluded` + `conflictFor`. Có xung đột thì thêm dòng nêu xung đột và gửi `allowWord {word, resolve: true, videoId}`.
  - `doSaveGlossary` với `exclude` ("Luôn dịch", "Loại trừ", "Loại trừ thuật ngữ"):
    - khớp `report.allowlist` thì thêm dòng xung đột và gửi `unallow`;
    - chỉ khớp `builtin_allow` thì thêm dòng "vẫn không bị báo", không gửi `unallow`.
  - Không xung đột thì thanh xác nhận giữ nguyên chữ cũ.

  Xác minh:
  - Test `review.js` cho hàm dựng nội dung thanh xác nhận (nếu tách thành hàm thuần) với 5 scenario của requirement "Cảnh báo xung đột khi cho phép hoặc luôn dịch một từ".
  - Thủ công: scenario "Luôn cho phép một từ đang luôn dịch" trên một từ thử, rồi kiểm tra hai file YAML bằng `git diff --no-index` với `.bak`.
- [x] 8.2 `panel.js`: dải cảnh báo xung đột có sẵn dưới header, hiện ở mọi tab.
  - Mỗi dòng có "Giữ luôn dịch" / "Giữ cho phép", đều qua thanh Accept (D44).
  - Dải không đổi số đếm.
  - Theo nguyên tắc thị giác: nút chính đặc màu, nút phụ có viền.

  Xác minh (thủ công) với xung đột thật `data set`:
  - scenario "Xung đột do sửa tay": dải hiện, tổng số mục không đổi;
  - "Giữ luôn dịch": Accept xong thì `data set` mất khỏi allowlist, file ghi đè vẫn có `data set: ~`, dải biến mất;
  - kiểm tra `.bak` được tạo.
- [x] 8.3 Cập nhật `extension/README.md`: bảng "Quy ước Accept" thêm các dòng về xung đột; mục bảng Kiểm tra thêm dải cảnh báo.

  Xác minh: đọc lại README khớp hành vi ở 8.1–8.2.

## 9. Nghiệm thu

- [x] 9.1 Chạy toàn bộ test: `cd server && uv run pytest` và `cd extension && node --test tests/`.

  Xác minh: cả hai xanh. Ghi số test vào `docs/eval-notes.md`.
- [x] 9.2 Kiểm tra hồi quy thủ công của `youtube-overlay`:
  - nút Vietsub đủ trạng thái;
  - chuyển video trong cùng tab;
  - ba chế độ hiển thị;
  - khung thuật ngữ;
  - tua, quảng cáo, toàn màn hình;
  - ẩn phụ đề gốc;
  - bảng Kiểm tra mở từ popup.

  Xác minh: checklist scenario (cũ + mới) trong `docs/eval-notes.md` được xác nhận.
- [x] 9.3 Kịch bản "máy khác": tắt server, nạp `en.srt` + `vi.srt` của một video đã dịch, xem hết 5 phút, đóng và mở lại Chrome, rồi xem tiếp.

  Xác minh: thử tay thấy phụ đề đúng thời gian, không có thông báo server, thẻ ghi "File .srt".

## Workflow follow-up

- Cập nhật memory kế hoạch `add-cloud-sync`:
  - thẻ trạng thái đã có `SOURCE_LABELS`, chỉ cần thêm `cloud`;
  - nguồn "file" đứng trước "local", nên cần chốt thứ tự với "cloud".
- Archive change sau khi hoàn tất các task thủ công.
