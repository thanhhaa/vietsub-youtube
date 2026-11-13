# Tasks

Thứ tự theo phụ thuộc: dữ liệu + phát hiện ($0) → sửa tự động trong job → ghi file → job/API → extension → nghiệm thu.

Task có bước kiểm tra thủ công trong Chrome chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test:
- server: `cd server && uv run pytest`
- extension: `cd extension && node --test tests/`

## 1. Mô hình dữ liệu và cấu hình

- [x] 1.1 `models.py` (D27):
  - `TranslationWarning.type` thêm `english_word`, `foreign_script`, `speaker_label`, kèm các trường tuỳ chọn `words`, `actions`, `label`.
  - Model mới `GlossaryWarning(term, reasons, words)`.
  - `Meta` thêm `glossary_warnings` và `review_open` (mặc định rỗng/0).
  - `JobStatus` thêm `kind` (mặc định `translate`) và `result`.

  Xác minh: unit test đọc `meta.json`/`cues.json` dạng cũ (không có trường mới) vẫn hợp lệ; trường mới round-trip qua `model_dump`/`model_validate`.
- [x] 1.2 `config.py` + `.env.example`:
  - thêm `allowlist_path` (mặc định `~/.vietsub/english_allowlist.yaml`, có `expanduser`);
  - thêm `split_transcribed_segments` (mặc định `True`).

  Xác minh: test hiện có "mọi trường trong `.env.example` khớp `config.py`" vẫn đạt; test mới đọc hai biến từ môi trường.
- [x] 1.3 Đọc danh sách cho phép (D29):
  - `load_allowlist(path)` trả tập từ chữ thường: file không tồn tại → rỗng; sai cú pháp hoặc phần tử không phải chuỗi → `AllowlistError` kèm `đường_dẫn:dòng:cột`.
  - Hằng `BUILTIN_ALLOW` (bản đầu theo D29).

  Xác minh: unit test 4 trường hợp (không có file, file đúng, YAML hỏng, phần tử là số).

## 2. Bộ phát hiện ($0) (`translation-review`)

- [x] 2.1 `validate.py`: tách token và quy tắc âm tiết tiếng Việt không dấu theo D21: bảng phụ âm đầu, bảng vần không tắc, hàm `is_vietnamese_syllable`.

  Xác minh: unit test
  - nhóm hợp lệ: "cho", "con", "ta", "anh", "nghieng", "khuya", "quan";
  - nhóm không hợp lệ: "layer", "model", "cost", "set", "input", "data", "matrix", "network", "ok", "jailbreak".
- [x] 2.2 `english_words(en, vi, glossary, allow)` (D21): loại vùng khớp glossary, âm tiết Việt, chữ hoa toàn bộ, code/tên sản phẩm, backtick, tên riêng (kể cả ngoại lệ đầu câu), danh sách cho phép; gộp cụm liền nhau; gán `actions` mặc định.

  Xác minh: unit test đủ 5 scenario của requirement "Phát hiện từ tiếng Anh ngoài glossary trong câu tiếng Việt", cộng thêm:
  - "Layer này…" ở đầu câu khi EN có "layer" → bị báo;
  - "Meta.ai" và "Zephyr 7b Beta" → không báo.
- [x] 2.3 `foreign_script(en, vi)` (D22) và `speaker_label(en, vi)` (D23).

  Xác minh: unit test 3 scenario chữ ngôn ngữ khác và 2 scenario nhãn người nói, cộng thêm:
  - chữ Hán và Hangul → bị báo;
  - "Schrödinger" → không báo;
  - EN không có nhãn → không báo.
- [x] 2.4 `gloss_issues(glossary, allow)` (D24) với ba lý do `starts_english`, `english_word`, `self_term`.

  Xác minh:
  - unit test 4 scenario của requirement "Phát hiện nghĩa glossary vi phạm quy ước";
  - chạy trên glossary của 3 video mẫu trộn với `~/.vietsub/glossary_overrides.yaml` thật (đọc cache, $0); số mục bị báo xấp xỉ ghi nhận của 8.3 (9–14 mục có chữ tiếng Anh, vi phạm thật ~5–6/video); ghi số liệu vào `docs/eval-notes.md`.
