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

- ~~Lệch thời gian~~ — **kiểm tra trên Mac, đạt (2026-11-13)**; task 8.3 hoàn tất.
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

## Nghiệm thu MVP — task 11.1 (2026-11-13)

Bằng chứng: **unit test** (`server/tests/*.py` — `uv run pytest`: 239 đạt; `extension/tests/*.test.js` — `node --test`:
24 đạt), **chạy thật** (task 5.5/5.6/8.2/8.3), **thủ công** (kiểm trong Chrome, nhóm 10).

### Xem trọn video qua extension

- [x] Video 60–80 phút có phụ đề tác giả — MIT Lec 01 6FkRvTtUc-o (61 phút), xem hết 2026-11-13
- [x] Video không có phụ đề tác giả — Karpathy zjkBMFhNj_g (60 phút, transcription), xem hết 2026-11-13,
  không lệch thời gian

### transcript-source (8/8)

- [x] Video có phụ đề tiếng Anh do tác giả upload — `test_fetch.py` (2.2); chạy thật Lec 01, Lec 02 (`manual_subs`)
- [x] Có nhiều biến thể tiếng Anh — `test_fetch.py` (en-US + en-GB; chỉ en-AU), `test_fixtures_real.py`
- [x] Video không có phụ đề tác giả — `test_fetch.py`, `test_pipeline.py` (6.3); chạy thật Karpathy (`transcribed`)
- [x] Audio dài vượt giới hạn kích thước của dịch vụ — `test_transcribe.py` (6.4, ngưỡng 24 MB, cắt tại khoảng lặng);
  chạy thật Karpathy 59.85 phút → 6 đoạn
- [x] Chỉ có phụ đề tự sinh, tuỳ chọn tắt — `test_fetch.py`, `test_pipeline.py` (6.3)
- [x] Chỉ có phụ đề tự sinh, tuỳ chọn bật — `test_fetch.py`, `test_pipeline.py` (6.3)
- [x] Gửi tiêu đề làm gợi ý — `test_transcribe.py` (6.4)
- [x] Video không tồn tại hoặc riêng tư — `test_fetch.py`, `test_pipeline.py` (2.2: lỗi rõ, không client mock nào bị gọi)

### translation-jobs (17/17)

- [x] Truy cập từ máy khác trong mạng — thủ công task 9.2 (curl IP LAN bị từ chối); `vietsub serve` từ chối host không phải loopback
- [x] Video chưa từng xử lý — `test_api.py` (9.2); thủ công 10.2 (`Vietsub +` → job → phụ đề)
- [x] Video đã có trong cache — `test_api.py` (9.1); smoke test 2026-11-12 (`POST /jobs` trả `done` ngay, $0)
- [x] ID video không hợp lệ — `test_api.py`, `test_ids.py`
- [x] Gửi trùng khi job đang chạy — `test_api.py` (9.1, cùng `job_id`)
- [x] Làm lại không chỉ định bước — `test_pipeline.py`, `test_cli.py`, `test_api.py` (8.1/8.2: `force` = `glossary`)
- [x] Bước làm lại không hợp lệ — `test_api.py` (422, không tạo job), `test_cli.py` (`--force=abc`)
- [x] Job đang dịch — `test_api.py`; thủ công 10.2 (nút hiện `%` + bước)
- [x] Job lỗi — `test_api.py`, `test_pipeline.py` (thông điệp nêu bước + nguyên nhân)
- [x] Video chưa dịch (`GET /subs` → 404) — `test_api.py`; extension hiện `Vietsub +`
- [x] Job lỗi giữa bước dịch rồi chạy lại — `test_pipeline.py` (5.3, 8.1)
- [x] Xem chi phí sau khi dịch — `test_cost.py`, `test_cli.py`; chạy thật (Lec 02 $0.193, Karpathy $0.521)
- [x] Chạy từ URL đầy đủ — `test_cli.py`, `test_ids.py` (URL có `&t=30s`)
- [x] Tạo review không tốn phí — `test_review.py` (5.4)
- [x] Sửa glossary ghi đè thấy ngay trong review — `test_review.py`
- [x] Câu thiếu thuật ngữ được đánh dấu — `test_review.py`
- [x] Bản dịch dở dang — `test_review.py` ("chưa dịch")

### term-glossary (17/17)

- [x] Transcript bài giảng machine learning — 8.3 (glossary Lec 02 có `gradient descent`, `loss`)
- [x] Thuật ngữ cơ bản của ngành — Phase 1 vòng 2–4 (`weight`, `bias` có mục; `model` bị loại trừ)
- [x] Thuật ngữ chưa có cách dịch thống nhất — 8.3 (không ghi đè: "phương pháp đi dần theo hướng giảm gradient…"; spec
  sửa 2026-11-13)
- [x] Nghĩa nhắc tới thuật ngữ khác của glossary — 8.3 (`batch size` — "số lượng mẫu trong mỗi batch")
- [x] Nghĩa chỉ là thuật ngữ ghép thêm chữ Việt — 3 glossary đang dùng (có ghi đè) không có mục vi phạm; vi phạm chỉ gặp
  khi chạy không ghi đè (`stochastic gradient descent` — "gradient descent ngẫu nhiên"). **Ghi chú:** chưa có bước phát
  hiện tự động → change mới (vấn đề 4 của 8.3)
- [x] Thuật ngữ mang tên riêng — Phase 1 ("hàm sigmoid")
- [x] Khái niệm dịch được — Phase 1 vòng 2 (`transformer` — "kiến trúc mạng nơ-ron dựa trên cơ chế chú ý")
- [x] Ghi đè nghĩa của một thuật ngữ — `test_glossary.py` (3.1, 3.3)
- [x] Loại một từ khỏi glossary — `test_glossary.py` (3.5)
- [x] File ghi đè không tồn tại — `test_glossary.py` (3.1)
- [x] File ghi đè sai cú pháp — `test_glossary.py`, `test_pipeline.py` (lỗi kèm vị trí, không gọi dịch vụ)
- [x] Biến thể và số nhiều trong câu gốc — `test_glossary.py` (3.4)
- [x] Không khớp một phần từ — `test_glossary.py` (3.4)
- [x] Thuật ngữ viết hoa và số nhiều (gắn cue) — `test_glossary.py` (7.1)
- [x] Thuật ngữ nằm ở cue sau của câu — `test_glossary.py` (7.1)
- [x] Thuật ngữ không có trong phần tiếng Việt — `test_glossary.py` (7.1)
- [x] Sửa nghĩa thuật ngữ cho video đã dịch — `test_pipeline.py`, `test_api.py`, `test_cli.py` (`reglossary`, không gọi LLM)

### subtitle-translation (15/16 đạt, 1 vấn đề đã biết)

- [x] Câu bị cắt qua nhiều mảnh — `test_segment.py` (4.1)
- [x] Transcript thiếu dấu câu — `test_segment.py` (4.1). **Ghi chú:** nhánh transcription còn câu chứa ranh giới câu ở
  giữa và 5 câu > 40 từ do một segment whisper dài sẵn → change mới (vấn đề 3 của 8.3)
- [x] Câu chứa số liệu và tên riêng — 8.3 (câu tương đương của Karpathy)
- [x] Câu có từ đệm văn nói — Lec 01 câu 321: "Rồi, để biến nó thành một linear classifier thì thực ra rất đơn giản, vì bạn
  chỉ cần đặt một ngưỡng trên mặt phẳng đó." — đủ 3 ý
- [x] Câu chứa hai thuật ngữ — 8.3 (Lec 01 cue 9; Lec 02 cue 835)
- [x] Bản dịch thiếu thuật ngữ được dịch lại — `test_translate.py` (7.2)
- [x] Thiếu thuật ngữ do mô hình tạo — `test_translate.py` (7.2: chỉ cảnh báo)
- [ ] **Từ tiếng Anh ngoài glossary — CHƯA ĐẠT, vấn đề đã biết.** 8.3: câu VI giữ từ tiếng Anh ngoài glossary ở 3.7% (Lec 01),
  10% (Lec 02), 2% (Karpathy) số câu. Ví dụ của scenario ("final project") không kiểm được vì mô hình đưa "final project"
  vào glossary của Lec 01. **Quyết định (2026-11-13): nghiệm thu MVP với vấn đề này, sửa trong change mới**
  (phát hiện bằng code + dịch lại/bổ sung glossary qua popup, có Accept — vấn đề 1 của 8.3)
- [x] Câu đầu một cụm dịch — `test_translate.py` (4.3: ngữ cảnh không nằm trong danh sách cần dịch)
- [x] Mô hình bỏ sót một câu — `test_translate.py` (4.4)
- [x] Thử lại thất bại nhiều lần — `test_translate.py` (4.4: chia đôi cụm → lỗi kèm khoảng thời gian)
- [x] Câu dịch quá ngắn — `test_translate.py` (4.4); 8.3 (ngưỡng 0.6 giữ nguyên)
- [x] Vẫn thiếu thuật ngữ sau khi hết lượt dịch lại — `test_translate.py` (7.2)
- [x] Câu tiếng Việt dài — `test_resegment.py` (7.3)
- [x] Chế độ song ngữ khớp nhau — `test_resegment.py` (7.3); thủ công 10.4
- [x] Xuất SRT sau khi dịch xong — `test_srt.py` (7.4); 8.2 (VLC)

