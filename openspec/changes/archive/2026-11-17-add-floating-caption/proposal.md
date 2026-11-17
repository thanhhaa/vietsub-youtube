# Proposal

## Why

Phụ đề Vietsub hiện chỉ nằm trong player YouTube. Khi vừa nghe video vừa làm việc ở tab hay app khác (VS Code, Terminal…) thì không còn thấy phụ đề. Chrome Live Caption giải quyết đúng chuyện này bằng một hộp chữ nổi trên mọi cửa sổ. Vietsub cần một hộp tương tự, có bản dịch tiếng Việt và khung thuật ngữ.

## What Changes

- Thêm **hộp phụ đề nổi**: một cửa sổ Document Picture-in-Picture của Chrome, luôn nằm trên mọi cửa sổ và app khác, kể cả khi tab YouTube bị ẩn hoặc người dùng chuyển sang app khác.
- Mở bằng nút "Hộp nổi" mới trên thanh điều khiển player, cạnh nút Vietsub. Bấm lần nữa thì đóng. Nút chỉ hiện khi video có phụ đề và trình duyệt hỗ trợ Document PiP.
- Trong hộp chỉ có câu đang nói, nằm chính giữa hộp (đổi ngày 2026-11-17: thay bản cuộn liên tục như Live Caption, rồi thay bản ba line câu trước/đang nói/sắp nói vì khó đọc khi dùng thật):
  - khoảng lặng giữa hai câu giữ câu vừa nói ở dạng nhạt cho tới câu sau;
  - tua video thì hiện ngay câu tại điểm vừa tua tới.
- Chế độ EN, VI, song ngữ dùng chung cài đặt hiện có. Song ngữ hiện dòng EN nhỏ, nhạt ở trên, dòng VI ở dưới.
- Khung thuật ngữ nằm ở đầu hộp, phía trên câu đang nói, liệt kê thuật ngữ của câu đang phát. Khung theo công tắc "Khung thuật ngữ" hiện có.
- Người dùng tự kéo và đổi cỡ cửa sổ; Chrome tự nhớ vị trí. Hộp không có nút mở rộng/thu gọn.
- Khi hộp nổi đang mở, phụ đề Vietsub trên video tự ẩn. Đóng hộp thì phụ đề hiện lại trên video.
- Trong lúc quảng cáo, hộp ẩn chữ và báo đang có quảng cáo. Chuyển sang video khác trong cùng tab thì hộp chuyển theo video mới. Nếu video mới chưa có phụ đề, hộp báo điều đó.
- Thẻ video trong popup:
  - khi hộp đang mở: hiện trạng thái hộp nổi và nút "Đóng hộp nổi";
  - khi hộp đang đóng: hiện dòng hướng dẫn bấm nút trên player để mở hộp.
  - Popup không mở được hộp, vì Chrome chỉ cho mở cửa sổ PiP khi người dùng thao tác ngay trên trang (xem design).
- Cỡ chữ của hộp theo cài đặt "Cỡ chữ" hiện có. "Độ mờ nền" và "Khoảng cách đáy" không áp dụng cho hộp: cửa sổ hệ điều hành không trong suốt được, và vị trí hộp do người dùng kéo.

## Capabilities

### New Capabilities

- `floating-caption`: hiển thị phụ đề Vietsub trong một hộp nổi trên mọi cửa sổ, ngoài player YouTube. Gồm cách mở/đóng, chỉ hiện câu đang nói, đồng bộ thời gian khi tab bị ẩn, và quan hệ với phụ đề trên video và popup.

### Modified Capabilities

(không có — phụ đề trên video giữ nguyên hành vi khi hộp nổi đóng)

## Impact

- `extension/floating.js` (mới): mở/đóng cửa sổ PiP, dựng DOM và CSS trong cửa sổ, vòng đồng bộ, vẽ câu đang nói.
- `extension/cues.js`: hàm thuần chọn câu hiển thị theo thời điểm phát (câu đang nói, hoặc câu vừa nói trong khoảng lặng), có unit test.
- `extension/content.js`: nút "Hộp nổi" trên player; ẩn overlay khi hộp mở; chuyển vòng đồng bộ sang hộp; thêm trạng thái hộp nổi vào `getStatus`; message `closeFloating`.
- `extension/overlay.css`: kiểu cho nút mới trên player.
- `extension/popup.html`, `extension/popup.js`: dòng trạng thái hộp nổi và nút "Đóng hộp nổi" trong thẻ video.
- `extension/manifest.json`: thêm `floating.js` vào `content_scripts`. Không thêm quyền.
- `extension/README.md`: mục "Hộp phụ đề nổi".
- Không đổi server, API hay định dạng dữ liệu.
- Yêu cầu Chrome 116 trở lên. Trình duyệt không hỗ trợ thì không hiện nút; phụ đề trên video vẫn chạy như cũ.

## Out of scope

- App native macOS. Hộp không viền, chuột bấm xuyên qua hộp, đặt vị trí hộp bằng code: Document PiP không làm được những việc này.
- Tự mở hộp khi mở video, hoặc mở hộp từ popup hay phím tắt toàn cục. Chrome chỉ cho mở khi người dùng thao tác ngay trên trang.
- Bỏ thanh tiêu đề của cửa sổ PiP. Đây là UI của Chrome và hệ điều hành.
- Giữ hộp khi tab YouTube bị đóng hoặc tải lại. Cửa sổ PiP đóng cùng tab.
- Điều khiển video (phát, dừng, tua) từ trong hộp.
- Nền trong suốt cho hộp; dùng "Khoảng cách đáy" và "Độ mờ nền" cho hộp.
- Hộp nổi cho bảng Kiểm tra bản dịch.
