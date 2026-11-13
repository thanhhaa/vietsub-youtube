# Design

## Context

Lý do và phạm vi: xem `proposal.md`. Hành vi cần đạt: xem các spec delta.

Hiện trạng code liên quan, sau khi `add-vietsub-mvp` được archive:

**Kiểm tra bản dịch**

- `validate.py` có hai hàm thuần, `compute_warnings` và `missing_terms`. Cả hai được dùng chung bởi `Pipeline.run`, `reglossary` và `review.py`.
- `TranslationWarning.type` mới có hai giá trị: `missing_term` và `length_ratio`.

**Dịch**

- `Translator` (`translate.py`) dịch theo cụm.
- `_retry_missing_terms` gửi lại các câu thiếu thuật ngữ `override`, kèm khối "Nhắc lại thuật ngữ bắt buộc" trong `build_chunk_message`.

**Ghép câu**

- `segment.build_sentences` (D4) chỉ ngắt câu ở cuối mảnh.
- Nguồn transcription lưu segment đã cộng offset trong `source.json`; `meta.source == "transcribed"`.

**Cache**

- `cache.py` (D12): khoá bước = `pipeline_version` + cấu hình bước + hash file đầu vào.
- Bước `translation` không băm chính `translation.json`, nên sửa vài câu trong file này không làm bước dịch bị coi là cũ.
- Bước `cues` có băm `translation.json`.

**Job và API**

- `JobManager` (D13) có một worker và hàng đợi `(job_id, force)`. Mỗi video có tối đa một job chưa xong (`_active`).
- `JobStatus` chưa có trường loại job hay kết quả.
- API (D14) có `/jobs`, `/subs/{id}`, `/subs/{id}/reglossary`. CORS cho phép `GET`, `POST`.

**Glossary ghi đè**

- `load_overrides` (D10) đọc YAML bằng `yaml.compose`, nên có sẵn vị trí (mark) của từng node.
- File thật `~/.vietsub/glossary_overrides.yaml` có comment theo nhóm, mục dạng chuỗi và mục dạng `{vi, aliases}` viết block.

**Extension** (D15)

- `api.js` là nơi duy nhất gọi `fetch`.
- `content.js` vẽ overlay trong player.
- Popup (300px) chỉ có tuỳ chọn hiển thị và địa chỉ server. Popup chưa biết tab nào đang mở.

**UI tham khảo**: extension Subtitle Overlay 1.8.0 đã cài trên máy phát triển. Đọc từ gói cài đặt:

- Side panel trong trang: `position: fixed; right: 0; top: 50%`, rộng `min(352px, 100vw − 24px)`, cao `min(72vh, 650px)`, bo góc trái 16px, nền tối trong mờ.
- Vùng trigger 24px ở mép phải (top 35%, cao 30%). Rê chuột vào thì hiện nút tròn 44px.
- Header gồm tiêu đề và tab. Danh sách "timeline" có cột thời gian, bấm vào để tua video.

## Goals / Non-Goals

**Goals:**

- Mọi bộ phát hiện là hàm thuần, chạy được trên dữ liệu cache, không gọi mạng. Dùng chung cho pipeline, `reglossary`, `review.md` và API.
- Các thao tác sửa tái dùng cơ chế sẵn có: dịch theo cụm có ngữ cảnh, `reglossary`, hàng đợi job, dựng cue. Không thêm con đường thứ hai làm cùng việc.
- Video đã có trong cache không bị dịch lại ngoài ý muốn chỉ vì nâng cấp code.
- Hiệu chỉnh bộ phát hiện từ tiếng Anh trên 3 video mẫu của task 8.3, có số đo so với `docs/eval-notes.md`.

**Non-Goals:**

- Không dùng LLM để phát hiện.
- Không thêm phụ thuộc mới: không dùng từ điển tiếng Anh, `regex`, hay `ruamel.yaml`.
- Không có undo nhiều bước. Chỉ có bản sao `.bak` của file ghi đè và bản dịch cũ trong job lỗi.
- Không đồng bộ trạng thái bỏ qua giữa các máy. Phần này thuộc `add-cloud-sync` nếu cần.

## Decisions

Đánh số tiếp theo design của `add-vietsub-mvp` (D1–D19) để tham chiếu không trùng.

### D20. Bộ phát hiện là hàm thuần trong `validate.py`, gọi qua một điểm duy nhất

Thêm vào `validate.py`:

- `english_words(en, vi, glossary, allow)`
- `foreign_script(en, vi)`
- `speaker_label(en, vi)`
- `gloss_issues(glossary, allow)`

`compute_warnings` gọi thêm ba bộ phát hiện theo câu. Hàm mới `compute_review(...)` trả về cả cảnh báo theo câu lẫn theo thuật ngữ. Pipeline, `reglossary`, `review.py` và endpoint kiểm tra đều đi qua hai hàm này, nên số đếm ở `meta`, `review.md` và panel luôn nhất quán.

- *Thay thế đã cân nhắc:* LLM làm giám khảo, chấm từng câu.
  - Bị loại vì tốn phí, không ổn định, và trái mục tiêu "$0".