### youtube-overlay (17/17) — thủ công nhóm 10, 2026-11-13

- [x] Mở video chưa dịch — 10.2/10.3 (`Vietsub +`)
- [x] Bấm nút để dịch — 10.2 (tiến độ `%` + vạch vàng → phụ đề)
- [x] Mở lại video đã dịch — 10.2 (tự hiện, không phải bấm)
- [x] Server chưa chạy — 10.1 (`Vietsub ✕` + hướng dẫn; popup báo lỗi kèm lệnh)
- [x] Bấm sang video đề xuất — 10.3
- [x] Đổi sang chế độ song ngữ — 10.6
- [x] Ghi nhớ lựa chọn — 10.6 (khởi động lại Chrome)
- [x] Cue có hai thuật ngữ — 10.5 (Lec 02 mốc 9:14)
- [x] Thuật ngữ lặp lại ở cue sau — 10.5
- [x] Tắt khung thuật ngữ — 10.6
- [x] Tua video — 10.4 (cả khi đang tạm dừng); `cues.test.js` (binary search)
- [x] Khoảng lặng giữa các cue — 10.4; `cues.test.js`
- [x] Chuyển sang toàn màn hình — 10.4
- [x] Quảng cáo chen giữa — 10.4
- [x] Bật Vietsub khi CC của YouTube đang bật — 10.6
- [x] Tắt Vietsub — 10.6 (CC hiện lại, không đổi cài đặt CC)
- [x] Kiểm tra lưu trữ của extension — 10.7

### Tổng kết

74/75 scenario đạt; 1 chưa đạt (Từ tiếng Anh ngoài glossary) ghi nhận là vấn đề đã biết, chuyển sang
change mới cùng 3 vấn đề khác của 8.3. Đã xem trọn cả hai video qua extension → task 11.1 hoàn tất.

## add-translation-review — hiệu chỉnh phát hiện (task 2.4, 2.7, 2026-11-13)

Chạy `compute_warnings`/`gloss_issues` trên cache thật của 3 video mẫu, glossary trộn với
`~/.vietsub/glossary_overrides.yaml` hiện hành, không có `english_allowlist.yaml` ($0, chỉ đọc cache).

### Từ tiếng Anh trong câu VI (D21)

| | Lec 01 | Lec 02 | Karpathy |
|---|---:|---:|---:|
| Câu có `english_word` — lần đầu (quy tắc D21 + `BUILTIN_ALLOW` ban đầu) | 94/623 | 205/915 | 128/622 |
| Câu có `english_word` — sau hiệu chỉnh | 69/623 | 175/915 | 113/622 |
| Cụm bị báo — sau hiệu chỉnh | 78 | 212 | 130 |
| Độ bắt so với danh sách từ thường đếm tay ở 8.3 (`layer, network, classifier, parameter, cost, input, output, data set, matrix, model`, ngoài vùng thuật ngữ) | 23/23 | 89/90 | 12/12 |

- Số câu bị báo cao hơn số đếm tay của 8.3 (23/93/13) vì 8.3 chỉ đếm *từ thường*; bộ phát hiện bắt thêm cụm
  chuyên ngành ngoài glossary ("ground truth", "local minima", "computation graph", "AI winter", "jailbreak"…), vốn
  cũng vi phạm spec "Chỉ giữ tiếng Anh cho thuật ngữ và tên riêng" — đúng mục đích (dịch lại hoặc thêm vào glossary).
- Câu bị bỏ sót duy nhất (Lec 02 câu 671) là tên bài báo "Neural Module Networks" — tên riêng, bỏ qua là đúng.
- **Báo nhầm (đọc toàn bộ 220 → 212 cụm của Lec 02):** lần đầu ~21/220 (9.5%), sau hiệu chỉnh ~14/212 (**6.6%**):
  tên code viết thường (`torch` ×3, `autograd` ×2, `torch operation`), `tweet` ×2, chỉ số `ij`, trích dẫn tiếng Pháp
  "est mort", "Software 2.0" đầu câu, `pixel`, `clip` (model CLIP), `sine`. Xử lý bằng "Bỏ qua"/"Luôn cho phép".
- Đạt mục tiêu design: bắt ≥ 90%, báo nhầm ≤ 10%.

Thay đổi quy tắc (đã ghi vào design D21/D29 trước khi sửa code):
1. `BUILTIN_ALLOW` thêm từ vay mượn `code, demo, vector, zip`; đơn vị `bit, byte, kilobyte, megabyte, gigabyte,
   terabyte`; ký hiệu đọc thành lời: tên chữ Hy Lạp (`alpha` … `omega`), `sub`, `max, min, cosin, log` (lần đầu:
   `vector` ×28, `code` ×12, `theta` ×9, `sub` ×4, `zip` ×3…).
2. Từ nối gạch toàn ASCII có một phần tiếng Anh → cả từ là một cụm ("state-of-the-art" trước bị cắt thành
   "state-of" + "art" vì "the" là âm tiết Việt hợp lệ).
3. Biến thể viết của thuật ngữ glossary (bỏ khoảng trắng/gạch nối, số nhiều `s/es/ies`) không bị báo:
   "back propagation" ×5, "machine-learning", "non-linearities".

`BUILTIN_ALLOW` cuối: `internet, email, video, online, offline, website, web, blog, app, file, chat, game, laptop,
slide, link, ok, code, demo, vector, zip, bit, byte, kilobyte, megabyte, gigabyte, terabyte, alpha … omega (24 chữ
Hy Lạp), sub, max, min, cosin, log`.

### Chữ ngôn ngữ khác, nhãn người nói (D22, D23)

- `foreign_script`: Lec 02 câu 188 (Armenian "պարզապես"), 212 (Arabic "منط"); Karpathy 34 (Cyrillic
  "предназнач"), 266, 595 (Armenian). 8.3 đếm tay chỉ thấy 212 và 34 — không có báo nhầm.
- `speaker_label`: Lec 01 câu 402, 403, 404, 408; Lec 02 câu 152, 815, 824, 833 (8.3 thấy 152, 833 nhờ cảnh báo tỉ lệ).
  Đọc lại 8 câu: đều mất nhãn thật.

### Nghĩa glossary (D24, task 2.4)

| | Lec 01 | Lec 02 | Karpathy |
|---|---:|---:|---:|
| Mục glossary | 94 | 76 | 60 |
| Mục có chữ ASCII ngoài âm tiết Việt trong nghĩa | 14 | 17 | 10 |
| Mục bị báo | 5 | 2 | 2 |

- Khớp ghi nhận 8.3 ("9–14 mục có chữ tiếng Anh, phần lớn là thuật ngữ khác của glossary hoặc tên riêng"). Phần không
  bị báo nhắc thuật ngữ khác (`gradient`, `loss`, `batch`, `softmax`, `momentum`, `pre-training`) hoặc từ được phép.
- Bị báo: Lec 01 `tanh` ("hyperbolic"), `one hot encoding` ("one-hot"), `sigmoid`/`GPT 4.0`/`Fourier` (`self_term` —
  tên riêng, người dùng bỏ qua hoặc giữ); Lec 02 `vanishing gradient`, `exploding gradient` (`starts_english`);
  Karpathy `prompt injection` ("hijack"), `universal transferable suffix` ("jailbreak").
- Số vi phạm thật thấp hơn ước lượng ~5–6/video của 8.3 vì `vector` giờ là từ được phép (trước bị đếm trong
  "vector đạo hàm…") và ghi đè đã sửa `gradient descent`/`stochastic gradient descent`.

## add-translation-review — tách mảnh transcription (task 3.2, 2026-11-13)

Đo trên `source.json` thật của Karpathy (`zjkBMFhNj_g`), chỉ ghép câu trong bộ nhớ ($0, không ghi cache):

| | Trước (D4) | Sau (D25 + D4) |
|---|---:|---:|
| Số câu | 622 | 678 |
| Câu chứa ranh giới câu ở giữa | 60 (8.3 đếm tay: 61) | **0** |
| Câu > 40 từ | 5 | 3 |
| Câu > 15 s | 1 | 1 |

3 câu > 40 từ còn lại (308, 315, 322 theo id mới; dài nhất 53 từ, 17 s) đều là **một** segment whisper không có dấu
kết thúc câu bên trong — D25 chỉ tách tại `. ? !`, D4 không cắt giữa mảnh. Áp dụng cho cache thật cần người dùng chạy
`uv run vietsub run zjkBMFhNj_g --force glossary` (task 9.2).

## add-translation-review — chạy lại Karpathy (task 9.2, 2026-11-14)