- [x] 2.5 Trạng thái bỏ qua và hàm tổng hợp (D20, D28):
  - Đọc/ghi `review_state.json`: file không có → rỗng; ghi nguyên tử.
  - Hàm sinh khoá vấn đề.
  - `compute_warnings` gọi thêm ba bộ phát hiện theo câu.
  - `compute_review(...)` trả báo cáo theo câu + theo thuật ngữ, đánh dấu `ignored`, kèm `counts`/`open`.
  - `Pipeline.run` và `reglossary` ghi `meta.glossary_warnings` và `meta.review_open`.

  Xác minh: unit test
  - scenario "Bỏ qua rồi khôi phục" (2 video trong `tmp_path`);
  - scenario "Job xong có vấn đề mới" (pipeline mock: `meta.warnings` có `english_word` cho câu kèm "parameters");
  - scenario "Phát hiện nhiều vấn đề sau job": số lần gọi mock không đổi so với khi không có bộ phát hiện.
- [x] 2.6 `review.py`:
  - render các loại cảnh báo mới bằng tiếng Việt;
  - glossary có cột vấn đề nghĩa;
  - mục đã bỏ qua ghi "đã bỏ qua";
  - đọc danh sách cho phép tại thời điểm render.

  Xác minh: 4 test hiện có của `test_review.py` vẫn đạt, thêm test cho scenario "Cảnh báo loại mới trong review" và kiểm tra không client mock nào bị gọi.
- [x] 2.7 Hiệu chỉnh trên dữ liệu thật ($0): chạy `compute_review` trên cache của Lec 01, Lec 02 và Karpathy.
  - So số câu có `english_word` với số đếm thủ công của 8.3 (23/623, 93/915, 13/622).
  - Đọc toàn bộ mục bị báo của Lec 02 để đếm báo nhầm.
  - Chỉnh quy tắc hoặc `BUILTIN_ALLOW` cho tới khi đạt mục tiêu của design (bắt ≥ 90%, báo nhầm ≤ 10%), hoặc ghi rõ lý do nếu không đạt.

  Xác minh: `docs/eval-notes.md` có mục "add-translation-review — hiệu chỉnh phát hiện" với số liệu trước/sau và danh sách `BUILTIN_ALLOW` cuối; mọi thay đổi quy tắc được ghi vào design D21/D29 trước khi sửa code.

## 3. Tách segment transcription (`subtitle-translation`)

- [x] 3.1 `segment.py`: `split_segments(segments)` theo D25: điểm tách hợp lệ qua `ends_sentence`, chia thời gian theo tỉ lệ ký tự.

  Xác minh: unit test 3 scenario mới của requirement "Ghép mảnh transcript thành câu" (mảnh chứa ranh giới câu; viết tắt và số thập phân; nhiều điểm tách trong một mảnh), và tổng thời lượng các phần bằng thời lượng mảnh gốc.
- [x] 3.2 Pipeline (D25):
  - `_step_sentences` gọi `split_segments` khi `meta.source == "transcribed"` và cấu hình bật;
  - thêm `split_transcribed_segments` vào cấu hình bước `sentences` trong `cache.py`.

  Xác minh: unit test
  - scenario "Phụ đề tác giả không bị tách bên trong mảnh": cache phụ đề tác giả chạy lại → `sentences.json` giống hệt, không gọi glossary hay dịch;
  - cache transcription chạy lại → câu được ghép lại, không gọi transcription.

  Đo trên `source.json` thật của Karpathy ($0, không ghi cache): số câu chứa ranh giới câu ở giữa giảm từ 61; số câu > 40 từ giảm từ 5. Ghi kết quả vào `docs/eval-notes.md`.

## 4. Tự dịch lại câu lẫn chữ ngôn ngữ khác (`subtitle-translation`)

- [x] 4.1 `translate.py` (D26):
  - tổng quát hoá `reminders` thành `notes` theo id;
  - đổi `_retry_missing_terms` sang dùng `notes`, giữ nguyên hành vi.

  Xác minh: toàn bộ `test_translate.py` hiện có vẫn đạt (kể cả test tiền tố prompt giống nhau giữa các cụm); test mới kiểm tra khối "Lưu ý khi dịch lại" chứa lời nhắc thuật ngữ như trước.