- *Thay thế đã cân nhắc:* module `review_detect.py` riêng.
  - Bị loại vì `validate.py` đã là nơi chứa kiểm tra hậu dịch, và tách ra thì phải sửa ba nơi gọi.

### D21. Nhận diện từ tiếng Anh trong câu tiếng Việt bằng quy tắc âm tiết

**Tách token.** Token là chuỗi chữ Latin `[A-Za-z][A-Za-z'’-]*`. Token có bất kỳ chữ nào ngoài ASCII (dấu tiếng Việt, `đ`) là tiếng Việt.

**Token ASCII bị loại (không báo)** khi rơi vào một trong các trường hợp:

1. Nằm trong vùng khớp thuật ngữ glossary, xác định bằng `locate_terms` (D9) trên câu VI.
   - Kể cả biến thể viết: dãy token liền nhau mà bỏ khoảng trắng/gạch nối thì trùng thuật ngữ hoặc alias (tính số nhiều `s/es/ies`), ví dụ "back propagation", "machine-learning", "non-linearities". Chốt ở task hiệu chỉnh 2.7.
2. Là âm tiết tiếng Việt hợp lệ khi viết không dấu: phụ âm đầu tuỳ chọn + vần.
   - Phụ âm đầu: `ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|b|c|d|g|h|k|l|m|n|p|r|s|t|v|x`.
   - Vần lấy từ bảng vần tiếng Việt *không* kết thúc bằng `p/t/c/ch`. Âm tiết tắc luôn mang dấu sắc/nặng nên không thể viết không dấu.
   - Kết quả: "cho", "con", "ta", "anh" bị loại; "layer", "model", "cost", "set", "input", "data", "matrix" được giữ lại để báo.
3. Toàn chữ hoa, dài ≥ 2 (từ viết tắt: GPU, SARA).
4. Có chữ số, `_`, hoặc chữ hoa sau chữ cái đầu (code, tên sản phẩm: `GPT`, `iPhone`, `ReLU`).
   - Token nối liền bằng dấu chấm (`train.py`, `e.g`) cũng là code. Token chỉ có một chữ cái (`x`, `k`) là ký hiệu.
5. Nằm trong backtick.
6. Là tên riêng: viết hoa chữ đầu.
   - Ngoại lệ: token đứng đầu câu VI mà dạng chữ thường của nó có trong câu EN thì vẫn coi là từ thường.
7. Thuộc danh sách cho phép (D29), so không phân biệt hoa thường, có tính số nhiều `s/es`.

**Gộp cụm.** Các token bị báo nằm liền nhau (chỉ cách bởi khoảng trắng hoặc `-`) gộp thành một cụm, ví dụ "linear layer".

Từ nối gạch toàn ASCII ("state-of-the-art", "non-linearities") có một phần bị báo thì cả từ bị báo như một cụm, kể cả phần trùng âm tiết Việt ("the", "non"). Chốt ở task hiệu chỉnh 2.7.

**Gợi ý hành động mặc định** cho mỗi cụm:

- `translate` nếu cụm là một từ hoặc có từ nằm trong danh sách loại trừ của file ghi đè;
- `glossary` nếu cụm có ≥ 2 từ.

Panel cho đổi lựa chọn này.

- *Thay thế đã cân nhắc:* chỉ báo token cũng có mặt trong câu EN.
  - Bị loại vì bỏ sót dạng biến đổi ("fit" so với "fitting") và từ mô hình tự thêm.
  - Vẫn dùng câu EN ở quy tắc 6 để phân biệt tên riêng đầu câu.
- *Thay thế đã cân nhắc:* từ điển tần suất tiếng Anh (`wordfreq`).
  - Bị loại vì là phụ thuộc lớn, và vẫn phải xử lý từ trùng với âm tiết Việt ("can", "do", "to").
- **Rủi ro:** từ tiếng Anh trùng âm tiết Việt không dấu ("can", "long", "man") bị bỏ sót.
  - Chấp nhận được: đếm trong 8.3 cho thấy các từ vi phạm thực tế (`layer`, `parameter`, `cost`, `input`, `output`, `model`, `network`…) đều không phải âm tiết hợp lệ.
  - Task hiệu chỉnh (nhóm 2) đo trên 3 video.

### D22. Chữ ngôn ngữ khác: dựa vào tên Unicode, bỏ qua Latin và Greek

**Quy tắc.** Một ký tự là "chữ lạ" khi:

- `ch.isalpha()`;
- `unicodedata.name(ch)` không bắt đầu bằng `LATIN` hay `GREEK`;
- ký tự đó không có trong câu EN.

Các ký tự lạ liền nhau gộp thành một đoạn để hiện trong lời nhắc và trên panel.

- *Thay thế đã cân nhắc:* thư viện `regex` với `\p{Script=…}`.
  - Chính xác hơn, nhưng là phụ thuộc mới. Tên Unicode đủ cho các hệ chữ đã gặp (Arabic, Cyrillic) và các hệ hay gặp trong lỗi "language confusion" (CJK, Hangul, Thai, Devanagari).
- *Thay thế đã cân nhắc:* chỉ cho phép bảng chữ tiếng Việt.
  - Bị loại vì sẽ báo nhầm ký hiệu toán (θ, λ) và tên riêng có dấu của ngôn ngữ Latin khác ("Schrödinger").