Quyết định: **chạy** `uv run vietsub run zjkBMFhNj_g --force glossary` để áp tách segment (D25) vào cache.
Chạy 215 s, chi phí lần chạy **$0.1723** (ước tính $0.15–0.2); tokens in/cached/out = 108464/46080/27128.

| | Trước | Sau |
|---|---:|---:|
| Số câu | 622 | 678 |
| Câu chứa ranh giới câu ở giữa | 60 | **0** |
| Câu > 40 từ | 5 | 3 (308, 315, 322 — khớp đo trước ở 3.2) |
| Câu > 15 s | 1 | 1 |
| Câu bắt đầu giữa một mảnh whisper (do tách) | — | 87 |
| Câu `foreign_script` | 3 (34, 266, 595) | 2 (55, 192) |
| Mục glossary (sau ghi đè) | 60 | 71 |

Báo cáo kiểm tra tính bằng cùng quy tắc hiện hành cho cả hai bản (trước: cache cũ sao lưu; sau: cache mới):

| Loại (số mục mở) | Trước | Sau |
|---|---:|---:|
| `english_word` | 113 | 84 |
| `missing_term` | 5 | 43 |
| `foreign_script` | 3 | 2 |
| glossary | 2 | 3 |
| Tổng mục mở | 121 | 127 |

Ghi nhận:
- `missing_term` tăng do glossary tạo lại, không do tách segment: mô hình thêm `Go` (cờ vây, AlphaGo) → khớp
  động từ "go" ở 26 câu; `system` ×8 (vd. "file system" → "hệ thống tệp"); `accuracy` ×6. Đây là báo nhầm từ
  glossary; xử lý bằng Loại trừ trong panel (`Go: ~`, `system: ~`…), chưa làm.
- `foreign_script` còn 2 câu sau lần tự dịch lại (D26): câu 55 lại ra Cyrillic "предназнач" ("intended for" — giống câu
  34 bản cũ), câu 192 Armenian "պետք". Dịch lại qua panel.
- Lệch thời gian: xem trên Mac các đoạn được tách giữa mảnh — 00:05 (câu 2), 02:16 (24), 04:11 (44),
  05:50 (63), 06:54 (79), 08:49 (99) — và xác nhận xong (2026-11-14).
- Sau đó người dùng xử lý qua panel (01:16–01:17): dịch lại → `foreign_script` còn 0; thêm glossary
  `backdark attacks`; bỏ qua 5 mục (`missing_term:4:go`, `gloss:C:self_term`…). Chi phí thao tác panel trên video này
  $0.0115 (`cost_usd` 0.53142 → 0.542884). Báo cáo còn 116 mục mở (`missing_term` 40 — phần lớn `Go`/`system`/`accuracy`
  chưa loại trừ; `english_word` 81).

## add-translation-review — chạy thật trên Lec 02 qua panel (task 9.1, 2026-11-14)

Bằng chứng lấy từ dữ liệu thật trong `~/.vietsub` (người dùng thao tác trong Chrome 00:31–01:02):

| Thao tác | Bằng chứng |
|---|---|
| Dịch lại câu `english_word` | `translation.json` ghi lúc 00:32 và 01:01; token bước `translation` tăng |
| Gợi ý nghĩa → sửa → Accept | 19 mục mới dưới `# --- Thêm từ bảng Kiểm tra (2026-11-14)` cho cả Lec 02 và Karpathy (vd. `vanishing gradient`, `exploding gradient`, `directed acyclic graph`, `psychedelic`); token bước `review` tăng |
| Bỏ qua | `review_state.json`: 8 khoá (`english_word:26:data set`, `length_ratio:33`, `gloss:chameleon:english_word`…) |
| Ghi glossary chỉ đổi đúng dòng | `diff glossary_overrides.yaml.bak glossary_overrides.yaml` kiểm 2 lần (00:33, 01:17): mỗi lần chỉ một dòng thêm (`> psychedelic: …`, `> backdark attacks: …`) |
| Loại trừ (**Luôn dịch** / **Loại trừ thuật ngữ**) | 8 dòng `từ: ~` mới trong phần "Thêm từ bảng Kiểm tra" (`Go`, `system`, `accuracy`, `audio`, `context window`, `jailbreak attack`, `minimum`, `partial`) |
| Luôn cho phép | `~/.vietsub/english_allowlist.yaml` tạo lúc 01:48 kèm comment đầu, 34 từ (`minimum`, `data set`, `linear layer`, `parameters`…) |

Chi phí thực (tính từ chênh lệch `step_usage` sau 00:33, giá `gpt-5.4-mini`; chưa gồm lần dịch lại lúc 00:32): dịch lại
$0.0105, gợi ý $0.0089. Báo cáo hiện tại của Lec 02: 152 mục mở (`english_word` 152, `missing_term` 2), 8 đã bỏ qua.

Kết quả sau khi người dùng làm nốt (2026-11-14, 01:38–01:48):
- Lec 02: 152 → **74** mục mở (`english_word` 56, `missing_term` 18), 7 đã bỏ qua; `cost_usd` 0.24581 → 0.256697
  (+$0.0109 cho các lần dịch lại/gợi ý thêm).
- Karpathy (task 8.7, D37): **Loại trừ thuật ngữ** `Go`, `system`, `accuracy` → `missing_term` 40 → **0**; còn 92 mục mở
  (`english_word`). `cost_usd` 0.542884 → 0.546765.
- `diff glossary_overrides.yaml.bak glossary_overrides.yaml` lần ghi cuối (01:48): chỉ một dòng thêm (`> transpose: …`).
- Ghi nhận: một số từ vừa nằm trong danh sách cho phép vừa có `từ: ~` trong file ghi đè (`model`, `layer`, `parameters`,
  `minimum`). Danh sách cho phép thắng (D21 quy tắc 7) nên các từ đó không còn bị báo dù file ghi đè yêu cầu luôn dịch.

## add-translation-review — checklist scenario (task 9.3, 2026-11-13)

Bằng chứng: **test** (`server/tests/…` chạy bằng `uv run pytest`, `extension/tests/…` bằng `node --test`), **thử
panel** (Playwright trên trang giả với `send` mock, 2026-11-13 — chỉ là kiểm tra sơ bộ), **thủ công** (người dùng
kiểm trong Chrome / chạy thật — `[ ]` = chờ xác nhận).

### subtitle-translation

- [x] Câu bị cắt qua nhiều mảnh — `test_segment.py::test_sentence_split_across_segments`
- [x] Transcript thiếu dấu câu — `test_segment.py::test_missing_punctuation_breaks_at_longest_silence`
- [x] Mảnh transcription chứa ranh giới câu — `test_segment.py::test_split_segment_with_inner_sentence_boundary`; Karpathy thật: 60 → 0 (mục "tách mảnh transcription" ở trên)
- [x] Viết tắt và số thập phân bên trong mảnh — `test_segment.py::test_split_keeps_abbreviations_and_decimals`
- [x] Phụ đề tác giả không bị tách bên trong mảnh — `test_pipeline.py::test_manual_subs_not_split_and_upgrade_costs_nothing`
- [x] Câu dịch quá ngắn — `test_translate.py::test_length_ratio_warning`
- [x] Vẫn thiếu thuật ngữ sau khi hết lượt dịch lại — `test_translate.py::test_override_term_always_missing_warns_after_retries`
- [x] Câu mất nhãn người nói — `test_validate.py::test_speaker_label_lost`, `test_compute_warnings_new_types`; dữ liệu thật: Lec 02 câu 152, 833
- [x] Dịch lại thành công (chữ lạ) — `test_translate.py::test_foreign_script_retried_once_and_fixed`
- [x] Vẫn còn chữ lạ sau khi dịch lại — `test_translate.py::test_foreign_script_still_present_keeps_fewer_and_warns`, `test_foreign_script_retry_failure_is_ignored`
- [x] Không có chữ lạ — `test_translate.py::test_no_foreign_script_no_retry`; khoá bước `translation` không đổi: `test_cache.py::test_translation_key_unchanged_by_translation_review`

### translation-jobs

- [x] Job đang dịch — `test_api.py::test_new_video_job_progresses_to_done`
- [x] Job lỗi — `test_api.py::test_job_error_reports_stage_and_cause`, `test_jobs.py::test_review_job_error_message`
- [x] Job gợi ý nghĩa hoàn tất — `test_jobs.py::test_suggest_job_has_kind_and_result`, `test_api_review.py::test_suggest_job_done_via_api`
- [x] Tạo review không tốn phí — `test_review.py::test_review_created_without_paid_calls`
- [x] Sửa glossary ghi đè thấy ngay trong review — `test_review.py::test_override_change_visible_immediately`
- [x] Câu thiếu thuật ngữ được đánh dấu — `test_review.py::test_missing_term_marked`
- [x] Bản dịch dở dang — `test_review.py::test_partial_translation_marks_untranslated`
- [x] Cảnh báo loại mới trong review — `test_review.py::test_new_issue_types_in_review`, `test_review_reads_allowlist_at_render_time`

