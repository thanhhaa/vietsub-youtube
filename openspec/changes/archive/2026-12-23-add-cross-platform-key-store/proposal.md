# Proposal

## Why

Kho key mới chỉ được thử trên macOS. Trên Windows, popup không lưu được key: khoá RSA 3072 bit của server cất trong kho
key chiếm 4.968 byte (PEM, UTF-16), vượt giới hạn 2.560 byte mỗi mục của Credential Manager. Lỗi đó lại không thuộc loại
server đang bắt, nên popup chỉ nhận lỗi 500 chung chung. Trên Linux không có Secret Service, key không lưu được mà thông
báo vẫn nói "Keychain". Máy phát triển chỉ có macOS nên cần CI chạy thật trên cả ba hệ điều hành.

## What Changes

- Khoá vận chuyển RSA chỉ nằm trong bộ nhớ của server, tạo mới mỗi lần chạy, không còn cất vào kho key. Mục
  `transport-private-key` cũ trong Keychain được xoá. Giao thức popup ↔ server không đổi.
- Mọi lỗi của kho key trên mọi hệ điều hành đổi thành lỗi có mã và thông báo tiếng Việt, không chứa key.
- Server chỉ nhận kho key được hệ điều hành bảo vệ (macOS Keychain, Windows Credential Manager, Secret Service, KWallet);
  không bao giờ ghi key ra file chữ thường. Không có kho phù hợp thì `vietsub serve` cảnh báo, popup báo rõ và chỉ cách
  dùng `server/.env`.
- Popup và thông báo hiện đúng tên kho key của máy thay cho chữ "Keychain" ghi cứng. Lời nhắc Python riêng chỉ hiện trên macOS.
- Thông báo thiếu `ffmpeg` gợi ý lệnh cài theo hệ điều hành; CLI in được tiếng Việt trên Windows.
- GitHub Actions chạy test server và extension trên Ubuntu, Windows, macOS (cloud trên Ubuntu), kèm test kho key **thật**
  trên cả ba.
- README ghi nơi lưu key và mức bảo vệ trên từng hệ điều hành.

## Capabilities

### New Capabilities
- `platform-support`: hệ điều hành được hỗ trợ, hành vi phụ thuộc hệ điều hành, và kiểm tra tự động trên từng hệ điều hành.

### Modified Capabilities
- `ai-providers`: nơi cất key theo hệ điều hành, khoá vận chuyển chỉ trong bộ nhớ, lỗi khi không có kho key, tên kho key ở popup.

## Ngoài phạm vi

- Quét bảo mật, badge, chuyển repo public và thử tay trên VM Windows: change `add-security-scanning`.
- Python riêng (ký code) cho Windows và Linux; `setup-python.sh` vẫn chỉ dành cho macOS.
- Kho key mã hoá bằng passphrase cho máy không có Secret Service; kho key trên cloud.
- Đóng gói bản cài đặt (installer, `.exe`, gói Linux).
- Đổi giá trị `source: "keychain"` trong API và `key_store` trong cấu hình (giữ để không phá tương thích).

## Impact

- **Server:** `transport_crypto.py`, `key_store.py`, `api.py`, `cli.py`, `transcribe.py`; test liên quan; thư mục mới
  `server/tests_real/`.
- **Extension:** `popup-keys.js`, `popup.html`; test liên quan. `manifest.json` không đổi.
- **API:** `GET /keys` thêm `key_store: {label, available}`; `dedicated_python` có thể là `null` (ngoài macOS); lỗi kho key
  trả 503 kèm `code`.
- **Repo:** `.github/workflows/ci.yml`, `.gitattributes`; `README.md`, `server/README.md`, `extension/README.md`,
  `openspec/config.yaml`.
- **Chi phí:** repo private gói GitHub Free có 12 USD Actions mỗi tháng. Ước tính 0,25 USD mỗi lần chạy (Linux 3 phút,
  Windows 5 phút, macOS 3 phút), khoảng 48 lần mỗi tháng. Không có phụ thuộc mới khi chạy.