### D23. Nhãn người nói

- **Câu EN có nhãn** khi khớp `^([A-Z][A-Z.'’-]*(?:\s+[A-Z][A-Z.'’-]*){0,3}):\s`.
- **Câu VI đạt** khi mở đầu bằng 1–4 từ không có chữ thường (Unicode), theo sau là `:`.
  - Nhờ vậy "KHÁN GIẢ:" là nhãn hợp lệ cho "AUDIENCE:".
- *Thay thế đã cân nhắc:* bắt buộc VI chứa nguyên văn nhãn EN.
  - Bị loại vì prompt (quy tắc 6) yêu cầu dịch nhãn vai trò chung.

### D24. Kiểm tra nghĩa glossary

Dùng cùng cách tách token và các quy tắc loại 2–5 và 7 của D21. Quy tắc 6 (tên riêng) dùng chữ hoa đầu, không xét đầu câu.

- **Mở đầu bằng tiếng Anh**: token đầu tiên của nghĩa là token ASCII không bị loại, kể cả khi nó là thuật ngữ khác của glossary. Bắt được "gradient descent ngẫu nhiên".
- **Từ tiếng Anh ngoài glossary**: token còn lại sau khi trừ vùng khớp của các thuật ngữ *khác* trong glossary của cùng video.
- **Chứa chính thuật ngữ**: vùng khớp của chính mục đó, ví dụ "hàm sigmoid".
  - Báo riêng với lý do "chứa chính thuật ngữ" để người dùng phân biệt tên riêng (bỏ qua hoặc luôn cho phép) với "mô hình transformer" (sửa nghĩa).

Ví dụ trên file thật: nghĩa "θ*, bộ tham số…" mở đầu bằng chữ Hy Lạp, không phải token ASCII, nên không bị báo.

- *Thay thế đã cân nhắc:* chỉ báo khi nghĩa mở đầu bằng thuật ngữ.
  - Bị loại vì bỏ sót "hijack" ở giữa nghĩa (8.3, `prompt injection`).

### D25. Tách segment transcription trước D4, bật bằng cấu hình nằm trong khoá bước `sentences`

**Hàm mới** `split_segments(segments)` trong `segment.py`:

- Tìm điểm tách bên trong text: `[.?!…]` theo sau bởi các ký tự đóng (`"'”’)]`), rồi khoảng trắng, rồi một ký tự viết hoa, chữ số hoặc ngoặc mở.
- Điểm tách chỉ hợp lệ khi `ends_sentence(prefix, rest)` (D4) trả `True`, để loại viết tắt và số thập phân.
- Thời gian chia theo tỉ lệ số ký tự (không tính khoảng trắng ở mép) của từng phần.

**Nơi gọi.** `Pipeline._step_sentences` chỉ gọi hàm này khi `meta.source == "transcribed"` và `settings.split_transcribed_segments` (mặc định `True`).

**Khoá bước `sentences`.** Thêm `split_transcribed_segments` vào cấu hình của bước này, nên khoá đổi với mọi video. Hệ quả:

- **Video phụ đề tác giả:** ở lần chạy kế tiếp, bước `sentences` chạy lại ($0) nhưng ra `sentences.json` giống hệt. Hash đầu vào của `glossary_llm`/`translation` không đổi, nên không dịch lại.
- **Video transcription (Karpathy):** chỉ khi người dùng chủ động chạy (`vietsub run` hoặc `force`), câu được ghép lại, glossary và bản dịch chạy lại. Transcription không chạy lại vì khoá `source` không đổi.
  - Job từ extension cho video đã có `cues.json` vẫn `done` ngay (D13), không tự chạy.

- *Thay thế đã cân nhắc:* timestamp mức từ (`timestamp_granularities=["word"]` của `whisper-1`).
  - Bị loại theo quyết định 2026-11-13: phải transcription lại (tốn phí), và model ngừng 2027-02-26.
- *Thay thế đã cân nhắc:* áp cho mọi nguồn.
  - Bị loại vì phụ đề tác giả gần như không có lỗi này (2 câu/video), và áp vào sẽ đổi `sentences.json` của 2 video đánh giá, kéo theo dịch lại.
- *Thay thế đã cân nhắc:* không đưa vào khoá, bắt người dùng `force=source`.
  - Bị loại vì `force=source` xoá `part_NN.json` (D12) và gọi lại transcription.

### D26. Tự dịch lại câu chữ lạ ngay trong `Translator`, không có cấu hình

**Lời nhắc chung.** Tổng quát hoá tham số `reminders` của `build_chunk_message` thành `notes: Mapping[int, Sequence[str]]`, là các dòng nhắc tự do theo id câu. Khối "Nhắc lại thuật ngữ bắt buộc" đổi thành "Lưu ý khi dịch lại", nội dung giữ nguyên với lời nhắc thuật ngữ. Dùng chung cho D26 và D33.

**Thứ tự trong `_translate_chunk`.** Sau `_retry_missing_terms`, gọi `_retry_foreign_script`:

