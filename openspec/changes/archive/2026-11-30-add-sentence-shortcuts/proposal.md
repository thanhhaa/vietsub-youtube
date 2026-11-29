# Proposal

## Why

Khi xem video để học, người dùng thường muốn nghe lại câu vừa nói hoặc lùi một câu. Phím ←/J của YouTube lùi cố định
5/10 s: với người nói nhanh, 10 s có thể là 3–6 câu, nên phải bấm tới bấm lui mới về đúng chỗ. Phụ đề Vietsub đã có ranh
giới câu, nên tua theo câu thay cho tua theo giây là việc làm được ngay, nhỏ và độc lập với các change sau trong lộ trình.

Lộ trình ban đầu dùng J/K/L, nhưng các phím này trùng phím mặc định của YouTube. Chốt (2026-11-28) dùng
**A/S/D**: YouTube không gán ba phím này nên không phải chặn phím nào của YouTube.

## What Changes

- Phím tắt trên trang xem video khi phụ đề Vietsub đang bật: **A** lùi kiểu nút "Previous" của trình phát nhạc — đã vào
  câu hiện tại quá 3 giây thì về đầu câu hiện tại, chưa quá 3 giây thì về đầu câu trước; **S** về đầu câu hiện tại (nghe
  lại câu đang nói, hoặc câu vừa nói nếu đang ở khoảng lặng), **D** sang đầu câu sau. Sau khi tua, video luôn phát (kể cả đang
  dừng) và phát tiếp bình thường, không tự dừng ở cuối câu.
- Đơn vị là **câu hoàn chỉnh**, không phải cue: một câu dài bị chia thành nhiều cue vẫn chỉ là một bước.
- Không bắt phím khi hộp tra từ đang mở, khi đang gõ chữ (ô nhập, ô bình luận, ô tìm kiếm, bảng Kiểm tra, bộ gõ tiếng Việt
  đang ghép chữ), khi có phím bổ trợ (Ctrl/⌘/Alt/Shift), khi đang chiếu quảng cáo, và khi Vietsub tắt hoặc video chưa có
  phụ đề. Các phím khác của YouTube (←/→, J/K/L, Space…) giữ nguyên.
- Server ghi số thứ tự câu (`sid`) vào từng cue của `cues.json`; `GET /subs/{video_id}` bổ sung `sid` cho cache cũ từ
  `sentences.json` mà không làm video cũ thành phụ đề cũ (không đổi phiên bản bước `cues`).
- Phụ đề nạp tay: `cues.json` có `sid` thì giữ `sid`; `.srt` hoặc `cues.json` không có `sid` thì ranh giới câu
  suy ra từ dấu kết thúc câu và khoảng lặng.
- README của extension ghi các phím tắt.

## Capabilities

### New Capabilities
- `playback-shortcuts`: phím tắt bàn phím điều khiển phát video theo phụ đề Vietsub (tua theo câu), điều kiện bắt phím
  và cách xác định ranh giới câu.

### Modified Capabilities
- `subtitle-file-import`: yêu cầu "Đọc file cues.json" — giữ trường `sid` của cue (trước đây mọi trường khác bị bỏ).

## Ngoài phạm vi

- Không đổi phím mặc định của YouTube, không chặn J/K/L hay ←/→.
- Không có tuỳ chọn đổi phím hay bật/tắt phím tắt trong popup.
- Phím tắt khi cửa sổ hộp nổi (Document Picture-in-Picture) đang được focus: chưa làm, chỉ trang YouTube nhận phím.
- Không có chế độ lặp câu (A-B loop) hay tự dừng ở cuối câu.
- Không hiện thông báo/toast khi tua; không đổi giao diện overlay.
- Không đổi cách ghép câu ở server (`segment.py`) và không chạy lại bước nào của pipeline.

## Impact

- `extension/cues.js`: hàm thuần tính nhóm câu từ danh sách cue và câu đích cho A/S/D; `parseCuesJson` giữ `sid`.
- `extension/content.js`: bộ nghe `keydown` và tua video.
- `server/vietsub/models.py` (`Cue.sid`), `server/vietsub/resegment.py` (`build_cues` ghi `sid`),
  `server/vietsub/api.py` (`GET /subs` bổ sung `sid` cho cache cũ).
- Test: `extension/tests/cues.test.js`, test mới cho bộ nghe phím (DOM giả), `server/tests` cho `build_cues` và
  `GET /subs`. Không có endpoint mới, không đổi header — không cần thêm vào `test_extension_contract.py`.
- Tài liệu: `extension/README.md`.
