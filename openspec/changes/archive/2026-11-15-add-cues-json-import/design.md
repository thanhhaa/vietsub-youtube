# Design

## Context

Lý do và phạm vi: xem `proposal.md`. Hành vi cần đạt: xem các spec delta.

Hiện trạng (sau `improve-extension-ux`, các quyết định D40–D42):

**Popup** (`popup.html`/`popup.js`)
- Khối "FILE .SRT" có hai dòng `.srt-row` (`data-lang="en"`/`"vi"`).
- Chọn file xong thì `parseSrt` đọc file và ghi bản nháp `storage.local["srtDraft"] = {videoId, en?, vi?}`.
- "Áp dụng" gọi `planSrtApply(draft, applied)`, ghi `srt:<id> = {v: 1, files: {en?, vi?}, cues: [{start, end, en, vi}], savedAt}` rồi xoá nháp.
- "Gỡ .srt" xoá `srt:<id>`.

**Nguồn đọc** (`api.js`)
- `createFileSource` đọc `srt:<id>` và luôn trả `{cues, glossary: [], files}`.

**Content script**
- `content.js:102` và `:405`: `state.glossaryMap = buildGlossaryMap(data.glossary)`.
- `renderCue` gọi `termLines(cue, glossaryMap)`. Chữ được chèn bằng `textContent`/`createTextNode`, không dùng `innerHTML`.
- `panel.setVideo(null)` khi `source !== "local"`.
- Nghe `storage.onChanged` trên khoá `srt:<videoId>` để tải lại phụ đề.

Như vậy content script đã hiển thị được khung thuật ngữ nếu nguồn `file` trả `glossary` và `cues[].terms`. Phần thiếu chỉ là đọc, lưu và trả hai trường này.

**`cues.json`** (`VideoResult`, `server/vietsub/models.py:132`)
- Định dạng: `{video_id, glossary: [{en, vi, aliases, source}], cues: [{id, start, end, en, vi, terms}], meta}`.
- Cue của pipeline không chồng thời gian, sắp theo `start`. `en` có thể rỗng khi câu EN ít từ hơn số cue.
- Kích thước thật trong cache hiện có: 42–333 KB, phần lớn là `meta.warnings`.

## Goals / Non-Goals

**Goals:**
- Tái dùng tối đa luồng nạp `.srt`: cùng khoá lưu `srt:<id>`, cùng bản nháp `srtDraft`, cùng nguồn đọc `file`, cùng cơ chế tải lại qua `storage.onChanged`.
- Logic đọc, kiểm tra và lập kế hoạch áp dụng nằm trong hàm thuần ở `cues.js` để test bằng `node --test`.
- Không phải sửa `content.js`.

**Non-Goals:**
- Không kiểm tra `cues.json` theo phiên bản pipeline (`meta.pipeline_version`). Chỉ kiểm tra những trường cần để hiển thị.
- Không dùng `aliases` hay `source` của glossary. Khung thuật ngữ chỉ cần `en` và `vi` (`termLines`).

## Decisions

### D47. `parseCuesJson(text, videoId)` là hàm thuần trong `cues.js`

Trả `{cues: [{start, end, en, vi, terms}], glossary: [{en, vi}], skipped}`, hoặc ném `Error` có thông điệp tiếng Việt.

- Bỏ BOM rồi `JSON.parse`. Lỗi cú pháp thì báo "File không đọc được: không phải JSON".
- Gốc phải là object có `cues` là mảng. Nếu không thì báo "không phải cues.json của Vietsub".
- `video_id`:
  - phải là chuỗi trùng `videoId`;
  - khác thì báo "File thuộc video `<id>`, không phải video đang mở";
  - thiếu thì báo như file không phải `cues.json`.
- Từng cue:
  - `start`, `end` là số hữu hạn với `end > start`;
  - `en`, `vi` là chuỗi (đã `trim`), ít nhất một chuỗi không rỗng;
  - `terms` là mảng thì chỉ giữ phần tử là chuỗi không rỗng; thiếu hoặc sai kiểu thì `[]`;
  - sai bất kỳ điều kiện nào thì `skipped += 1`.
- Sắp theo `start`. Cue có `start` nhỏ hơn `end` của cue vừa nhận thì bị bỏ (`skipped += 1`), để giữ bất biến không chồng thời gian mà `findCueIndex` cần.
- Glossary:
  - không phải mảng thì coi là `[]`;
  - mục hợp lệ có `en`, `vi` là chuỗi không rỗng;
  - trùng `en` (so chữ thường) thì giữ mục đầu;
  - chỉ giữ `{en, vi}`.