- Một request duy nhất cho mọi câu của cụm còn chữ lạ, với lời nhắc: "bản trước có chữ không phải tiếng Việt «…», chỉ dùng chữ tiếng Việt và thuật ngữ tiếng Anh."
- Lấy bản ít chữ lạ hơn; hoà thì giữ bản đầu.
- Request lỗi thì bỏ qua (cùng cách với D6).
- Token tính vào bước `translation`.

**Không cấu hình.** Số lần dịch lại cố định là 1 và không nằm trong khoá bước `translation`, nên video đã cache không bị coi là cũ.

- *Thay thế đã cân nhắc:* gộp vào request dịch lại thuật ngữ thiếu.
  - Bị loại vì logic chọn bản tốt nhất phải xét hai tiêu chí cùng lúc, mà trường hợp này hiếm (2/1537 câu).
- *Thay thế đã cân nhắc:* biến `script_retries` trong cấu hình.
  - Bị loại vì đổi khoá `translation` thì lần chạy kế tiếp sẽ dịch lại cả video.

### D27. Mô hình dữ liệu cảnh báo

`TranslationWarning.type` thêm ba giá trị `english_word`, `foreign_script`, `speaker_label`, kèm các trường tuỳ chọn:

- `words: list[str]` — cụm tiếng Anh, hoặc đoạn chữ lạ;
- `actions: list[Literal["translate","glossary"]]` — hành động mặc định theo từng cụm;
- `label: str` — nhãn bị mất.

Model mới `GlossaryWarning`:

- `term`;
- `reasons: list[Literal["starts_english","english_word","self_term"]]`;
- `words: list[str]`.

`Meta` thêm:

- `glossary_warnings: list[GlossaryWarning]`;
- `review_open: int` — số **mục** (câu, thuật ngữ) còn vấn đề chưa bỏ qua, tính lại mỗi khi ghi meta qua D20.

**Đơn vị đếm** (chốt 2026-11-14 sau khi thấy bảng hiện "204 vấn đề" cạnh tab "Câu (166)" và chip "Từ tiếng Anh 201"): mọi số đếm — `counts`, `open`, `ignored`, `review_open`, tab, chip, badge, popup, `review.md` — tính theo mục. Câu có hai cụm tiếng Anh tính 1; thuật ngữ có hai lý do tính 1. `counts[type]` = số mục có ít nhất một vấn đề loại đó chưa bỏ qua; `ignored` = số mục có ít nhất một vấn đề đã bỏ qua. Khoá bỏ qua vẫn theo từng cụm/lý do.

`cues.json` mang `meta`, nên nguồn cloud sau này có ngay số đếm.

**Khoá vấn đề** (dùng cho bỏ qua):

- theo câu: `"{type}:{id}:{chi tiết}"`, ví dụ `english_word:152:parameters`;
- theo nghĩa glossary: `"gloss:{term}:{reason}"`.

Chi tiết là cụm từ, nên bỏ qua "parameters" ở câu 152 không ẩn cụm khác của cùng câu.

- *Thay thế đã cân nhắc:* một model `Issue` chung với `detail: dict`.
  - Bị loại vì mất kiểm tra kiểu của pydantic (quy ước code) và khó tương thích ngược với `meta.warnings` hiện có.

### D28. Trạng thái bỏ qua: `<cache>/<id>/review_state.json`

- Nội dung: `{"ignored": [<khoá D27>, ...]}`, ghi nguyên tử.
- Không nằm trong khoá bước nào. Pipeline không ghi hay xoá file này; chỉ đọc để tính `review_open` (spec: mục đã bỏ qua không được tính vào số vấn đề).
- Khoá cũ không còn khớp vấn đề nào (ví dụ sau khi dịch lại) được giữ nguyên nhưng vô hại.
- *Thay thế đã cân nhắc:* lưu trong `meta.json`.
  - Bị loại vì `meta.json` do pipeline quản lý và ghi đè liên tục. Tách file thì làm lại job không bao giờ đụng tới quyết định của người dùng.

### D29. Danh sách cho phép: `~/.vietsub/english_allowlist.yaml` + danh sách có sẵn trong code

**File người dùng**

- Định dạng: YAML là một danh sách chuỗi, cho phép comment.
- Cấu hình `allowlist_path` (tiền tố `VIETSUB_`).
- Đọc giống `load_overrides`: file không tồn tại thì rỗng; sai cú pháp thì `AllowlistError` kèm `đường_dẫn:dòng:cột`.
- Ghi: nối dòng `- <từ>` vào cuối file (tạo file kèm comment đầu nếu chưa có); trùng thì không ghi.

**Danh sách có sẵn** `BUILTIN_ALLOW` (chốt ở task hiệu chỉnh 2.7):

- từ vay mượn phổ biến: `internet, email, video, online, offline, website, web, blog, app, file, chat, game, laptop, slide, link, ok, code, demo, vector, zip`;
- đơn vị: `bit, byte, kilobyte, megabyte, gigabyte, terabyte`;
- ký hiệu toán đọc thành lời: tên chữ Hy Lạp (`alpha` … `omega`), `sub` ("z sub j"), `max, min, cosin, log`.

