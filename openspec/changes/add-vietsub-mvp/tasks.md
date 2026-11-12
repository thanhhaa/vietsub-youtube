# Tasks

Thứ tự thực hiện theo design D18: làm xong **Phase 1 — lát chất lượng** (nhóm 1–5: video có phụ đề tác giả → `review.md`) rồi mới sang **Phase 2 — hoàn thiện MVP** (nhóm 6–11). Task 5.6 là cổng chuyển phase.

## 1. [Phase 1] Khởi tạo và spike

- [x] 1.1 Dựng gốc repo (đã có `git` và `openspec/` tại gốc): tạo `server/`, `extension/`; `.gitignore` gốc loại `.env`, `.venv/`, `__pycache__/`, `*.pyc`. Thêm vào `.claude/settings.json` (giữ nguyên các khoá đang có) `permissions.deny`: `Read(./**/.env)`, `Edit(./**/.env)` — rào chắn chống sơ suất để Claude Code không đọc/sửa file chứa key; không chặn được lệnh Bash nên không thay cho việc cách ly test ở task 1.3. Tạo `docs/api-key.md`: hướng dẫn ngắn rút từ design D19 (khi nào cần key, tạo `server/.env` an toàn, những điều không làm, kiểm tra biến môi trường shell, giới hạn chi tiêu, xử lý khi lộ key). Xác minh: `docs/api-key.md` có đủ 6 mục trên và không chứa chuỗi giống key thật (chỉ ví dụ dạng `sk-...`); `openspec list` chạy từ gốc repo thấy change `add-vietsub-mvp`; `openspec validate add-vietsub-mvp --strict` sạch; `git check-ignore server/.env` trả về đường dẫn (đã bị ignore); `.claude/settings.json` là JSON hợp lệ và còn khoá `language`; tạo thử `server/.env` giả rồi yêu cầu Claude Code đọc → bị từ chối, sau đó xoá file thử.
- [x] 1.2 Tạo `server/` với `uv init`, Python 3.11+, thêm phụ thuộc (fastapi, uvicorn, yt-dlp, openai, pydantic, pydantic-settings, pyyaml, pytest); tạo `.env.example` và `server/.gitignore` (loại `.env`). Xác minh: `uv run pytest` chạy được (0 test).
- [x] 1.3 Viết `config.py` (pydantic-settings, tiền tố `VIETSUB_`) với đủ các nhóm (kể cả nhóm chỉ dùng ở Phase 2, để không phải quay lại):
  - Model/API: `OPENAI_API_KEY` (không tiền tố, để trống trong `.env.example`), model dịch, model transcription, reasoning effort, `cost_warn_usd`.
  - Nguồn: `allow_auto_captions`, thứ tự ưu tiên biến thể (`sub_lang_priority`, mặc định `en,en-US,en-GB`), `audio_chunk_seconds` (mặc định 600).
  - Ghép câu (D4): `silence_gap_seconds` (1.2), `sentence_max_words` (40), `sentence_max_seconds` (15).
  - Dịch (D5): `chunk_size` (40), `context_before` (5), `context_after` (3), `max_retries` (2), `min_split_size` (5), `term_retries` (1).
  - Kiểm tra: `min_length_ratio` (0.6).
  - Cue (D11): `cue_max_lines` (2), `cue_max_chars_per_line` (42), `cue_min_seconds` (1.0).
  - Server: `host` (127.0.0.1), `port` (8765), `extension_id` (cho CORS).
  - Đường dẫn: cache dir, overrides path.

  Mọi biến liệt kê trong `.env.example` kèm giá trị mặc định. Viết `models.py` (Segment, Sentence, GlossaryEntry, Cue, VideoResult, Meta — gồm `source_lang` và `step_keys` theo D12/D16 —, JobStatus).

  Cách ly test khỏi key thật: `tests/conftest.py` có fixture `autouse` khởi tạo settings với `_env_file=None`, xoá `OPENAI_API_KEY` khỏi môi trường rồi đặt key giả (`sk-test-not-a-real-key`) qua `monkeypatch`; mọi test lấy settings qua fixture này. Không test, log hay thông điệp lỗi nào được in giá trị key (trường key dùng `SecretStr`).

  Xác minh: test load config từ biến môi trường + test mọi trường trong `.env.example` khớp trường trong `config.py`; test tạo file `.env` chứa key "thật" giả lập trong `tmp_path` (`monkeypatch.chdir` vào đó, không đụng `server/.env` thật) và đặt `OPENAI_API_KEY` trong môi trường → settings trong test vẫn chỉ thấy key giả; test `repr`/`str` của settings không chứa giá trị key.
