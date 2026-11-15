# Design

## Context

Lý do và phạm vi: xem `proposal.md`. Hành vi cần đạt: xem spec delta `subtitle-export`.

Hiện trạng server:

- **Cấu hình** (`config.py`, D12): `Settings` (pydantic-settings, tiền tố `VIETSUB_`, đọc `server/.env`). Các đường dẫn `cache_dir`, `overrides_path`, `allowlist_path` được `expanduser()` trong `_expand_user`.
  - `tests/test_config.py` buộc `server/.env.example` có đủ mọi trường của `Settings`, với giá trị bằng giá trị mặc định.
  - `tests/conftest.py` trỏ mọi đường dẫn vào `tmp_path`.
- **Ghi kết quả**: chỉ có một hàm là `pipeline.write_outputs(cache, result, max_chars, glossary)`. Hàm ghi `cues.json` rồi `en.srt`, `vi.srt` vào cache bằng `atomic_write_text` (tạo file tạm trong cùng thư mục rồi `os.replace`). Có đúng ba nơi gọi:
  - `Pipeline` (`pipeline.py:338`): job dịch, `vietsub run`;
  - `reglossary` (`pipeline.py:471`): `POST /subs/{id}/reglossary`, ghi glossary và cho phép từ trong bảng Kiểm tra, `vietsub reglossary`;
  - dịch lại câu (`review_actions.py:245`).
- **Job "xong ngay"**: video đã có `cues.json` thì job xong ngay, không gọi `write_outputs` (`jobs.py`). Video dịch trước change này vì vậy chỉ có bản xuất khi chạy lệnh xuất.
- **API**:
  - `GET /health` trả `{ok, version}`;
  - `GET /subs/{id}` trả nguyên nội dung `cues.json` trong cache.
- **CLI** (`cli.py`, argparse): `run`, `review`, `reglossary`, `serve`.

Hiện trạng extension:

- Popup không tự gọi `fetch`. Mọi yêu cầu đi qua background bằng message (`health`, `getSubs`, …). `getSubs` trả `{status, source, data}`, với `data` là `cues.json` khi `source === "local"`.
- Thẻ video có hàng nút `card-actions` (`makeButton`). Khu Kết nối có `server-status` hiển thị kết quả `health`.
- `manifest.json` chưa có quyền `downloads`.

## Goals / Non-Goals

**Goals:**
- Lấy được phụ đề mà không phải mở thư mục ẩn: bản xuất tự có sau mỗi lần ghi kết quả, kèm nút tải một file.
- Bản xuất luôn khớp cache, vì dùng chung một điểm ghi.
- Xuất lỗi không bao giờ làm hỏng job hay cache.
- Không thêm phụ thuộc, không thêm quyền extension.

**Non-Goals:**
- Extension tự đọc thư mục xuất (xem Out of scope của proposal).
- Bản xuất cho video chỉ có nạp tay. Những video này không có trên server.

## Decisions

### D52. `export_dir: Path | None`, mặc định `~/Documents/Vietsub`, rỗng là tắt

- Thêm trường `export_dir` vào `Settings`, mục "Đường dẫn".
- Validator `mode="before"` đổi chuỗi rỗng hoặc chỉ có khoảng trắng thành `None`. Nếu không có bước này, pydantic sẽ hiểu `""` là `Path(".")`, tức thư mục làm việc của server.
- `_expand_user` áp cho cả `export_dir` khi khác `None`.
- `.env.example` thêm `VIETSUB_EXPORT_DIR=~/Documents/Vietsub` để `test_env_example_*` vẫn qua. `tests/test_config.py` so sánh trực tiếp giá trị đã expand như với `cache_dir`.
- `conftest.py` đặt mặc định `export_dir = tmp_path / "export"`, để test không bao giờ ghi ra `~/Documents`.

- *Thay thế đã cân nhắc:* mặc định tắt, chỉ xuất khi người dùng tự đặt.
  - Không chọn: đã chọn có mặc định. Mặc định tắt thì phải sửa `.env` mới giải quyết được vấn đề gốc, mà `.env` cũng nằm trong thư mục dự án.
- *Thay thế đã cân nhắc:* cờ riêng `VIETSUB_EXPORT=true/false` cùng đường dẫn.
  - Bị loại: hai biến cho một việc. Đường dẫn rỗng đã đủ để diễn đạt "tắt".
