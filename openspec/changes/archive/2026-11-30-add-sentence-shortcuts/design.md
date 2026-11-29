# Design

## Context

- Phụ đề trên trang là danh sách cue `{id?, start, end, en, vi}` (`state.cues` trong `content.js`), tìm cue theo thời gian bằng
  `lastStartedIndex`/`findCueIndex` (`cues.js`). Cue **không** mang thông tin câu: `build_cues` (`resegment.py`) chia mỗi
  `Sentence` thành 1..n cue rồi đánh `id` liên tục, ranh giới câu mất khi ghi `cues.json`.
- Câu của pipeline (`sentences.json`) kết thúc ở dấu câu **hoặc** khi quá `sentence_max_words`/`sentence_max_seconds`, nên
  suy ranh giới câu từ dấu chấm trong cue không khớp hoàn toàn với câu của pipeline.
- Phụ đề nạp tay: `.srt` (ghép EN/VI bằng `mergeTracks`, cue có thể là lát cắt của hai track) hoặc `cues.json`
  (`parseCuesJson` hiện bỏ mọi trường ngoài `start/end/en/vi`).
- Bắt phím hiện có: Esc của hộp tra từ (`content.js`, capture trên `document`), Esc của bảng Kiểm tra và chặn lan phím gõ
  trong bảng (`panel.js`, nghe trên phần tử bảng — pha bubble).
- Phím tắt mặc định của YouTube không gồm A, S, D (J/K/L, ←/→, Space, F, M, T, I, C, 0–9, `,`/`.`, `<`/`>`, Shift+N/P…).
- Thay đổi không có endpoint mới, không dựa vào header do trình duyệt đặt; `GET /subs` chỉ thêm trường trong phản hồi.

## Goals / Non-Goals

**Goals:**
- A/S/D tua theo câu đúng ranh giới câu của pipeline, kể cả video dịch trước change này, không làm video nào thành "phụ đề
  cũ".
- Logic chọn câu đích là hàm thuần, test được bằng `node --test`; bộ nghe phím test được bằng sự kiện giả.

**Non-Goals:**
- Không có cấu hình phím, không có phím trong cửa sổ hộp nổi, không lặp câu (xem proposal — Ngoài phạm vi).

## Decisions

### D130 — Chọn A/S/D, không chặn phím nào của YouTube
A = câu trước, S = nghe lại câu hiện tại, D = câu sau; YouTube không gán ba phím này nên không cần chặn hay thay hành vi
của YouTube. Phím đã xử lý thì gọi `preventDefault()` + `stopImmediatePropagation()` để không phím nào khác (của trang
hoặc YouTube nếu sau này gán) chạy chồng.
- *Đã cân nhắc:* J/K/L (lộ trình cũ) — trùng lùi/tới 10 s và dừng/phát của YouTube, phải chặn có điều kiện và người dùng mất
  phím quen. ←/→ thay tua 5 s khi Vietsub bật — cũng phải chặn phím của YouTube. Shift+←/→ — không trùng nhưng hai tay,
  khó bấm. Chọn A/S/D (2026-11-28).

### D131 — Số thứ tự câu `sid` trong cue, do server ghi
`Cue` có thêm `sid: int | None` (không ghi khi `None`, như cách `_OptionalWords` bỏ `words`). `build_cues` gán
`sid = sentence.id` cho mọi cue sinh từ câu đó. Không tăng `STEP_VERSIONS["cues"]`: cache cũ vẫn tươi, chỉ thiếu `sid`.
- *Đã cân nhắc:* chỉ suy câu ở extension từ dấu chấm — sai với câu pipeline cắt vì quá dài (gộp hai câu thành một bước) và
  với viết tắt cuối cue. Tăng phiên bản bước `cues` để mọi video sinh lại `sid` — làm mọi video thành phụ đề cũ, phải bấm
  "Làm mới" từng video. Thêm endpoint riêng trả ranh giới câu — thêm request, thêm test hợp đồng, không cần thiết.