- Không còn cue hợp lệ nào thì báo "không có cue hợp lệ nào".
- `meta`, `id` và mọi trường khác bị bỏ, nên dữ liệu lưu nhỏ hơn file gốc.

- *Thay thế đã cân nhắc:* lưu nguyên object `cues.json`, để content script tự lọc.
  - Bị loại: `meta.warnings` chiếm phần lớn dung lượng, làm phí hạn mức 10 MB. Dữ liệu hỏng cũng lọt tới overlay thay vì bị báo ngay ở popup.
- *Thay thế đã cân nhắc:* kiểm tra bằng JSON Schema (thư viện như Ajv).
  - Bị loại: extension không có bundler và không thêm phụ thuộc. Vài điều kiện viết tay đủ rõ và test được.
- *Thay thế đã cân nhắc:* báo lỗi cả file khi có cue chồng thời gian.
  - Bị loại: pipeline không sinh cue chồng nhau, nên trường hợp này chỉ xảy ra với file bị sửa tay. Bỏ cue lỗi và báo số cue bỏ qua giống `parseSrt` (D41) thì nhất quán hơn.

### D48. Cùng khoá `srt:<id>`, thêm `kind: "cues"`

Giá trị lưu khi áp dụng `cues.json`:

```
{v: 1, kind: "cues", files: {cues: "cues.json"}, cues: [{start, end, en, vi, terms}], glossary: [{en, vi}], savedAt}
```

- Giá trị cũ không có `kind` vẫn được hiểu là nạp từ `.srt`, nên không cần chuyển đổi dữ liệu đã lưu.
- `createFileSource` trả `glossary: Array.isArray(value.glossary) ? value.glossary : []`. Cue lưu từ `.srt` không có `terms`, nên khung thuật ngữ tự ẩn như trước.
- `files.cues` đi qua `getStatus` → `files` (`content.js` đã chuyển nguyên `data.files`). Popup dựa vào đó để hiện nhãn nguồn và trạng thái dòng "Đầy đủ".

- *Thay thế đã cân nhắc:* khoá riêng `cues:<id>`.
  - Bị loại vì bốn chỗ đang dựa trên tiền tố `srt:`: listener ở `content.js`, `storedVideos()` cho thông báo hết dung lượng, "Gỡ file" và `createFileSource`. Thêm khoá thứ hai phải sửa cả bốn chỗ.
  - Hai khoá có thể cùng tồn tại cho một video, trái requirement "Mỗi video chỉ dùng một nguồn nạp tay". Một khoá thì việc ghi đè tự bảo đảm điều này.
- *Thay thế đã cân nhắc:* tăng `v` lên 2.
  - Không cần: trường mới là tuỳ chọn và code cũ không đọc dữ liệu mới (cả extension cập nhật cùng lúc).

### D49. Bản nháp `srtDraft` thêm `full`, loại trừ với `en`/`vi`

```
{videoId, en?: {name, cues, skipped}, vi?: {…}}      // nháp .srt (như D40)
{videoId, full: {name, cues, glossary, skipped}}     // nháp cues.json
```

- Chọn `cues.json` thì bản nháp mới chỉ còn `full`, bỏ `en`/`vi`.
- Khi nháp có `full`, nút "Chọn file…" của hai dòng `.srt` bị vô hiệu hoá (kèm `title` giải thích). Bỏ `full` bằng nút "×" của dòng "Đầy đủ" hoặc "Bỏ chọn" thì chọn lại được.
- `currentDraft()` coi nháp có `en`, `vi` hoặc `full` là có nháp.
- `planSrtApply(draft, applied)` (vẫn là hàm thuần):
  - `draft.full` có mặt thì trả `{kind: "cues", files: {cues: name}, cues, glossary}`;
  - ngược lại, chỉ tách track từ `applied` khi `applied.kind !== "cues"`. Áp dụng `.srt` lên `cues.json` đang dùng vì vậy thay hoàn toàn: chỉ nạp `vi-v2.srt` thì chỉ còn VI. Kết quả không có `kind`.
  - Popup ghi `{v: 1, ...plan, savedAt}`.
- Cảnh báo thay nguồn: nháp có `en`/`vi` và video đang dùng nguồn `file` có `files.cues` thì `srt-msg` hiện "Áp dụng sẽ thay cues.json — khung thuật ngữ sẽ không còn." (kiểu gợi ý, không phải lỗi). Chiều ngược lại không cần cảnh báo vì không mất gì.