- *Thay thế đã cân nhắc:* đặt mặc định ở `~/Downloads/Vietsub` hoặc `~/Desktop`.
  - Bị loại: Downloads hay bị dọn, Desktop bị rối. `~/Documents` là chỗ người dùng macOS tìm tài liệu.

### D53. Xuất trong `write_outputs`, sau khi cache đã ghi xong

- `write_outputs` nhận thêm tham số `export_dir: Path | None`. Ba nơi gọi truyền `settings.export_dir`.
- Sau khi ghi đủ ba file vào cache, hàm gọi `export_video(cache, export_dir)`:
  - tạo `<export_dir>/<video_id>/` (`mkdir(parents=True, exist_ok=True)`);
  - với `cues.json`, `en.srt`, `vi.srt` lần lượt: đọc bytes từ cache rồi ghi bằng tệp tạm trong thư mục đích + `os.replace`, cùng cách `atomic_write_text` đang làm;
  - không đụng file nào khác trong thư mục.
- Mọi `OSError` của việc xuất bị bắt trong `export_video`, rồi ghi `log.warning("Không xuất được … vào <đường dẫn>: <lý do>")`. Hàm trả `False` để lệnh `export` dùng; còn `write_outputs` không ném lỗi.
- `export_video` được tách thành hàm riêng trong một module mới `server/vietsub/export.py`, để lệnh `export` và test dùng lại.

- *Thay thế đã cân nhắc:* xuất ở tầng job (`jobs.py`) khi job chuyển sang `done`.
  - Bị loại: `vietsub run` và reglossary không đi qua job. Muốn đủ thì phải móc thêm ở ba nơi, dễ sót. `write_outputs` là điểm ghi duy nhất.
- *Thay thế đã cân nhắc:* symlink `<export_dir>/<id>` trỏ vào thư mục cache.
  - Bị loại: lộ cả file trung gian và thư mục `audio/`. Google Drive và OneDrive thường không đồng bộ symlink, hoặc đồng bộ sai.
- *Thay thế đã cân nhắc:* ghi thẳng bằng `shutil.copy2`.
  - Bị loại: ứng dụng đồng bộ có thể bắt được file đang ghi dở. Tệp tạm + `os.replace` tránh được điều đó.

### D54. Lệnh `vietsub export [VIDEO_ID ...] [--all]`

- Thêm lệnh con trong `cli.py`, cần đúng một trong hai: danh sách ID, hoặc `--all`. Thiếu cả hai, hoặc có cả hai, thì argparse báo lỗi.
- `export_dir is None` thì in "Việc xuất đang tắt — đặt VIETSUB_EXPORT_DIR trong server/.env" rồi trả mã 1.
- `--all`: duyệt các thư mục con của `cache_dir` có `cues.json`. Bản xuất được sao từ file trong cache: không chạy lại pipeline, không gọi mạng.
- Mỗi ID: không có `cues.json` thì in lỗi cho ID đó. `en.srt`/`vi.srt` chưa có (cache rất cũ) thì sinh lại từ `cues.json` bằng `to_srt`, giống `write_outputs`.
- Cuối lệnh in "Đã xuất n video vào <đường dẫn>". Có ID lỗi thì trả mã 1, ngược lại trả 0.

- *Thay thế đã cân nhắc:* tự xuất video cũ khi server khởi động.
  - Bị loại: ghi ngầm hàng loạt file mỗi lần `serve`, khó đoán. Lệnh tường minh chỉ cần chạy một lần.
- *Thay thế đã cân nhắc:* xuất khi extension gọi `GET /subs/{id}`.
  - Bị loại: `GET` không nên có tác dụng phụ ghi file.

### D55. `/health` trả `export_dir`; popup hiện dòng "Thư mục xuất"

- `/health` trả `{ok, version, export_dir}`, với `export_dir` là chuỗi đường dẫn tuyệt đối đã expand, hoặc `null`.
  - Server chỉ nghe loopback và đường dẫn chỉ nằm trên máy người dùng, nên không có vấn đề riêng tư.
- Popup, trong `checkHealth` thành công:
  - thêm dòng `#export-dir` dưới `server-status`, dạng "Thư mục xuất: <đường dẫn>" hoặc "Thư mục xuất: tắt";
  - đường dẫn dài thì cắt bằng ellipsis, đường dẫn đầy đủ nằm trong `title`;
  - server cũ không có trường này (`undefined`) thì ẩn dòng.
