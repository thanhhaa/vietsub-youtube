# Tasks

## 1. Khoá vận chuyển chỉ trong bộ nhớ

- [x] 1.1 `TransportKeys` tạo khoá trong bộ nhớ, bỏ phụ thuộc `KeyStore` (D138). Xác minh: `test_transport_crypto.py` — hai lần gọi cùng instance trả cùng public key; hai instance khác nhau; payload của khoá cũ bị từ chối; `MemoryKeyStore` rỗng sau `GET /keys/public-key`
- [x] 1.2 Thay `get_blob`/`set_blob` bằng `delete_blob`, `create_app` xoá `transport-private-key` và bỏ qua lỗi. Xác minh: test có mục cũ → bị xoá, key dịch vụ còn; kho ném lỗi → app vẫn tạo được; `rg -n "set_blob|get_blob" server` không còn kết quả
- [x] 1.3 Cập nhật docstring `transport_crypto.py`, `api.py` và mục mã hoá trong `server/README.md`. Xác minh: `rg -n "transport-private-key" server/README.md` không còn nói khoá nằm trong Keychain

## 2. Kho key theo hệ điều hành

- [x] 2.1 Đổi `KeychainKeyStore` → `OsKeyStore`, bắt lỗi ở ranh giới, thêm `KeyStoreUnavailable` (D139). Xác minh: test backend ném lỗi lạ chứa "SECRET" ở đọc/ghi/xoá → `KeyStoreError` không chứa "SECRET"; xoá mục không có trả `False`; xoá bị từ chối ném lỗi, không trả `False`
- [x] 2.2 Danh sách kho được phép và `label` (D140). Xác minh: test từng lớp backend, `fail`, `null`, kho chữ thường, chainer có lẫn kho chữ thường (chỉ gọi kho được phép); `test_only_key_store_imports_keyring` xanh
- [x] 2.3 Cảnh báo thiếu kho một lần mỗi process, gồm lúc `vietsub serve` khởi động; cảnh báo Python riêng chỉ trên macOS. Xác minh: test ba lần `resolved_settings` → một cảnh báo; giả `sys.platform` là `win32`/`linux` → không cảnh báo Python
- [x] 2.4 `GET /keys` thêm `key_store`, `dedicated_python: null` ngoài macOS; lỗi kho trả 503 kèm mã (D141). Xác minh: `test_api_keys.py` phủ hai mã lỗi ở PUT và DELETE; `test_extension_contract.py` và `test_key_leaks.py` xanh
- [x] 2.5 Ghi nơi lưu và mức bảo vệ theo hệ điều hành trong `README.md`, `server/README.md`; sửa câu về KeyStore trong `openspec/config.yaml`. Xác minh: README có bảng ba hệ điều hành và câu nói rõ Windows/Linux không bảo vệ theo từng chương trình

## 3. Popup

- [x] 3.1 `popup-keys.js` và `popup.html` dùng `key_store.label`; server cũ không trả trường này thì hiện "kho key của hệ điều hành". Xác minh: `popup-keys.test.js` — nhãn Windows: lưu/xoá/phần "Key được cất ở đâu" không có "Keychain"; thiếu trường không lỗi
- [x] 3.2 Kho không dùng được: thông báo, vô hiệu "Lưu", giữ "Kiểm tra"; hiển thị hai mã lỗi 503. Xác minh: `popup-keys.test.js` phủ scenario "Linux không có Secret Service" và "Kho key bị khoá"; `node --test` xanh
- [x] 3.3 Cập nhật `extension/README.md`. Xác minh: mục "Dịch vụ AI" không ghi cứng macOS Keychain; `manifest.test.js` xanh

## 4. Tương thích Windows và Linux

- [x] 4.1 Thêm `.gitattributes` (D144). Xác minh: `git add --renormalize .` không tạo thay đổi ngoài ý muốn; `git check-attr text eol` đúng cho `.py`, `.png`
- [x] 4.2 UTF-8 cho stdout/stderr và `subprocess`. Xác minh: test chạy `vietsub --help` qua subprocess với `PYTHONUTF8=0` và `PYTHONIOENCODING=cp1252` → mã 0, output giải mã UTF-8 có chữ Việt
- [x] 4.3 Gợi ý cài ffmpeg theo hệ điều hành; README thêm lệnh cài uv/ffmpeg cho Windows và Linux. Xác minh: test ba giá trị `sys.platform`
- [x] 4.4 Sửa test phụ thuộc POSIX (`test_export.py`, `test_key_store.py`) bằng `skipif` có lý do. Xác minh: `uv run pytest` trên Mac không thêm test bị skip; trong Docker `mcr.microsoft.com/playwright:v1.61.1-noble` xanh với cả user thường lẫn root

## 5. CI trên ba hệ điều hành

- [x] 5.1 Viết `server/tests_real/` (D143), gồm ca không có kho. Xác minh: `uv run pytest` không thu thập thư mục này; chạy với `VIETSUB_TEST_REAL_KEYRING=1` trong Docker xanh ở cả hai chế độ D-Bus
- [x] 5.2 Viết `.github/workflows/ci.yml` (D142) và test soát workflow (SHA 40 ký tự, quyền, không `secrets.`). Xác minh: test soát xanh; `actionlint` sạch nếu máy có
- [x] 5.3 Đẩy nhánh, mở PR, đọc log cả ba hệ điều hành và sửa lỗi lộ ra. Xác minh: mọi job xanh; log Windows cho thấy kho thật là `WinVaultKeyring` và không bị skip
- [x] 5.4 Chứng minh CI chặn được lỗi cũ: nhánh tạm khôi phục việc cất PEM RSA vào kho thật. Xác minh: job Windows đỏ đúng ở test kho thật, ghi link lần chạy vào PR rồi xoá nhánh tạm (hỏi trước khi đẩy)

## 6. Thử trên Chrome thật

- [x] 6.1 Người dùng thử trên Mac: lưu, kiểm tra, xoá, lưu lại sau khi khởi động lại server khi popup vẫn mở; key cũ còn; Keychain không còn `transport-private-key`. Chỉ đánh dấu khi có kết quả thử tay

## Workflow follow-up

- Khi archive: sửa Purpose của `openspec/specs/ai-providers/spec.md` ("macOS Keychain" → "kho key của hệ điều hành"); hỏi người dùng trước khi sync spec.
- Thử popup trên Windows thật nằm ở change `add-security-scanning`.