- [x] 1.4 Spike yt-dlp (phần Phase 1): lấy phụ đề tác giả của 1 video mẫu có phụ đề tác giả (bài giảng kỹ thuật 50–80 phút), lưu output json3/vtt thành fixture trong `tests/fixtures/`. Xác minh: fixture tồn tại và được mô tả trong `tests/fixtures/README.md` (video, biến thể phụ đề, ngày lấy).

## 2. [Phase 1] Nguồn transcript từ phụ đề tác giả (`transcript-source`)

- [x] 2.1 `ids.py`: tách ID video từ URL (`watch?v=`, `youtu.be/`, có tham số `t`, `list`) và kiểm tra định dạng ID. Xác minh: unit test các dạng URL và ID sai.
- [x] 2.2 `fetch.py`: lấy metadata (tiêu đề, thời lượng, danh sách phụ đề), chọn phụ đề tác giả theo thứ tự ưu tiên (không có biến thể nào trong danh sách → biến thể `en-*` đầu tiên theo chữ cái, design D2), parse json3/vtt → `Segment[]`; báo lỗi rõ cho video riêng tư/không tồn tại. Ở Phase 1, video không có phụ đề tác giả → lỗi rõ "chưa hỗ trợ video không có phụ đề tác giả". Xác minh: unit test parse từ fixture; test chọn biến thể (`en-US` + `en-GB`; chỉ có `en-AU`); test video riêng tư/không tồn tại → lỗi "không truy cập được video" và client transcription/LLM mock không bị gọi.

## 3. [Phase 1] Glossary (`term-glossary`)

- [x] 3.1 Đọc glossary ghi đè YAML (dạng phẳng và dạng mở rộng), xử lý file không tồn tại, báo lỗi cú pháp kèm vị trí. Xác minh: unit test 3 trường hợp.
- [x] 3.2 Prompt lượt 1 (`prompts/glossary.md`) với quy tắc nghĩa tiếng Việt dạng diễn giải (không ghép nửa Anh nửa Việt); gọi model với structured output `{summary, terms}`. Xác minh: unit test với client mock kiểm tra schema và việc ghi đè được đưa vào prompt.
- [x] 3.3 Trộn glossary LLM + ghi đè (ghi đè thắng, gắn `source`). Xác minh: unit test trùng thuật ngữ khác hoa thường.
- [x] 3.4 Bộ so khớp (design D9): `find_terms(text, glossary)` — không phân biệt hoa thường, ranh giới từ, số nhiều đơn giản, aliases; dùng cho cả EN và VI. Xác minh: unit test các scenario của "Xác định thuật ngữ của câu" (biến thể + số nhiều, "glossary" không khớp "loss", viết hoa).
- [x] 3.5 Mục loại trừ trong file ghi đè (`term: ~`/`null`, design D10, bổ sung sau vòng 3 của task 5.6): loại khỏi glossary đã trộn, báo cho lượt 1 như mục không chọn; giá trị bỏ trống vẫn là lỗi. Xác minh: unit test `parameter: ~` → glossary không có "parameter", prompt lượt 1 liệt kê "parameter" trong mục không chọn; `loss:` (bỏ trống) → lỗi kèm vị trí.

## 4. [Phase 1] Ghép câu và dịch (`subtitle-translation`)