- Không kết nối được thì ẩn dòng.
- Khu Kết nối tự thu gọn khi đã kết nối (D39). Dòng này vì vậy nằm trong phần thân, không ở dòng tóm tắt; bấm mở khu thì thấy.

- *Thay thế đã cân nhắc:* endpoint riêng `GET /config`.
  - Không cần: popup đã gọi `health` mỗi lần mở. Thêm một trường thì không phải thêm request hay message mới.
- *Thay thế đã cân nhắc:* hiện ngay trên thẻ video.
  - Bị loại: thẻ đã dày. Đường dẫn là thông tin của server, không riêng video nào, nên hợp với khu Kết nối hơn.

### D56. Nút "Tải cues.json": `getSubs` qua background, lưu bằng thẻ `<a download>`

- Nút `btnDownload = makeButton("Tải cues.json")` chỉ hiện khi `hasSubs && s.source === "local"`.
- Bấm thì popup gửi `{type: "getSubs", videoId}` tới background.
  - Background dùng `readSubs` sẵn có. Với `source === "local"` thì nguồn file không có bản nạp tay, nên kết quả đi tới server.
- Kết quả `found` với `source === "local"`:
  - popup tạo `Blob([JSON.stringify(data, null, 1) + "\n"], {type: "application/json"})`;
  - đặt `URL.createObjectURL` vào một thẻ `<a download="<video_id>.cues.json">` rồi `click()`, sau đó `revokeObjectURL`.
- Nội dung là cùng dữ liệu JSON server đang có (`GET /subs` trả nguyên file). Có thể khác khoảng trắng so với file trong cache; `parseCuesJson` không phụ thuộc định dạng khoảng trắng.
- Lỗi thì `setDetail` báo "Không tải được cues.json: <lý do>" (class `bad`): không kết nối được, `not_found`, hoặc kết quả không phải `local`. Không file nào được lưu trong các trường hợp này.

- *Thay thế đã cân nhắc:* `chrome.downloads.download`.
  - Bị loại ở bước đầu vì cần thêm quyền `downloads`, mà Chrome sẽ hiện cảnh báo quyền mới khi cập nhật extension.
  - Nếu kiểm tra thật cho thấy `<a download>` không chạy được trong popup, task 3.2 dừng lại xem lại phương án trước khi thêm quyền.
- *Thay thế đã cân nhắc:* tên file `cues.json`.
  - Bị loại: tải nhiều video thì trình duyệt đổi tên thành `cues (1).json`…, mất dấu video. Có ID trong tên thì nhìn là biết, còn `parseCuesJson` kiểm `video_id` bên trong file nên tên file không ảnh hưởng.
- *Thay thế đã cân nhắc:* lấy dữ liệu từ content script (đã có `data`).
  - Bị loại: content script không giữ `meta` và `getStatus` không trả dữ liệu cue. Đi qua background lấy đúng bản của server.

## Risks / Trade-offs

- [Mặc định ghi vào `~/Documents` ngay sau khi cập nhật] → Đây là chủ ý (D52). README nêu rõ cách tắt. Server chỉ ghi `<id>/` với ba file, không ghi gì khác.
- [`~/Documents` được iCloud đồng bộ ("Desktop & Documents")] → Không hại: file nhỏ (tối đa ~330 KB cho mỗi `cues.json`), ghi nguyên tử.
- [Thư mục xuất trên ổ mạng hoặc ổ đồng bộ chậm làm job chậm] → Ba file nhỏ, ghi đồng bộ sau khi cache xong. Lỗi chỉ log, không thử lại, nên không treo job.
- [Người dùng sửa tay file trong thư mục xuất] → Lần ghi kết quả sau sẽ ghi đè. README nêu rõ thư mục xuất là bản sao.
- [`<a download>` trong popup bị chặn, hoặc popup đóng trước khi tải xong] → Blob tạo xong mới `click()`, việc tải do trình duyệt đảm nhận sau đó. Kiểm tra thật ở task 3.2; không chạy thì dừng hỏi (D56).
- [Bản xuất thiếu với video dịch trước change] → Lệnh `vietsub export --all` (D54); README hướng dẫn chạy một lần sau khi cập nhật.

## Migration Plan

- Sau khi cập nhật: chạy `cd server && uv run vietsub export --all` một lần để có bản xuất cho video cũ.
- Không đổi cấu trúc cache hay định dạng file.
- Rollback: quay về bản trước; thư mục xuất còn nguyên và có thể xoá tay.
