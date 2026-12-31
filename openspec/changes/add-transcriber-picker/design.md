# Design

## Context

`Settings` được tạo một lần khi server khởi động. Trước mỗi job, `jobs.job_settings` tạo một bản `Settings` riêng có key mới nhất
(D117); lệnh `run` và `refresh-stale` làm việc tương tự ở `cli.with_keys`. `pipeline.py` và `asr_select.py` chỉ đọc
`settings.transcribe_providers` từ bản này, nên đổi thứ tự ở bước tạo bản riêng là đủ.

Hai chi tiết của code hiện tại ảnh hưởng tới thiết kế:
- `job_settings` trả thẳng `Settings` gốc khi không có kho key được truyền vào.
- `model_copy(update=…)` của pydantic không chạy validator.

Số quyết định của change này: D208–D216.

## Goals / Non-Goals

**Goals:**
- Một nơi áp lựa chọn, dùng chung cho job của server và lệnh dòng lệnh.
- File cài đặt không bao giờ làm job lỗi.

**Non-Goals:**
- Hệ thống cài đặt tổng quát: file chỉ có một trường, thêm trường khác khi có nhu cầu thật.

## Decisions

### D208: Chọn một dịch vụ đứng đầu
Thứ tự có hiệu lực là dịch vụ được chọn, rồi các dịch vụ còn lại theo `VIETSUB_TRANSCRIBE_PROVIDERS`.
- **Phương án khác: kéo thả đủ bốn dịch vụ.** Nhiều thao tác hơn, khó dùng bằng bàn phím, trong khi nhu cầu là đổi dịch vụ chính.
- **Phương án khác: chỉ dùng đúng dịch vụ được chọn.** Mất dự phòng khi hết credit.

### D209: Lưu ở server, trong `settings.json` cạnh thư mục cache
Đường dẫn là `settings.cache_dir.parent / "settings.json"`, mặc định `~/.vietsub/settings.json`; nội dung `{"transcriber": "revai"}`.
Không có lựa chọn thì không có trường này. Ghi bằng `atomic_write_json`, giữ nguyên các trường lạ nếu file đang hợp lệ.
- **Phương án khác: `chrome.storage.local`, gửi kèm `POST /jobs`.** `vietsub run` và `refresh-stale` không thấy lựa chọn.
- **Phương án khác: sửa `server/.env`.** File do người dùng viết tay và chứa key; server không nên ghi vào đó.
- **Phương án khác: biến cấu hình cho đường dẫn.** Thêm một biến phải giải thích mà chưa ai cần. Đặt `VIETSUB_CACHE_DIR` riêng (worktree,
  test dùng `tmp_path`) là đã có file riêng.

### D210: Popup đứng trước `.env`, nhưng chỉ trong danh sách của `.env`
`VIETSUB_TRANSCRIBE_PROVIDERS` quyết định dịch vụ nào **được phép**; lựa chọn ở popup chỉ đưa một dịch vụ trong đó lên đầu. Nhờ vậy
`VIETSUB_TRANSCRIBE_PROVIDERS=whisper` vẫn có nghĩa là chỉ dùng Whisper.
- **Phương án khác: popup chọn được cả bốn dịch vụ.** Gửi audio tới dịch vụ mà người dùng đã cố ý loại ra.
- **Phương án khác: `.env` thắng popup khi có đặt.** Ô chọn không có tác dụng mà người dùng không hiểu vì sao.

### D211: Áp lựa chọn trong một hàm riêng, gọi ở hai chỗ
Module mới `user_settings.py` có `load_transcriber(settings)`, `save_transcriber(settings, name)` và
`with_user_choice(settings) -> Settings`. `job_settings` gọi hàm cuối ở **cả hai nhánh** (có và không có kho key); `with_keys` gọi sau
`resolved_settings`. Tên đọc từ file được đối chiếu với `settings.transcribe_providers` trước khi `model_copy`.
- **Phương án khác: đặt trong `resolved_settings`.** Hàm đó chỉ lo key và nằm ở `key_store.py`; nhánh không có kho key không đi qua nó.
- **Phương án khác: sửa `Settings` của server khi lưu.** Job đang chạy và lệnh dòng lệnh chạy song song sẽ thấy khác nhau.

### D212: Đọc lỗi thì bỏ qua, ghi lỗi thì báo
- **Đọc:** thiếu file là chưa chọn, không cảnh báo. File không đọc được, sai JSON, sai kiểu, hoặc tên không có trong danh sách thì
  `log.warning` kèm đường dẫn và lý do, rồi dùng thứ tự `.env`. Hàm đọc không bao giờ ném lỗi.