- *Thay thế đã cân nhắc:* thêm khoá đặc biệt vào file ghi đè.
  - Bị loại vì phá cấu trúc D10, nơi mọi khoá đều là thuật ngữ.

### D30. Ghi file ghi đè bằng sửa văn bản theo vị trí node, có `.bak` và kiểm tra lại

Module mới `overrides_writer.py`, với hàm `apply_override_edits(path, terms, exclude)`:

1. **Đọc và phân tích.** Đọc văn bản, `yaml.compose` để lấy node gốc. File sai cú pháp thì từ chối ghi (`OverridesError`).
2. **Mục đã có** (so khoá chữ thường):
   - Value là scalar: thay đúng đoạn `[value.start_mark.index, value.end_mark.index)` bằng scalar mới.
   - Value là mapping `{vi, aliases}`: chỉ thay scalar của `vi`.
   - Loại trừ một mục đang có nghĩa: thay toàn bộ value bằng `~`. Mapping block thì xoá cả các dòng con.
   - Sửa từ cuối file lên đầu để vị trí các node chưa sửa không lệch.
3. **Mục mới.** Nối vào cuối file, dưới comment `# --- Thêm từ bảng Kiểm tra (YYYY-MM-DD)`. Comment chỉ thêm một lần cho mỗi ngày nếu chưa có.
4. **Định dạng scalar.** Scalar mới viết một dòng: plain nếu `yaml.safe_load` đọc lại đúng chuỗi đó, ngược lại thì double-quoted (`json.dumps`).
5. **Ghi an toàn.**
   - Chép file cũ sang `glossary_overrides.yaml.bak`, rồi ghi nguyên tử.
   - Gọi lại `load_overrides` để kiểm tra; lỗi thì khôi phục `.bak` và báo lỗi.

Sau khi ghi, endpoint gọi `reglossary(settings, video_id)` (D10, $0).

- *Thay thế đã cân nhắc:* `ruamel.yaml` round-trip.
  - Giữ comment tốt hơn trong trường hợp tổng quát, nhưng là phụ thuộc mới và vẫn có thể đổi thụt lề hoặc kiểu trích dẫn của dòng khác.
- *Thay thế đã cân nhắc:* `yaml.safe_dump` lại toàn file.
  - Bị loại vì mất hết comment nhóm mà người dùng tự viết.

### D31. API mới

Tất cả nằm trên server local. Ràng buộc chung với D14: chỉ loopback, CORS chỉ cho extension, không trả key.

| Method | Path | Mô tả |
|---|---|---|
| GET | `/subs/{id}/review` | Báo cáo kiểm tra (D20) với glossary ghi đè, danh sách cho phép và bỏ qua hiện hành. Gồm `counts` theo loại, `open`, `ignored` (đều đếm theo mục, D27), `sentences[]` (id, start, end, en, vi, issues[] có `key`, `type`, `words`/`terms`/`label`/`ratio`, `actions`, `ignored`), `glossary[]` (term, vi, source, issues[]), `estimate` (USD/câu dịch lại, USD/lần gợi ý). Trả 404 khi chưa có `cues.json`. |
| POST | `/subs/{id}/review/retranslate` | `{ids: [int]}` → `{job_id, status}`. Trả 422 khi id không tồn tại hoặc danh sách rỗng, 409 khi video có job chưa xong. |
| POST | `/subs/{id}/review/suggest` | `{phrases: [str]}` (1–20 cụm) → `{job_id, status}`. Trả 409 như trên. |
| POST | `/subs/{id}/review/glossary` | `{terms: [{en, vi, aliases?}], exclude: [str]}` → ghi file (D30), `reglossary`, trả báo cáo mới. Trả 422 khi nghĩa rỗng, 409 khi video có job. |
| POST | `/subs/{id}/review/ignore` | `{key, ignored: bool}` → trả báo cáo mới. Trả 409 khi video có job. |
| POST | `/review/allowlist` | `{word}` → `{ok: true}`. Không gắn với video; client tự tải lại báo cáo. |

`GET /jobs/{job_id}` trả thêm `kind` và `result`.

**Chi phí ước tính** = chi phí bước `translation` (từ `meta.step_usage`, theo bảng giá) / số câu × 2. Hệ số 2 bù cho phần prompt cố định trên ít câu hơn. Ghi rõ "ước tính".

- *Thay thế đã cân nhắc:* dùng `/jobs` chung với trường `kind`.
  - Bị loại vì payload mỗi loại khác nhau, và đặt dưới `/subs/{id}/review` thì kiểm tra 404/409 theo video gọn hơn.

### D32. Hàng đợi job tổng quát hoá theo loại

- Hàng đợi chứa `JobSpec(kind, video_id, force | ids | phrases)`.
- `JobStatus` thêm:
  - `kind: Literal["translate","retranslate","suggest"] = "translate"`;
  - `result: dict | None`.
- `submit` (job dịch) giữ nguyên hành vi.
- `submit_review(kind, video_id, payload)` báo `JobConflict` khi `_active` đã có video đó.
- Runner theo loại:
  - `translate` → `Pipeline`;
  - `retranslate`, `suggest` → `review_actions` (D33, D34).