- [x] 4.1 `segment.py`: ghép mảnh thành câu theo design D4 (dấu câu, viết tắt, số thập phân, khoảng lặng, độ dài tối đa). Xác minh: unit test scenario "câu cắt qua nhiều mảnh" và "thiếu dấu câu"; chạy trên fixture của task 1.4, kiểm tra không câu nào vượt 40 từ / 15 s.
- [x] 4.2 Prompt lượt 2 (`prompts/translate.md`): dịch sát, giữ thuật ngữ glossary bằng tiếng Anh, giữ tên riêng/số/code; dựng request theo thứ tự cố định-trước, thay đổi-sau (design D7). Xác minh: unit test tiền tố prompt giống hệt nhau giữa các cụm.
- [x] 4.3 `translate.py`: chia cụm, ngữ cảnh trước/sau chỉ đọc, structured output `{items:[{id, vi}]}`, ghi `translation.json` dần theo cụm. Xác minh: unit test với client mock, kiểm tra ngữ cảnh không nằm trong danh sách cần dịch.
- [x] 4.4 `validate.py` (phần Phase 1): đối chiếu tập id, câu rỗng → retry 2 lần → chia đôi cụm (tối thiểu 5 câu) → lỗi kèm khoảng thời gian; hàm thuần phát hiện câu thiếu thuật ngữ (dựa trên `find_terms`, task 3.4) và câu có tỉ lệ độ dài VI/EN < `min_length_ratio`, ghi vào `meta.warnings` — **chưa dịch lại** câu thiếu thuật ngữ (task 7.2). Xác minh: unit test mock trả thiếu 1 câu, trả rỗng, thất bại liên tục; mock luôn thiếu "gradient descent" → job hoàn tất, `meta.warnings` có `{type: "missing_term", id, terms}` và không có request dịch lại.

## 5. [Phase 1] Pipeline, cache, chi phí, review và đánh giá (`translation-jobs`)

- [x] 5.1 `cache.py`: đường dẫn theo video, ghi nguyên tử, tính và so `step_key` theo design D12 (chuỗi khoá, bảng cấu hình theo bước, loại file ghi đè khỏi khoá). Xác minh: unit test ghi/đọc; đổi `pipeline_version` → mọi bước chạy lại; sửa nội dung `prompts/translate.md` → chỉ translation (và các bước sau) chạy lại; đổi `cue_max_chars_per_line` → chỉ khoá bước cues đổi; đổi model dịch → glossary_llm, translation, cues chạy lại, source/sentences giữ nguyên; sửa file ghi đè → không bước trả phí nào chạy lại.
- [x] 5.2 `cost.py` + `pricing.yaml`: cộng dồn token (input, cached, output) và phút audio, tính `cost_usd`, cảnh báo vượt ngưỡng. Xác minh: unit test với usage mẫu.
- [x] 5.3 `pipeline.py` (phần Phase 1): đọc + kiểm tra file glossary ghi đè trước mọi bước (design D10); nối các bước `source` → `sentences` → `glossary_llm` → `translation`, bỏ qua bước có `step_key` khớp, báo tiến độ qua callback (stage, progress). Chưa có bước `cues` và `force` (task 8.1). Xác minh: unit test chạy lại sau lỗi giữa bước dịch không gọi lại fetch phụ đề/glossary và chỉ dịch các cụm còn thiếu; file ghi đè sai cú pháp → lỗi nêu đường dẫn và vị trí, không client mock nào bị gọi; sửa `prompts/translate.md` rồi chạy lại → không gọi glossary, có gọi dịch.
- [x] 5.4 `review.py`: renderer thuần tạo `review.md` trong thư mục cache của video theo design D18 — bảng theo câu (id, thời điểm bắt đầu, EN, VI, thuật ngữ của câu từ `find_terms` trên EN, cảnh báo thiếu thuật ngữ/tỉ lệ độ dài tính lại bằng hàm thuần của task 4.4), glossary đã trộn ghi đè **tại thời điểm render** kèm nguồn `llm`/`override`, tóm tắt token và chi phí từ `meta.json`; câu chưa có trong `translation.json` đánh dấu "chưa dịch". Xác minh: unit test với cache dựng tay cho 4 scenario của requirement "Xuất bảng đối chiếu để đánh giá bản dịch" (không client mock nào bị gọi; đổi nghĩa "loss" trong ghi đè → nghĩa mới, nguồn `override`; câu thiếu "gradient descent" có cảnh báo; dịch dở 2/5 cụm → đủ mọi câu, phần còn lại "chưa dịch").
- [x] 5.5 `cli.py` (phần Phase 1) + entry point `[project.scripts] vietsub = "vietsub.cli:main"` trong `pyproject.toml`: `vietsub run <url|id>` chạy pipeline Phase 1, in tiến độ + chi phí + đường dẫn `review.md` (tự render review sau khi dịch xong hoặc khi lỗi giữa chừng); `vietsub review <url|id>` chỉ render lại. Xác minh: `uv run vietsub --help` liệt kê `run` và `review`; unit test `run` với URL có `&t=30s` tách đúng ID; chạy thật `run` với video của task 1.4, mở `review.md` đọc được, ghi nhận chi phí và thời gian thực tế.
- [x] 5.6 **Cổng chuyển phase** — đánh giá chất lượng trên video của task 1.4 bằng `review.md`: đếm câu thiếu thuật ngữ (tách riêng thiếu thật và thiếu do glossary rút ra từ quá phổ thông), câu bị rút gọn/tóm tắt, nghĩa glossary kiểu ghép chữ, lỗi tên riêng/số liệu; ghi chi phí và thời gian. Sửa prompt và chạy lại cho tới khi chấp nhận được, ghi từng vòng (lưu bản `review.md` của từng vòng để so). Kết luận: retry thuật ngữ (task 7.2) có đáng làm không, D5/D6 có cần đổi không. Xác minh: `docs/eval-notes.md` có mục "Phase 1" với số liệu từng vòng và kết luận; mọi thay đổi design phát sinh được ghi vào design.md trước khi bắt đầu Phase 2.

