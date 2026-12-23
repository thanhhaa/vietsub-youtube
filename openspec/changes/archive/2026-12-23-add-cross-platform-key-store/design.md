# Design

## Context

Xem proposal.md - Why. Những điều đã xác minh (2026-11-30):

- `transport_crypto.py` cất private key RSA 3072 (PEM 2.484 ký tự) qua `KeyStore.set_blob`. `keyring` 25.7 ghi Windows bằng
  UTF-16 nên thành 4.968 byte; [Microsoft](https://learn.microsoft.com/windows/win32/api/wincred/ns-wincred-credentialw)
  giới hạn `CRED_MAX_CREDENTIAL_BLOB_SIZE` = 5×512 = 2.560 byte. **Chưa chạy trên Windows thật**; đây là kết luận từ code.
- `key_store.py` chỉ bắt `KeyringError`; backend Windows ném `pywintypes.error`, không bọc lại.
- `popup-keys.js` gọi `getPublicKey` **mỗi lần** bấm "Lưu", không giữ lại giữa các lần.
- Docker Ubuntu 24.04 tại commit 577e4b4: có gnome-keyring thì lưu/đọc/xoá được; không có thì mọi thao tác ném
  `NoKeyringError`, gồm cả lấy public key. User thường: server 691/691, extension 236/236. Root: 1 test hỏng
  (`test_export.py`, root bỏ qua quyền chỉ đọc).
- Test dùng `os.geteuid`, `symlink_to`, `bash`, bit quyền chạy: không chạy được hoặc không có nghĩa trên Windows.
- Fixture autouse `fake_keyring` và `no_network` (chặn `socket.connect`, gồm cả D-Bus) khiến test kho thật không thể nằm
  trong `server/tests/`.

## Goals / Non-Goals

**Goals:** lưu key được trên ba hệ điều hành mà không giảm bảo vệ trên macOS; popup không phải đổi giao thức mã hoá; lỗi
chỉ xảy ra ở một hệ điều hành bị CI chặn.

**Non-Goals:** mức bảo vệ theo từng chương trình trên Windows/Linux như macOS; kiểm tra popup tự động trên Windows.

## Decisions

### D138. Khoá vận chuyển chỉ nằm trong bộ nhớ (thay phần cất khoá của D124)
`TransportKeys` tạo RSA 3072 khi được hỏi lần đầu, giữ trong process, không nhận `KeyStore` nữa. Khoá này chỉ bảo vệ đường
popup → server trong vài mili giây và không mã hoá dữ liệu nào được cất, nên không cần sống qua lần khởi động lại.
`create_app` xoá mục `transport-private-key` cũ qua `KeyStore.delete_blob`; `get_blob`/`set_blob` bị gỡ khỏi interface.
Việc xoá bỏ qua mọi lỗi kho key. Khởi động lại giữa lúc lấy public key và lúc lưu thì nhận 400, người dùng lưu lại.
- *Phương án khác:* EC P-256 + ECDH (khoảng 200 byte, cất được trên Windows). Phải đổi giao thức ở cả popup, server và test,
  mà vẫn để một bí mật không cần thiết trong kho key. Bị loại.
- *Phương án khác:* chia PEM thành nhiều mục. Ghi/xoá không nguyên tử, khó dọn. Bị loại.

### D139. Lớp kho key bắt mọi lỗi ở ranh giới
`KeychainKeyStore` đổi tên thành `OsKeyStore`. `_read`/`_write`/`_remove` bắt `PasswordDeleteError` (không có mục), rồi
`Exception`, đổi thành `KeyStoreError` chỉ chứa tên loại lỗi, `from None`. Bắt rộng ở đúng ranh giới này vì mỗi backend ném
loại riêng (`pywintypes.error`, lỗi D-Bus, lỗi `secretstorage`). `KeyStoreUnavailable(KeyStoreError)` dùng cho trường hợp
không có kho. `api.py` trả 503 `{code, message}` với `key_store_unavailable` / `key_store_error`, theo dạng phản hồi của
`ExtensionOriginError`. Với `_remove`, backend thật phải được kiểm tra rằng "bị từ chối" không bị báo thành "không có mục";
nếu một backend dùng `PasswordDeleteError` cho cả hai thì đọc lại sau khi xoá để phân biệt.
- *Phương án khác:* import có điều kiện `pywintypes` để bắt đúng loại. Vẫn sót lỗi D-Bus và phải cập nhật theo backend. Bị loại.

### D140. Danh sách kho key được phép
Nhận diện `keyring.get_keyring()` theo module + tên lớp: macOS `Keyring`, `WinVaultKeyring`, `SecretService.Keyring`,
`libsecret.Keyring`, `kwallet.DBusKeyring` và lớp con. `ChainerBackend` (xuất hiện khi máy có nhiều kho): chọn kho đầu tiên
thuộc danh sách, gọi thẳng kho đó. Kho khác, hay `fail`/`null`: coi như không có. Danh sách này cũng cho `label`.
`OsKeyStore` nhận `backend` qua tham số để test tiêm backend giả; `make_key_store` luôn kiểm tra danh sách. Kiểm tra chỉ xem
loại backend, không đọc mục nào, nên không làm hệ điều hành hỏi mở khoá.
- *Phương án khác:* tin `keyring` tự chọn. `PYTHON_KEYRING_BACKEND` hoặc `keyringrc.cfg` có thể chỉ tới kho ghi file chữ
  thường của `keyrings.alt`. Bị loại.
- *Phương án khác:* thêm kho mã hoá bằng passphrase cho máy không có kho. Phải nhập passphrase mỗi lần chạy; `server/.env` đã
  là lối thoát. Ngoài phạm vi.

### D141. Trạng thái kho key trong API
`GET /keys` thêm `key_store: {label: str | null, available: bool}`. `dedicated_python` là `null` ngoài macOS (popup chỉ nhắc
khi `=== false`, nên popup cũ vẫn đúng). `source` giữ `"keychain"` với nghĩa "kho key". Cảnh báo thiếu kho ghi một lần mỗi
process. Không có endpoint mới và không thêm kiểm tra header, nhưng `server/tests/test_extension_contract.py` vẫn phải xanh
(Chrome chỉ gửi `Origin` cho POST từ service worker; GET/PUT/DELETE dựa vào `X-Vietsub-Extension`, không đổi).
- *Phương án khác:* đổi `source` thành `"store"`. Phá popup cũ khi server mới, không thêm giá trị cho người dùng. Bị loại.

### D142. CI một job cho mỗi hệ điều hành
`.github/workflows/ci.yml`: `pull_request` và `push` vào `main`; `permissions: contents: read`; `concurrency` huỷ lần chạy cũ
của cùng nhánh; `fail-fast: false`; `timeout-minutes: 20`. Ma trận `ubuntu-latest`, `windows-latest`, `macos-latest`: cài uv,
Python theo `server/.python-version`, Node 24; `uv sync --locked`; `pytest`; `node --test` của extension; test kho thật. Job
`cloud` chạy trên Ubuntu. Action ghim SHA, `persist-credentials: false`. Server và extension chung job để bớt phút bị làm tròn.
- *Phương án khác:* VM hay thuê server Windows. Phải chạy tay, không chặn được lỗi ở PR. VM dành cho thử tay popup.
- *Phương án khác:* chỉ chạy macOS trên `main` để tiết kiệm (macOS đắt khoảng 10 lần Linux). Để dành; nếu hết hạn mức thì đổi.

### D143. Test kho thật nằm riêng ở `server/tests_real/`
Không thuộc `testpaths`, không dùng `conftest.py` của `tests/`. Chỉ chạy khi `VIETSUB_TEST_REAL_KEYRING=1`, thiếu biến thì
skip. Tên service `vietsub-test-<uuid>` (và bản `-meta`), dọn trong `finally`. Đi trọn đường: `create_app` + payload mã hoá như
Web Crypto → `PUT` → đọc → `DELETE`. Ubuntu chạy hai lần: trong `dbus-run-session` với gnome-keyring đã mở khoá, và không có D-Bus.
- *Phương án khác:* marker trong `tests/`. Fixture autouse chặn D-Bus và thay `keyring`; phải đục lỗ các lớp bảo vệ. Bị loại.

### D144. Tương thích ngoài kho key
- `.gitattributes`: `* text=auto eol=lf`, để Windows checkout không đổi byte của fixture; file nhị phân ghi rõ.
- `cli.main` gọi `reconfigure(encoding="utf-8")` cho `stdout`/`stderr` khi có. Python 3.14 chưa mặc định UTF-8 mode.
- `subprocess.run(text=True)` ghi rõ `encoding="utf-8"`.
- Test phụ thuộc POSIX dùng `skipif` kèm lý do; không bỏ cả file. Test quyền chỉ đọc bỏ qua khi chạy root.
- *Phương án khác:* đặt `PYTHONUTF8=1` trong CI. CI xanh nhưng máy người dùng vẫn lỗi. Bị loại.

## Risks / Trade-offs

- [Runner macOS/Windows không cho dùng kho key hoặc treo chờ hỏi quyền] → `timeout-minutes`; macOS tạo keychain tạm đã mở khoá
  trong CI. Nếu Windows vẫn không được thì báo người dùng, không âm thầm skip.
- [Windows và GNOME Keyring đã mở khoá cho mọi chương trình cùng user đọc key] → README nói rõ; biện pháp chính vẫn là giới hạn
  chi tiêu của key.
- [Bắt `Exception` che lỗi lập trình] → chỉ ở ba hàm ranh giới, tên loại lỗi vẫn vào thông báo.
- [Test phụ thuộc hệ điều hành bị skip quá tay] → CI in danh sách skip (`-rs`), soát khi làm nhóm 5.
- [Windows còn lỗi chưa thấy vì chưa chạy lần nào] → nhóm 5 dự phòng một task sửa theo kết quả thật.

## Migration Plan

Không cần thao tác tay. Lần chạy đầu server xoá `transport-private-key`; key dịch vụ giữ nguyên tên service `vietsub`. Quay
lại bản cũ: bản cũ tự tạo lại khoá RSA. Server mới với popup cũ: lưu/xoá vẫn chạy, chỉ còn chữ "Keychain".