- [x] 4.2 `_retry_foreign_script`: một lần, chọn bản ít chữ lạ hơn (hoà → bản đầu), lỗi thì bỏ qua; token tính vào bước `translation`; không thêm cấu hình hay khoá bước.

  Xác minh: unit test với client mock cho 3 scenario của requirement "Tự dịch lại câu lẫn chữ ngôn ngữ khác"; test khoá bước `translation` không đổi so với trước thay đổi (video đã cache không bị dịch lại).

## 5. Ghi file theo yêu cầu

- [x] 5.1 `overrides_writer.py` (D30):
  - sửa tại chỗ value scalar, `vi` trong mapping, và đổi thành `~`;
  - thêm mục mới cuối file dưới comment theo ngày;
  - chọn cách viết scalar (plain hoặc double-quoted);
  - `.bak` + kiểm tra lại + khôi phục khi lỗi;
  - từ chối ghi khi file đang sai cú pháp.

  Xác minh: unit test trên bản sao cấu trúc của file ghi đè thật (comment nhóm, mapping block có aliases, mục `~`) cho các scenario "Thêm thuật ngữ mới" (mọi dòng cũ giữ nguyên, so diff), "Sửa nghĩa của mục đã có", "Chọn dịch thay vì thêm vào glossary"; nghĩa chứa `:`, `#`, ngoặc kép đọc lại đúng; file gốc hỏng → không ghi, không tạo `.bak`.
- [x] 5.2 Ghi danh sách cho phép (D29): nối `- <từ>`, tạo file kèm comment đầu nếu chưa có, bỏ qua từ trùng (không phân biệt hoa thường).

  Xác minh: unit test tạo mới, nối thêm giữ comment, từ trùng không ghi lần hai, file kết quả đọc lại bằng `load_allowlist` đúng.

## 6. Job và thao tác trả phí (`translation-review`, `translation-jobs`)

- [x] 6.1 `jobs.py` (D32):
  - hàng đợi `JobSpec` theo loại;
  - `submit_review` báo `JobConflict` khi video có job chưa xong;
  - runner theo loại;
  - `STAGE_SPANS` cho `retranslate`/`suggest`;
  - `kind`/`result` trong trạng thái.

  Xác minh: test hiện có của `JobManager` vẫn đạt; test mới:
  - scenario "Gửi dịch lại khi video đang dịch" (runner giả bị chặn bằng `threading.Event`);
  - job `suggest` xong có `result`;
  - gửi job dịch khi đang có job `retranslate` cùng video → trả về job đó.
- [x] 6.2 `review_actions.retranslate` (D33): lời nhắc theo vấn đề, ngữ cảnh đầy đủ, ghi theo cụm, cụm lỗi giữ bản cũ; tính lại cảnh báo; dựng lại cue và SRT; lưu khoá `cues`; cộng token vào `step_usage["translation"]`.

  Xác minh: unit test với client mock cho 3 scenario của requirement "Dịch lại các câu đã chọn":
  - request chứa lời nhắc "parameters";
  - chỉ câu chọn đổi;
  - chi phí tăng đúng bằng usage mock;
  - cụm lỗi giữ bản cũ và job lỗi nêu câu;
  - id không tồn tại → lỗi.

  Thêm test: sau khi dịch lại, chạy `Pipeline` không `force` → không bước nào chạy lại.
- [x] 6.3 `prompts/suggest_meaning.md` + `review_actions.suggest` (D34): tối đa 3 câu ví dụ mỗi cụm; kết quả kèm `gloss_issues` của gợi ý; token vào `step_usage["review"]`; không ghi file.

  Xác minh: unit test với client mock cho scenario "Gợi ý nghĩa cho linear layer":
  - file ghi đè và `cues.json` không đổi (so hash);
  - prompt chứa tóm tắt và câu ví dụ;
  - gợi ý "gradient descent ngẫu nhiên" được trả kèm vấn đề `starts_english`.

## 7. API (`translation-review`, `translation-jobs`)