### translation-review

- [x] Từ đơn bị giữ tiếng Anh — `test_validate.py::test_single_english_word`
- [x] Cụm chuyên ngành không có trong glossary — `test_validate.py::test_multiword_phrase_not_in_glossary`
- [x] Thuật ngữ glossary, tên riêng và từ viết tắt — `test_validate.py::test_glossary_terms_names_and_acronyms`
- [x] Từ tiếng Việt không dấu — `test_validate.py::test_unaccented_vietnamese_words`, `test_vietnamese_syllables`
- [x] Từ đã khai báo loại trừ — `test_validate.py::test_excluded_word_is_reported`
- [x] Chữ Arabic lọt vào câu — `test_validate.py::test_arabic_letters`
- [x] Ký hiệu Hy Lạp — `test_validate.py::test_greek_symbols_ignored`
- [x] Câu gốc đã có chữ đó — `test_validate.py::test_script_already_in_en`
- [x] Mất nhãn tên người — `test_validate.py::test_speaker_label_lost`
- [x] Nhãn vai trò đã dịch — `test_validate.py::test_speaker_label_translated_role`
- [x] Nghĩa chứa từ tiếng Anh khác — `test_validate.py::test_meaning_contains_other_english_word`
- [x] Nghĩa nhắc thuật ngữ khác của glossary — `test_validate.py::test_meaning_mentions_other_glossary_term`
- [x] Nghĩa mở đầu bằng thuật ngữ tiếng Anh — `test_validate.py::test_meaning_starts_with_english_term`
- [x] Nghĩa chứa chính thuật ngữ — `test_validate.py::test_meaning_contains_itself`
- [x] Xem danh sách không tốn phí — `test_api_review.py::test_review_list_costs_nothing`, `test_review_actions.py::test_report_and_estimate_read_only`
- [x] Sửa file ghi đè thấy ngay trong danh sách — `test_api_review.py::test_override_change_visible_immediately`
- [x] Video chưa dịch — `test_api_review.py::test_review_404_and_missing_allowlist`
- [x] Đếm theo mục — `test_validate.py::test_counts_are_per_item`
- [x] Job xong có vấn đề mới — `test_pipeline.py::test_job_done_records_new_issue_types`
- [x] Phát hiện nhiều vấn đề sau job — `test_pipeline.py::test_detected_issues_cause_no_extra_calls`
- [x] Dịch lại câu giữ từ tiếng Anh — `test_review_actions.py::test_retranslate_sentence_with_english_word`, `test_api_review.py::test_retranslate_endpoint`
- [x] Kết quả dịch lại không hợp lệ — `test_review_actions.py::test_retranslate_invalid_keeps_old_and_names_sentence`, `test_retranslate_partial_failure_keeps_successful_chunk`
- [x] Id câu không tồn tại — `test_review_actions.py::test_retranslate_unknown_id`, `test_api_review.py::test_retranslate_422`
- [x] Gợi ý nghĩa cho "linear layer" — `test_review_actions.py::test_suggest_meaning_for_linear_layer`
- [x] Thêm thuật ngữ mới — `test_overrides_writer.py::test_add_new_term_keeps_every_old_line`, `test_api_review.py::test_glossary_endpoint_writes_and_reglossaries`
- [x] Sửa nghĩa của mục đã có — `test_overrides_writer.py::test_edit_mapping_vi_only`
- [x] Chọn dịch thay vì thêm vào glossary — `test_overrides_writer.py::test_exclude_new_word`, `test_exclude_existing_entries`
- [x] Nghĩa rỗng — `test_api_review.py::test_glossary_422_file_untouched`, `test_overrides_writer.py::test_rejects_empty_and_duplicates`
- [x] Bỏ qua rồi khôi phục — `test_validate.py::test_ignore_then_restore_per_video`, `test_api_review.py::test_ignore_endpoint`
- [x] Luôn cho phép một từ — `test_api_review.py::test_allowlist_on_two_videos`
- [x] File danh sách chưa tồn tại — `test_validate.py::test_allowlist_missing_file_is_empty`, `test_api_review.py::test_review_404_and_missing_allowlist`
- [x] Gửi dịch lại khi video đang dịch — `test_jobs.py::test_retranslate_rejected_while_translating`, `test_api_review.py::test_write_endpoints_409_while_job_running`

### youtube-overlay (thủ công — task 8.3, 8.4, 8.5, 9.1)

Đã thử panel sơ bộ (Playwright, `send` giả): mở từ mép phải, badge 3, tab/chip đúng số; bấm mốc tua `currentTime = 754`;
Huỷ không gửi request; không request ghi nào trước Accept; dịch lại 2 câu gửi `ids: [152, 212]`, hiện chi phí thực, gọi
`onChanged`; gợi ý → ô sửa → Lưu gửi đúng nội dung ô; Esc đóng; server không chạy → hướng dẫn khởi động; không có vấn
đề → thông báo, badge ẩn; đổi video → mở lại cho video đã dịch, đóng khi chưa dịch. Đã kiểm cả 13 scenario trong Chrome (2026-11-14).

- [x] Mở bảng từ mép phải — thủ công 8.3
- [x] Bấm vào một mục câu — thủ công 8.3
- [x] Video không có vấn đề — thủ công 8.3
- [x] Server không kết nối được — thủ công 8.3
- [x] Chuyển sang video khác — thủ công 8.3
- [x] Chọn nhiều câu để dịch lại — thủ công 8.4, 9.1
- [x] Thêm cụm vào glossary với gợi ý của mô hình — thủ công 8.4, 9.1
- [x] Tự viết nghĩa không cần gợi ý — thủ công 8.4
- [x] Huỷ trước khi Accept — thủ công 8.4
- [x] Loại trừ thuật ngữ từ mục thiếu thuật ngữ — `review.test.js` (termIssueCount), `test_api_review.py::test_exclude_term_clears_its_missing_term_issues`; thủ công 8.7 (Karpathy: `Go`/`system`/`accuracy`, `missing_term` 40 → 0)
- [x] Mở popup trên video có vấn đề — thủ công 8.5
- [x] Mở popup ngoài trang video — thủ công 8.5
- [x] Dịch lại xong (tải lại phụ đề) — thủ công 8.4, 9.1
- [x] Ghi glossary xong (tải lại phụ đề) — thủ công 8.4, 9.1

**Tổng:** 65/65 scenario có bằng chứng: 52 tự động, 13 giao diện kiểm tay trong Chrome (2026-11-14); scenario "Loại trừ thuật ngữ từ mục thiếu thuật ngữ" (D37) có cả test và kiểm thủ công. Scenario "Đếm theo mục" bổ sung khi verify (test đã có, checklist trước sót).

## improve-extension-ux — test tự động (task 9.1, 2026-11-14)

- `cd server && uv run pytest` → **409 passed** (trước change: 364; thêm 45 — gỡ từ khỏi hai file, báo cáo xung đột,
  API `resolve`/`unallow`, bảng ca so khớp dạng từ `tests/fixtures/word_forms_cases.json`).
- `cd extension && node --test tests/` → **75 pass** (trước change: 53; thêm 22 — cài đặt `bottomOffset`/`bgOpacity`,
  `parseSrt`, `mergeTracks`, nguồn đọc `file`, payload `resolve`/`unallow`, `sameWord` dùng chung bảng ca với server,
  nội dung thanh xác nhận khi xung đột, `splitTrack`/`planSrtApply` cho khối File .srt).
- Fixture `.srt`: `extension/tests/fixtures/pipeline_{en,vi}.srt` = 60 cue đầu của `6FkRvTtUc-o` sinh bằng
  `server/vietsub/srt.py::to_srt` (có xuống dòng theo `wrap`); `pipeline_cues.json` là cue gốc.
- Ghi chú khi làm: `_forms("bus")` cho `{bus, bu}` nên `bus`/`bu` **khớp**; ca không khớp vì độ dài ≤ 2 là `as`/`a`
  (đã sửa câu ghi chú trong design D44, quy tắc D21 không đổi).
- Ghi chú khi làm: nguồn `file` trả "không có" không được tính là "đã có nguồn trả lời", nếu không, server tắt + video
  chưa nạp tay sẽ ra "chưa có phụ đề" thay vì "không kết nối được" (scenario "Gỡ khi server không chạy").
  `createFileSource` đặt `quietMiss: true`, `readSubs` bỏ qua câu trả lời rỗng của nguồn đó; có test.

Đã xem thử popup và `srt.html` ngoài extension (Playwright, API `chrome` giả lập): bố cục 380px không cuộn ngang ở
sáng/tối; thẻ đúng nội dung ở 8 trạng thái (bật/local, bật/file, tắt, đang xử lý 42% bước "dịch", không kết nối
được, không có content script, trang chủ); thanh kéo ghi ~10 lần/giây và giá trị cuối khi `change`; cửa sổ nạp
`.srt` hiện số cue/khoảng thời gian/2 dòng đầu, báo lỗi file `.txt`, lỗi quota không đóng cửa sổ, thiếu `?v=` thì
khoá Áp dụng. Đây **không** thay cho kiểm tra trong Chrome thật bên dưới.