## 6. [Phase 2] Nguồn transcript: transcription (`transcript-source`)

- [x] 6.1 Spike transcription: gọi `gpt-transcribe` với 1 đoạn audio ngắn, ghi lại các `response_format`/timestamp hỗ trợ; quyết định nhánh theo design D2 và ghi kết quả vào design.md. Xác minh: ghi chú quyết định có trong design.md.
- [x] 6.2 Spike yt-dlp (phần Phase 2): bổ sung fixture cho video chỉ có phụ đề tự sinh và video không có phụ đề. Xác minh: đủ 3 fixture (cùng fixture của task 1.4) được mô tả trong `tests/fixtures/README.md`.
- [x] 6.3 Logic chọn nguồn: tác giả → transcription → (nếu bật) phụ đề tự sinh; bỏ lỗi "chưa hỗ trợ" của Phase 1. Xác minh: unit test với fetch được mock cho cả 3 trường hợp, kiểm tra `meta.source`.
- [x] 6.4 `transcribe.py`: ffmpeg chuẩn hoá + chia đoạn, ffprobe lấy độ dài thực từng đoạn, gọi API kèm tiêu đề làm gợi ý, offset = tổng độ dài thực các đoạn trước (design D3), ghi số phút audio; cache `audio/part_NN.json` theo từng đoạn và bỏ qua đoạn đã có. Xác minh: unit test offset cộng dồn với độ dài đoạn không đều (vd. 600.4 s, 599.7 s, 312.1 s) và kết quả API mock — timestamp ghép lại tăng dần; unit test lỗi ở đoạn 3/4 rồi chạy lại chỉ gọi API cho đoạn 3–4; test thủ công 1 đoạn audio thật.

## 7. [Phase 2] Gắn thuật ngữ, dịch lại thuật ngữ và chia cue (`term-glossary`, `subtitle-translation`)

