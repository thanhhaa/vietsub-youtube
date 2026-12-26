# Tasks

Quy ước cho mọi nhóm: test dùng câu và cue tự dựng, không dựa vào nội dung fixture phụ đề thật; key giả không có tiền tố giống key
thật (vd. `test-google-SECRET123`), vì CI sắp quét lộ key.

## Bàn giao (đọc trước khi apply, phiên chính cập nhật sau mỗi nhóm)

Cập nhật 2026-12-26: nhóm 1–4 xong (23/25 task được đánh dấu), đã gộp `main` có chặn `Host` (D163), CI xanh. Nghe thử trên
Chrome (5.1): đạt 2026-12-26. 5.2 và 5.3 để sau, đo khi dùng hằng ngày; không chặn
merge. Đã đối chiếu với spec 2026-12-24, mọi mục đã sửa (xem dưới).

**Ghi chú từng task:**
- Task 1.1 xong 2026-12-24, khớp D156 và D160; số đo nằm ở mục Context của `design.md`.
- Task 1.6 xong 2026-12-26: đạt trên Mac thật, và CI đạt trên Ubuntu, Windows, macOS với kho key thật của từng hệ điều hành.

**Nhóm 4 đã thử bằng Chromium với extension thật và server thật của worktree, chỉ Google là giả (giọng macOS nén Ogg Opus):**
- Trên YouTube thật: giọng phát được, tiếng gốc giảm mà thanh âm lượng không đổi, câu 11 giây làm video dừng đúng 1 giây sau đầu câu kế
  tiếp rồi tự phát, bấm phát lúc đang chờ, phím S, âm lượng, tắt tiếng, mức 0%, 1,5×, tắt phụ đề, tắt voice sub.
- Trên trang giả ở địa chỉ youtube.com (máy đang khoá màn hình, và YouTube chặn trình duyệt headless): tra từ lúc đang chờ, quảng cáo, đổi
  video, các lỗi `no_key`, `api_disabled`, 429, một câu lỗi, server dừng; popup với đủ bốn trạng thái của task 4.5.

**Hành vi cần để ý khi nghe thử (đúng spec, đổi thì sửa spec trước):**
- Bấm phát hoặc tra từ lúc video đang chờ: câu kế tiếp thường đã trễ quá 1,5 giây khi câu cũ đọc xong nên bị bỏ.
- Video hết khi câu áp chót còn đang đọc: câu cuối không được đọc.
- Phím media dừng giọng: giọng tự đọc tiếp trong vòng 1 giây khi video vẫn phát.

**Sửa sau khi soát (2026-12-24):**
- Phím S nghe lại câu giọng đang đọc, kể cả khi giọng trễ hoặc video đang chờ (spec delta `playback-shortcuts`, D158).
- Hết 45 giây chờ là lỗi tạm thời, không báo nhầm server không chạy (D161). Âm lượng YouTube về đúng mức đang giảm vẫn nhận ra (D159).
- Spec ghi rõ cache giọng dùng chung trong một video, không dùng chung giữa các video.
- `http_request` không đi theo chuyển hướng, để key không bị gửi sang host khác (D164; test trong `test_asr_base.py`).

**Chưa đo (5.2, 5.3):** mới có số đo thử trên Chromium với tab ẩn, giọng giả, khoảng 40 giây mỗi mức: trễ giữa 0,12–0,15 giây, lớn nhất
0,23 giây (mức 20%) và 1,29 giây (mức 0%), không câu nào bị bỏ. Chưa đo 10 phút trên Chrome thật và chưa đối chiếu chi phí với Google.

