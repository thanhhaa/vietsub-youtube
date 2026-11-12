# Ghi chú đánh giá chất lượng

## Phase 1

Video: [Lec 01. Introduction to Deep Learning](https://www.youtube.com/watch?v=6FkRvTtUc-o) — MIT OpenCourseWare, 1:00:51,
phụ đề tác giả `en-j3PyPqV-e1s` (fixture task 1.4). 1342 mảnh → 623 câu, ~9.9k từ.

### Vòng 1 — 2026-11-11 (prompt ban đầu, `pipeline_version` 1)

Bản lưu: `docs/eval/6FkRvTtUc-o-review-r1.md`, `docs/eval/6FkRvTtUc-o-glossary-r1.json`.

**Chạy thật (task 5.5):** `uv run vietsub run <url>` — 186 s, 17 request (1 glossary + 16 cụm dịch, không retry),
tokens in/cached/out = 61 377 / **0** / 22 446, chi phí ≈ **$0.147** (`gpt-5.4-mini`, reasoning `low`).
Đã dịch 623/623 câu; tỉ lệ ký tự VI/EN toàn bài 1.03.

**Thuật ngữ:** glossary 40 mục; 173 câu có thuật ngữ, 205 lượt xuất hiện.

| Loại | Số câu | Chi tiết |
|---|---:|---|
| Thiếu thật | 4 câu / 5 lượt (2.4% lượt) | id 322 (`neural network` → "mạng nơ-ron", `non-linearity` → "phi tuyến"), 339, 405, 421 (`non-linearity` → "phi tuyến"). `non-linearity` mất 4/19 lần. |
| Thiếu giả — glossary quá phổ thông/đa nghĩa | 1 | id 240: "biodiversity **loss**" (không phải nghĩa ML) |
| Thiếu giả — alias sai | 1 | id 526: alias `generalize` của `generalization` (khác từ loại) |

**Rút gọn / tóm tắt:** cảnh báo tỉ lệ độ dài 10 câu, trong đó 9 là báo nhầm do câu rất ngắn ("Yeah." → "Ừ.",
"It's slightly biased." → "Nó hơi lệch."). 1 trường hợp thật: id 232/233 — câu bị ngắt giữa cụm tại giới hạn 40 từ
("…million-plus" | "dollar training costs."), model dồn "chi phí huấn luyện hơn một triệu" sang câu 232, câu 233
chỉ còn "đô la." → không mất ý tổng thể nhưng lệch nội dung giữa hai câu.
Ngoài ra id 218: nhãn người nói "AUDIENCE:" bị bỏ (trong khi "SARA BEERY:" được giữ).

**Nghĩa glossary kiểu ghép chữ / chưa phải diễn giải:**
- Nửa Anh nửa Việt (vi phạm MUST NOT): `perceptron` "mô hình perceptron", `sigmoid` "hàm sigmoid", `softmax` "hàm softmax",
  `one hot encoding` "mã hóa one-hot", `gradient-based optimization` "tối ưu hóa dựa trên gradient",
  `transformer` "mô hình transformer", `tensor` "tensor nhiều chiều" — **7/40**.
- Sai nghĩa: `tanh` "hàm tiếp tuyến hyperbolic" (tanh là tang hyperbolic).
- Chỉ là bản dịch, chưa diễn giải cho người mới: "học sâu", "học máy", "phi tuyến", "học biểu diễn", "mô hình sinh", …
- Chọn thuật ngữ: `ai`, `gpu`, `parallel processing` quá phổ thông; `local optimal` sai dạng chuẩn.
- Dạng `en`: model viết thường cả từ viết tắt (`ai`, `gpu`, `relu`, `nerf`) dù prompt yêu cầu giữ.

**Tên riêng / số liệu:** 53 câu có số — không thấy sai giá trị (65%, 35%, 1958, 1972, 1986, 1998, 2012, 2028, GPT 4.0,
"1 hoặc 0", x1/x2, w1/w2 đều giữ đúng). Tên riêng (Rosenblatt, Minsky, Papert, AlexNet, NeurIPS, Yann LeCun) giữ nguyên.

**Lỗi khác phát hiện khi đọc:**
- Viết hoa thuật ngữ sai: câu VI chép dạng chữ thường của glossary — "deep learning rõ ràng đã bùng nổ…" (đầu câu),
  "có hỗ trợ ai", "3d reconstruction". Nguyên nhân: trường `terms` gửi cho model là `en` chuẩn hoá chữ thường.
- Giữ tiếng Anh cả từ ngoài glossary: "final project", "weights và architecture", "hidden unit".
- Prompt caching không ăn: `tokens_cached = 0` ở mọi request, dù tiền tố cố định (prompt + tóm tắt + glossary) > 1024 token.

**Đánh giá (đọc đoạn 252–269, 318–334, 498–510):**
- Nghĩa glossary được chứa tên riêng: "hàm sigmoid" là đúng (sigmoid là tên, không dịch được). Khái niệm dịch được
  thì phải diễn giải: "mô hình transformer" là chưa đạt.
- Mọi từ tiếng Anh được giữ trong câu VI phải có nghĩa trong khung thuật ngữ (vd. "weights" → cần mục `weight`).
- Thuật ngữ bị bỏ sót khỏi glossary: `theta star` (259), `stochastic` (262), `bias` (326), `misclassification` (329),
  `overparameterized` (500), `underparametrized` (508) — cùng với `weight` (261).
- Không chèn thuật ngữ gượng kiểu "khả năng generalization" (506).
- Câu 321 cần dịch dễ hiểu hơn → lỗi dịch sát từng chữ từ đệm văn nói:

| Từ EN | Số câu EN | Bản dịch vòng 1 |
|---|---:|---|
| "So …" đầu câu | 139 | 110 câu VI mở đầu "Vì vậy"/"Vậy" |
| "basically/essentially" | 44 | 42 câu "về cơ bản" |
| "actually" | 56 | 77 câu "thực ra"/"thực sự" |
| "some" | 54 | 22 câu "… nào đó" |

**Đánh giá ban đầu (Claude):** dịch sát, không thấy câu bị tóm tắt; số liệu và tên riêng tốt. Vấn đề chính nằm ở glossary
(ghép chữ, chưa diễn giải, viết hoa) và việc viết hoa thuật ngữ trong câu VI. Tỉ lệ thiếu thuật ngữ gốc thấp (2.4% lượt).

### Vòng 2 — 2026-11-11 (`pipeline_version` 2)

Thay đổi: spec (ngoại lệ tên riêng trong nghĩa glossary; mọi từ tiếng Anh được giữ phải có trong glossary; cho
lược từ đệm văn nói); prompt glossary (chọn cả danh từ cơ bản/tính từ/ký hiệu, diễn giải, giữ hoa từ viết tắt,
alias chỉ là cách viết khác); prompt dịch (tự nhiên, không dịch từng chữ, nhãn người nói, không kéo chữ sang câu
bên cạnh); code (gửi thuật ngữ theo dạng viết trong câu gốc; bỏ kiểm tra tỉ lệ độ dài với câu EN < 25 ký tự;
`prompt_cache_key`). Bản lưu: `docs/eval/6FkRvTtUc-o-*-r2.*`.

**Chạy thật:** 193 s, tokens in/cached/out = 159 711 / 35 456 / 48 714, chi phí ≈ **$0.315** (gấp đôi vòng 1 — prefix
glossary dài hơn 2.5 lần). Prompt caching đã ăn (22% input).

| Chỉ số | Vòng 1 | Vòng 2 |
|---|---:|---:|
| Mục glossary | 40 | 100 |
| Lượt thuật ngữ trong transcript | 205 | 454 |
| Câu VI mở đầu "Vì vậy"/"Vậy" | 110 | 71 |
| "về cơ bản" | 42 | 34 |
| "thực ra"/"thực sự" | 77 | 61 |
| Tỉ lệ ký tự VI/EN | 1.03 | 0.98 |
| Cảnh báo thiếu thuật ngữ | 6 | 11 |
| Cảnh báo tỉ lệ độ dài | 10 (9 nhầm) | 1 (330, đúng nghĩa — báo nhầm) |

**Tốt lên:** đủ các mục đã yêu cầu (`theta star`, `bias`, `misclassification`, `overparameterized`, `weight`);
nghĩa glossary là diễn giải ("transformer — kiến trúc mạng nơ-ron dựa trên cơ chế chú ý"); 321 tự nhiên hơn; 506
"khó generalize" (hết gượng); 233 không còn "đô la." cụt; "AUDIENCE:" → "KHÁN GIẢ:" nhất quán; viết hoa thuật ngữ đúng.

**Xấu đi / còn lỗi:**
- **Glossary quá rộng (100 mục):** cả từ tiếng Việt đã có tên chuẩn: `model`, `parameter`, `architecture`, `classifier`,
  `data set`, `optimization`, `memory`, `precision`, `depth`, `breadth`, `batch`, `distribution`, `representation`;
  cả tên riêng dù prompt cấm (`NeurIPS`, `ImageNet`, `PyTorch`, `TensorFlow`, `Gaussian`). Hệ quả: câu VI lai nhiều
  tiếng Anh — "bộ model parameters tối ưu", "decision surface của bạn", "một tập parameters nhỏ nhất".
- **Vẫn giữ tiếng Anh ngoài glossary:** "bad fit", "OK fit" (328, 332), "final project" (30), "network", "train" (404),
  "neural net", "grids, graphs" (63), "vector", "layer".
- **Bịa nhãn:** 404 "AUDIENCE: But it's usually…" → "ĐÚNG GIẢNG VIÊN: Đúng, nhưng…" (sai nghiêm trọng).
- **Thiếu thuật ngữ thật:** "deep learning" → "Học sâu" (3, 161) — model lấy chữ đầu của nghĩa glossary để dịch.
- **Alias vẫn sai/chồng nhau:** `generalize` của `generalization`, `overfitting` của `overfit`, `non-linearity` là alias
  của cả `nonlinearity` lẫn `activation function`, `architectures` của `machine learning architecture` → báo thiếu
  giả (63, 65). `stochastic`, `underparametrized` vẫn chưa có mục riêng.

### Vòng 3 — 2026-11-11

Thay đổi: spec (từ đã có tên tiếng Việt chuẩn không đưa vào glossary; thuật ngữ cần tra cứu vẫn giữ dù có tên Việt);
prompt glossary (tiêu chí giữ/dịch theo quyết định đã chốt, danh sách KHÔNG chọn, cấm tên riêng, alias chặt hơn,
gợi ý 40–70 mục); prompt dịch (giữ thuật ngữ dù có tên Việt; danh sách từ phải dịch; cấm bịa nhãn); code (lọc alias
trùng/chồng khi trộn glossary). Bản lưu: `docs/eval/6FkRvTtUc-o-*-r3.*`.

**Chạy thật:** 151 s, tokens in/cached/out = 246 521 / 67 712 / 72 051, chi phí ≈ **$0.463** — cao hơn vòng 2 dù
glossary nhỏ hơn; không có cụm nào bị chia đôi, nghi có dịch lại cùng cụm (chưa đo được → đã thêm log cụm bị từ chối).

| Chỉ số | Vòng 2 | Vòng 3 |
|---|---:|---:|
| Mục glossary | 100 | 62 |
| Lượt thuật ngữ | 454 | 281 |
| "Vì vậy"/"Vậy" đầu câu | 71 | 68 |
| "về cơ bản" | 34 | 32 |
| Cảnh báo thiếu thuật ngữ | 11 | 10 |

**Tốt lên:** câu lai tiếng Anh giảm hẳn — 259 "bộ tham số mô hình tối ưu", 328 "khớp kém", 329 "Bạn bị phân loại sai
7 điểm", 332 "khớp tạm được", 404 hết bịa nhãn ("KHÁN GIẢ: … mạng dễ huấn luyện hơn"), 3 "Deep learning rõ ràng đang
bùng nổ", 63 "lưới, đồ thị".

**Còn lỗi:**
- Glossary bỏ sót thuật ngữ đã chốt giữ: `gradient` (17 lần giữ tiếng Anh mà không có nghĩa), `decision surface`
  (334 bị dịch "Bề mặt quyết định"), `stochastic`, `underparametrized`.
- Glossary vẫn có từ thuộc nhóm phải dịch (`parameter` → 3 cảnh báo thiếu giả: 257, 259, 450) và 13 tên riêng
  (PyTorch, OpenAI, ImageNet, NeurIPS, GPT 4.0…) dù prompt cấm.
- Vẫn giữ tiếng Anh ngoài glossary: "final project" (30), "gradient step" (333).
- Thiếu thuật ngữ thật: 13 (`non-linearity` → "phi tuyến"), 271, 481 (`weight` → "trọng số").
- Từ đệm gần như không giảm thêm so với vòng 2.

**Nhận định:** độ phủ glossary của model dao động giữa các vòng (cùng một danh sách giữ/dịch mà mỗi lần lệch vài từ).
Sửa prompt tiếp cho kết quả giảm dần; danh sách giữ/dịch đã chốt nên được đưa vào cơ chế xác định (glossary ghi đè).

### Vòng 4 — 2026-11-11 (glossary ghi đè + mục loại trừ)

Thay đổi: tính năng mục loại trừ `term: ~` (task 3.5, design D10); tạo `~/.vietsub/glossary_overrides.yaml`
(25 thuật ngữ giữ tiếng Anh theo quyết định đã chốt, 15 từ loại trừ); xoá `glossary_llm.json` để đưa ghi đè vào
lượt 1. Bản lưu: `docs/eval/6FkRvTtUc-o-*-r4.*`.

**Chạy thật:** 170 s, tokens in/cached/out = 100 690 / 34 560 / 24 121, chi phí ≈ **$0.161**. Không cụm nào bị từ chối.

**Lỗi phát hiện khi đọc số liệu vòng 2–4 — đã sửa:** `meta.json` cộng dồn token/chi phí qua mọi lần chạy lại
(con số $0.315 / $0.463 / $0.624 in ra ở vòng 2–4 là tổng tích luỹ). Chi phí thật từng vòng:

| Vòng | tokens in / cached / out | Chi phí thật |
|---|---|---:|
| 1 | 61 377 / 0 / 22 446 | $0.147 |
| 2 | 98 334 / 35 456 / 26 268 | $0.168 |
| 3 | 86 810 / 32 256 / 23 337 | $0.148 |
| 4 | 100 690 / 34 560 / 24 121 | $0.161 |

Sửa: `meta.step_usage` ghi token theo bước; bước trả phí chạy lại từ đầu thì bỏ token cũ của bước đó; tiếp tục sau lỗi
(cùng `step_key`) vẫn cộng dồn. CLI in riêng chi phí của lần chạy và tổng của kết quả trong cache.

**Kết quả:** glossary 94 mục (25 ghi đè + 69 do model); 269 câu có thuật ngữ, 352 lượt; cảnh báo: 3 thiếu thuật ngữ
+ 1 tỉ lệ độ dài (330 "Bạn sai nhiều hơn đúng." — đúng nghĩa, báo nhầm).

- Đủ mọi thuật ngữ đã chốt giữ: `gradient`, `decision surface` (334), `stochastic`, `underparametrized`, `weight`,
  `theta star`; không còn cảnh báo giả do `parameter`/`architecture`/`optimization`.
- 3 cảnh báo thiếu thuật ngữ đều không phải lỗi dịch: 82 `final project`, 459 `compute` (model đưa từ thông dụng vào
  glossary, người dịch dịch đúng sang tiếng Việt); 590 `gradient` ("light and dark gradients" — nghĩa đời thường).
- Glossary do model tạo vẫn chọn tràn lan và bỏ qua danh sách KHÔNG chọn: "clownfish", "grizzly bear", "chameleon",
  "iguana", "hardware", "prediction", "batch", "coursework", "final project", "problem set", "API", "open source",
  tên riêng (PyTorch, JAX, OpenAI, NeurIPS, GPT 4.0…). Hệ quả: 30 "final project" giữ tiếng Anh, 82 thì dịch.
- Lùi: 404 mất nhãn "KHÁN GIẢ:" (vòng 3 đúng). Từ đệm không giảm thêm ("Vì vậy/Vậy" đầu câu 77/623).
- Giữ được: 3 "Deep learning rõ ràng đang bùng nổ", 328 "khớp kém", 321, 506, số liệu và tên riêng.

## Kết luận Phase 1 — 2026-11-11, chuyển sang Phase 2

1. **Chất lượng câu dịch: chấp nhận được.** Không thấy câu bị tóm tắt; số liệu, tên riêng giữ đúng; tỉ lệ ký tự VI/EN
   ~0.98–1.03. Còn lại là văn phong (từ đệm dịch sát, ~12% câu mở đầu "Vì vậy/Vậy") — hiệu chỉnh ở task 8.3 trên 3 video.
2. **Glossary do model tạo không kiểm soát được bằng prompt:** độ phủ dao động giữa các lần chạy, chọn cả từ đời thường
   và tên riêng dù bị cấm. Cơ chế xác định là glossary ghi đè (thuật ngữ + mục loại trừ) — dùng được ngay, $0.
   D5 (two-pass) giữ nguyên; D10 mở rộng thêm mục loại trừ.
3. **Retry thuật ngữ (task 7.2):** sau vòng 4, tỉ lệ thiếu thật ~0/352 lượt; các cảnh báo còn lại đều do glossary thừa
   hoặc nghĩa đời thường. Retry khi glossary còn nhiễu sẽ ép giữ tiếng Anh những từ đáng ra phải dịch ("final project",
   "compute"). **Quyết định:** task 7.2 chỉ dịch lại câu thiếu thuật ngữ `override`; thuật ngữ `llm` chỉ cảnh báo
   (spec subtitle-translation và design D6 đã sửa).
4. **Chi phí và thời gian:** ~$0.15–0.17 và 150–190 s cho video 61 phút có phụ đề tác giả (dự kiến ~$0.3);
   prompt caching ăn ~34% input sau khi thêm `prompt_cache_key`.
5. **Thay đổi design phát sinh** (ghi vào design.md): D10 mục loại trừ; D12 quy ước tăng `PIPELINE_VERSION` khi đổi code
   ảnh hưởng đầu ra mà `step_key` không bắt được, `meta.step_usage`; D7 `prompt_cache_key`; ngưỡng bỏ qua kiểm tra tỉ lệ
   độ dài với câu EN < 25 ký tự; lọc alias trùng/chồng khi trộn glossary.

## Phase 2 — task 8.3 (2026-11-13): 3 video mẫu, 50 cue ngẫu nhiên mỗi video

Mẫu chọn bằng `random.Random(83).sample(...)` trên `cues.json`; bảng mẫu: `docs/eval/<id>-sample-8.3.md`.
Glossary ghi đè hiện hành (25 thuật ngữ, 15 mục loại trừ) áp cho cả 3 video.

| Video | Nguồn | Thời lượng | Câu / cue | Glossary | Thời gian chạy | Chi phí | Cảnh báo |
|---|---|---|---|---:|---:|---:|---|
| [6FkRvTtUc-o](https://www.youtube.com/watch?v=6FkRvTtUc-o) MIT Lec 01 | phụ đề tác giả | 1:00:51 | 623 / 1067 | 94 | (vòng 4 Phase 1) | $0.161 | 3 thiếu thuật ngữ, 1 tỉ lệ |
| [vidCX_dMCu0](https://www.youtube.com/watch?v=vidCX_dMCu0) MIT Lec 02 | phụ đề tác giả | 1:19:34 | 915 / 1343 | 76 | 255 s | $0.193 | 14 thiếu thuật ngữ, 5 tỉ lệ |
| [zjkBMFhNj_g](https://www.youtube.com/watch?v=zjkBMFhNj_g) Karpathy, Intro to LLMs | transcription `whisper-1` (59.85 phút, 6 đoạn cắt tại khoảng lặng) | 59:48 | 622 / 1140 | 60 | 453 s | $0.521 | 5 thiếu thuật ngữ |

Tỉ lệ ký tự VI/EN toàn bài: 0.98 / 0.95 / 0.97.

### Đếm trên mẫu 50 cue

| Lỗi | Lec 01 | Lec 02 | Karpathy |
|---|---:|---:|---:|
| Thiếu thuật ngữ thật (VI dịch mất thuật ngữ glossary) | 0 | 1 (cue 357 `continuous` → "liên tục") | 0 |
| Giữ tiếng Anh ngoài glossary (vi phạm spec "Chỉ giữ tiếng Anh cho thuật ngữ và tên riêng") | 4 | **9** | 7 (sample, open-source ×2, process, jailbreak, suffix, attack) |
| — trong đó là từ **đã loại trừ** trong ghi đè (`parameter`, `layer`, `data set`, `representation`) | 2 | 5 | 0 |
| Câu bị rút gọn / bỏ ý | 0 | 0 | 0 |
| Dịch sai nghĩa | 2 (cue 263 "get out a categorization" → "nhận ra một cách phân loại"; 357 "plane of enthusiasm" → "mặt phẳng hào hứng") | 0 | 0 |
| Chữ không phải tiếng Việt lọt vào câu | 0 | 0 | 1 (cue 91 "**предназнач** cho…") |
| Sai số liệu / tên riêng | 0 | 0 | 0 |
| Lệch thời gian | xem trên Mac | | |

Ngoài mẫu (quét toàn bài):
- **Giữ tiếng Anh từ thường ngoài glossary** (đếm câu, đã trừ chỗ từ nằm trong một thuật ngữ glossary như `cost function`;
  bản đếm đầu tính cả những chỗ đó nên bị thổi phồng): Lec 01 23/623 câu (3.7%) — `layer` 8, `network` 6, `classifier` 4,
  `parameter` 3; Lec 02 **93/915 (10%)** — `layer` 29, `parameter` 19, `cost` 18, `input` 9, `output` 9, `data set` 7,
  `matrix` 7; Karpathy 13/622 (2%) — `model` 10. Hai dạng: (a) từ đơn bị giữ ("các **parameters** khác nhau", "một
  **cost** nào đó"); (b) cụm chuyên ngành không có trong glossary ("**linear layer**", "**hidden layer**", "**hidden
  state**"). Prompt dịch (quy tắc 4) **đã** liệt kê đúng các từ này ("parameters" → "tham số", "layer" → "lớp", "data
  set" → "tập dữ liệu") — mô hình biết mà vẫn vi phạm, nhiều hơn khi câu dày thuật ngữ giữ tiếng Anh (Lec 02). Mục loại
  trừ (D10) chỉ dùng ở lượt 1 và khi trộn glossary, không có bước kiểm tra nào trên câu VI.
- **Chữ lạ trong VI:** 2/1537 câu của 2 video mới — Lec 02 câu 212 "Does that make sense?" → "Như vậy có **منط**?"
  (Arabic); Karpathy câu 34 (Cyrillic). Không validator nào bắt được.
- **Mất nhãn người nói:** Lec 02 câu 152, 833 bỏ "SARA BEERY:" (bắt được nhờ cảnh báo tỉ lệ độ dài). 3/5 cảnh báo tỉ lệ
  còn lại của Lec 02 là câu gọn tự nhiên, không mất ý (33, 363, 485) → ngưỡng 0.6 vẫn báo nhầm ~60%.
- **Nhánh transcription — ghép câu (D4):** segment `whisper-1` dài 5–11 s, chứa nhiều câu; D4 chỉ cắt câu ở **cuối mảnh**
  nên 61/622 câu chứa ranh giới câu ở giữa, câu bắt đầu/kết thúc giữa chừng;
  5 câu vượt 40 từ / 15 s (dài nhất 53 từ, 17 s) vì một segment đã dài hơn giới hạn và D4 không cắt được bên trong segment.
  Với phụ đề tác giả (mảnh 2–5 s): 2 câu / video, không câu nào vượt giới hạn.
- Lỗi nhận dạng của whisper giữ nguyên trong bản dịch: "Llama270B" (Llama 2 70B), "scale AI".
- Nghĩa glossary còn chữ tiếng Anh: Karpathy `prompt injection` — "… để **hijack** mô hình".

### Scenario phụ thuộc đầu ra LLM thật

| Scenario | Kết quả |
|---|---|
| "Câu chứa số liệu và tên riêng" | **Đạt** (không có câu GPT-2/1.5 tỉ trong 3 video; dùng câu tương đương của Karpathy): "70 billion parameter model" → "mô hình 70 tỉ tham số"; "7 billion, 13 billion, 34 billion" → "7 tỉ, 13 tỉ, 34 tỉ"; "$2 million" → "2 triệu đô la"; "$150 billion" → "150 tỉ đô la"; "$2 trillion" → "2 nghìn tỉ đô la"; LLAMA2-70B, Meta.ai, Zephyr 7b Beta, Mistral, InstructGPT, Greg Brockman, Sam Altman giữ nguyên. |
| "Câu chứa hai thuật ngữ" | **Đạt**: Lec 01 cue 9 "AI-assisted text generation to 3D reconstruction" → VI giữ "AI" và "3D reconstruction", khung thuật ngữ hiện 2 dòng (smoke test extension 2026-11-12); Lec 02 cue 835 giữ "weights", "ReLU", "forward pass". |
| "Transcript bài giảng machine learning" | **Đạt**: glossary Lec 02 có `gradient descent` và `loss` (nghĩa không rỗng). |
| "Thuật ngữ chưa có cách dịch thống nhất" (không ghi đè) | **Đạt theo spec đã sửa 2026-11-13** (trước đó: chưa đạt theo nghĩa chặt). Gọi riêng lượt 1 trên Lec 02 **không kèm ghi đè** (`docs/eval/vidCX_dMCu0-glossary-no-overrides-8.3.json`, 16.7k token vào, ~$0.02): `gradient descent` — "phương pháp đi dần theo hướng giảm **gradient** để tối ưu". Không ra "hạ gradient", nhưng không "hoàn toàn bằng tiếng Việt" (chứa "gradient", vốn là một thuật ngữ glossary khác). Tương tự `stochastic gradient descent` — "**gradient descent** ngẫu nhiên…". Có ghi đè thì đạt ("phương pháp giảm dần độ dốc, …"). |

### Còn chờ thử tay

- Lệch thời gian: xem trên Mac qua extension (đặc biệt Karpathy — nhánh transcription, mốc cắt 563.5 s, 1216.2 s,
  1831.5 s, 2444.5 s, 3034.6 s).
- Quyết định các phương án sửa (nêu trong hội thoại 2026-11-13) và hiệu chỉnh ngưỡng tỉ lệ độ dài.
  - **Đã chốt — giữ tiếng Anh ngoài glossary:** kiểm tra bằng code + dịch lại / bổ sung glossary, nhưng **không tự động**:
    phát hiện tự chạy khi job xong ($0); popup extension hiện cảnh báo + nút "Kiểm tra"; dịch lại, gọi LLM gợi ý nghĩa
    (sửa được) và ghi file ghi đè chỉ chạy khi bấm "Accept". Làm trong change mới sau khi archive `add-vietsub-mvp`.
  - **Đã chốt — chữ ngôn ngữ khác trong VI** ("language confusion", [Marchisio et al., EMNLP 2024](https://arxiv.org/abs/2406.20052v1)):
    trong job, code phát hiện VI có chữ ngoài Latin mà EN không có → **tự** dịch lại riêng câu đó một lần; vẫn lỗi →
    cảnh báo vào luồng popup ở trên. Cùng change mới.
  - **Đã chốt — ghép câu nhánh transcription:** tách segment whisper tại `. ? !` bên trong trước khi chạy D4, chia thời
    gian theo tỉ lệ ký tự ($0, dùng `audio/part_NN.json` đã cache). Timestamp mức từ của whisper-1 không làm (model ngừng
    2027-02-26) — xem lại trong design chuyển khỏi whisper-1. Cùng change mới.
  - **Đã chốt — chữ tiếng Anh trong nghĩa glossary:** nới spec term-glossary (đã sửa trong `add-vietsub-mvp`): nghĩa được
    nhắc thuật ngữ khác của glossary cùng video, tên riêng, từ vay mượn phổ biến; vẫn cấm nghĩa là thuật ngữ ghép thêm chữ
    Việt và từ tiếng Anh khác. Code phát hiện các trường hợp vi phạm ($0) → luồng popup (sửa nghĩa, LLM gợi ý, Accept ghi
    file ghi đè). Phát hiện thuộc change mới. Đếm trên 3 glossary có ghi đè: 9–14 mục có chữ tiếng Anh, phần lớn là thuật
    ngữ khác của glossary hoặc tên riêng; vi phạm thật ~5–6 mục/video.