- [x] 7.1 Hàm thuần `assign_terms(sentence, cues, glossary)` (design D11): tập thuật ngữ lấy từ câu EN, gắn vào mọi cue có phần VI chứa thuật ngữ, không tìm thấy → cue đầu; thứ tự theo vị trí trong VI, dự phòng đứng cuối, không trùng. Xác minh: unit test các scenario của "Gắn thuật ngữ cho từng cue" (viết hoa trong cue, thuật ngữ ở cue sau, thuật ngữ không có trong VI) với cue dựng tay.
- [x] 7.2 Dịch lại câu thiếu thuật ngữ **có nguồn `override`** (design D6, theo kết luận của task 5.6): sau khi cụm hợp lệ, gửi lại các câu thiếu thuật ngữ override của cụm trong một request kèm nhắc, tối đa `term_retries` → vẫn thiếu thì giữ bản thiếu ít nhất + cảnh báo `missing_term`; thiếu thuật ngữ `llm` chỉ cảnh báo, không dịch lại. Xác minh: unit test mock lần đầu thiếu "gradient descent" (override) rồi lần sau đủ → không cảnh báo, request dịch lại có nhắc thuật ngữ; mock luôn thiếu → job `done`, `meta.warnings` có id câu và thuật ngữ; mock thiếu "final project" (llm) → không có request dịch lại, có cảnh báo.
- [x] 7.3 `resegment.py`: chia câu thành cue theo design D11, tách song song EN/VI chung mốc thời gian, không chồng thời gian; câu EN chỉ cắt tại ranh giới từ và không cắt giữa thuật ngữ glossary; gắn thuật ngữ bằng `assign_terms` (task 7.1). Xác minh: unit test câu dài, câu ngắn, kiểm tra bất biến (cue nằm trong khoảng của câu, không chồng nhau, nối các phần EN/VI của cue lại đúng bằng câu gốc, không phần EN nào bắt đầu/kết thúc giữa từ, "gradient descent" không bị tách sang hai cue).
- [x] 7.4 `srt.py`: xuất `en.srt`/`vi.srt`. Xác minh: unit test định dạng timestamp `HH:MM:SS,mmm` và số thứ tự.

## 8. [Phase 2] Hoàn thiện pipeline, CLI và đánh giá (`translation-jobs`)

- [x] 8.1 `pipeline.py` (phần Phase 2): thêm bước `source` qua transcription, bước `cues` (+ `cues.json`, `en.srt`, `vi.srt`) và `force=<stage>` (design D12). Xác minh: unit test chạy lại sau lỗi giữa bước dịch không gọi lại transcription/glossary; `force` không kèm bước → không gọi transcription, có gọi glossary và dịch; `force="cues"` → không lần gọi trả phí nào.
- [x] 8.2 `cli.py` (phần Phase 2): `vietsub run <url|id> [--force[=<source|glossary|translation|cues>]]`; `vietsub reglossary <id>`; `vietsub serve` chạy uvicorn với host/port từ config. Xác minh: unit test parse `--force` (không kèm bước = `glossary`), `--force=translation`, `--force=abc` → lỗi; `uv run vietsub --help` liệt kê đủ 4 lệnh; `uv run vietsub serve` rồi `curl http://127.0.0.1:8765/health` trả `ok`; chạy thật `run` với video mẫu có phụ đề tác giả, mở `vi.srt` bằng VLC.
- [ ] 8.3 Đánh giá chất lượng thủ công trên 3 video mẫu (50 cue ngẫu nhiên mỗi video): đếm lỗi thuật ngữ, câu bị rút gọn, lệch thời gian; hiệu chỉnh ngưỡng trong Open Questions. Đây cũng là nơi nghiệm thu các scenario phụ thuộc đầu ra LLM thật mà unit test với client mock không chứng minh được: "Câu chứa số liệu và tên riêng" (GPT-2 / 1.5 tỉ), "Câu chứa hai thuật ngữ", "Transcript bài giảng machine learning", "Thuật ngữ chưa có cách dịch thống nhất" (không ra "hạ gradient"). Xác minh: ghi kết quả từng scenario và số liệu đếm vào `docs/eval-notes.md`.

## 9. [Phase 2] Server API (`translation-jobs`)

- [x] 9.1 `jobs.py`: hàng đợi asyncio 1 worker, registry trong bộ nhớ, chống tạo job trùng cho cùng video, suy trạng thái `done` từ cache. Xác minh: unit test gửi trùng trả cùng job_id.
- [x] 9.2 `api.py`: các endpoint theo design D14, validate ID và `force`, 404 khi chưa có phụ đề, bind 127.0.0.1, CORS chỉ origin extension. Xác minh: test bằng FastAPI TestClient cho mọi endpoint và mã lỗi (gồm `force` không hợp lệ → 422, không tạo job); thủ công: khi `vietsub serve` đang chạy, `curl http://<IP LAN của máy>:8765/health` bị từ chối kết nối.
- [x] 9.3 Kiểm tra không phản hồi nào chứa API key (test quét toàn bộ response body). Xác minh: test tự động.
- [x] 9.4 Hướng dẫn chạy trong `server/README.md` (brew install ffmpeg, uv sync, cấu hình .env, `uv run vietsub serve`, `vietsub review`). Xác minh: làm theo README trên máy sạch chạy được.