- `STAGE_SPANS` thêm `retranslate` và `suggest` (0→1).
- Endpoint ghi dữ liệu không qua hàng đợi (`glossary`, `ignore`) cũng kiểm tra `_active` để trả 409.
- Vì dùng chung `_active`: bấm nút Vietsub trong lúc đang dịch lại sẽ nhận đúng job đó (spec "Gửi trùng khi job đang chạy"). Content script poll tới `done` rồi tải lại phụ đề, vẫn đúng.

- *Thay thế đã cân nhắc:* endpoint đồng bộ, khoá theo video.
  - Bị loại vì dịch lại vài chục câu mất 10–60 giây: vượt timeout 5 giây của `api.js` và chặn worker của uvicorn.
  - Ngoài ra, ghi `meta.json` song song với một job khác dễ gây ghi đè lẫn nhau.

### D33. Dịch lại theo yêu cầu (`review_actions.retranslate`)

**Đầu vào** đọc từ cache: `sentences`, `translation`, `glossary_llm` trộn với file ghi đè hiện hành, `summary`.

**Dịch.**

- Lời nhắc theo vấn đề hiện hành của từng câu, dùng `notes` của D26:
  - `english_word` → dịch sang tiếng Việt các từ «…»;
  - `foreign_script` → chỉ dùng chữ tiếng Việt;
  - `speaker_label` → giữ nhãn «…» ở đầu câu;
  - `missing_term` → giữ nguyên văn «…»;
  - `length_ratio` → bản trước có thể thiếu ý, dịch đủ mọi ý.
- Dựng `Translator` trên toàn bộ danh sách câu (để có ngữ cảnh trước/sau), rồi chạy `_translate_chunk` trên các câu được chọn, chia theo `chunk_size`, kèm `notes`.
- Quy tắc thuật ngữ `override` (D6) và D26 vẫn áp dụng.
- `cache_key` dùng giống pipeline để tận dụng prompt caching.

**Ghi kết quả.**

- Mỗi cụm thành công được ghi ngay vào `translation.json`.
- Cụm nhỏ nhất thất bại → `TranslationError`, job `error`, câu của cụm đó giữ bản cũ.

**Sau khi dịch.**

1. Tính lại cảnh báo (D20).
2. Dựng lại cue bằng `build_cues` và ghi `cues.json`/SRT (`write_outputs`).
3. Lưu khoá mới của bước `cues`, để pipeline không coi cue là cũ.
4. Cộng token vào `meta.step_usage["translation"]`. Nếu sau này dịch lại cả video, phần này bị trừ theo `_reset_usage`, đúng ngữ nghĩa "token của kết quả hiện có trong cache".

- *Thay thế đã cân nhắc:* chạy `Pipeline` với `force="translation"` chỉ cho các câu chọn.
  - Bị loại vì pipeline xoá toàn bộ `translation.json` khi bước bị ép chạy lại.

### D34. Gợi ý nghĩa (`review_actions.suggest`)

**Prompt** mới `prompts/suggest_meaning.md`. Phần quy tắc nghĩa trích từ `prompts/glossary.md`: diễn giải dễ hiểu, không ghép chữ, chỉ được nhắc thuật ngữ khác của glossary.

**Đầu vào gửi mô hình:**

- tóm tắt video;
- glossary hiện hành (`en — vi`);
- mỗi cụm kèm tối đa 3 câu EN chứa nó, tìm bằng so khớp D9.

**Đầu ra.**

- Schema `{items: [{en, vi}]}`.
- Mỗi gợi ý được chạy qua `gloss_issues`. Vấn đề tìm được trả kèm kết quả để panel cảnh báo trước khi Accept lần cuối.
- Token cộng vào `meta.step_usage["review"]`. Bước giả này không nằm trong `STEPS`, nên không bao giờ bị `_reset_usage` trừ.

- *Thay thế đã cân nhắc:* chạy lại lượt 1 (`glossary.md`) trên toàn transcript.
  - Bị loại vì tốn ~16k token cho mỗi lần gợi ý, và có thể làm đổi cả glossary.

### D35. Extension: side panel trong Shadow DOM, popup biết tab đang mở

**File mới** (thêm vào `content_scripts` theo thứ tự `selectors.js, cues.js, review.js, panel.js, content.js`):

- `review.js`: hàm thuần, có `node --test`.
  - Mô tả vấn đề bằng tiếng Việt.
  - Tô sáng: tìm vị trí `words` trong câu VI và trả các đoạn text/mark.
  - Gom lựa chọn thành payload.
  - Định dạng chi phí ước tính và mốc thời gian.
- `panel.js`: `self.VietsubPanel.create({ send, getVideo, onChanged })`.
  - Panel tự chứa CSS dạng chuỗi trong Shadow DOM (`attachShadow({mode: "open"})`), gắn vào `document.body`.

**Bố cục** (theo Subtitle Overlay):