Sửa ngày 2026-11-14 theo kết quả dùng thử:
- Lần 1 (D39): popup 760px hai cột kiểu macOS — đã kiểm, giao diện ổn.
- Lần 2 (D40): bỏ tab `srt.html`, chọn file `.srt` ngay trong popup (khối FILE .SRT dưới thẻ video), lưu nháp
  `srtDraft` ngay khi chọn. Thử Subtitle Overlay: huỷ hộp chọn file thì popup đóng, chọn file thì không.

Xem lại lần 2 bằng Playwright (API `chrome` giả lập, storage giả lập giữ qua tải lại trang): popup cao ≤ 595px ở mọi
trạng thái (cao nhất: không kết nối + khu Kết nối mở + nháp hai file; lỗi quota 587px); chọn `vi.srt`, tải lại trang
(giả lập popup đóng) thì nháp còn với nhãn "chưa áp dụng"; file `.txt` báo lỗi ở dòng đó, nháp không đổi; quota giả
lập giữ nháp; Áp dụng ghi `srt:zjkBMFhNj_g` 1.158 cue rồi xoá nháp; đổi riêng VI giữ EN `en.srt`; trang chủ ẩn khối.
Vẫn **không** thay cho kiểm tra trong Chrome thật.

## improve-extension-ux — checklist scenario (task 9.2)

### subtitle-file-import

- [x] Nạp cả hai file — thủ công 5.2, 6.2 — **thử tay trên Mac: đạt 2026-11-15**
- [x] Chỉ nạp file tiếng Việt — `cues.test.js` (mergeTracks: chỉ EN hoặc chỉ VI); thủ công 6.2 — **extension thật qua Playwright 2026-11-15**
- [x] Đổi riêng một file — `cues.test.js` (planSrtApply: VI mới, EN giữ), xem thử popup; thủ công 5.2 — **thử tay trên Mac: đạt 2026-11-15**
- [x] Popup ngoài trang video — xem thử popup (không có khối File .srt); thủ công 5.2, 7.2 — **thử tay trên Mac: đạt 2026-11-15**
- [x] Popup đóng giữa chừng — xem thử popup (nháp còn sau khi tải lại); thủ công 5.2 — **thử tay trên Mac: đạt 2026-11-15**; máy Windows kiểm ở 9.3
- [x] Bỏ chọn — xem thử popup; thủ công 5.2 — **thử tay trên Mac: đạt 2026-11-15**
- [x] File do pipeline xuất ra — `cues.test.js` (parseSrt: file do pipeline xuất ra)
- [x] Cue nhiều dòng có thẻ in nghiêng — `cues.test.js` (parseSrt: cue nhiều dòng có thẻ in nghiêng)
- [x] File không phải .srt — `cues.test.js` (ném lỗi tiếng Việt), xem thử popup; thủ công 5.2 — **thử tay trên Mac: đạt 2026-11-15**
- [x] Hai file cùng thời gian — `cues.test.js` (mergeTracks: hai file cùng thời gian)
- [x] Hai file lệch ranh giới — `cues.test.js` (mergeTracks: hai file lệch ranh giới)
- [x] Mở lại video đã nạp tay — `api.test.js` (server không chạy nhưng có bản nạp tay); thủ công 6.2, 9.3 — **extension thật qua Playwright 2026-11-15** (Mac, cả khi tắt hẳn rồi mở lại trình duyệt); **thử tay 9.3 trên Windows: đạt 2026-11-15**
- [x] Server cũng có phụ đề — `api.test.js` (có bản nạp tay → không gọi server); thủ công 6.2 — **extension thật qua Playwright 2026-11-15**
- [x] Video khác không bị ảnh hưởng — `api.test.js` (không có bản nạp tay → gọi server); thủ công 6.2 — **extension thật qua Playwright 2026-11-15**
- [x] Không có khung thuật ngữ — thủ công 6.2 — **extension thật qua Playwright 2026-11-15**
- [x] Không có bảng Kiểm tra — thủ công 6.2, 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Gỡ khi server có phụ đề — thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Gỡ khi server không chạy — `api.test.js` (không bản nạp tay + server tắt → unreachable); thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Hết dung lượng — xem thử popup (quota giả lập) — **kiểm bằng Playwright, 2026-11-15**

### translation-review

- [x] Có xung đột — `test_review_actions.py::test_report_conflict_data_set`
- [x] Dạng số nhiều (báo cáo) — `test_review_actions.py::test_report_conflict_plural`
- [x] Không có xung đột — `test_review_actions.py::test_report_no_conflict_and_builtin_not_counted`, `test_report_counts_same_with_or_without_conflict`
- [x] Luôn cho phép một từ — `test_api_review.py::test_allowlist_on_two_videos`
- [x] File danh sách chưa tồn tại — `test_api_review.py::test_review_404_and_missing_allowlist`
- [x] Cho phép kèm giải quyết xung đột — `test_api_review.py::test_allow_with_resolve`
- [x] Cho phép không kèm giải quyết xung đột — `test_api_review.py::test_allow_without_resolve_keeps_overrides`
- [x] Gỡ từ khỏi danh sách cho phép — `test_overrides_writer.py::test_remove_allowed_word_scenario`
- [x] Thêm thuật ngữ mới / Sửa nghĩa / Chọn dịch / Nghĩa rỗng — giữ nguyên test của add-translation-review
- [x] Luôn dịch kèm gỡ khỏi danh sách cho phép — `test_api_review.py::test_exclude_with_unallow`
- [x] File ghi đè hỏng khi có yêu cầu gỡ — `test_api_review.py::test_unallow_broken_overrides_both_untouched`

### youtube-overlay (mới)

- [x] Video đã dịch từ server — xem thử popup; thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Video đang dịch — xem thử popup (42%, bước "dịch"); thủ công 7.2 (đổi bước khi popup mở) — **extension thật qua Playwright 2026-11-15**
- [x] Video dùng phụ đề nạp tay — xem thử popup; thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Server không chạy — xem thử popup; thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Trang không phải video — xem thử popup; thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Tắt từ popup — thủ công 6.1, 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Video chưa có phụ đề (không có nút bật/tắt, không có nút dịch) — thủ công 7.2 — **extension thật qua Playwright 2026-11-15**
- [x] Đẩy phụ đề lên cao — thủ công 3.1, 7.3 — **extension thật qua Playwright 2026-11-15**
- [x] Thanh điều khiển hiện ra — thủ công 3.1, 7.3 — **extension thật qua Playwright 2026-11-15**
- [x] Toàn màn hình — thủ công 7.3 — **extension thật qua Playwright 2026-11-15**
- [x] Bỏ nền — thủ công 3.1, 7.3 — **extension thật qua Playwright 2026-11-15**
- [x] Ghi nhớ — `cues.test.js` (normalizeSettings); thủ công 7.3 — **extension thật qua Playwright 2026-11-15**
- [x] Luôn cho phép một từ đang luôn dịch — `review.test.js` (allowConflict); thủ công 8.1 — **extension thật qua Playwright 2026-11-15**
- [x] Luôn dịch một từ đang được cho phép — `review.test.js` (excludeConflicts), `test_api_review.py::test_exclude_with_unallow`
- [x] Dạng số nhiều (thanh xác nhận) — `review.test.js` (allowConflict: dạng số nhiều)
- [x] Từ có sẵn của hệ thống — `review.test.js` (excludeConflicts: từ có sẵn)
- [x] Không có xung đột — `review.test.js` (không có xung đột → thanh xác nhận như cũ)
- [x] Xung đột do sửa tay (`data set`) — thủ công 8.2 — **extension thật qua Playwright 2026-11-15**
- [x] Giữ luôn dịch — `test_api_review.py::test_keep_excluded_for_existing_conflict`; thủ công 8.2 — **extension thật qua Playwright 2026-11-15**

Hồi quy `youtube-overlay` cũ: nút đủ trạng thái (`on`/`off`/`no_subs`/`processing`/`unreachable`), chuyển video
trong cùng tab (SPA sang video liên quan → `no_subs`, Back → `on`), ba chế độ, khung thuật ngữ khớp `cues.json` sau
khi tua, toàn màn hình, ẩn phụ đề gốc, bảng Kiểm tra mở từ popup — **đạt, kiểm 2026-11-15**. Chưa thử được: quảng cáo
(không chủ động tạo được) và popup báo "Tải lại trang video" khi tab không có content script (môi trường thử không
reload được extension).

### Cách kiểm ngày 2026-11-15 (task 3.1, 6.1, 6.2, 7.1–7.3, 8.1, 8.2, 9.2)