## 10. [Phase 2] Chrome extension (`youtube-overlay`)

- [ ] 10.1 `manifest.json` MV3, `host_permissions` cho `http://127.0.0.1/*`, `http://localhost/*` và `https://www.youtube.com/*`; `api.js` là nơi duy nhất gọi `fetch`, có danh sách nguồn đọc cho `getSubs` và `normalizeServerUrl` chỉ nhận loopback (design D15); `background.js` nạp `api.js` và chuyển tiếp message theo ý nghĩa; xử lý server không chạy. Xác minh: unit test `api.js` bằng `node --test` (chuẩn hoá/loại địa chỉ, 404 → `not_found`, lỗi mạng → `unreachable`, nguồn sau thắng khi nguồn đầu không kết nối được, message sai → `invalid`); load unpacked, tắt server → popup/nút báo đúng trạng thái.
- [x] 10.2 `selectors.js` + nút "Vietsub" trong `.ytp-right-controls` với đủ trạng thái; bấm → POST `/jobs` → poll mỗi 2 s. Xác minh: thủ công với video chưa dịch và video đã dịch.
- [x] 10.3 Xử lý chuyển video qua `yt-navigate-finish`: dọn overlay cũ, tải phụ đề video mới. Xác minh: thủ công bấm sang video đề xuất.
- [ ] 10.4 Overlay phụ đề trong `#movie_player`, vòng `requestAnimationFrame` + binary search, 3 chế độ EN/VI/song ngữ (EN trên VI), ẩn khi `ad-showing`, khoảng lặng không hiện gì. Xác minh: thủ công tua, tạm dừng, tốc độ 1.5x, toàn màn hình, chế độ rạp; unit test hàm binary search (chạy bằng node).
- [ ] 10.5 Khung thuật ngữ góc trái phía trên phụ đề, dạng `<thuật ngữ> — <nghĩa>`, hiện ở mọi lần xuất hiện, ẩn khi cue không có thuật ngữ. Xác minh: thủ công với cue chứa "loss" và "gradient descent".
- [ ] 10.6 `popup.html/js`: chế độ hiển thị, cỡ chữ, bật/tắt khung thuật ngữ, ẩn phụ đề gốc YouTube (class `vietsub-hide-native`, selector trong `selectors.js`, design D15); lưu `chrome.storage.sync`, áp ngay qua `onChanged`. Địa chỉ server (mặc định `http://127.0.0.1:8765`, chỉ loopback) lưu `chrome.storage.local`, kèm dòng trạng thái kết nối; đổi địa chỉ → tab YouTube đang mở tải lại phụ đề theo địa chỉ mới. Xác minh: đổi chế độ khi đang phát, khởi động lại trình duyệt vẫn giữ; bật CC YouTube rồi bật Vietsub → chỉ còn phụ đề Vietsub; tắt Vietsub → CC YouTube hiện lại, không tải lại trang, cài đặt CC không đổi.
- [x] 10.7 Kiểm tra không có API key trong storage của extension. Xác minh: xem `chrome.storage` qua DevTools.

## 11. [Phase 2] Nghiệm thu

- [ ] 11.1 Xem trọn một video 60–80 phút có phụ đề tác giả và một video không có phụ đề qua extension; đối chiếu toàn bộ scenario trong 5 spec. Xác minh: checklist scenario tick đủ trong `docs/eval-notes.md`.
- [ ] 11.2 `openspec validate add-vietsub-mvp --strict` sạch trước khi archive. `openspec/specs/` đang chứa bản sync cũ của chính change này (thiếu 4 requirement thêm sau) → archive từ chối delta `ADDED`; chốt (2026-11-12): xoá 5 file `openspec/specs/*/spec.md` ngay trước khi archive để archive tạo lại từ delta (bản cũ còn trong git history). Xác minh: validate sạch, không còn thông báo "Archive would refuse this delta".
