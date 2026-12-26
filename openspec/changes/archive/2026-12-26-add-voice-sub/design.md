# Design

## Context

Xem `proposal.md` (Why) và `specs/voice-sub/spec.md`. Những điều đã xác minh ngày 2026-12-23:

- **API Google thật:** `POST https://texttospeech.googleapis.com/v1/text:synthesize`, header `X-Goog-Api-Key`, giọng
  `vi-VN-Chirp3-HD-Achernar`, `LINEAR16` 24 kHz mono chạy được với API key thường. Có một lần gọi quá 60 giây. Cùng câu đọc hai
  lần lệch khoảng 9% thời lượng, nên thời lượng phải đo từ file thật.
- **Ogg Opus thật (task 1.1, đo 2026-12-24):** `OGG_OPUS` với Achernar chạy được, Opus 48 kHz mono, khoảng 4 KB mỗi giây.
  5 câu (47–108 ký tự, đọc 2,4–6,2 giây) gọi 3 luồng: mỗi câu chờ 0,61–1,27 giây, tổng 2,16 giây, không câu nào phải thử lại. Nghe thử:
  đạt. Chromium đọc được thời lượng hữu hạn của cả 5 file, khớp `ffprobe`.
- **Lỗi thật khi key sai:** HTTP 400, `status` là `INVALID_ARGUMENT`, `details` có `ErrorInfo` với `reason` `API_KEY_INVALID`, giống nhau ở
  `voices` và `text:synthesize`; code phân loại đúng `invalid_key`.
- **Chưa xác minh bằng API thật:** `SERVICE_DISABLED`, `BILLING_DISABLED`, key giới hạn sang API khác (chưa có dự án hay key để thử), hạn mức
  request mỗi phút.
- **Player YouTube thật (Playwright):** đặt `video.volume` trực tiếp không đổi thanh âm lượng, `getVolume()` hay
  `yt-player-volume`; YouTube chỉ ghi đè `video.volume` khi người dùng đổi âm lượng. `video.pause()`/`play()` từ script được
  player nhận đúng trạng thái. `Audio` có `preservesPitch = true` và phát được Ogg Opus.
- **Dữ liệu 17 video trong cache:** ghép `vi` của các cue cùng câu trùng hoàn toàn `translation.json`. Mô phỏng D157 với thời
  lượng ước theo số ký tự (hồi quy từ 42 câu của spike): video dừng tổng 0–3 giây mỗi video, trễ tối đa 1 giây.
