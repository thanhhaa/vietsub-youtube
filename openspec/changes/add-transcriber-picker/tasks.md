# Tasks

## 1. Server

- [x] 1.1 Tạo `server/vietsub/user_settings.py` (D208–D210, D212): đọc, lưu, tính thứ tự có hiệu lực. Xác minh: `tests/test_user_settings.py` kiểm chưa có file, đã chọn, bỏ chọn, file sai JSON, sai kiểu, tên không có trong `.env` (có cảnh báo kèm đường dẫn, không ném lỗi), ghi lại được file đang hỏng, giữ trường lạ.
- [x] 1.2 Áp lựa chọn vào job và CLI (D211). Xác minh: `test_jobs.py` kiểm job kế tiếp dùng thứ tự mới ở cả hai nhánh có và không có kho key, job đang chạy giữ thứ tự cũ; `test_cli.py` kiểm `with_keys`; một test chạy pipeline với dịch vụ giả kiểm Rev.ai được gọi và Deepgram thì không, và dịch vụ được chọn hết credit thì chuyển sang Deepgram; `test_source_key_unchanged_by_transcribe_providers` vẫn xanh.
- [x] 1.3 API (D213, D215): phần `transcriber` trong `GET /keys`, endpoint `PUT /transcriber`, lỗi `settings_write_failed`, bảng endpoint ở đầu `api.py`. Xác minh: `test_api.py` hoặc `test_api_keys.py` kiểm chọn, bỏ chọn, 422 với tên lạ và tên ngoài `.env`, 500 khi không ghi được, 403 với origin lạ và khi thiếu header mà file không đổi, `whisper` có `key_provider` là `openai`, không có `google`; `test_local_requests_only.py` xanh.
- [x] 1.4 Cập nhật `server/README.md`: mục 2.1 (chọn trong popup, vị trí `settings.json`, quan hệ với `VIETSUB_TRANSCRIBE_PROVIDERS`, cách ép một dịch vụ, trường hợp trả phí hai lần), bảng endpoint, dòng `VIETSUB_EXTENSION_ID`. Xác minh: đọc lại, khớp với D208–D213.

## 2. Extension

- [x] 2.1 Thêm `setTranscriber` vào `api.js` (`createLocalServer`, `createClient`, `handleMessage`) và vào `DUMP_REQUESTS_JS` của `test_extension_contract.py`. Xác minh: `api.test.js` kiểm method, path, body, và từ chối giá trị không phải chuỗi tên hoặc `null`; test hợp đồng xanh và đỏ khi tạm bỏ `X-Vietsub-Extension`.
- [x] 2.2 Nhóm "CHÉP LỜI" trong `popup.html`, `popup-keys.js`, nhãn Whisper trong `providers.js` (D214, D216). Xác minh: `popup-keys.test.js` kiểm từng scenario của ba requirement mới trong spec `ai-providers`: danh sách mục, chọn và bỏ chọn, chưa có key, lưu/xoá key cập nhật ngay, thứ tự hiện ra, server tắt, server bản cũ, lưu lỗi thì trả về giá trị cũ, không ghi vào storage.
- [x] 2.3 Cập nhật `extension/README.md` (mục Dịch vụ AI) và `README.md`. Xác minh: đọc lại, không ghi cứng thư mục repo; `manifest.test.js` xanh.

## 3. Kiểm tra chung

- [x] 3.1 Chạy `scripts/test-all.sh`. Xác minh: mọi phần xanh.
- [x] 3.2 Thử trên Chrome thật với extension và server của worktree, `VIETSUB_CACHE_DIR` trỏ tới thư mục tạm (nên có `settings.json` riêng), `VIETSUB_EXTENSION_ID` là ID của extension nạp từ worktree. Xác minh: chọn Rev.ai → `settings.json` đổi, đóng mở popup và khởi động lại server vẫn giữ; bỏ chọn; tắt server thì ô bị khoá; ảnh chụp tab ở sáng và tối, không vỡ bố cục.
- [x] 3.3 Hỏi người dùng trước khi chạy vì tốn phí: một video ngắn không có phụ đề tác giả, chọn dịch vụ khác Deepgram. Xác minh: `meta.json` ghi đúng `transcriber`; người dùng không muốn chạy thì ghi lại là chưa thử với dịch vụ thật.

## Workflow follow-up

- 3.2, chạy tự động 2026-12-31: Chromium 1255 (headless, profile tạm) nạp extension từ worktree, server của worktree ở cổng riêng, dữ liệu
  tạm, kho key trong bộ nhớ với key giả. Đạt: `PUT /transcriber` từ service worker được nhận; Rev.ai được ghi vào `settings.json`, còn nguyên
  sau khi mở lại popup và khởi động lại server; bỏ chọn; xoá/lưu key cập nhật ngay; không ghi được file thì về giá trị cũ kèm lý do; ô bị khoá
  khi server tắt hoặc thiếu `VIETSUB_EXTENSION_ID`; storage của extension không có lựa chọn; bố cục sáng và tối ổn. Sau đó thử bằng tay với
  server của worktree: chọn được Rev.ai trong popup.
- 3.3, chạy 2026-12-31 với dịch vụ thật: `settings.json` chọn `revai`, thứ tự cấu hình có Deepgram đứng đầu, gửi `POST /jobs` cho video
  `2y5NfYwoTeo` (9 phút 23 giây). `meta.json` ghi `transcriber: revai/machine`, tổng chi phí 0,059 USD.
- Archive sau khi PR được merge.
- `add-voice-audio-file` lấy `main` mới về trước khi bắt đầu code.