- **Trigger:** vùng 24px ở mép phải (top 35%, cao 30%). Rê chuột vào hiện nút tròn 44px kèm badge số mục cần xem. Chỉ có khi video có phụ đề từ server local.
- **Panel:** `position: fixed; right: 0; top: 50%; transform: translateY(-50%)`, rộng `min(380px, 100vw − 24px)`, cao `min(72vh, 650px)`, bo góc trái 16px, nền tối trong mờ. `z-index` cao hơn masthead YouTube.
- **Header:** tiêu đề "Kiểm tra bản dịch", tổng số, nút đóng. Tab "Câu (n)", "Glossary (n)", "Đã bỏ qua (n)". Chip lọc theo loại vấn đề.
- **Mục câu:**
  - checkbox; nút mốc thời gian (`video.currentTime = start`); badge loại;
  - câu EN; câu VI có `<mark>`;
  - các nút "Dịch lại", "Thêm vào glossary" (cụm `english_word`), "Luôn cho phép", "Loại trừ thuật ngữ" (vấn đề `missing_term`, D37), "Bỏ qua".
- **Mục glossary:** thuật ngữ, nghĩa hiện tại trong `<textarea>`, lý do, các nút "Gợi ý nghĩa (tốn phí)", "Lưu nghĩa", "Bỏ qua".
- **Thanh hành động** ở đáy khi có lựa chọn: "Dịch lại k câu".

**Accept** là thanh xác nhận ngay trong panel: mô tả, phạm vi, chi phí ước tính, nút Accept/Huỷ. Không dùng `confirm()`/`alert()`.

- Thao tác $0 (lưu nghĩa, loại trừ, bỏ qua, cho phép) cũng qua thanh này, chỉ không có dòng chi phí.
- Job dịch lại/gợi ý được poll qua `getJob` (2 giây) và hiện tiến độ trong panel.
- Xong thì gọi `onChanged()`. `content.js` tải lại phụ đề (`loadSubs`), panel tải lại báo cáo.

**Popup** thêm fieldset "Kiểm tra bản dịch":

- Lấy tab đang mở bằng `chrome.tabs.query({active: true, currentWindow: true})`. `tab.url` đọc được nhờ host permission `youtube.com`, không cần quyền `tabs`.
- Lấy video ID bằng `videoIdFromUrl`, gửi `getReview` để lấy số mục cần xem (`open`).
- Nút "Kiểm tra" gửi `chrome.tabs.sendMessage(tab.id, {type: "openReviewPanel"})` rồi `window.close()`.
- Popup rộng 300px như cũ.

**`api.js`** thêm các message `getReview`, `retranslate`, `suggest`, `saveGlossary`, `setIgnored`, `allowWord`:

- Chỉ đi tới server local, kể cả `getReview`. Nguồn cloud của `add-cloud-sync` không có báo cáo.
- Kiểm tra payload: id là số nguyên, cụm là chuỗi không rỗng, tối đa 20 cụm.
- `saveGlossary` dùng timeout 30 giây (gồm `reglossary`).

**Toàn màn hình:** panel gắn vào `document.body` nên không hiện. Đây là non-goal đã nêu trong proposal.

- *Thay thế đã cân nhắc:* trang `review.html` mở ở tab riêng.
  - Bị loại theo hướng thiết kế (tham khảo Subtitle Overlay).
  - Panel trong trang cho phép bấm mốc thời gian để tua và xem ngay câu trong video.
- *Thay thế đã cân nhắc:* CSS toàn cục có tiền tố như `overlay.css`.
  - Bị loại vì panel có nhiều điều khiển form, dễ bị CSS của YouTube đè. Shadow DOM cô lập hai chiều.
- *Thay thế đã cân nhắc:* `chrome.sidePanel` (side panel của trình duyệt).
  - Bị loại vì cần thêm quyền `sidePanel`, panel không nằm trên trang để tua bằng `video.currentTime` trực tiếp, và khác mẫu UI đã chọn.

### D36. Không tăng `PIPELINE_VERSION`

- Tăng `PIPELINE_VERSION` sẽ đổi khoá của mọi bước, kể cả `source`, nên mọi video phải chạy lại từ đầu.
- Các thay đổi đầu ra đã được khoanh vùng bằng cấu hình bước (D25), hoặc chỉ áp cho bản dịch mới (D26).
- Bộ phát hiện tính lại từ cache khi cần (D20).

### D37. Loại trừ thuật ngữ ngay từ mục "thiếu thuật ngữ"

Bổ sung khi nghiệm thu 9.1–9.2 (2026-11-14). Karpathy sau `--force glossary`: glossary mô hình tạo có `Go` (cờ vây),
`system`, `accuracy` → 40 câu báo `missing_term` nhầm ("go" là động từ, "file system" dịch đúng là "hệ thống tệp").
Nút "Loại trừ" của D35 chỉ có ở mục glossary, mà mục glossary chỉ hiện khi nghĩa có vấn đề (D24) — các thuật ngữ này
nghĩa không sai nên không hiện. Panel chỉ còn "Bỏ qua" từng câu (40 lần, và câu mới có thuật ngữ đó lại bị báo).

- Mỗi vấn đề `missing_term` (một thuật ngữ, D27) có thêm nút **"Loại trừ thuật ngữ"**.
- Bấm → thanh xác nhận (D35): "Loại “Go” khỏi glossary — N câu đang báo thiếu thuật ngữ này". N = số câu có vấn đề
  `missing_term` chưa bỏ qua với thuật ngữ đó (so không phân biệt hoa thường), tính bằng hàm thuần
  `termIssueCount(report, term)` trong `review.js`.