- *Thay thế đã cân nhắc:* khoá nháp riêng `cuesDraft`.
  - Bị loại vì "Bỏ chọn" và "Áp dụng" phải xử lý hai khoá, lại phải tự bảo đảm hai nháp không cùng tồn tại. Một nháp duy nhất thì giữ nguyên các nút hiện có.
- *Thay thế đã cân nhắc:* cho chọn `.srt` khi nháp có `full` rồi tự bỏ `full`, đối xứng với chiều ngược lại.
  - Chọn bố cục khoá hai dòng `.srt` khi đã chọn `cues.json`. Cách này tránh bấm nhầm làm mất một file lớn vừa chọn.

### D50. Bố cục dòng "Đầy đủ" và các nhãn

- `popup.html`: dưới hai `.srt-row` thêm một dòng phân cách chữ "hoặc", rồi một `.srt-row` với `data-lang="full"`.
  - Nhãn "Đầy đủ", input `accept=".json,application/json"`.
  - Dùng chung cấu trúc tên file, tag, nút "×", nút "Chọn file…" và dòng thông tin, nên `setRow` dùng lại được.
- Dòng thông tin trong nháp: "n cue · m thuật ngữ" + " · bỏ qua k cue hỏng" khi có cue bỏ qua. Không hiện chữ cue đầu như `.srt`, vì JSON không có rủi ro sai mã hoá kiểu file `.srt` cũ.
- File đang dùng (nguồn `file` có `files.cues`): tên file, tag "đang dùng". Hai dòng `.srt` lúc đó hiện "Chưa chọn".
- `sourceText`: `files.cues` có mặt thì hiện "File cues.json (<tên>) · n cue". Nếu không thì giữ "File .srt (EN: …, VI: …)".
- Nút "Gỡ .srt" đổi nhãn thành "Gỡ file". `id` giữ là `srt-remove`.
- Hằng `NEED_VIDEO` và lời nhắc trong `setDetail` ("chọn file .srt") đổi thành "chọn file phụ đề".

- *Thay thế đã cân nhắc:* nhận `.json` ở cả hai dòng EN/VI rồi tự điền.
  - Không chọn: một file mà hiện ở hai dòng thì khó hiểu, và khó diễn đạt quan hệ loại trừ.

### D51. Không sửa `content.js` và server

- Content script đã dựng `glossaryMap` từ `data.glossary`, vẽ khung theo `cue.terms` và `showTerms`, và tắt bảng Kiểm tra khi `source !== "local"`.
- Chỉ cần `createFileSource` trả đủ dữ liệu (D48).
- Server không đổi; `cues.json` đã có đủ trường cần thiết.

- *Thay thế đã cân nhắc:* thêm trường `kind` vào kết quả `getStatus` để popup phân biệt nguồn.
  - Không cần: `files.cues` đã đủ để phân biệt, và đi qua sẵn.

## Risks / Trade-offs

- [`cues.json` lớn làm đầy `storage.local` (10 MB)] → File lớn nhất hiện có là 333 KB. Sau khi bỏ `meta`, `id`, `aliases` thì còn nhỏ hơn, tương đương một cặp `.srt`. Lỗi quota đi theo đường báo lỗi sẵn có (requirement "Giới hạn lưu trữ").
- [File sửa tay chứa chuỗi độc hại] → Overlay và popup chỉ chèn chữ bằng `textContent`/`createTextNode`, không dùng `innerHTML`. `parseCuesJson` chỉ giữ chuỗi và số.
- [`cues.json` cũ từ pipeline trước khi có `terms`] → `terms` thiếu thì coi là `[]`: phụ đề vẫn hiện, chỉ không có khung thuật ngữ.
- [Bản dịch trong `cues.json` mang sang là bản chụp tại lúc copy] → Sửa glossary hay bản dịch trên máy có server không tự cập nhật ở máy kia. Đây là bản chất của nạp tay và nằm ngoài phạm vi (proposal).
- [Hộp chọn file đóng popup trên Windows (rủi ro D40)] → Không đổi so với `.srt`. Bản nháp vẫn ghi ngay khi chọn file.

## Migration Plan

- Không cần chuyển dữ liệu: giá trị `srt:<id>` cũ không có `kind` vẫn được hiểu là `.srt`.
- Rollback: quay về bản extension trước. Giá trị có `kind: "cues"` vẫn đọc được ở bản cũ, chỉ mất khung thuật ngữ (bản cũ trả `glossary: []`, `files.cues` không hiện trong nhãn nguồn).