**Chưa đối chiếu với Google thật:** `SERVICE_DISABLED`, `BILLING_DISABLED`, và key đúng nhưng giới hạn sang API khác (hiện báo "Key sai hoặc đã
bị thu hồi").

**Thay đổi so với bản đề xuất đầu:**
- Cách bỏ nhãn người nói chặt hơn: đã ghi vào D153 và spec.
- Sửa lỗi có từ trước, key có xuống dòng ở giữa bị lộ trong thông báo lỗi: sửa ở `asr_base.http_request` (gồm cả đường chép lời, nơi
  `redact` không che được) và `providers.verify` trả `invalid_key`. Có test trong `test_asr_base.py`, `test_api_keys.py`.

## 1. Google Cloud là dịch vụ thứ năm

- [x] 1.1 Đo API thật trước khi viết code: script tạm ngoài repo, chạy tay với `GOOGLE_TTS_API_KEY` thật (dưới 0,02 USD). Kiểm: `OGG_OPUS` với Achernar có trả về và nghe được không, kích thước và thời gian chờ của 5 câu gọi 3 luồng; phản hồi khi key sai, và khi API chưa bật nếu có dự án để thử. Xác minh: kết quả ghi vào mục Context của `design.md`; nếu khác D156 hoặc D160 thì sửa design trước khi làm tiếp
- [x] 1.2 Server: thêm `google` vào `providers.py` (kiểm tra key bằng danh sách giọng, `classify` theo D160, lý do mới `api_disabled`), `key_store.py` (`ENV_FIELDS`, `ENV_NAMES`), `config.py` (`google_tts_api_key`, rỗng coi như thiếu). Xác minh: `test_api_keys.py`, `test_config.py` có ca 200, 400 `API_KEY_INVALID`, 403 `SERVICE_DISABLED`, 403 `BILLING_DISABLED`, 429, lỗi mạng; `GET /keys` trả đúng năm dòng theo thứ tự
- [x] 1.3 Thêm dòng `GOOGLE_TTS_API_KEY=` vào `server/.env.example` (sửa tay). Xác minh: `uv run pytest tests/test_config.py` xanh
- [x] 1.4 `redact` che key Google (theo giá trị trong cấu hình và theo mẫu key). Xác minh: `test_key_store.py` có ca key Google nằm trong thông báo lỗi; chuỗi thử được ghép lúc chạy để không có chuỗi giống key thật trong repo
- [x] 1.5 Extension: thêm Google Cloud vào `providers.js` (ghi chú "Voice sub"), `popup-keys.js` hiện lý do `api_disabled`. Xác minh: `providers.test.js`, `popup-keys.test.js` với năm dòng; `node --test` xanh
- [x] 1.6 `server/tests_real/test_real_keyring.py` lưu và đọc đủ năm dịch vụ. Xác minh: chạy trên máy với `VIETSUB_TEST_REAL_KEYRING=1` xanh, và xanh trên ba hệ điều hành khi mở PR
- [x] 1.7 Tài liệu key: `docs/api-key.md` (tạo dự án, bật Cloud Text-to-Speech API, tạo key, giới hạn key chỉ cho API đó, đặt cảnh báo ngân sách), `server/README.md` và `README.md` ghi `GOOGLE_TTS_API_KEY` "cần cho Voice sub", `openspec/config.yaml` thêm Google Cloud vào danh sách dịch vụ và danh sách không gọi mạng thật. Xác minh: `rg -n "GOOGLE_TTS_API_KEY" README.md server/README.md docs/api-key.md` thấy cả ba

## 2. Server: tạo, cache và tính phí giọng

- [x] 2.1 `voice.py`: hàm lấy chữ của câu theo `sid` từ `cues.json` (tách `_with_sentence_ids` khỏi `api.py` để dùng chung) và hàm bỏ nhãn, tiếng động (D153). Xác minh: `test_voice.py` có câu ba cue, cache cũ thiếu `sid`, `sid` không tồn tại, "[CƯỜI] SARA BEERY: Được rồi.", "(Sami) Tuyệt.", câu chỉ có tiếng động, và "(ví dụ) thử cách này" giữ nguyên; test `GET /subs` cũ vẫn xanh
- [x] 2.2 Gọi Google qua `http_request`: request đúng giọng và định dạng, chờ 20 giây, thử lại một lần theo D161, đổi lỗi thành mã `no_key`, `invalid_key`, `api_disabled`, `no_credit`, `rate_limit`, `timeout`, `bad_response`. Xác minh: test với HTTP giả cho từng mã; không thông báo hay log nào chứa key
- [x] 2.3 Cache theo hash và `usage.json` theo D155, gồm khoá cho request trùng. Xác minh: test hai luồng cùng một câu chỉ gọi dịch vụ một lần; đổi chữ thì gọi lại, câu khác lấy từ cache; lỗi không ghi file và không cộng ký tự; `stale_from` không đổi sau khi có thư mục `voice/`; `force` làm lại phụ đề không lỗi vì thư mục này
- [x] 2.4 Giá `speech` trong `pricing.yaml` và hàm tính trong `cost.py`. Xác minh: `test_cost.py` — 12.345 ký tự với giá 30 USD ra 0,37035
- [x] 2.5 Endpoint `POST /subs/{video_id}/voice` theo D154, `require_extension_origin`, bảng endpoint trong docstring `api.py` và `server/README.md`. Xác minh: `test_api_voice.py` — thành công, từ cache, không có lời (`audio: null`), 404 câu lạ và video chưa dịch, 422 trường lạ, 403 origin khác và thiếu ID extension, mỗi mã lỗi đúng HTTP status
- [x] 2.6 `vietsub serve` cảnh báo một dòng khi không có key Google ở kho key lẫn `.env`; `test_key_leaks.py` phủ endpoint voice. Xác minh: `test_cli.py` có ca có key ở kho, có key ở `.env`, không có key; toàn bộ `uv run pytest` xanh

## 3. Extension: đường gọi và phần tính toán

- [x] 3.1 `api.js`: `getVoice(videoId, sid)` và message `getVoice`, chờ 45 giây; thêm vào `server/tests/test_extension_contract.py`. Xác minh: `api.test.js` — body chỉ có `sid`, `sid` sai bị từ chối trước khi gọi mạng, lỗi server giữ `code`; test hợp đồng xanh với header theo hành vi Chrome (POST có `Origin`)
- [x] 3.2 Phần thuần của `voice-sub.js`: danh sách câu từ cue, chọn câu sau khi tua, `k` theo D157, hạn dừng, cửa sổ tải 60 giây, câu bỏ qua vì trễ. Xác minh: `voice-sub.test.js` phủ mọi scenario có số của các yêu cầu "Tua video khi voice sub bật", "Bắt kịp khi câu đọc dài hơn chỗ của nó", "Chỉ tạo giọng quanh chỗ đang nghe"; câu không có lời không tính là câu kế tiếp
- [x] 3.3 `cues.js`: cài đặt `voiceDuck` (mặc định 20, 0–100, bước 5). Xác minh: `cues.test.js` có giá trị thiếu, sai kiểu, ngoài khoảng

## 4. Extension: bộ điều khiển và giao diện

- [x] 4.1 Bộ điều khiển trong `voice-sub.js` theo D158: tải tối đa 3 câu song song, phát, dừng, tua, đổi tốc độ, chờ, quảng cáo, đổi mảng cue. Xác minh: test với video, `Audio` và đồng hồ giả cho mọi scenario của "Đọc theo câu khớp thời gian video" và "Bắt kịp…", gồm người dùng bấm phát lúc đang chờ và hạn chờ tối đa; không bao giờ có hai giọng cùng phát
- [x] 4.2 Giảm tiếng gốc theo D159. Xác minh: test 80% → 16% → 80%; YouTube đổi âm lượng lúc đang đọc; tắt tiếng; kéo mức về 0%; âm lượng được trả lại sau tắt, đổi video, quảng cáo và mỗi loại lỗi
- [x] 4.3 Báo lỗi: tắt ngay với lỗi người dùng phải sửa, bỏ câu với lỗi tạm thời, tắt sau ba câu lỗi liên tiếp. Xác minh: test cho từng mã, cả server không chạy và `extension_id_missing`; thông báo gợi ý đúng tab hoặc biến và không ghi cứng thư mục repo (`manifest.test.js`)
- [x] 4.4 Nối vào `content.js`: nút "Voice sub" cạnh "Hộp nổi" (chỉ khi nguồn là server local), ba trạng thái, tắt khi đổi video, hộp tra từ theo D158; `overlay.css`; thêm file vào `manifest.json`. Xác minh: `manifest.test.js` và `word-lookup.test.js` xanh; mở extension thật bằng Chromium với server giả lập giọng: bật, tắt, đổi video, bấm từ lúc video đang chờ
- [x] 4.5 Popup: thanh kéo "Âm lượng tiếng gốc khi đọc" áp ngay khi kéo, dòng trạng thái voice sub với số ký tự và chi phí trong thẻ, câu giải thích khi dùng phụ đề nạp tay. Xác minh: mở popup thật với trạng thái đang bật, đã tắt sau khi dùng, chưa dùng, và nguồn `.srt`; hiện "12.345 ký tự" và "≈ $0.37"
- [x] 4.6 `extension/README.md` và `README.md`: cách dùng Voice sub, chi phí, chữ được gửi tới Google, giới hạn với phụ đề nạp tay. Xác minh: README có mục mới và `node --test` xanh

## 5. Thử trên Chrome thật

Trước khi thử: worktree đã có `server/.env`; kiểm tra file có `VIETSUB_EXTENSION_ID` đúng ID của extension nạp từ
thư mục `extension/` của worktree này. Chỉ đánh dấu sau khi thử tay đạt.

- [x] 5.1 Nghe ít nhất 10 phút với một video nói nhanh và một video dài: giọng khớp câu, dừng chờ không khó chịu, S đọc lại câu, tua, 1,5×, phím M, quảng cáo, toàn màn hình, hộp nổi, phím media. Xác minh: từng mục đạt, ghi ngày thử
- [ ] 5.2 Nghe khi tab ẩn 10 phút, ở mức tiếng gốc 20% và 0%: ghi độ trễ đầu câu từ log tạm. Xác minh: trễ không quá 1,5 giây ở cả hai mức; vượt thì sửa design trước khi sửa code
- [ ] 5.3 Đối chiếu chi phí: số ký tự popup hiện sau khi nghe 10 phút so với số ký tự trên trang thanh toán Google, và nghe lại đoạn đó không tăng. Xác minh: hai con số khớp (chênh lệch chỉ do request quá giờ)

## Workflow follow-up

- Trước khi mở PR: lấy `main` mới nhất về nhánh rồi chạy lại `scripts/test-all.sh`.
- Archive sau khi nhóm 5 đạt; hỏi người dùng trước khi gộp spec.
