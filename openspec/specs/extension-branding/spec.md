# extension-branding Specification

## Purpose

Giúp người dùng nhận ra extension Vietsub qua một icon riêng, dùng thống nhất trên thanh công cụ Chrome, trang quản lý extension và header popup. Icon không được trông giống icon chữ của bộ gõ tiếng Việt.

## Requirements

### Requirement: Icon riêng trên giao diện Chrome
Extension SHALL khai báo icon riêng ở các cỡ 16, 32, 48 và 128 px, dùng cho cả thanh công cụ Chrome lẫn trang quản lý extension. Chrome MUST NOT phải tự vẽ icon chữ thay thế. Mỗi file icon MUST là PNG vuông, đúng cỡ đã khai báo, nền trong suốt.

#### Scenario: Manifest khai báo đủ cỡ
- **WHEN** đọc `manifest.json` của extension
- **THEN** có icon cho đủ bốn cỡ 16, 32, 48, 128 ở cả phần icon của extension lẫn icon của nút trên thanh công cụ, và mỗi đường dẫn trỏ tới một file PNG có thật, đúng cỡ, có kênh alpha

#### Scenario: Thanh công cụ hiện icon riêng
- **WHEN** nạp extension vào Chrome và ghim nút Vietsub lên thanh công cụ
- **THEN** nút hiện hình hai ô xanh "A" và cam "Ă", không phải ô xám chữ "V" do Chrome tự vẽ

#### Scenario: Trang quản lý extension
- **WHEN** mở `chrome://extensions`
- **THEN** thẻ Vietsub hiện icon hai ô "A" và "Ă" kèm hai mũi tên xám

#### Scenario: Nền trong suốt trên thanh công cụ tối
- **WHEN** Chrome dùng giao diện tối và nút Vietsub đang ghim
- **THEN** quanh hai ô màu không có viền hay nền trắng

### Requirement: Icon gọn ở cỡ nhỏ
Ở cỡ 16 và 32 px, icon SHALL chỉ gồm hai ô "A" và "Ă", không có hai mũi tên xám, để vẫn đọc rõ trên thanh công cụ sáng và tối. Ở cỡ 48 và 128 px, icon SHALL giữ nguyên ảnh gốc gồm cả hai mũi tên.

#### Scenario: Cỡ nhỏ không có mũi tên
- **WHEN** xem file icon cỡ 16 và 32 px
- **THEN** không có pixel xám của mũi tên, chỉ có hai ô xanh và cam

#### Scenario: Cỡ lớn giữ mũi tên
- **WHEN** xem file icon cỡ 48 và 128 px
- **THEN** thấy cả hai ô và hai mũi tên xám như ảnh gốc

### Requirement: Icon ở header popup
Header popup SHALL hiện icon của extension, bản không có mũi tên, ở vị trí và kích thước của ô chữ "Vi" trước đây (28 × 28 px), cạnh tên "Vietsub". Icon MUST nét trên màn hình mật độ 2x. Header MUST NOT còn ô chữ "Vi".

#### Scenario: Mở popup
- **WHEN** người dùng bấm nút Vietsub trên thanh công cụ để mở popup
- **THEN** header hiện icon hai ô "A" và "Ă" bên trái tên "Vietsub", không có ô chữ "Vi"

#### Scenario: Màn hình Retina
- **WHEN** mở popup trên màn hình mật độ 2x
- **THEN** icon ở header không bị nhoè
