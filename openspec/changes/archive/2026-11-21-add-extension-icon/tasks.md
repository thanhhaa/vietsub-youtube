# Tasks

Thứ tự theo phụ thuộc: tạo bộ icon → khai báo manifest → header popup → nghiệm thu trên Chrome.

Task có bước kiểm tra thủ công trong Chrome chỉ được đánh dấu xong sau khi thử tay đạt.

Lệnh test: `cd extension && node --test tests/`.

## 1. Tạo bộ icon từ ảnh nguồn (D1–D4)

- [x] 1.1 Copy `~/Downloads/icon_vxwk5cvxwk5cvxwk.jpeg` vào `extension/icons/source/icon-source.jpeg`.
  Xác minh: `magick identify` báo JPEG 1024x1024.
- [x] 1.2 Viết `extension/icons/build-icons.sh`:
  - chạy từ thư mục bất kỳ, tự tìm ảnh nguồn theo đường dẫn tương đối với script;
  - đầu script có biến cho màu nền, `fuzz` tách nền (10%), màu mũi tên `rgb(172,180,193)` và `fuzz` bỏ mũi tên (14%), kèm ghi chú;
  - tách nền bằng flood fill 4 góc rồi co alpha 1 px (D2);
  - cắt vuông chung cho hai bản: trim rồi đệm 4% (D3);
  - xuất `icon-16.png`, `icon-32.png`, `icon-popup-64.png` từ bản bỏ mũi tên, `icon-48.png`, `icon-128.png` từ bản nguyên gốc, Lanczos + PNG RGBA (D4);
  - in alpha ở góc (phải là 0) và ở tâm hai ô (phải là 1) để tự kiểm.

  Xác minh: chạy `sh extension/icons/build-icons.sh` hai lần, 5 file PNG giống hệt nhau giữa hai lần (`shasum`). `magick identify` báo đúng cỡ và `srgba`. Mở các PNG cạnh nhau: 16/32/64 không còn mũi tên, 48/128 còn mũi tên, không có quầng trắng ở mép.
- [x] 1.3 Ghi cách tạo lại icon vào `extension/README.md`: lệnh chạy, cần `magick`, file nào là bản bỏ mũi tên, file nào dùng ở đâu.
  Xác minh: làm theo đúng lệnh trong README thì tạo ra 5 PNG như ở 1.2.

## 2. Khai báo icon trong manifest (spec: Icon riêng trên giao diện Chrome)

- [x] 2.1 Viết `extension/tests/manifest.test.js` (D6), kiểm cho cả `icons` và `action.default_icon`:
  - có đủ khoá `16`, `32`, `48`, `128`;
  - file tồn tại, chữ ký PNG đúng, IHDR có width = height = cỡ khai báo, color type 6.

  Xác minh: chạy test trước khi sửa manifest thì test thất bại vì thiếu `icons`.
- [x] 2.2 Thêm `icons` và `action.default_icon` vào `extension/manifest.json`, trỏ tới `icons/icon-{16,32,48,128}.png`.
  Xác minh: `cd extension && node --test tests/` qua toàn bộ, kể cả `manifest.test.js`.

## 3. Icon ở header popup (spec: Icon ở header popup, D5)

- [x] 3.1 Thêm vào `manifest.test.js` một ca đọc `popup.html`:
  - header có `<img class="app-icon">` trỏ tới file PNG có thật;
  - không còn phần tử `app-icon` chứa chữ "Vi".

  Xác minh: ca mới thất bại trước khi sửa `popup.html`.
- [x] 3.2 Trong `extension/popup.html`, thay `<span class="app-icon" aria-hidden="true">Vi</span>` bằng `<img class="app-icon" src="icons/icon-popup-64.png" width="28" height="28" alt="">`. Rút CSS `.app-icon` còn cỡ 28 × 28 px và `display: block`, bỏ gradient, bóng và thuộc tính chữ.
  Xác minh: `cd extension && node --test tests/` qua. Mở `popup.html` bằng Chromium của Playwright ở `deviceScaleFactor: 2`, chụp header: icon nét, thẳng hàng với tên "Vietsub", không còn chữ "Vi".

## 4. Nghiệm thu trên Chrome

- [x] 4.1 Nạp lại extension đã giải nén trong Chrome, ghim nút Vietsub, rồi kiểm:
  - thanh công cụ sáng và tối đều hiện hai ô "A"/"Ă", không có mũi tên, không viền trắng;
  - `chrome://extensions` hiện icon có hai mũi tên;
  - mở popup thấy icon ở header.

  Xác minh: kiểm từng điểm trên. Chụp màn hình bằng Playwright (`--load-extension`) làm bằng chứng phụ.
