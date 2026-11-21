# Design

## Context

- `extension/manifest.json` (MV3) chưa có `icons` và `action.default_icon`. Header `extension/popup.html` có `<span class="app-icon">Vi</span>`: CSS `.app-icon` vẽ ô 28 × 28 px, gradient xanh, chữ trắng.
- Ảnh nguồn: JPEG 1024 × 1024, nền trắng (góc khoảng `#fbfbfb`–`#ffffff`), gồm ô xanh "A", ô cam "Ă" và hai mũi tên xám (khoảng `rgb(172,180,193)`). Mũi tên nằm trong khung bao của hai ô, nên bỏ mũi tên không làm đổi khung cắt.
- Chrome không nhận SVG cho icon trong manifest, chỉ nhận PNG. Trên màn Retina, thanh công cụ dùng bản 32 px cho ô 16 pt. Màn 1x mới dùng bản 16 px.
- Extension là JS thuần, không bundler. Test chạy bằng `cd extension && node --test tests/`.
- Máy có ImageMagick 7 (`magick`), không có `rsvg-convert`. Tách nền, bỏ mũi tên và thu nhỏ đã thử trong lúc explore, cho kết quả sạch.

## Goals / Non-Goals

**Goals:**
- Tạo lại bộ icon từ ảnh nguồn được bằng một lệnh, kết quả lần nào cũng như nhau.
- Có test tự động bắt lỗi manifest trỏ sai file, sai cỡ hoặc PNG mất alpha.

**Non-Goals:**
- Không tự động hoá việc tạo icon trong lúc chạy hay lúc test. PNG được commit vào repo.

## Decisions

### D1. Commit PNG đã tạo, kèm ảnh nguồn và script tạo lại
PNG nằm trong `extension/icons/`, ảnh nguồn ở `extension/icons/source/icon-source.jpeg`, script ở `extension/icons/build-icons.sh`. Chrome nạp PNG trực tiếp, không cần bước build.
- *Đã cân nhắc*: chỉ commit PNG, bỏ ảnh nguồn. Như vậy sau này không tạo lại được khi muốn đổi cỡ hay đổi cách cắt.
- *Đã cân nhắc*: để ảnh nguồn ngoài `extension/` (vd. `docs/`). Nhưng gom vào một chỗ dễ tìm hơn, và Chrome bỏ qua file thừa trong thư mục extension. Cái giá là bản extension nạp vào nặng thêm khoảng 220 KB, chấp nhận được với extension dùng cá nhân.

### D2. Tách nền bằng flood fill từ 4 góc, không xoá theo màu trắng toàn ảnh
`magick` loang từ 4 góc với `-fuzz 10%` thành trong suốt, rồi co alpha 1 px (`-morphology Erode Disk:1`) để bỏ quầng sáng ở mép. Chữ "A" và "Ă" màu trắng nằm trong các ô màu nên không bị loang tới.
- *Đã cân nhắc*: `-transparent white` toàn ảnh. Cách này xoá luôn chữ trắng trong ô.

### D3. Bộ trộn: cỡ nhỏ bỏ mũi tên, cỡ lớn giữ nguyên
- 16, 32 và bản 64 cho popup: bỏ pixel xám của mũi tên (`-fuzz 14% -fill none -opaque` theo màu mũi tên), giữ nguyên khung cắt.
- 48 và 128: ảnh nguyên gốc.
- Hai bản dùng chung một khung cắt vuông (trim rồi đệm thêm 4%), nên khi Chrome đổi giữa các cỡ, hai ô không bị nhảy vị trí.
- *Đã cân nhắc*: một ảnh cho mọi cỡ. Khi đó ở 32 px mũi tên thành vệt xám mờ, gần như mất trên thanh công cụ tối (đã xem trong bảng so sánh lúc explore).
- *Đã cân nhắc*: phóng to hai ô cho đầy khung ở cỡ nhỏ. Như vậy lệch so với cỡ lớn, và vẫn không cứu được dấu trăng của "Ă" ở 16 px.

### D4. Thu nhỏ bằng Lanczos, ghi PNG RGBA
`-filter Lanczos -resize NxN -define png:color-type=6`. Ép kiểu RGBA để ảnh không bị ghi thành bảng màu hay mất kênh alpha.
- *Đã cân nhắc*: dựng lại bằng Chromium headless như các biến thể tự vẽ. Không cần thiết, vì nguồn là ảnh raster chứ không phải SVG.

### D5. Header popup dùng `<img>` bản 64 px bỏ mũi tên
`<img class="app-icon" src="icons/icon-popup-64.png" width="28" height="28" alt="">`. Bỏ gradient, chữ và bóng của `.app-icon`, chỉ giữ cỡ. 64 px cho 28 pt nên vẫn nét ở mật độ 2x.
- *Đã cân nhắc*: dùng lại `icon-32.png`. Ở mật độ 2x ô 28 pt cần 56 px, nên ảnh 32 px bị nhoè.
- *Đã cân nhắc*: `srcset` 32/64. Thêm phức tạp mà không được gì, vì popup chỉ mở trên một máy.

### D6. Test manifest bằng cách đọc header PNG, không thêm dependency
`extension/tests/manifest.test.js` đọc `manifest.json`, kiểm `icons` và `action.default_icon` có đủ khoá `16/32/48/128`, file tồn tại, chữ ký PNG đúng, IHDR có width = height = cỡ khai báo và color type 6 (RGBA). Đọc thêm `popup.html` để kiểm header có `<img>` trỏ tới file có thật và không còn chữ "Vi".
- *Đã cân nhắc*: dùng thư viện đọc ảnh (`pngjs`). Repo extension không có `package.json`/`node_modules`, và đọc 24 byte đầu là đủ.
- Kiểm "cỡ nhỏ không có mũi tên" bằng mắt (bảng so sánh), không viết test tự động: muốn tự động phải giải nén pixel PNG, mà phần này hầu như không bao giờ đổi.

## Risks / Trade-offs

- [Ở 16 px dấu trăng của "Ă" gần như mất, hai ô chỉ còn là hai mảng màu] → Chấp nhận. Trên Retina thanh công cụ dùng bản 32 px. Hai mảng xanh/cam vẫn đủ khác các icon khác.
- [Flood fill có thể ăn vào ô nếu mép ô quá sáng] → `-fuzz 10%` đã thử ổn với ảnh này. Script in ra giá trị alpha ở tâm hai ô để tự kiểm.
- [Đổi ảnh nguồn khác màu mũi tên thì bước bỏ mũi tên sai] → Màu mũi tên là biến ở đầu script, có ghi chú.
- [Nguồn gốc ảnh chưa rõ, có thể cần ghi nguồn nếu tải từ trang icon] → Extension dùng cá nhân, không phát hành. Nếu sau này phát hành thì kiểm lại giấy phép.

## Migration Plan

Nạp lại extension trong `chrome://extensions`, icon mới hiện ngay. Muốn rollback thì revert commit, Chrome quay lại icon chữ tự vẽ. Không có dữ liệu cần chuyển đổi.
