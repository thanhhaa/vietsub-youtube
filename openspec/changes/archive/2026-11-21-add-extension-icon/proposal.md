# Proposal

## Why

Extension hiện không có icon. `manifest.json` thiếu `icons` và `action.default_icon`, nên Chrome tự vẽ một ô xám chữ "V" trên thanh công cụ. Header popup thì dùng ô chữ "Vi". Cả hai đều chỉ có chữ, trông giống icon bộ gõ tiếng Việt (Unikey, EVKey, ô "VI" trên menu bar macOS), nên khó nhận ra đây là Vietsub giữa các extension và app khác. Đã chọn một ảnh riêng ("A → Ă": ô xanh chữ A, ô cam chữ Ă, hai mũi tên xám) làm icon.

## What Changes

- Thêm bộ icon PNG nền trong suốt, làm từ ảnh nguồn, theo **bộ trộn**:
  - Cỡ 48 và 128 (trang `chrome://extensions`, hộp thoại cài đặt): ảnh nguyên gốc, có hai mũi tên xám.
  - Cỡ 16 và 32 (thanh công cụ Chrome): ảnh đã bỏ hai mũi tên xám. Ở cỡ này mũi tên chỉ còn là vệt mờ, nhất là trên thanh công cụ tối.
- Khai báo bộ icon trong `manifest.json`, ở cả `icons` lẫn `action.default_icon`.
- Thay ô chữ "Vi" ở header popup bằng icon bản bỏ mũi tên.
- Lưu ảnh nguồn và cách tạo lại PNG trong repo, để sau này đổi ảnh thì tạo lại được bộ icon giống hệt.

### Ngoài phạm vi

- Không đổi tên extension ("Vietsub"), mô tả, hay màu giao diện popup và overlay.
- Không vẽ lại hay chỉnh nét ảnh. Chỉ tách nền, cắt vuông, bỏ mũi tên và thu nhỏ.
- Không thêm icon cho cửa sổ hộp nổi (Document PiP), favicon hay nút Vietsub trên player.
- Không đổi icon theo trạng thái (badge, icon xám khi server không chạy).
- Không làm phiên bản icon riêng cho giao diện tối.

## Capabilities

### New Capabilities
- `extension-branding`: hình ảnh nhận diện của extension trên giao diện Chrome và trong popup (icon trên thanh công cụ và trang quản lý extension, icon ở header popup).

### Modified Capabilities
(không có)

## Impact

- `extension/manifest.json`: thêm `icons` và `action.default_icon`.
- `extension/icons/` (mới): PNG 16/32/48/128, bản 64px cho header popup, ảnh nguồn và script tạo lại.
- `extension/popup.html`: header thay `<span class="app-icon">Vi</span>` bằng ảnh icon, bỏ CSS gradient của `.app-icon`.
- `extension/tests/`: thêm test kiểm tra manifest khai báo đủ cỡ icon, file tồn tại, đúng kích thước, có kênh alpha.
- `extension/README.md`: ghi cách tạo lại icon.
- Công cụ: ImageMagick (`magick`, đã cài bằng Homebrew) chỉ cần khi tạo lại icon, không phải dependency lúc chạy. Server không bị ảnh hưởng.
