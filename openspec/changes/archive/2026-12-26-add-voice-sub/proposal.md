# Proposal

## Why

Người dùng muốn nghe nội dung video trong lúc làm việc, thay vì phải nhìn phụ đề liên tục. Bản dịch theo câu đã có sẵn
trên server, và thử API thật (2026-12-23) cho thấy giọng Google Chirp 3 HD Achernar đọc tiếng Việt lẫn thuật ngữ tiếng Anh
đủ tốt để nghe lâu.

## What Changes

- Nút **"Voice sub"** trên player, cạnh "Hộp nổi": bật thì bản dịch tiếng Việt được đọc theo từng câu, khớp thời gian video.
  Dùng được cả khi tab ở nền và khi phụ đề đang tắt. Luôn tắt khi mở video mới, nên chỉ tốn phí khi người dùng chủ động bấm.
- **Vừa nghe vừa tạo**: server chỉ tạo giọng cho các câu quanh chỗ đang phát (khoảng 1 phút tới) và lưu cache từng câu.
  Nghe lại không tốn thêm tiền; bỏ dở video thì không trả phần chưa nghe.
- **Câu đọc dài hơn chỗ của nó**: tăng tốc tối đa 1,3×; vẫn trễ quá 1 giây so với câu sau thì dừng video chờ đọc xong.
- **Tiếng gốc** giảm còn 20% trong lúc đọc, chỉnh 0–100% trong popup; trở lại bình thường ở đoạn không có lời.
- **Google Cloud** là dịch vụ thứ năm trong tab "Dịch vụ AI" (key cất ở kho key hoặc `GOOGLE_TTS_API_KEY` trong `server/.env`).
- Popup hiện số ký tự đã tạo giọng và chi phí ước tính của video đang nghe.

## Capabilities

### New Capabilities
- `voice-sub`: đọc bản dịch tiếng Việt theo câu trên trang xem video — bật/tắt, đồng bộ, bắt kịp khi trễ, âm lượng tiếng gốc,
  tạo và cache giọng, chi phí, báo lỗi.

### Modified Capabilities
- `ai-providers`: tab "Dịch vụ AI" có năm dịch vụ thay vì bốn; thêm cách kiểm tra key Google Cloud; test kho key thật phủ
  mọi dịch vụ.
- `youtube-overlay`: yêu cầu "Không lộ khoá API" tính cả Google Cloud.
- `playback-shortcuts`: khi Voice sub đang đọc, phím S nghe lại câu giọng đang đọc.

## Ngoài phạm vi

- Giọng của máy (`speechSynthesis`), giọng khác Achernar, dịch vụ TTS khác, chọn giọng trong popup.
- Phụ đề nạp tay (`.srt`, `cues.json`): không có dữ liệu câu trên server nên không có voice sub.
- Tạo giọng trước cho cả video, xuất file âm thanh, đồng bộ giọng lên Cloudflare R2.
- Tự bật ở video kế tiếp; bật từ popup; phím tắt cho voice sub.
- Dịch lại cho ngắn hơn để vừa thời lượng; nhiều giọng cho nhiều người nói; tách lời khỏi nhạc nền.
- Đưa chi phí voice sub vào `/videos` và dashboard.
- Sửa cách phát âm từng từ (từ điển phiên âm, SSML).

## Impact

- **Server:** module mới `voice.py`; sửa `providers.py`, `key_store.py`, `config.py`, `cost.py`, `pricing.yaml`, `api.py`, `cli.py`.
  Endpoint mới `POST /subs/{video_id}/voice`, chỉ nhận extension. Cache mới `<cache_dir>/<video_id>/voice/`.
- **Extension:** module mới `voice-sub.js`; sửa `manifest.json`, `api.js`, `providers.js`, `cues.js`, `shortcuts.js`, `content.js`, `overlay.css`,
  `popup.html`, `popup.js`. Không thêm quyền, không thêm host.
- **Dữ liệu ra ngoài:** chữ của các câu được đọc gửi tới Google Cloud Text-to-Speech.
- **Chi phí:** 30 USD mỗi 1 triệu ký tự, 1 triệu ký tự đầu miễn phí (trang giá Google, tính theo tháng). Đo trên 17 video trong
  cache: video 10 phút khoảng 0,30 USD, 60–80 phút khoảng 1,65–1,96 USD, gấp 3–10 lần chi phí dịch.
- **Tài liệu:** `README.md`, `server/README.md`, `extension/README.md`, `docs/api-key.md`, `openspec/config.yaml`.
- **Cấu hình:** dòng mới `GOOGLE_TTS_API_KEY=` trong `server/.env.example` (có test bắt buộc).