### D132 — `GET /subs` bổ sung `sid` cho cache cũ, chỉ trong phản hồi
Khi `cues.json` có cue thiếu `sid` và `sentences.json` đọc được, `GET /subs` gán `sid` cho từng cue = `id` của câu cuối
cùng có `start ≤ cue.start + 0.001` (câu sắp theo `start`). Đúng vì `build_cues` đặt `start` của cue đầu mỗi câu
`= max(s.start, prev_end) ≥ s.start` và các cue của một câu nằm trước câu sau. Không ghi lại `cues.json` (giống
`stale_from`, D75); lỗi đọc `sentences.json` thì trả cue như cũ, extension dùng cách suy ở D134.
- *Đã cân nhắc:* ghi `sid` vào `cues.json` khi đọc — `GET` không nên sửa cache, và đổi byte `cues.json` mà không qua
  pipeline. Lệnh CLI chuyển đổi một lần — thêm việc cho người dùng, video đồng bộ R2 vẫn cũ.

### D133 — Nhóm câu và câu đích là hàm thuần trong `cues.js`
`sentenceStarts(cues)` trả mảng chỉ số cue mở đầu mỗi câu (theo `sid` nếu mọi cue có `sid`, ngược lại theo D134);
`sentenceTarget(cues, starts, t, key)` trả thời điểm cần tua hoặc `null`:
- câu hiện tại = nhóm chứa `lastStartedIndex(cues, t + 0.05)`; dung sai 0,05 s để khi trình duyệt tua tới hơi sớm hơn
  `start` (vd. 11,999 thay vì 12,0) thì lần nhấn A kế tiếp vẫn coi đang ở câu đích, không lặp lại cùng một câu;
- `S` → đầu câu hiện tại; `A` → nếu `t − đầu câu hiện tại > 3` giây thì đầu câu hiện tại, ngược lại đầu câu trước (đang ở
  câu đầu thì đầu câu đầu) — xem D137; `D` → đầu câu sau (câu cuối → `null`);
- trước cue đầu: `D` → đầu câu đầu, `A`/`S` → `null`.
Nhóm câu được tính lại khi `state.cues` đổi (lưu theo tham chiếu mảng), không tính mỗi lần nhấn.
- *Đã cân nhắc:* đặt logic trong `content.js` — không test được vì IIFE gắn DOM thật. Nhớ "câu vừa tua tới" trong 1–2 s thay
  cho dung sai — thêm trạng thái theo thời gian, khó test hơn mà lợi ích như nhau.

### D137 — A kiểu nút "Previous": quá 3 giây thì về đầu câu hiện tại
Thử trên Chrome thật (2026-11-30, video 29RNfxge9ws): ở 1:32, giữa một câu dài 12 giây bắt đầu ở 1:24, A về đầu câu trước
ở 1:17 — lùi 15 giây, quá xa chỗ đang nghe. Chọn hành vi như nút "Previous" của trình phát nhạc: `t` đã quá đầu
câu hiện tại hơn `PREV_RESTART = 3` giây thì A về đầu câu hiện tại, không thì về đầu câu trước. Dùng `t` thật (không cộng
dung sai 0,05 s) để so ngưỡng; ngay sau khi tua `t − đầu câu ≈ 0` hoặc âm vài ms nên nhấn A liên tiếp vẫn lùi từng câu.
Trong khoảng lặng dài sau câu, A (đã quá 3 giây) về đầu câu vừa nói, giống S.
- *Đã cân nhắc:* giữ A luôn về câu trước (dùng S để nghe lại) — lùi quá xa với câu dài, khó dùng. A lùi theo
  cue khi câu dài — trái yêu cầu "đơn vị là câu hoàn chỉnh", khó đoán A dừng ở đâu.

### D134 — Suy ranh giới câu khi không có `sid`
Cue `i+1` mở câu mới khi chữ của cue `i` (EN; rỗng thì VI) sau khi bỏ khoảng trắng và dấu đóng `" ' ” ’ ) ]` tận cùng bằng
`.`, `?`, `!` hoặc `…`, **hoặc** `cues[i+1].start - cues[i].end ≥ 2` giây. Cue liền nhau có cùng chữ EN (lát cắt do
`mergeTracks` tạo khi chỉ track VI đổi) không bao giờ bị tách giữa chừng ngoài hai điều kiện trên.
- *Đã cân nhắc:* chỉ dựa khoảng lặng — nhiều người nói liền, câu bị gộp dài. Dùng `ABBREVIATIONS` như server để tránh
  "Dr." — thêm danh sách trùng lặp ở JS cho trường hợp hiếm; sai thì chỉ tách thừa một bước.

