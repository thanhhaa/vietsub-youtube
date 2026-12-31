# Proposal

## Why

Muốn đổi dịch vụ chép lời thì hiện phải sửa `VIETSUB_TRANSCRIBE_PROVIDERS` trong `server/.env` rồi khởi động lại server. Key của các dịch vụ đã nhập được trong popup, nên chỗ chọn dịch vụ cũng nên nằm cạnh đó.

## What Changes

- Tab "Dịch vụ AI" của popup có nhóm mới **CHÉP LỜI**, phía trên "TRA TỪ": chọn một dịch vụ để thử đầu tiên, hoặc "Mặc định của server".
  Các dịch vụ còn lại vẫn dự phòng theo thứ tự cũ. Nhóm hiện thứ tự thử đang có hiệu lực.
- Lựa chọn lưu ở server, có hiệu lực từ job bắt đầu sau đó mà không cần khởi động lại, và áp dụng cả cho `vietsub run` và
  `vietsub refresh-stale`.
- Lựa chọn ở popup đứng trước thứ tự trong `server/.env`, nhưng chỉ chọn được trong số dịch vụ mà `server/.env` cho phép.
- Dịch vụ chưa có key vẫn hiện trong ô chọn nhưng không chọn được.
- Endpoint mới `PUT /transcriber`, chỉ nhận extension; `GET /keys` trả thêm phần `transcriber`.

## Capabilities

### New Capabilities

Không có.

### Modified Capabilities
- `ai-providers`: thêm ô chọn dịch vụ chép lời trong tab "Dịch vụ AI"; endpoint lưu lựa chọn cũng chỉ nhận extension.
- `transcript-source`: thứ tự thử dịch vụ có thêm lựa chọn của người dùng đứng đầu; quy định cách lưu và khi nào lựa chọn bị bỏ qua.

## Ngoài phạm vi

- Thêm dịch vụ mới, đổi model của từng dịch vụ.
- Sắp xếp lại toàn bộ thứ tự, bật/tắt từng dịch vụ trong popup.
- Chọn dịch vụ riêng cho từng video; nút chép lại video cũ bằng dịch vụ mới.
- Biến cấu hình mới trong `server/.env`.

## Impact

- **Server:** module mới `user_settings.py`; sửa `jobs.py`, `cli.py`, `api.py`. Không đổi `pipeline.py`, `asr_select.py`, khoá bước hay cache.
- **Extension:** `api.js`, `providers.js`, `popup.html`, `popup-keys.js`. Không thêm quyền, không thêm host, không lưu gì mới trong extension.
- **Dữ liệu:** file mới `~/.vietsub/settings.json`, không chứa key.
- **Chi phí:** đổi dịch vụ đổi giá chép lời của video mới theo bảng giá sẵn có; bản thân thao tác chọn không tốn phí.
- **Change khác:** `add-voice-audio-file` cùng sửa `api.py`, `cli.py`, `jobs.py`, `popup.html`, `api.js`; làm sau và lấy `main` mới về.
- **Tài liệu:** `README.md`, `server/README.md`, `extension/README.md`.