- Claude in Chrome không mở được trang `chrome-extension://`, nên dùng Chromium của Playwright (bản 1248), nạp thẳng
  `extension/` bằng `--load-extension` (cùng ID `nkahgbl…`), xem YouTube thật, server thật `127.0.0.1:8765`.
- Popup thật mở trong tab riêng 760×600; chỉ thay `chrome.tabs.query` để trỏ vào tab video. `getStatus`/`setEnabled`
  gửi từ service worker của extension.
- "Server tắt" = `serverUrl` trỏ cổng chết (chỉ trong profile thử). "Đang dịch" = server giả trả job
  `glossary 30% → translation 42%/55% → cues 90%` (không gọi OpenAI).
- 8.1/8.2 ghi vào YAML thật: tạm thêm `state-of-the-art: ~` và `data set: ~` (lúc đó không có xung đột `data set`
  vì file ghi đè đang ghi `dataset: ~`, khác dạng từ), kiểm xong khôi phục hai file YAML, `.bak` và
  `cues.json`/`meta.json` của `zjkBMFhNj_g` từ bản sao lưu (so từng byte).
- Số đo: vị trí mặc định 13%/64px khi thanh điều khiển hiện, 4% khi ẩn (như trước change); popup cao nhất 554/600px.

### Lỗi tìm thấy ở 7.3 và cách sửa (D39, sửa 2026-11-15)

- Bản đầu ghi `storage.sync` mỗi `input` (throttle 100ms ≈ 10 lần/giây) trong khi hạn mức là 120 lần/phút: kéo 15 giây
  có 43/144 lần ghi bị từ chối (`MAX_WRITE_OPERATIONS_PER_MINUTE`, bị `.catch` nuốt nên console sạch), overlay khựng,
  giá trị cuối có thể không được lưu.
- Sửa: `input` gửi `previewSettings` tới content script (không ghi), `change` ghi một lần (debounce 300ms,
  `saveWithRetry` thử lại mỗi 5 giây tối đa 12 lần), `pagehide` ghi ngay lần đang chờ.
- Kiểm lại: kéo 15 giây → 0 lần ghi trong lúc kéo, overlay theo đúng giá trị; thả tay → 1 lần ghi đúng 20%; 40 lần
  bấm mũi tên → 1 lần ghi; đóng popup ngay sau khi bấm phím vẫn ghi. **Thử tay 7.3 trong Chrome: đạt 2026-11-15.** `node --test` 78 pass (thêm 3 test
  `saveWithRetry`), `uv run pytest` 409 passed.

## align-cue-timing — nghiệm thu với video thật (task 2.3, 7.1, 7.2, 2026-11-22)

Chạy bằng key mới, cache thật `~/.vietsub/cache` (bản trước khi chạy sao lưu trong scratchpad của phiên).

### 2.3 Tỉ lệ ghép từ whisper vào mảnh (D66)

| Video | Lệnh | Mảnh khớp | Từ | Chi phí |
|---|---|---|---|---|
| 29RNfxge9ws (9:50) | `vietsub run 29RNfxge9ws --force=source` | **99/99 (100%)** | 1904, tăng dần | audio 9,85 phút + dịch $0.036 |
| eOyrkSMsEas (~15 phút, 2 đoạn audio) | `--force=source` (task 7.2) | **147/162 (90,7%)** | — | audio + dịch $0.060 |

- Token có dấu nháy (85), gạch nối (10, vd. "short-term" ↔ `short`,`term`), số (6) đều ghép đúng nhờ chuẩn hoá và ghép một token với nhiều từ.
- 15 mảnh lệch của eOyrkSMsEas thuộc **một kiểu duy nhất: từ ở mép mảnh bị chia nhầm mảnh**. Text mảnh kết thúc ở
  "…about the" nhưng thời gian của từ `brain` (đầu mảnh sau) có điểm giữa nằm trong mảnh trước → cả hai mảnh lệch
  số lượng (luôn đi theo cặp: 17–18, 30–31, 83–84, 101–102, 6–7–8–9, 49–50; mảnh 18 của đoạn 2 thiếu từ cuối).
  Không phải lỗi chuẩn hoá. Cách sửa đề xuất: ghép tuần tự toàn bộ token của đoạn audio với toàn bộ từ (không chia theo
  điểm giữa trước), rồi chia lại theo mảnh — cần cập nhật D66.
- Video bắt buộc của task (29RNfxge9ws) đạt ≥ 95% nên chưa bổ sung quy tắc.

### 7.1 Làm mới 29RNfxge9ws và m0WGNHWzhvU

- 29RNfxge9ws đã được làm lại toàn bộ ở 2.3 (có thời gian từ) → `stale_from = null`.
  Đoạn 6:24–6:40: câu ngắn ở 6:27 là câu riêng, có cue riêng (386.70–387.76) — **đuôi câu tiếng Việt không
  còn nằm ở cue câu sau**.
- m0WGNHWzhvU: `stale_from = sentences` → `vietsub run m0WGNHWzhvU` không `--force` (cùng đường với nút Làm mới):
  không chép lời lại (`part_00.json` giữ nguyên từng byte), chỉ dịch lại $0.0285; `audio/silences.json` có 206 khoảng
  lặng. Video này chép lời trước khi có câu mẫu: 49/95 câu vẫn thiếu dấu câu (làm mới không gọi whisper nên không sửa
  được — muốn sửa phải `--force=source`).
- **Lệch so với audio** (ffmpeg `silencedetect` −35 dB, ≥ 0,1 s, 29RNfxge9ws 382–396 s). Mốc của whisper so với khoảng lặng:

  | Khoảng lặng thật | Câu trước kết thúc (whisper) | Câu sau bắt đầu (whisper) |
  |---|---|---|
  | 384.67–385.08 | 384.08 (sớm 0,59 s) | 384.12 (**sớm 0,96 s**) |
  | 386.77–386.95 | 386.68 (sớm 0,09 s) | 386.70 (sớm 0,25 s) |
  | 390.57–391.08 | 390.22 (sớm 0,35 s) | 390.60 (**sớm 0,48 s**) |
  | 392.92–393.33 | 392.82 (sớm 0,10 s) | 393.28 (sớm 0,05 s) |
  | 394.74–395.16 | 394.72 (sớm 0,02 s) | 394.72 (**sớm 0,44 s**) |

  whisper-1 hay kéo `start` của từ đầu câu về đầu khoảng lặng phía trước, nên cue câu sau hiện trước khi người nói
  bắt đầu — 3/5 ranh giới vượt tiêu chí ≤ 0,3 s của task 7.1.
- **Kiểm bằng mắt (2026-11-23)**: demo `cues.json` trên máy Windows, đoạn 6:24–6:40 đạt — lần đầu thấy lệch
  là do extension còn giữ cue cũ (`srt:<id>` trong storage), nạp lại thì đúng. Đánh dấu 7.1; chưa mở rộng D70 cho nhánh
  có thời gian từ (để change sau nếu cần).

### 7.2 Chép lời lại eOyrkSMsEas với câu mẫu (D74)

| | Trước | Sau |
|---|---|---|
| Câu | 107 | 221 |
| Câu bị cắt giữa chừng (không kết thúc bằng `. ? ! …`) | 107 (100%) | **7 (3%)** |
| Dấu `. ? !` / dấu phẩy trong transcript | 0 / 0 | 214 / 248 |
| Chữ hoa đầu mảnh | 0/166 | 46/162 |

- Transcript **giữ dấu câu** nhờ câu mẫu, kể cả đoạn audio thứ hai (cắt tại 609,8 s).
- Câu mẫu **không bị chép** vào transcript.
- 7 câu còn lại: 5 câu cắt theo giới hạn 15 s/câu tại chỗ ngừng sau dấu phẩy (hợp lệ), 1 câu ở mảnh lệch từ (2.3),
  1 chỗ whisper lặp câu (~810 s).
- Không cần change "LLM chấm câu" cho kiểu video này.

## add-transcribe-providers — benchmark dịch vụ ASR (2026-11-26, task 6.3)

Dữ liệu thô (phản hồi đầy đủ của từng dịch vụ) và script gọi API: `~/.vietsub/benchmark-asr-2026-11-26/`.
Số liệu dưới đây tính lại từ dữ liệu đó bằng [`docs/eval/asr_benchmark_score.py`](eval/asr_benchmark_score.py).

### Cấu hình từng dịch vụ

| Dịch vụ | Cấu hình |
|---|---|
| OpenAI `whisper-1` | `verbose_json`, timestamp `word` + `segment`, `language=en`, `prompt` = câu mẫu văn nói có "gonna/kinda/wanna" + tiêu đề |
| Deepgram `nova-3` | `POST /v1/listen?model=nova-3&language=en&smart_format=true`, body `audio/ogg` |
| Rev.ai `machine` | job bất đồng bộ, `{"transcriber": "machine", "verbatim": true, "language": "en"}` |
| AssemblyAI `assemblyai-stt-3-7` | `/v2/upload` → `/v2/transcript` với `{"speech_models": ["assemblyai-stt-3-7"], "disfluencies": true, "language_code": "en"}` |