- **Timer nền:** Chrome miễn giới hạn timer cho trang đang phát tiếng nghe được và vài giây sau đó
  ([Chrome 57](https://developer.chrome.com/blog/background_tabs), [Chrome 88](https://developer.chrome.com/blog/timer-throttling-in-chrome-88)).
  Tài liệu cũ, phải đo lại (task 5.2).
- Vòng vẽ overlay dùng `requestAnimationFrame`, không chạy khi tab ẩn, nên voice sub không dùng vòng này được.

## Goals / Non-Goals

**Goals:** nghe được liên tục khi tab ẩn; không trả tiền hai lần cho cùng một câu; mọi đường thoát (tắt, đổi video, lỗi, quảng
cáo) đều trả lại âm lượng và trạng thái phát của video.

**Non-Goals:** khớp môi, khớp từng cue; chọn giọng; giữ bộ đệm giọng qua lần tải lại trang (server đã cache).

## Decisions

### D153. Đơn vị đọc là câu, chữ lấy từ `cues.json`
Server ghép `vi` của các cue cùng `sid`; extension lấy đầu câu từ `sentenceStarts` sẵn có. Đọc cả câu cho ngữ điệu tự nhiên và ít
request hơn. `_with_sentence_ids` trong `api.py` tách thành hàm dùng chung để cache cũ thiếu `sid` cũng chạy; vẫn không có `sid`
thì bấm nút hiện thông báo cần làm mới phụ đề.

Bỏ nhãn người nói theo hướng chắc mới bỏ, vì đọc thừa một nhãn đỡ hại hơn mất lời nói. Chỉ xét chỗ một
lượt nói có thể bắt đầu: đầu câu, sau tiếng động, dấu kết câu hoặc gạch ngang.
- "TÊN:" viết hoa toàn bộ: bỏ khi có từ hai từ trở lên, hoặc một từ từ 5 chữ cái. "SAMI:" giữ lại vì giống "API:"; từ viết tắt không có
  nguyên âm ("HTTP API:") và các cụm như "LƯU Ý:" cũng giữ.
- "(Tên)": bỏ khi là 1–3 từ đều viết hoa chữ đầu và có hai chữ cái liền nhau, nên "(A)" giữ lại.
- Ngoặc vuông: bỏ khi có hai chữ cái liền nhau và không dính vào từ đứng trước; "[i]", "DP[i-1][j]" là lời nói.

Đo trên 17 video trong cache (5.042 câu): bỏ 167 nhãn "TÊN:", còn sót 6 nhãn nằm giữa mệnh đề.
- *Phương án khác:* bỏ mọi chuỗi viết hoa trước dấu hai chấm và mọi ngoặc. Mất lời nói như "API: giao diện lập trình". Bị loại.
- *Phương án khác:* đọc theo cue. Câu bị ngắt giữa chừng, ngữ điệu sai. Bị loại.
- *Phương án khác:* đọc `translation.json`. File này bị làm rỗng rồi ghi dần khi job dịch lại đang chạy, có thể lệch với phụ đề đang hiện. Bị loại.

### D154. Tạo từng câu khi cần, endpoint đồng bộ
`POST /subs/{video_id}/voice` body `{sid}` (cấm trường lạ) trả
`{sid, mime, audio, cached, usage: {chars, cost_usd}}`; `audio` là base64, hoặc `null` khi câu không có lời. Lỗi trả
`{error, message}` như `/lookup`. Body không nhận chữ, nên endpoint không thể bị dùng để đọc văn bản tuỳ ý bằng tiền của người dùng.
Extension giữ cửa sổ 60 giây tới, tối đa 3 request song song.
- *Phương án khác:* job tạo cả video. Phải chờ và trả đủ tiền kể cả khi bỏ dở. Bị loại.
- *Phương án khác:* trả nhị phân `audio/ogg`. Message từ service worker tới content script là JSON nên vẫn phải đổi base64, lại
  phải có đường báo lỗi riêng. Bị loại.

Endpoint dùng `require_extension_origin` (D125). Chrome gửi `Origin: chrome-extension://<id>` cho **POST** từ service worker, không
gửi cho GET/PUT/DELETE; request vẫn kèm `X-Vietsub-Extension` như mọi request khác. `test_extension_contract.py` thêm thao tác
`getVoice` để kiểm request thật của `api.js` (task 3.1).

### D155. Cache và lượng dùng nằm ngoài pipeline
File: `<cache_dir>/<video_id>/voice/<sha256(phiên bản | giọng | định dạng | chữ)>.ogg`, ghi nguyên tử. Lượng dùng:
`voice/usage.json` (`{chars}`), cộng sau mỗi lần gọi thành công. Chi phí tính lúc trả lời từ `pricing.yaml`, mục mới
`speech: {google/chirp3-hd: 30.0}` (USD mỗi 1 triệu ký tự). Khoá theo hash để request trùng chờ nhau; khoá riêng cho `usage.json`.
Không thêm vào `STEPS`, nên `stale_from` không đổi; R2 và thư mục xuất có danh sách file cố định nên không lấy file giọng.
- *Phương án khác:* ghi vào `meta.json`. Job dịch cũng ghi file này, hai bên sẽ ghi đè nhau. Bị loại; đổi lại dashboard chưa có
  chi phí voice sub.
- *Phương án khác:* đặt tên file theo `sid`. Dịch lại sẽ đọc nhầm giọng cũ. Bị loại.

### D156. Định dạng Ogg Opus
Xin `OGG_OPUS` từ Google. WAV 24 kHz tốn 48 KB mỗi giây, tức khoảng 200 MB cho video 80 phút. Ogg Opus đo được
khoảng 4 KB mỗi giây, tức khoảng 20 MB (task 1.1). Nếu sau này Google bỏ định dạng này thì xin `LINEAR16` rồi nén bằng `ffmpeg` (đã là
phụ thuộc); spec và API không đổi.
- *Phương án khác:* MP3. Lớn hơn ở cùng chất lượng và thêm khoảng lặng đầu/cuối. Chỉ là phương án sau `ffmpeg`.

### D157. Bắt kịp bằng `playbackRate` của trình duyệt
Lúc bắt đầu câu ở thời điểm video `t`, với `d` là thời lượng file và `next` là đầu câu có lời kế tiếp:
`k = clamp(d / (next − t), 1, 1.3)`, `audio.playbackRate = video.playbackRate × k`. Mọi đại lượng tính theo thời gian video nên đúng ở
mọi tốc độ phát. Khi `t ≥ next + 1` mà câu chưa xong thì dừng video tới khi câu xong. Nhờ vậy mỗi câu bắt đầu trễ không quá 1
giây cộng độ trễ sự kiện; câu trễ quá 1,5 giây (người dùng bấm phát lúc chờ, giọng về muộn) bị bỏ qua. Các hằng số nằm một chỗ.
- *Phương án khác:* gọi lại Google với `speakingRate`. Trả tiền hai lần cho một câu, cache phụ thuộc tốc độ, và `1.3` thực tế chỉ
  nhanh khoảng 1,23×. Bị loại.
- *Phương án khác:* Web Audio `AudioBufferSourceNode`. `playbackRate` làm đổi cao độ giọng. Bị loại.

### D158. Module `voice-sub.js` chạy theo sự kiện của video
Phần thuần (chọn câu, tính `k`, quyết định dừng, cửa sổ cần tải) tách khỏi phần điều khiển để test bằng Node với video, audio và
đồng hồ giả. Bộ điều khiển có một hàm `tick()` gọi từ `timeupdate`, `play`, `pause`, `seeking`, `seeked`, `ratechange`, `ended` của
giọng, và một `setTimeout` đặt đúng mốc kế tiếp (đầu câu hoặc hạn dừng), vì `timeupdate` chỉ khoảng 4 lần mỗi giây. Giọng phát
bằng `Audio` với blob URL; giữ các câu gần vị trí phát, thu hồi URL của câu ở xa.

Phím S (`playback-shortcuts`) nghe lại câu **giọng đang đọc**, lấy từ `speakingStart()`, vì giọng có thể trễ hơn video tối đa 1 giây hoặc
video đang chờ ở câu sau. A và D vẫn theo vị trí video.
- *Phương án khác:* S luôn theo vị trí video. Nhấn S lúc câu dài đọc trễ thì phần còn lại của câu đó mất. Bị loại.

Dừng để chờ dùng cờ `holding` đặt trước `video.pause()`:
- `pause` khi `holding` là của mình, bỏ qua; `pause` khác là của người dùng, giọng dừng theo (trừ khi video đã hết).
- `play` khi `holding` là của người dùng: bỏ chờ cho câu này.
- Hộp tra từ gọi video qua `content.js`: `isPlaying` trả `true` khi đang chờ; `pause` huỷ chờ và dừng giọng. Không làm vậy thì hộp
  mở lúc đang chờ sẽ không phát tiếp khi đóng, hoặc video tự phát sau lưng hộp.
- *Phương án khác:* `requestAnimationFrame` như overlay. Không chạy khi tab ẩn. Bị loại.
- *Phương án khác:* offscreen document để phát. Thêm quyền, thêm một lớp message, xa thời gian video. Bị loại.

### D159. Giảm tiếng gốc bằng `video.volume`
`base` là âm lượng YouTube đặt. Khi đọc: `video.volume = base × mức`, `audio.volume = base`, `audio.muted = video.muted`. Sự kiện
`volumechange` có giá trị khác giá trị mình vừa đặt nghĩa là YouTube đổi: cập nhật `base` rồi áp lại. Một hàm `release()` duy nhất trả
`base`, bỏ `holding`, dừng giọng; mọi đường thoát đều gọi nó. Cài đặt `voiceDuck` (0–100, mặc định 20) nằm trong `DEFAULT_SETTINGS`
và `previewSettings` như các thanh kéo khác.

Giá trị đặt cho `video.volume` luôn cộng thêm 0,0001 (không nghe được). Không có phần lệch này thì YouTube đặt đúng bằng mức đang giảm sẽ
không nhận ra được: đo trên player thật, hạ âm lượng về 0 thì `video.volume` là 0 mà `muted` vẫn `false`, nên ở mức tiếng gốc 0% giọng
vẫn đọc ở âm lượng cũ.
- *Phương án khác:* `createMediaElementSource` với `GainNode`. Không gỡ ra được sau khi gắn và đụng extension âm thanh khác. Bị loại.
- *Phương án khác:* `player.setVolume()`. Đổi thanh âm lượng và giá trị YouTube lưu. Bị loại.

### D160. Google Cloud là dịch vụ thứ năm
Id `google`, nhãn "Google Cloud", biến `GOOGLE_TTS_API_KEY`; dùng nguyên đường mã hoá, kho key và popup sẵn có. Kiểm tra key bằng
`GET /v1/voices?languageCode=vi-VN`. `classify` đọc `error.details[].reason` của Google: `API_KEY_INVALID` → `invalid_key`;
`SERVICE_DISABLED` → `api_disabled` (lý do mới); `BILLING_DISABLED` → `no_credit`; 403 khác → `invalid_key`; 429 → `rate_limit`.
`API_KEY_INVALID` đã đối chiếu với API thật (task 1.1); hai tên còn lại theo hiểu biết về `google.rpc.ErrorInfo`. `redact` thêm mẫu key `AIza…`.
- *Phương án khác:* service account JSON. Khó nhập qua popup, phải ký JWT, vượt giới hạn kích thước mục của Windows. Bị loại.

Theo bài học trong `CLAUDE.md`, `vietsub serve` cảnh báo một dòng khi không có key ở cả kho key lẫn `.env`.

### D161. Gọi Google: chờ ngắn, thử lại một lần
Mỗi lần gọi chờ tối đa 20 giây, thử lại một lần ngay khi gặp `TransientError` hoặc 5xx; 429 không thử lại. Extension chờ 45 giây. Giọng
đến muộn vô ích, nên không dùng `with_retries` (chờ 5 giây, 15 giây…). Ở extension: lỗi cần người dùng sửa thì tắt ngay; lỗi tạm thời
bỏ câu, ba câu liên tiếp thì tắt. Hết 45 giây ở extension là lỗi tạm thời: `api.js` vẫn trả `kind: "unreachable"` như các request khác
nhưng kèm `code: "timeout"`; không có mã này mới là server không chạy.
- *Phương án khác:* chờ 60 giây như chép lời. Giữ một trong ba chỗ tải trong khi các câu sau tới lượt. Bị loại.

### D162. Tên giọng là hằng số
`VOICE_NAME` nằm trong `voice.py`, không có biến cấu hình, vì chỉ dùng một giọng là Achernar. Tên giọng nằm trong khoá cache nên đổi
sau này không đọc nhầm file cũ.
- *Phương án khác:* `VIETSUB_VOICE_NAME`. Thêm một biến phải ghi tài liệu và kiểm giá trị mà chưa ai cần. Để sau.

### D164. Không đi theo chuyển hướng khi gọi dịch vụ AI
`asr_base.http_request` trả 3xx về như một status thường. Mặc định `urllib` đi theo `Location` và gửi lại mọi header, gồm
`X-Goog-Api-Key` hay `Authorization`, sang host mới. Áp cho mọi dịch vụ gọi qua hàm này (tạo giọng, chép lời, nút "Kiểm tra"); không API nào
trong số đó cần chuyển hướng.
- *Phương án khác:* vẫn đi theo nhưng bỏ header chứa key khi đổi host. Phải biết tên header của từng dịch vụ, và request tới nơi cũng
  không dùng được. Bị loại.

## Risks / Trade-offs

- [Lần gọi quá giờ có thể vẫn bị Google tính tiền mà `usage.json` không ghi] → chi phí ghi là "ước tính"; `docs/api-key.md` hướng dẫn đặt
  cảnh báo ngân sách và giới hạn key chỉ cho Text-to-Speech API.
- [Người dùng kéo mức tiếng gốc về 0%, giữa các câu có đoạn im, tab nền bị giới hạn timer] → `timeupdate` vẫn gọi `tick()`; đo ở task 5.2.
- [Phím media trên bàn phím có thể điều khiển giọng thay vì video] → kiểm ở task 5.1; nếu sai thì sửa design trước khi sửa code.
- [Chrome chặn `audio.play()` khi trang chưa có thao tác] → bật bằng click trên player nên có activation; bị chặn thì tắt kèm thông báo.
- [Bộ điều khiển kẹt lúc `holding`, video đứng im] → chỉ chờ khi giọng đang thực sự phát; có hạn chờ bằng thời lượng còn lại cộng 2 giây.
- [Dịch lại đổi `sid` lúc đang nghe] → mảng cue đổi thì bỏ bộ đệm giọng ở extension và tính lại từ vị trí phát.
- [Nhãn người nói nhận nhầm phần chữ trong ngoặc tròn đầu câu] → quy tắc chặt ở D153; phụ đề vẫn đủ chữ.

## Migration Plan

Không có dữ liệu cần chuyển. Thêm `GOOGLE_TTS_API_KEY=` vào `server/.env.example`, nhập key ở popup, khởi động lại server và tải
lại extension. Quay lại: bỏ change; thư mục `voice/` trong cache không ảnh hưởng gì, xoá lúc nào cũng được.