### D135 — `parseCuesJson` giữ `sid` khi hợp lệ toàn bộ
Giữ `sid` nếu mọi cue được nhận có `sid` là số nguyên dương và không giảm theo thứ tự thời gian; ngược lại bỏ `sid` ở mọi
cue (trộn hai cách xác định câu trong một video gây bước nhảy khó đoán). `planSrtApply`/`splitTrack` không đổi: `.srt` không
có `sid`.
- *Đã cân nhắc:* giữ `sid` của từng cue riêng lẻ — nhóm câu nửa theo `sid` nửa theo dấu câu. Bỏ `sid` như mọi trường khác —
  `cues.json` mới mất ranh giới câu chính xác.

### D136 — Bộ nghe phím: module `shortcuts.js`, capture trên `window`
Module mới `extension/shortcuts.js` (`self.VietsubShortcuts.create({getVideo, getCues, isActive, isBlocked})` trả
`{onKeyDown}`), nạp trước `content.js` trong `manifest.json`. `content.js` gắn `window.addEventListener("keydown",
onKeyDown, true)` — pha capture trên `window` chạy trước mọi bộ nghe của YouTube và của bảng Kiểm tra. Thứ tự kiểm tra:
1. `e.code` không phải `KeyA`/`KeyS`/`KeyD`, hoặc có `ctrlKey`/`metaKey`/`altKey`/`shiftKey`, hoặc `e.isComposing` /
   `e.keyCode === 229` (bộ gõ tiếng Việt đang ghép chữ — Telex dùng `s` làm dấu sắc) → bỏ qua, không đụng sự kiện.
2. `isBlocked(e)`: hộp tra từ đang mở; trong `e.composedPath()` có `input`, `textarea`, `select`, phần tử
   `isContentEditable`, phần tử bảng Kiểm tra hoặc hộp tra từ → bỏ qua.
3. `isActive()` = `subsVisible()` của `content.js` (Vietsub bật, kể cả hộp nổi đang mở hoặc đang "Làm mới" từ trạng thái
   bật) và không đang chiếu quảng cáo (`SEL.adShowingClass`) → không thì bỏ qua.
4. `e.repeat` (giữ phím) → chặn sự kiện nhưng không tua, tránh hàng chục lần tua mỗi giây.
5. Tính đích (D133); `null` thì bỏ qua; có đích thì `video.currentTime = đích`, `video.play().catch(() => {})`,
   `preventDefault()` + `stopImmediatePropagation()`.
Tua bằng `video.currentTime` như bảng Kiểm tra (`panel.js`) đang làm; vòng `requestAnimationFrame` tự vẽ cue mới.
- *Đã cân nhắc:* `e.key` thay `e.code` — Caps Lock cho `"A"`, bộ gõ có thể đổi `key`; `code` theo vị trí phím, đủ cho
  một người dùng bàn phím QWERTY. Nghe trên `document` — vẫn chạy sau bộ nghe capture của YouTube trên `window` nếu có. Gọi
  API player của YouTube (`seekTo`) — cần chạy trong main world, phức tạp hơn mà `currentTime` đã đủ.

## Risks / Trade-offs

- [Trình duyệt tua lệch vài ms trước `start`] → dung sai 0,05 s (D133); test với `t = start - 0.01`.
- [YouTube sau này gán A/S/D] → bộ nghe capture trên `window` + `stopImmediatePropagation` vẫn thắng; kiểm lại khi thử
  trên Chrome thật.
- [`sentences.json` của cache cũ lệch `cues.json` (sửa tay `cues.json`)] → `sid` theo thời gian vẫn ra nhóm liền mạch,
  sai nhất chỉ là ranh giới câu lệch; sửa tay thì xoá `sid`/xuất lại.
- [Focus trong iframe (chat trực tiếp, bình luận nhúng)] → phím không tới trang chính nên không bị bắt; đúng ý.
- [Video dài 80 phút ~1.500 cue] → nhóm câu tính một lần mỗi lần `state.cues` đổi, O(n); mỗi lần nhấn tìm nhị phân.

## Migration Plan

- Không chạy lại pipeline. Video cũ có `sid` qua `GET /subs` (D132); video dịch/dịch lại/làm mới sau change có `sid` trong
  `cues.json`. Bản xuất `cues.json` mới có `sid`; extension cũ đọc file mới vẫn được (bỏ trường lạ).
- Rollback: gỡ bộ nghe phím; trường `sid` thừa trong `cues.json` vô hại với code cũ (`Cue` có `extra="ignore"`).