- **Ghi:** lỗi hệ thống file → 500 `{error: "settings_write_failed", message}`, `message` có đường dẫn file. File đang hỏng thì lần lưu
  kế tiếp ghi lại file mới.
- **Phương án khác: dừng job khi file hỏng.** Một file cài đặt phụ chặn cả việc dịch.

### D213: API
`GET /keys` trả thêm:

    "transcriber": {
      "selected": "revai",                  // hoặc null = mặc định của server
      "order": ["revai", "deepgram", "assemblyai", "whisper"],
      "options": [{"name": "deepgram", "key_provider": "deepgram"}, …, {"name": "whisper", "key_provider": "openai"}]
    }

`options` theo thứ tự của `.env`, `order` là thứ tự có hiệu lực. `selected` là `null` khi lựa chọn đã lưu bị bỏ qua (D212).
`PUT /transcriber` nhận `{"provider": "revai" | null}` (cấm trường lạ), trả cùng đối tượng `transcriber`. Tên không có trong `options` → 422.
Dịch vụ chưa có key vẫn lưu được ở API: key có thể bị xoá bất cứ lúc nào nên job phải chịu được trạng thái này; chỉ popup khoá mục đó.
- **Phương án khác: `PUT /keys/transcriber`.** Trùng mẫu `PUT /keys/{provider}`, kết quả phụ thuộc thứ tự khai báo route.
- **Phương án khác: `GET /transcriber` riêng.** Popup phải gọi hai request và xử lý hai lần lỗi cho cùng một tab.

### D214: Popup tự suy ra dịch vụ nào có key
Danh sách chép lời gọi Whisper là `whisper`, còn kho key gọi là `openai`; `key_provider` nối hai tên này ở server. Popup lấy trạng thái có
key từ các hàng key đang hiện, nên lưu hoặc xoá key thì ô chọn cập nhật ngay mà không cần thêm request. `google` không có trong `options`.
- **Phương án khác: server trả sẵn `present` trong `options`.** Có hai nguồn cho cùng một trạng thái; sau khi lưu key phải gọi lại `GET /keys`.

### D215: Kiểm tra nguồn request
`PUT /transcriber` dùng `extension_only` như `/keys*`. Chrome chỉ gửi `Origin` cho POST; GET, PUT và DELETE từ service worker của extension
không có `Origin`, nên request này được nhận qua `X-Vietsub-Extension` do `api.js` đặt. `server/tests/test_extension_contract.py` thêm thao
tác `setTranscriber`, chạy đúng request của `api.js` với header theo hành vi Chrome.
- **Phương án khác: để mở như `POST /jobs`.** Trang web khác có thể đổi nơi audio của người dùng được gửi tới.

### D216: Giao diện
Nhóm "CHÉP LỜI" ở cột phải, trên "TRA TỪ", dùng lại `popup-select`, `row`, `hint`. Nhãn dịch vụ lấy từ `providers.js`, thêm nhãn "Whisper".
Dòng "Thứ tự thử" lấy từ `order` server trả về. Trong lúc lưu, ô chọn bị khoá; lỗi thì trả về giá trị cũ và hiện lý do. Server không trả
`transcriber` (bản cũ) thì ẩn cả nhóm.
- **Phương án khác: tính thứ tự ở popup.** Lặp lại quy tắc D208 ở hai nơi.

## Risks / Trade-offs

- [Job Rev.ai hoặc AssemblyAI đã gửi rồi bị dừng giữa chừng, sau đó người dùng chọn dịch vụ khác] → Chạy lại sẽ dùng dịch vụ mới, tốn phí hai
  lần. Đã như vậy khi đổi thứ tự trong `.env`; ghi trong README.
- [Đặt `VIETSUB_TRANSCRIBE_PROVIDERS=deepgram,revai` cho một lệnh nhưng popup đang chọn Rev.ai thì Rev.ai vẫn đứng đầu] → README nêu cách ép
  một dịch vụ: chỉ liệt kê đúng dịch vụ đó.
- [Đặt `VIETSUB_CACHE_DIR` ở nơi khác thì `settings.json` cũng chuyển theo và lựa chọn cũ không còn] → README ghi vị trí file.
- [Thử tay từ worktree ghi vào `~/.vietsub/settings.json` thật] → Task thử tay dùng `VIETSUB_CACHE_DIR` riêng.

## Migration Plan

Không có bước chuyển đổi: chưa có file thì hành vi như cũ. Server mới với extension cũ, hoặc ngược lại, đều chạy được (D216). Quay lại bản cũ:
server cũ không đọc `settings.json`; có thể xoá file này.