- [x] 7.1 Endpoint đọc:
  - `GET /subs/{id}/review` với `estimate` (D31);
  - `GET /jobs/{id}` trả `kind`/`result`;
  - lỗi danh sách cho phép hoặc file ghi đè → 500 kèm đường dẫn và vị trí.

  Xác minh: test FastAPI `TestClient` cho các scenario "Xem danh sách không tốn phí" (không mock nào bị gọi, mtime các file không đổi), "Sửa file ghi đè thấy ngay trong danh sách", "Video chưa dịch" (404), "File danh sách chưa tồn tại", và scenario "Job gợi ý nghĩa hoàn tất".
- [x] 7.2 Endpoint ghi: `retranslate`, `suggest`, `glossary`, `ignore`, `POST /review/allowlist`; kiểm tra 404/409/422 theo D31.

  Xác minh: test cho mỗi endpoint:
  - đường thành công;
  - 409 khi video có job;
  - 422 khi payload sai (id lạ, danh sách rỗng, nghĩa rỗng, > 20 cụm);
  - scenario "Luôn cho phép một từ" trên 2 video.

  Kiểm tra lại: CORS vẫn chỉ cho origin extension; không phản hồi nào chứa key.
- [x] 7.3 Tài liệu: `server/README.md` thêm bảng endpoint mới, file `english_allowlist.yaml`, `review_state.json`, `.bak`, cảnh báo không sửa file ghi đè trong editor lúc đang dùng panel. Cập nhật comment đầu của `~/.vietsub/glossary_overrides.yaml` mẫu trong README cho đúng cách làm mới (panel Kiểm tra / `reglossary`).

  Xác minh: các lệnh trong README chạy đúng như viết (`uv run vietsub review <id>`, `curl` tới `GET /subs/<id>/review`).

## 8. Extension (`youtube-overlay`)

- [x] 8.1 `api.js`: thêm message `getReview`, `retranslate`, `suggest`, `saveGlossary`, `setIgnored`, `allowWord` (D35): chỉ tới server local, kiểm tra payload, `saveGlossary` timeout 30 giây.

  Xác minh: `tests/api.test.js` thêm test cho từng message:
  - URL và body đúng;
  - payload sai → `invalid`, không gọi `fetch`;
  - `getReview` không đi qua nguồn đọc phụ;
  - 409 → lỗi `http` có `status`.
- [x] 8.2 `review.js` (hàm thuần): mô tả vấn đề bằng tiếng Việt, tách đoạn tô sáng từ `words`, gom lựa chọn thành payload, định dạng chi phí và mốc thời gian, đếm theo nhóm/chip lọc.

  Xác minh: `tests/review.test.js`:
  - tô sáng cụm lặp lại và khác hoa thường;
  - payload dịch lại sắp theo id, không trùng;
  - chi phí `0.0123` → "~$0.012";
  - đếm "Đã bỏ qua" tách khỏi số mở.
- [x] 8.3 `panel.js` — khung: Shadow DOM, trigger mép phải có badge, panel cố định theo kích thước của D35, header + tab + chip lọc, danh sách mục câu/glossary/đã bỏ qua, bấm mốc thời gian để tua, đóng bằng × hoặc Esc, trạng thái rỗng, trạng thái server không kết nối được.

  Thêm `review.js`, `panel.js` vào `manifest.json`; `content.js` tạo panel khi video có phụ đề, huỷ hoặc làm mới khi đổi video.

  Xác minh thủ công trong Chrome trên Lec 02 với 5 scenario của requirement "Bảng Kiểm tra bản dịch trên trang xem video": mở từ mép phải; bấm mốc tua đúng; video không có vấn đề; tắt server; chuyển video đề xuất. Thêm: panel không vỡ bố cục ở chế độ mặc định và chế độ rạp.
- [x] 8.4 `panel.js` — thao tác có Accept: thanh xác nhận trong panel (không dùng `confirm`/`alert`):
  - dịch lại nhiều câu;
  - thêm vào glossary (gợi ý → ô sửa → Accept lần cuối, hoặc tự gõ);
  - lưu nghĩa glossary; loại trừ; bỏ qua/khôi phục; luôn cho phép.

  Poll job, hiện tiến độ và chi phí thực khi xong, gọi `onChanged`. `content.js` tải lại phụ đề rồi panel tải lại báo cáo.

  Xác minh thủ công 4 scenario của requirement "Accept trước mọi thao tác tốn phí hoặc sửa dữ liệu" và 2 scenario của "Tải lại phụ đề sau khi bản dịch hoặc glossary đổi". Mở tab Network của service worker: không có request ghi nào trước khi bấm Accept.