- Accept → `saveGlossary(videoId, [], [term])` — cùng đường ghi `từ: ~` của "Loại trừ"/"Luôn dịch" (D30, D31), $0,
  rồi `onChanged()` như mọi lần ghi glossary. Server không đổi: thuật ngữ bị loại khỏi glossary hiện hành nên mọi
  vấn đề `missing_term` của nó biến mất khi tính lại báo cáo (D20); bản dịch không cần dịch lại.
- Thuật ngữ đến từ file ghi đè (mục người dùng tự thêm) cũng loại được — `overrides_writer` thay value bằng `~` (D30).
  Báo cáo chỉ có nguồn (`model`/`override`) của mục glossary có vấn đề nghĩa, nên thanh xác nhận không nêu nguồn mà
  luôn ghi: "nếu file ghi đè đã có nghĩa của thuật ngữ này, nghĩa đó bị thay bằng `~`" — không đổi API (D31).
- *Thay thế đã cân nhắc:* liệt kê mọi thuật ngữ glossary trong tab Glossary (không chỉ mục có vấn đề).
  - Bị loại: tab thành danh sách 70–90 mục không có vấn đề, lệch khỏi vai trò "danh sách việc cần xem" (D20);
    người dùng vẫn phải tự đoán thuật ngữ nào gây báo nhầm.
- *Thay thế đã cân nhắc:* tự loại thuật ngữ khi tỉ lệ câu báo thiếu cao.
  - Bị loại: trái nguyên tắc mọi thay đổi glossary chỉ chạy khi bấm Accept.

## Risks / Trade-offs

- **[Báo nhầm hoặc bỏ sót từ tiếng Anh (D21)]**
  - Task hiệu chỉnh đo trên 3 video mẫu so với số đếm thủ công của 8.3 (Lec 02: 93/915 câu). Mục tiêu: bắt ≥ 90% câu đã đếm, báo nhầm ≤ 10% số mục.
  - "Bỏ qua" và "Luôn cho phép" xử lý phần còn lại.
- **[File ghi đè hỏng khi ghi (D30)]**
  - Có `.bak` + kiểm tra lại + khôi phục tự động.
  - Test chạy trên bản sao cấu trúc của file thật: comment, mapping block, `~`.
- **[Người dùng đang mở file ghi đè trong editor]**
  - Editor có thể ghi đè thay đổi của panel.
  - Mỗi lần ghi, server đọc lại file mới nhất. Ghi chú trong comment đầu file và `server/README.md`.
- **[Dịch lại tạo vấn đề mới]**
  - Báo cáo được tính lại sau job. Panel hiện câu đó nếu còn vấn đề, không tự lặp lại.
- **[Chi phí ước tính lệch]**
  - Ghi rõ "ước tính". Chi phí thực hiện trong panel khi job xong (`cost_usd` của job).
- **[Panel che giao diện YouTube]**
  - Mặc định đóng. Trigger chỉ chiếm 24px ở mép phải. Đóng bằng nút × hoặc phím Esc.
- **[YouTube đổi DOM]**
  - Panel không phụ thuộc selector YouTube nào ngoài `video` (đã có trong `selectors.js`).

## Migration Plan

1. Triển khai server rồi extension. Server mới vẫn phục vụ extension cũ vì các trường thêm vào đều tuỳ chọn. Extension mới gọi server cũ thì `getReview` trả 404 và panel báo "server chưa hỗ trợ kiểm tra".
2. Video đã có trong cache: không cần migrate. Vấn đề loại mới hiện trong panel ngay (tính khi yêu cầu). `meta.warnings` có loại mới sau lần `reglossary` hoặc lần chạy pipeline kế tiếp.
3. Karpathy (`zjkBMFhNj_g`): muốn áp dụng tách segment thì chạy `uv run vietsub run zjkBMFhNj_g --force glossary` (~$0.15–0.2, không transcription lại). Không làm tự động.
4. Rollback: revert code. `review_state.json` và `english_allowlist.yaml` bị bỏ qua. File ghi đè vẫn hợp lệ với code cũ (chỉ có mục dạng chuẩn D10), có `.bak` của lần ghi gần nhất.

## Open Questions

- ~~Danh sách từ vay mượn có sẵn (`BUILTIN_ALLOW`, D29) chốt sau task hiệu chỉnh trên 3 video.~~ Đã chốt ở task 2.7 (xem D29 và `docs/eval-notes.md`).
- Xung đột danh sách cho phép với `từ: ~` (phát hiện khi nghiệm thu 9.1, 2026-11-14): `model`, `layer`, `parameters`,
  `minimum` vừa trong `english_allowlist.yaml` vừa có `từ: ~` trong file ghi đè. Danh sách cho phép thắng (D21 quy tắc 7)
  nên các từ đó không còn bị báo dù file ghi đè yêu cầu luôn dịch. Quyết định archive rồi xử lý ở change sau:
  panel cảnh báo khi "Luôn cho phép" một từ đã có `từ: ~` và ngược lại.