Audio gửi đi là `full.ogg` của pipeline (mono 16 kHz Opus 24 kbps).

### Cách chấm

- **Chuẩn:** phụ đề do người làm của JN6TrB3Zfsk (Hot Ones, 23:41) — `manual_subs.en.vtt`, bỏ dòng lặp: 3 812 từ,
  33 lần gonna/wanna/gotta.
- **Token hoá** (cả chuẩn lẫn kết quả): chữ thường, tách tại dấu gạch nối, bỏ dấu câu (giữ dấu nháy), bỏ từ đệm
  `um, umm, uh, uhh, uhm, erm, mm, hmm`.
- **Bắt dạng nói tắt:** gióng hai dãy token bằng `difflib.SequenceMatcher`; một lần gonna/wanna/gotta của chuẩn được
  tính là bắt đúng khi nằm trong khối khớp, tức dịch vụ cũng ra đúng token đó ở đúng chỗ.
- **WER:** khoảng cách Levenshtein theo token chia cho số token của chuẩn, sau khi đổi gonna → going to,
  wanna → want to, gotta → got to ở cả hai phía (để không phạt hai lần chuyện dạng nói tắt).

### Kết quả trên JN6TrB3Zfsk

| Dịch vụ | Bắt đúng dạng nói tắt | Số dạng nói tắt dịch vụ ra | WER |
|---|---:|---:|---:|
| whisper-1 | 3/33 (9%) | 3 | 13,4% |
| Deepgram nova-3 | 31/33 (94%) | 35 | 13,1% |
| AssemblyAI stt-3-7 | 26/33 (79%) | 28 | 10,4% |
| Rev.ai machine | 31/33 (94%) | 34 | 10,2% |

- Deepgram và Rev.ai ra nhiều dạng nói tắt hơn chuẩn (35 và 34 so với 33). Có lẽ phụ đề do người làm đã chuẩn hoá
  vài chỗ (chưa nghe lại để kiểm).
- Ghi chú lúc chạy benchmark ghi WER 9,4% / 9,3% / 6,6% / 6,8% với cách chuẩn hoá không lưu lại. Số tính lại ở trên cao
  hơn nhưng thứ hạng giữ nguyên: Rev.ai ≈ AssemblyAI < Deepgram ≈ whisper.

### Hai video không có chuẩn (cùng người nói)

| Video | whisper-1 | Deepgram | AssemblyAI | Rev.ai |
|---|---:|---:|---:|---:|
| m0WGNHWzhvU (10:21) — số lần "wanna" | 0 | 15 | 2 | 14 |
| 29RNfxge9ws (9:50) — số lần "wanna" | 0 | 1 | 0 | 1 |

Không video nào có "gonna" hay "gotta" trong kết quả của cả bốn dịch vụ.

### Tốc độ

- Rev.ai: thời gian xử lý phía hãng (`created_on` → `completed_on` của job) là 17 s, 18 s và 129 s cho 3 video, chưa
  tính thời gian upload và hỏi trạng thái.
- Deepgram: theo ghi chú lúc chạy, trả kết quả trong 3–7 s, nhưng có lần bị treo quá thời gian chờ 150 s của script,
  phải gọi lại. Thời gian không được lưu trong dữ liệu. Đây là lý do có timeout và gọi lại (D98).
- AssemblyAI, whisper: không lưu thời gian.

### Chi phí ước tính (giá trong `pricing.yaml`, độ dài theo `metadata.duration` của Deepgram)

| Video (phút) | whisper-1 (0,006) | Deepgram (0,0043) | AssemblyAI (0,0035) | Rev.ai (0,00333) |
|---|---:|---:|---:|---:|
| JN6TrB3Zfsk (23,68) | 0,142 | 0,102 | 0,083 | 0,079 |
| m0WGNHWzhvU (10,35) | 0,062 | 0,044 | 0,036 | 0,034 |
| 29RNfxge9ws (9,84) | 0,059 | 0,042 | 0,034 | 0,033 |
| Tổng (43,87) | 0,263 | 0,189 | 0,154 | 0,146 |

### Kết luận

Deepgram và Rev.ai giữ dạng nói tắt tốt nhất (94%). Rev.ai sai ít từ hơn nhưng phải đợi job bất đồng bộ. Deepgram trả
kết quả ngay trong một request nhưng thỉnh thoảng bị treo. Thứ tự được chọn: Deepgram → Rev.ai → AssemblyAI →
Whisper (D96–D106). Whisper xếp cuối vì gần như không giữ dạng nói tắt và `whisper-1` ngừng hoạt động 2027-02-26.

## remove-glossary-add-word-lookup — so chất lượng dịch trước/sau (task 10.3, 2026-11-26)