- [x] 8.5 Popup: fieldset "Kiểm tra bản dịch".
  - Lấy tab đang mở, video ID và số vấn đề qua `getReview`.
  - Nút "Kiểm tra" gửi `openReviewPanel` tới tab rồi đóng popup.
  - Ngoài trang video đã dịch thì hiện hướng dẫn.
  - `content.js` lắng nghe `openReviewPanel`.

  Xác minh thủ công 2 scenario của requirement "Số vấn đề và nút Kiểm tra trong popup"; `manifest.json` không thêm quyền mới.
- [x] 8.6 `extension/README.md`: mô tả panel Kiểm tra, quy ước Accept, các thao tác tốn phí.

  Xác minh: `node --test tests/` đạt toàn bộ; README liệt kê đúng tên nút như trên giao diện.

- [x] 8.7 Nút "Loại trừ thuật ngữ" cho vấn đề `missing_term` (D37, bổ sung 2026-11-14):
  - `review.js`: `termIssueCount(report, term)` — số câu có `missing_term` chưa bỏ qua với thuật ngữ đó, không phân biệt hoa thường.
  - `panel.js`: nút trên mỗi vấn đề `missing_term` → thanh xác nhận nêu thuật ngữ, số câu và việc nghĩa ghi đè (nếu có) bị thay bằng `~` → Accept gửi `saveGlossary` với `exclude: [term]`.
  - `extension/README.md`: thêm nút vào bảng thao tác.

  Xác minh: `tests/review.test.js` (đếm đúng, khác hoa thường, bỏ qua mục đã bỏ qua); `test_api_review.py` (loại trừ thuật ngữ → báo cáo hết `missing_term` của nó, câu khác giữ nguyên); thủ công scenario "Loại trừ thuật ngữ từ mục thiếu thuật ngữ" trên Karpathy với `Go`.

## 9. Nghiệm thu

- [x] 9.1 Chạy thật trên Lec 02 (`vidCX_dMCu0`, tốn phí nhỏ, ghi chi phí):
  - Dịch lại 5 câu `english_word` qua panel; ghi số câu hết vấn đề.
  - Gợi ý nghĩa cho 2 cụm (vd. "linear layer", "hidden layer"), sửa một gợi ý rồi Accept.
  - Loại trừ một từ; bỏ qua một mục; luôn cho phép một từ.
  - Kiểm tra `glossary_overrides.yaml` chỉ đổi đúng các dòng liên quan (`diff` với `.bak`).

  Xác minh: `docs/eval-notes.md` có mục nghiệm thu với chi phí thực, so với chi phí ước tính, và kết quả từng thao tác; thử tay đạt.
- [x] 9.2 Karpathy (`zjkBMFhNj_g`): quyết định có chạy `uv run vietsub run zjkBMFhNj_g --force glossary` (~$0.15–0.2) để áp tách segment hay không.
  - Nếu chạy: ghi số câu chứa ranh giới câu ở giữa, số câu > 40 từ, số câu `foreign_script` trước/sau, và xem lại vài đoạn trên Mac để kiểm tra lệch thời gian.

  Xác minh: `docs/eval-notes.md` ghi quyết định và số liệu (nếu chạy).
- [x] 9.3 Checklist scenario của change: mỗi scenario trong 4 spec delta được gắn bằng chứng (tên test hoặc task thủ công), giống mục nghiệm thu 11.1 của MVP.

  Xác minh: `docs/eval-notes.md` có checklist đủ mọi scenario; `openspec validate add-translation-review --strict` sạch.

## Workflow follow-up

- Archive change bằng `/opsx:archive` sau khi nghiệm thu nhóm 9.
- Sau archive: cập nhật kế hoạch `add-cloud-sync` (popup và `api.js` đã có message kiểm tra chỉ dành cho server local).