Video benchmark: [dtAJ2dOd3ko](https://www.youtube.com/watch?v=dtAJ2dOd3ko) "/handoff is my new favourite skill"
(12:24, transcription, 134 câu, nhiều thuật ngữ lập trình). Chạy trên **bản sao cache** (cache thật không đổi), tắt
đồng bộ R2, không xuất file: `vietsub run dtAJ2dOd3ko --force translation` với `gpt-5.4-mini`. "Trước" là
`translation.json` hiện có (glossary 30 mục có nghĩa); "sau" là bước `summary` mới (27 thuật ngữ giữ nguyên, không
nghĩa, có phiên âm IPA giọng Anh) + prompt dịch mới.

| | Trước (glossary) | Sau (summary + danh sách giữ nguyên) |
|---|---:|---:|
| Thời gian / chi phí lần chạy | — | 47 s / $0.043 |
| Câu có "từ tiếng Anh" — `review.md` của từng phiên bản | 39 | 22 |
| Câu có "từ tiếng Anh" — cùng bộ đếm mới (danh sách tự động mới + allowlist 38 từ) | 30 | 22 |
| Câu tỉ lệ độ dài thấp / chữ lạ / mất nhãn người nói | 0 / 0 / 0 | 0 / 0 / 0 |

Hàng thứ hai chưa so được trực tiếp, vì cách đếm cũ dùng glossary làm ngoại lệ. Hàng thứ ba đếm cả hai bản dịch
bằng cùng một bộ đếm.

**Đọc thử 20 câu** (`random.Random(103)`, bảng: `docs/eval/dtAJ2dOd3ko-sample-remove-glossary.md`):
- Không câu nào sai nghĩa, rút gọn hay mất ý.
- 15 câu tương đương bản cũ.
- Câu 20 tốt hơn: "tool calls", "file edits" được dịch thành "gọi tool", "chỉnh sửa file".
- 3 câu (28, 31, 33) dịch "dumb zone" thành "vùng ngu ngốc". Glossary cũ giữ nguyên "dumb zone"/"smart zone" (khái
  niệm do diễn giả đặt ra), còn danh sách tự động mới không chọn hai cụm này. Cả hai cách đều hiểu được, nhưng
  bản cũ khớp lời nói hơn. Người dùng có thể thêm hai cụm vào danh sách cho phép để giữ nguyên.
- Câu 87: "phiên prototype" trở thành "session prototype", thống nhất với thuật ngữ `session` được giữ nguyên.

**Từ tiếng Anh còn sót ở bản mới (ngoài mẫu):**
- Câu 46 để nguyên "essentially" ở cuối câu: đây là lỗi thật, `review.md` có báo.
- Câu 73 "current Q2 collapses" là chỗ transcript nhận sai, không phải lỗi dịch.
- Lỗi lặp nhiều nhất vẫn là "harness" (3 câu), giống bản cũ.

**Lỗi tìm ra khi chạy thật (đã sửa):** sau khi làm mới, `meta.json` vẫn giữ `step_keys`/`step_usage` của bước
`glossary_llm`, nên tổng chi phí trong cache bị cộng cả token của glossary cũ. Lần tạo lại tóm tắt giờ bỏ các mục
này (`LEGACY_STEPS`). Test: `test_pipeline.py::test_refresh_drops_legacy_glossary_step_usage_and_key`.

Kết luận: bỏ glossary không làm giảm chất lượng. Số câu có từ tiếng Anh giảm từ 30 xuống 22 khi đếm cùng một cách.
Riêng khái niệm do diễn giả tự đặt ra có thể bị dịch thay vì giữ nguyên. Cần đọc bảng mẫu để kiểm lại.

## remove-glossary-add-word-lookup — Keychain và Python riêng (task 4.7 phần 1, 4.8, 2026-11-26)

Người dùng chạy trên máy thật (macOS, x86_64). Python riêng là `~/.vietsub/python/cpython-3.14.6-macos-x86_64-none/bin/python3.14`,
ký lại ad-hoc với identifier `vietsub.python`. `~/.local/bin` không có lệnh `python*` (script dùng `--no-bin`).
`server/.venv` trỏ tới binary này, `is_dedicated_python()` = `True`, và 668 test xanh khi chạy bằng Python mới.

| Bước | Lệnh | Kết quả |
|---|---|---|
| 1 | `server/scripts/setup-python.sh` | Đạt: cài Python 3.14.6, ký lại, tạo lại `.venv` |
| 2 | Python riêng lưu key giả `openai` | Đạt: không có hộp hỏi; Keychain Access có mục `vietsub` và `vietsub-meta`; Access Control chỉ tin `python3.14` trong `~/.vietsub/python` |
| 3 | Python riêng đọc lại | Đạt: đọc được, không có hộp hỏi |
| 4 | Python Homebrew 3.14.4 (`keyring` qua `PYTHONPATH`) đọc mục `vietsub` | Đạt: macOS hiện hộp hỏi; người dùng bấm Deny; lệnh báo lỗi, không lộ key |
| 5 | Python riêng xoá key giả | Đạt: hai mục biến mất khỏi Keychain Access |

Kết luận: Keychain phân biệt Python riêng với Python Homebrew. Script lạ chạy bằng Python khác không đọc được key
mà không qua hộp hỏi. Phần còn lại của task 4.7 (lưu và xoá key từ tab "Dịch vụ AI" của popup) làm sau nhóm 6.

## Tra từ thật (task 7.5, D126) — 2026-11-26

Gọi `POST /lookup` của server local (key OpenAI thật, model mặc định `gpt-5.4-mini`, reasoning `none`).
Mỗi lần tra khoảng 2 giây. Câu thử khác câu few-shot trong `prompts/lookup.md`.

| Chọn | Câu | Kết quả | Mẫu D126 / spec | Đánh giá |
|---|---|---|---|---|
| loss | We minimize the loss with gradient descent. | Loss /lɒs/ (n): Hàm mất mát | Hàm mất mát | Khớp |
| habits | Small habits compound over time. | Habit /ˈhæb.ɪt/ (n): Thói quen | Habit /ˈhæb.ɪt/ (n): Thói quen | Khớp |
| let go | (một câu trong vlog 29RNfxge9ws) | Let go /let ɡəʊ/ (phr v): Buông bỏ | Buông bỏ, từ bỏ | Khớp (thiếu "từ bỏ") |
| question | The interviewer gave the candidate a coding question. | 3 lần: Câu hỏi · Bài toán · Câu hỏi lập trình | có "Đề bài" | **Lệch** |
| problem sets | Problem sets are worth 65% of your grade. | 4 lần: Bài tập ×3 · Bài tập về nhà ×1 | Bài tập về nhà, không có 65% | Gần (không lộ 65%) |
| ballerina | She trained for years to become a ballerina. | Ballerina /ˌbæl.əˈriː.nə/ (n): Nữ diễn viên múa ba lê | /ˌbæl.əˈriː.nə/ | Khớp |
| turn around | If you turn around now, you will see the truth. | Turn around /tɜːn əˈraʊnd/ (phr v): Quay lại | /tɜːn əˈraʊnd/ (phr v) | Khớp |
| bottleneck | Memory bandwidth is the real bottleneck in training. | Bottleneck /ˈbɒt.əl.nek/ (n): Điểm nghẽn | Điểm nghẽn / Nút thắt gây chậm trễ | Khớp (một cách dịch) |
| perfectionism | Perfectionism kept me from shipping anything. | Perfectionism /pəˌfek.ʃəˈnɪ.zəm/ (n): Chủ nghĩa hoàn hảo (sợ mắc lỗi) | như mẫu | Khớp |
| capacity | Increasing the model's capacity lets it fit more complex functions. | Capacity /kəˈpæs.ɪ.ti/ (n): Sức chứa / Khả năng biểu diễn | Sức chứa / Số lượng tham số | Gần |
| ImageNet | AlexNet won the ImageNet competition in 2012. | ImageNet /ˈɪm.ɪdʒ.net/ (n): Tập dữ liệu ImageNet | Tập dữ liệu ImageNet | Khớp |
| tensors | PyTorch stores data in tensors on the GPU. | Tensor /ˈten.sə/ (n): Tensor (Mảng số nhiều chiều) | Tensor (n) | Khớp |

Nhận xét: IPA giọng Anh, dấu chấm tách âm tiết, dạng gốc số ít và từ loại đều đúng ở cả 12 từ. Nghĩa với từ đa
nghĩa ("question", "problem sets") dao động giữa các lần gọi dù prompt có ví dụ gần như trùng — cần soát thêm
(chấp nhận, hay thử reasoning `low` / thêm quy tắc "từ đa nghĩa: nghĩa thường gặp / nghĩa theo ngữ cảnh").

## Prompt cho video đời thường (D127, task 2.9) — 2026-11-27

Chỉ đọc cache, không ghi đè; model `gpt-5.4-mini`; tổng chi phí khoảng 0,4 USD. Mỗi lần chạy cho kết quả hơi khác nhau, nên đo nhiều lần.

**Số câu VI còn từ tiếng Anh, vlog 29RNfxge9ws (113 câu):**

| Bản | `keep_terms` | Câu còn tiếng Anh |
|---|---|---|
| Bản đang lưu (prompt cũ) | 9 mục | 32–39 |
| Prompt mới, "of" vẫn trong danh sách cho phép | 0–4 | 3 và 16 ("of" bị ép giữ ở khoảng 35 câu) |
| Prompt mới, bỏ "of" (như `FUNCTION_WORDS`) | 0 | 6 |

6 câu còn sót: "self-improvement" (4 câu, từ trong tiêu đề), "ballerina", "dancer". Bảng Kiểm tra vẫn báo các câu này
để bấm "Dịch lại".

**Số thuật ngữ tự động:**

| Video | Prompt cũ | Prompt mới |
|---|---|---|
| 6FkRvTtUc-o (bài giảng 60 phút) | 63, 68, 57, 66 | 74, 50 |
| dtAJ2dOd3ko (nói chuyện về công cụ AI) | 26 | 19 |
| eOyrkSMsEas (mẹo học) | 22 | 16 |
| 29RNfxge9ws (vlog) | 9 (bản lưu) | 0, 0, 0 |

Bản nháp áp quy tắc "chỉ thuật ngữ thật" cho mọi video làm bài giảng mất "loss", "weight", "gradient", "overfitting"
(31–46 mục), nên bị bỏ.

## Nghiệm thu (remove-glossary-add-word-lookup) — 2026-11-28

- 4.7 Keychain thật (lưu, xoá từ popup; Python riêng D108): đạt.
- 6.1 Ba tab popup, 6.4 tab Glossary: đạt.
- 7.5 Kết quả tra từ ("question", "problem sets" và các từ mẫu D126): đạt.
- 9.2 README gốc: đã đọc duyệt.
- 10.2 Nghiệm thu trên Chrome thật: đạt. Phát hiện khung thuật ngữ trên overlay xuống dòng với nghĩa thường gặp
  ("Share my thoughts /ʃeə maɪ θɔːts/ (phrase): Chia sẻ suy nghĩ của mình") vì `max-width: 45%`; đã nới lên 90%.
- 10.3 Sau khi làm mới 29RNfxge9ws bằng prompt D127, số câu còn từ tiếng Anh giảm rất nhiều; còn 8 câu đều là
  "self-improvement" (từ trong tiêu đề, `keep_terms` rỗng nên do bước dịch tự giữ). Kết quả: đạt.
- 10.4 `vietsub cleanup-glossary`: đã soát danh sách dry-run, đã xoá 15 file (`glossary_llm.json` của 14 video
  và `~/.vietsub/glossary_overrides.yaml`; `glossary_overrides.yaml.bak` không thuộc danh sách nên còn). Sau đó
  `find ~/.vietsub/cache -name glossary_llm.json` không ra kết quả, `cues.json` của các video vẫn còn.
- 10.5 `vietsub refresh-stale --dry-run`: 13 video phụ đề cũ, ước tính ≈ $1.23. Quyết định không chạy, giữ
  nguyên làm tài liệu đối chứng.

## Nghiệm thu (add-cross-platform-key-store) — 2026-12-23

- 5.3 CI PR #4: Ubuntu, Windows, macOS, cloud xanh. Lần đầu Windows lộ 3 lỗi (cache ghi CRLF, asyncio cần
  `socketpair` qua 127.0.0.1, test giả định đường dẫn POSIX), đã sửa. Kho thật trên Windows là `WinVaultKeyring`.
- 5.4 Nhánh tạm khôi phục việc cất PEM RSA vào kho key: Windows đỏ (503 `key_store_error`, vượt 2.560 byte), Ubuntu
  không D-Bus đỏ (không lấy được public key), macOS xanh. Lần chạy 51349365317; nhánh tạm đã xoá.
- 6.1 Mac thật: server khởi động không lỗi; key cũ còn, tab ghi "macOS Keychain"; lưu, kiểm tra, xoá đạt; giữ popup
  mở, khởi động lại server rồi lưu lại được; `security find-generic-password -s vietsub -a transport-private-key`
  báo không tìm thấy. Đạt.
