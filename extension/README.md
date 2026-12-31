# Vietsub — Chrome extension

Hiển thị phụ đề tiếng Việt từ server vietsub chạy local lên player YouTube (design D15). Bấm một từ trên dòng tiếng
Anh để tra nghĩa, nghe phát âm và lưu vào glossary riêng của bạn; khung thuật ngữ trên video hiện các từ đã lưu.

## Cài đặt

1. Chạy server: `cd server && uv run vietsub serve` (xem `server/README.md`). Tra từ và tab **Dịch vụ AI** cần
   `VIETSUB_EXTENSION_ID=<ID của extension>` trong `server/.env` (ID xem ở `chrome://extensions`; tab Dịch vụ AI
   hiện đúng dòng cần thêm khi thiếu).
2. Chrome → `chrome://extensions` → bật **Developer mode** → **Load unpacked** → chọn thư mục `extension/`.
3. Mở một video YouTube: nút **Vietsub** nằm bên phải thanh điều khiển của player.

Server chạy cổng khác `8765` (`VIETSUB_PORT`) → bấm biểu tượng extension, mở khu **Server**, sửa thành
`http://127.0.0.1:<cổng>` rồi **Lưu**. Chỉ nhận địa chỉ trên máy này (`127.0.0.1` / `localhost`).

Máy không chạy server: dùng [Nạp file phụ đề thủ công](#nạp-file-phụ-đề-thủ-công).

## Popup

Bấm biểu tượng extension. Popup rộng 760px, có ba tab ở header (nhớ tab mở lần trước):

- **Phụ đề**: hai cột, cột trái là **thẻ video**, **File phụ đề** và **Server**, cột phải là **Hiển thị**,
  **Vị trí và nền** và **Voice sub** (công tắc, segmented control, thanh kéo kiểu macOS; tự theo chế độ sáng/tối của hệ điều hành).
- **Glossary**: các từ bạn đã lưu (xem [Glossary của bạn](#glossary-của-bạn)).
- **Dịch vụ AI**: key của OpenAI, Deepgram, Rev.ai, AssemblyAI, Google Cloud, dịch vụ chép lời thử đầu tiên và cài đặt
  tra từ (xem [Dịch vụ AI](#dịch-vụ-ai)).

Nút **⟳ Tải lại trang** nằm ở header, trước các tab, và chỉ hiện khi trang video được mở trước lúc extension được
cài hoặc tải lại (trang chưa có content script).

### Thẻ video

Trạng thái của video trong tab đang mở — đúng như nút Vietsub trên player đang thể hiện (popup hỏi content
script mỗi giây, nên tiến độ dịch tự cập nhật khi popup đang mở).

| Dòng | Nội dung |
|---|---|
| Trạng thái | Đang kiểm tra / Chưa có phụ đề / Đang xử lý — 42% (kèm bước: lấy transcript, dịch…) / Đang bật / Đang tắt / Lỗi / Không kết nối được server (kèm lệnh khởi động server) |
| Video | ID video |
| Nguồn | nơi lấy phụ đề + số cue: **Server local** (server vietsub trên máy này), **File .srt** (nạp tay, kèm tên file EN/VI) hoặc **File cues.json** (nạp tay, kèm tên file) |
| Voice sub | chỉ khi đã bật [Voice sub](#voice-sub) trên video này: Đang chuẩn bị / Đang bật / Đã tắt, kèm số ký tự đã tạo giọng và chi phí ước tính của video, vd. "Đang bật · 12.345 ký tự · ≈ $0.37". Phát từ [file giọng](#file-giọng-việt) thì chỉ có trạng thái, vì không tốn phí |

| Nút | Khi nào | Tác dụng |
|---|---|---|
| **Tắt** / **Bật** | video đã có phụ đề | như bấm nút Vietsub trên player; popup không có nút dịch — dịch video vẫn bắt đầu từ nút trên player |
| **Kiểm tra** (kèm "n mục cần xem") | phụ đề từ server local | mở bảng Kiểm tra bản dịch trên trang |
| **Tải cues.json** | phụ đề từ server local | lưu `cues.json` của video vào thư mục tải về (`<video_id>.cues.json`) để nạp ở dòng **Đầy đủ** trên máy khác |
| **Tạo file giọng Việt** | phụ đề từ server local | tạo một file giọng đọc trọn video để nghe trên máy không chạy server; hiện chi phí và chờ xác nhận trước, xem [File giọng Việt](#file-giọng-việt) |
| **Làm mới** (kèm dòng "⚠ Phụ đề tạo bằng phiên bản cũ (từ bước …) — làm mới có thể tốn phí.") | phụ đề từ server local được tạo bằng phiên bản cũ (server trả `stale_from`) | bấm là đồng ý chi phí: server chạy lại từ bước đã cũ (bước Ghép câu trở đi thường chỉ tốn phí dịch lại, không chép lời lại). Trong lúc chạy, thẻ và nút Vietsub hiện tiến độ, phụ đề cũ vẫn hiện trên video; xong thì phụ đề mới thay vào, không cần tải lại trang. Lỗi (vd. API key hết hạn) → thẻ ghi "Làm mới thất bại: …", phụ đề cũ giữ nguyên. Phụ đề nạp tay không bao giờ có dòng này |
| **Đóng hộp nổi** | hộp phụ đề nổi đang mở (thẻ ghi "Hộp nổi: đang mở") | đóng hộp, phụ đề hiện lại trên video. Khi hộp đóng, thẻ chỉ có dòng hướng dẫn bấm nút **Hộp nổi** trên player — popup không mở được hộp (xem [Hộp phụ đề nổi](#hộp-phụ-đề-nổi)) |

Ngoài trang xem video, thẻ chỉ có dòng nhắc mở một video YouTube (không có khối File phụ đề); các tuỳ chọn hiển thị
vẫn dùng được.

### File phụ đề

Nằm ngay dưới thẻ video, gồm hai dòng **Tiếng Anh** / **Tiếng Việt** (file `.srt`), chữ "hoặc", rồi dòng **Đầy đủ**
(file `cues.json`) — xem [Nạp file phụ đề thủ công](#nạp-file-phụ-đề-thủ-công). Dòng cuối **Giọng Việt** nhận file giọng đọc
trọn video, dùng cùng lúc được với mọi file phụ đề — xem [File giọng Việt](#file-giọng-việt).

### Server

Địa chỉ server và kết quả kiểm tra kết nối. Đã kết nối thì khu này thu gọn (bấm để mở); không kết nối được thì
tự mở kèm lệnh khởi động server. Khi đã kết nối, khu này có thêm dòng **Thư mục xuất** (nơi server ghi `en.srt`, `vi.srt`,
`cues.json` theo `<video_id>/`, hoặc "tắt"; rê chuột để xem đường dẫn đầy đủ).

## Nạp file phụ đề thủ công

Xem phụ đề Vietsub khi **không có server**, bằng một trong hai nguồn:

- **`cues.json`** (dòng **Đầy đủ**, nên dùng): có cả phụ đề EN và VI trong một file. Lấy trên máy có server
  bằng một trong hai cách, không cần mở `~/.vietsub` (thư mục ẩn):
  - **Thư mục xuất** `~/Documents/Vietsub/<video_id>/cues.json` (đổi bằng `VIETSUB_EXPORT_DIR` trong `server/.env`,
    xem [server/README](../server/README.md)) — server tự ghi mỗi lần dịch xong/sửa. Đặt thư mục này trong Google
    Drive/OneDrive thì máy kia có sẵn file;
  - nút **Tải cues.json** trên thẻ video (khi phụ đề lấy từ server local) → file `<video_id>.cues.json` vào thư mục
    tải về.

  Mang file sang máy kia (USB, AirDrop, Drive…) rồi nạp trên đúng video `<video_id>` (tên file không quan trọng).
- **`en.srt` / `vi.srt`** (dòng **Tiếng Anh** / **Tiếng Việt**): cùng thư mục xuất, hoặc file `.srt` từ nguồn khác.

Mỗi video chỉ dùng **một** nguồn: áp dụng `cues.json` thì thay hoàn toàn cặp `.srt` đang dùng, và ngược lại.

1. Mở video trên YouTube → popup. Khối **FILE PHỤ ĐỀ** nằm ngay dưới thẻ video.
2. Dòng **Tiếng Anh** / **Tiếng Việt**: bấm **Chọn file…**. Nạp một hoặc cả hai đều được. Mỗi dòng hiện tên file, nhãn
   **chưa áp dụng**, số cue, khoảng thời gian và chữ của cue đầu (chữ lỗi font nghĩa là file không phải UTF-8; rê chuột
   để xem 2 dòng đầu), hoặc lỗi nếu file không đọc được. Nút **×** bỏ riêng file đó.

   Hoặc dòng **Đầy đủ**: chọn `cues.json`. Dòng hiện tên file, nhãn **chưa áp dụng**, số cue (kèm số cue hỏng bị bỏ
   qua nếu có). File không phải `cues.json`, hoặc `cues.json` của video khác (dòng báo ID video của
   file), bị từ chối và không vào bản nháp. Khi đã chọn `cues.json`, file `.srt` đang chọn bị bỏ và hai dòng `.srt`
   bị khoá; bấm **×** ở dòng **Đầy đủ** (hoặc **Bỏ chọn**) để chọn lại `.srt`.
3. **Áp dụng** → phụ đề hiện ngay trên video, không phải tải lại trang. **Bỏ chọn** → bỏ các file đã chọn, phụ đề
   không đổi.

- **Popup đóng giữa chừng không mất file:** file chọn xong được lưu ngay (bản nháp, khoá `srtDraft` trong
  `chrome.storage.local`). Mở lại popup trên cùng video thì file vẫn ở đó với nhãn **chưa áp dụng**. Chỉ giữ một bản
  nháp: chọn file cho video khác thì bản nháp cũ bị thay. (Huỷ hộp chọn file có thể làm popup đóng — chỉ cần mở lại.)
- **Đổi riêng một file:** video đang dùng `en.srt` + `vi.srt` (nhãn **đang dùng**), chọn file VI mới rồi **Áp dụng**
  thì EN vẫn giữ từ `en.srt`.
- **Thay `cues.json` bằng `.srt`:** video đang dùng `cues.json`, chọn file `.srt` thì popup báo áp dụng sẽ thay
  `cues.json`. Áp dụng `vi.srt` thì chỉ còn dòng VI (không giữ EN từ `cues.json`).
- Không nhận kéo thả vào popup (bấm sang Finder/Explorer là popup đóng).

- Đọc được: UTF-8 (có/không BOM), xuống dòng `\n` hoặc `\r\n`, mili giây sau `,` hoặc `.`, cue nhiều dòng; thẻ
  `<i>`, `<b>`, `<font>`, `{\an8}` bị bỏ. Khối hỏng bị bỏ qua (dòng file báo số khối bỏ qua).
- Hai file có ranh giới cue khác nhau vẫn ghép đúng: tại mỗi thời điểm, dòng EN là cue EN đang chạy, dòng VI là cue
  VI đang chạy. Chỉ nạp một file thì chỉ có một dòng.
- Lưu theo ID video trong `chrome.storage.local` của máy đang dùng, còn sau khi tải lại trang và mở lại Chrome.
- **Ưu tiên hơn server:** video đã nạp tay luôn dùng bản nạp tay, kể cả khi server đang chạy và có phụ đề, cho tới
  khi bấm **Gỡ file**. Thẻ video ghi nguồn **File .srt** hoặc **File cues.json**. Video khác không bị ảnh hưởng.
- **Khung thuật ngữ và tra từ** dùng glossary của trình duyệt đang mở, giống phụ đề từ server: có dòng EN (từ
  `en.srt` hoặc `cues.json`) là bấm từ được. Glossary không đi theo file phụ đề; máy kia có glossary riêng. Tra nghĩa
  mới cần server chạy trên máy đó; "Phát âm" và từ đã lưu thì không cần.
- Phụ đề nạp tay **không có bảng Kiểm tra** (không có vạch mép phải, popup không có nút Kiểm tra). Chế độ hiển thị,
  cỡ chữ, vị trí, độ mờ nền vẫn áp dụng.
- **Hạn mức:** khoảng 10 MB cho toàn bộ phụ đề nạp tay (~20 video dài 80 phút). Hết chỗ thì khối File phụ đề báo lỗi (rê chuột lên thông báo để xem
  các video đang lưu), file đã chọn và phụ đề hiện tại giữ nguyên; mở từng video đó → popup → **Gỡ file** để giải phóng.
- **Gỡ:** popup → **Gỡ file** trên video đó (gỡ cả `.srt` lẫn `cues.json`). Phụ đề quay về theo server (server không chạy thì nút Vietsub báo không
  kết nối được). Gỡ toàn bộ: gỡ cài đặt extension, hoặc chạy `chrome.storage.local.clear()` trong DevTools của
  service worker (xoá cả địa chỉ server đã lưu).

## Trạng thái nút

| Nhãn | Ý nghĩa | Bấm |
|---|---|---|
| `Vietsub…` | đang kiểm tra | — |
| `Vietsub +` | chưa có phụ đề | tạo job dịch |
| `Vietsub 42%` + vạch vàng | đang xử lý (di chuột xem bước) | xem tiến độ |
| `Vietsub` + vạch đỏ | đang bật | tắt |
| `Vietsub` mờ | đang tắt | bật |
| `Vietsub !` | lỗi (di chuột xem chi tiết) | thử lại |
| `Vietsub ✕` | không kết nối được server | hiện hướng dẫn + thử lại |

## Tuỳ chọn hiển thị

Trong popup, khu **Hiển thị**. Mọi tuỳ chọn lưu trong `chrome.storage.sync` (nhớ qua các lần mở trình duyệt) và áp
ngay lên mọi tab YouTube, không phải tải lại trang.

| Tuỳ chọn | Giá trị | Mặc định |
|---|---|---|
| Chế độ | `EN` / `VI` / `Song ngữ` | Song ngữ |
| Tiếng Việt ở trên (nút ⇅ cạnh chế độ) | bật/tắt (chỉ có tác dụng ở chế độ Song ngữ; chỉ đổi vị trí, dòng ở trên luôn nhỏ, nhạt hơn) | tắt |
| Cỡ chữ | 75–200% | 100% |
| Khung thuật ngữ (từ trong glossary của bạn có trong câu đang phát) | bật/tắt | bật |
| Ẩn phụ đề gốc của YouTube | bật/tắt | bật |
| **Khoảng cách đáy** | 2–40% chiều cao player | 4% |
| **Độ mờ nền** | 0% (không nền) – 100% (nền đặc), bước 5 | 75% |
| **Âm lượng tiếng gốc khi đọc** (khu **Voice sub**) | 0% (tắt hẳn tiếng gốc) – 100% âm lượng YouTube, bước 5 | 20% |

- **Khoảng cách đáy** đo từ đáy player tới đáy vùng phụ đề, theo % chiều cao player, nên vị trí tương đối giữ nguyên ở
  chế độ mặc định, chế độ rạp và toàn màn hình. Khung thuật ngữ luôn nằm ngay phía trên vùng phụ đề.
- Khi thanh điều khiển của YouTube **đang hiện**, phụ đề không xuống thấp hơn 13% chiều cao (tối thiểu 64px) để không bị
  thanh điều khiển che; khi thanh ẩn, phụ đề về đúng khoảng cách đã chọn. Với mặc định 4%, vị trí giống hệt trước khi có
  thanh kéo.
- **Độ mờ nền** áp cho nền sau chữ phụ đề và khung thuật ngữ; màu chữ không đổi. Hộp thông báo (lỗi, server không chạy)
  luôn có nền đặc.
- **Âm lượng tiếng gốc khi đọc** chỉ có tác dụng trong lúc [Voice sub](#voice-sub) đang đọc một câu.
- Kéo thanh trượt thì overlay (hoặc tiếng gốc) đổi ngay trong lúc kéo: popup gửi giá trị thẳng tới trang video, chưa ghi gì. Chỉ khi
  thả tay (hoặc nhả phím mũi tên) mới ghi `storage.sync` một lần, vì `storage.sync` chỉ cho 120 lần ghi/phút. Nếu
  vẫn vượt hạn mức, popup thử ghi lại mỗi 5 giây trong lúc còn mở.

## Hộp phụ đề nổi

Một cửa sổ nhỏ nền đen, luôn nằm trên mọi cửa sổ và app khác (VS Code, Terminal…), hiện phụ đề Vietsub như Chrome Live
Caption. Dùng khi vừa nghe video vừa làm việc khác: tab YouTube bị ẩn hay Chrome bị thu nhỏ thì chữ vẫn chạy theo
video. Cần **Chrome 116** trở lên (Document Picture-in-Picture); trình duyệt không hỗ trợ thì không có nút, phụ đề trên
video vẫn như cũ.

- **Mở / đóng:** nút **Hộp nổi** trên thanh điều khiển player, ngay sau nút Vietsub (chỉ có khi video đã có phụ đề).
  Bấm lần nữa để đóng (nút có vạch đỏ khi hộp đang mở). Cũng đóng được bằng nút đóng của chính cửa sổ, hoặc nút
  **Đóng hộp nổi** trong popup. Popup **không mở** được hộp: Chrome chỉ cho mở cửa sổ này khi bấm ngay trên trang.
- **Khi hộp mở, phụ đề và khung thuật ngữ trên video ẩn đi**; đóng hộp thì hiện lại tại câu đang phát. Tuỳ chọn ẩn
  phụ đề gốc của YouTube vẫn giữ tác dụng.
- **Chỉ hiện câu đang nói**, nằm chính giữa hộp (cả ngang lẫn dọc, kéo hộp to nhỏ vẫn ở giữa). Giữa hai câu (khoảng lặng) hộp giữ câu vừa nói ở dạng nhạt cho tới câu sau.
  Tua tới đâu hộp hiện ngay câu ở đó.
- **Khung thuật ngữ** ở đầu hộp (viền vàng), phía trên câu đang nói, liệt kê các từ trong glossary của bạn có trong
  câu đó, mỗi dòng `Từ /IPA/ (từ loại): Nghĩa` (từ in đậm).
- Kéo để di chuyển, kéo mép để đổi cỡ như cửa sổ thường; Chrome nhớ vị trí cho lần mở sau.
- **Theo trạng thái video:** đang có quảng cáo → "Đang chiếu quảng cáo — phụ đề tạm ẩn"; tắt Vietsub → "Phụ đề
  Vietsub đang tắt"; chuyển sang video khác trong cùng tab → hộp theo video mới (video chưa có phụ đề thì báo "Video
  này chưa có phụ đề Vietsub"; rời trang xem video thì báo "Không có video đang phát").

| Tuỳ chọn (popup) | Áp dụng cho hộp nổi? |
|---|---|
| Chế độ `EN` / `VI` / `Song ngữ` | có — song ngữ hiện từng cặp: dòng EN nhỏ, nhạt ở trên, dòng VI ở dưới (bật **Tiếng Việt ở trên** thì đổi vị trí; dòng ở trên vẫn nhỏ, nhạt) |
| Cỡ chữ | có — 100% là chữ 20px trong hộp (không co giãn theo player) |
| Khung thuật ngữ | có |
| Ẩn phụ đề gốc của YouTube | không liên quan tới hộp — vẫn áp cho player |
| Khoảng cách đáy, Độ mờ nền | **không** — vị trí hộp do bạn kéo; cửa sổ hệ điều hành không trong suốt được, nền luôn đen đặc |

Giới hạn:

- Hộp có **thanh tiêu đề của Chrome** (không bỏ được), khác Live Caption; không bấm xuyên qua hộp được.
- Hộp **đóng theo tab YouTube**: đóng tab hoặc tải lại trang là hộp đóng. Mỗi tab có hộp riêng.
- Khi tab YouTube đang ẩn, lúc quảng cáo bắt đầu hộp có thể còn hiện chữ thêm **khoảng 1 giây** (YouTube cập nhật
  trạng thái quảng cáo chậm khi tab ẩn).
- Bật PiP video hoặc miniplayer của YouTube có thể làm Chrome đóng hộp; nút **Hộp nổi** luôn theo đúng trạng thái thật.
- Hộp không điều khiển được video (phát, dừng, tua) — dùng player.

## Voice sub

Nghe bản dịch tiếng Việt thay vì nhìn phụ đề: giọng đọc từng câu, khớp thời gian video. Nghe được cả khi tab YouTube bị
ẩn và khi phụ đề Vietsub đang tắt.

**Cần có:** server đang chạy và phụ đề từ server đó, hoặc một [file giọng Việt](#file-giọng-việt) đã nạp cho video. Đọc từ
server cần thêm key Google Cloud, nhập ở tab **Dịch vụ AI** hoặc đặt `GOOGLE_TTS_API_KEY` trong
`server/.env`. Cách tạo key: [`docs/api-key.md`](../docs/api-key.md#7-key-google-cloud-cho-voice-sub).

- **Bật / tắt:** nút **Voice sub** trên thanh điều khiển player, ngay sau nút Hộp nổi. Mờ là đang tắt, vạch vàng nhấp nháy
  là đang chuẩn bị giọng, vạch đỏ là đang bật. Mở video mới hoặc tải lại trang thì Voice sub **luôn tắt**, chỉ bật khi bạn bấm.
- **Tiếng gốc** giảm còn 20% trong lúc đọc rồi trở lại bình thường ở đoạn không có lời. Chỉnh bằng thanh **Âm lượng tiếng
  gốc khi đọc** trong popup. Giọng đọc theo âm lượng và nút tắt tiếng của YouTube.
- **Câu đọc dài hơn chỗ của nó** được đọc nhanh hơn, tối đa 1,3 lần. Vẫn không kịp thì video **tự dừng ngắn** để chờ đọc
  xong rồi tự phát tiếp; bấm phát nếu không muốn chờ.
- **Tua:** giọng dừng ngay và đọc theo vị trí mới. Tua vào giữa câu thì đọc từ câu kế tiếp; phím **S** đọc lại câu giọng đang đọc
  (khi phụ đề đang bật).
- **Chi phí:** 30 USD mỗi 1 triệu ký tự, Google miễn phí 1 triệu ký tự đầu mỗi tháng. Video 10 phút khoảng 0,30 USD, video
  60–80 phút khoảng 1,65–1,96 USD. Giọng chỉ được tạo cho khoảng 1 phút sắp tới, nên bỏ dở video thì không trả phần chưa
  nghe. Server lưu giọng từng câu, nghe lại không tốn thêm. Số trong thẻ video là ước tính, chưa trừ phần miễn phí.
- **Dữ liệu gửi đi:** chữ tiếng Việt của các câu được đọc được server gửi tới Google Cloud Text-to-Speech. Extension chỉ gửi
  cho server ID video và số thứ tự câu.
- **Phụ đề nạp tay** (`.srt`, `cues.json`) không đọc từ server được: video đó chỉ có nút Voice sub khi đã nạp file giọng.

### File giọng Việt

Một file `.vi.ogg` chứa giọng đọc của cả video. Nạp vào popup thì Voice sub phát từ file: không cần server, không cần key,
không gửi gì đi và không tốn phí, kể cả khi video chưa có phụ đề.

**Tạo và tải, trên máy có server:**

1. Mở video đã dịch → popup → **Tạo file giọng Việt**. Popup hiện số ký tự còn phải đọc và chi phí ước tính; bấm **Tạo** để
   bắt đầu, **Huỷ** thì không có gì được gửi. Câu đã nghe bằng Voice sub không tính phí lại.
2. Chờ tới khi popup báo **Đã có file giọng**. Đóng popup thì server vẫn làm tiếp.
3. Mở dashboard của server (`http://127.0.0.1:8765/dashboard`), bấm link **Giọng** ở hàng của video để tải file.

Điều kiện, chi phí và cách xử lý lỗi: [server/README](../server/README.md#8-file-giọng-việt).

**Nạp, trên máy cần nghe:**

1. Chép file sang máy đó (USB, AirDrop, Drive…). Đổi tên file cũng được, vì ID video nằm trong file.
2. Mở đúng video đó → popup → khối **FILE PHỤ ĐỀ**, dòng **Giọng Việt** → **Chọn file…**. File của video khác, file hỏng hoặc
   file không do vietsub tạo thì bị từ chối kèm lý do.
3. Bấm **Áp dụng**. Nút **Voice sub** hiện ngay trên player, không phải tải lại trang; bấm nút để nghe. Có thể chọn
   `cues.json` cùng lúc để vừa nghe vừa có phụ đề.

**Thay hoặc gỡ:** **Đổi file…** để thay, **×** ở dòng **Giọng Việt** để gỡ. Giọng đang đọc thì dừng, tiếng gốc trở lại bình
thường, phụ đề không đổi. **Gỡ file** ở cuối khối chỉ gỡ phụ đề.

Khác với đọc từ server:

- Đã nạp file thì Voice sub **luôn phát từ file**, kể cả khi server đang chạy. Gỡ file để quay về đọc từ server. Dịch lại video
  thì file không tự đổi theo: tạo, tải và nạp lại.
- Video **không dừng chờ** giọng. Ở đoạn nói dày, giọng có thể trễ tới khoảng 2 giây so với phụ đề.
- Tua vào giữa câu thì nghe tiếp từ giữa câu đó. Phím **S** đưa về đầu câu đang nghe, và vẫn cần phụ đề đang bật.
- Tiếng gốc trở lại bình thường ở khoảng lặng dài hơn 1,5 giây.
- File nặng khoảng 14 MB mỗi giờ video, lưu trong trình duyệt này, không tính vào hạn mức của phụ đề nạp tay. Chrome có thể dọn
  khi máy gần hết chỗ; lúc đó Voice sub báo cần nạp lại, nên giữ file gốc.

## Phím tắt

Khi phụ đề Vietsub đang bật trên trang xem video (kể cả khi hộp phụ đề nổi đang mở), ba phím tua theo **câu** thay vì
theo giây:

| Phím | Tác dụng |
|---|---|
| **A** | như nút "Previous" của trình phát nhạc: đã nghe câu hiện tại quá 3 giây thì về đầu câu hiện tại, chưa quá 3 giây thì về đầu câu trước (nhấn A liên tiếp lùi từng câu; đang ở câu đầu thì về đầu câu đầu) |
| **S** | về đầu câu hiện tại — nghe lại câu đang nói, hoặc câu vừa nói nếu đang ở khoảng lặng; [Voice sub](#voice-sub) đang đọc thì về đầu câu giọng đang đọc |
| **D** | sang đầu câu sau (đang ở câu cuối thì không làm gì) |

- Một bước là một câu hoàn chỉnh: câu dài chia thành nhiều dòng phụ đề vẫn chỉ là một bước. Phụ đề từ server dùng ranh
  giới câu của server (cả video dịch trước khi có phím tắt). Phụ đề nạp tay: `cues.json` mới xuất có số thứ tự câu
  (`sid`) thì theo đó; `.srt` hoặc `cues.json` cũ thì câu kết thúc ở dấu `.` `?` `!` `…` hoặc trước khoảng lặng từ 2 giây.
- Sau khi tua, video luôn phát (kể cả đang dừng) và phát tiếp bình thường, không tự dừng ở cuối câu. Giữ phím không
  tua liên tục.
- Phím **không** có tác dụng (trang và YouTube nhận phím như bình thường) khi: Vietsub tắt hoặc video chưa có phụ đề;
  hộp tra từ đang mở; đang gõ trong ô nhập (ô tìm kiếm, ô bình luận…) hoặc bảng Kiểm tra; bộ gõ tiếng Việt đang ghép
  chữ; có kèm Ctrl, ⌘, Alt hoặc Shift; đang chiếu quảng cáo; focus đang ở cửa sổ hộp nổi.
- Không đổi phím nào của YouTube: J/K/L, ←/→, Space, F, M… vẫn như mặc định (YouTube không dùng A, S, D).

## Tra từ trên phụ đề

Mỗi từ trên dòng **tiếng Anh** của phụ đề bấm được (overlay trên video; chưa hỗ trợ trong hộp nổi).

- **Chọn:** bấm một từ, hoặc nhấn giữ rồi kéo qua nhiều từ liền nhau để chọn một cụm ("gradient descent").
- **Hộp tra từ** mở ngay trên phụ đề và **dừng video** nếu đang phát. Đóng bằng **×**, **Esc** hoặc bấm ra ngoài;
  video phát tiếp nếu trước đó đang phát.
- Từ **chưa có** trong glossary:
  - **Dịch nghĩa**: tra một lần, chưa lưu. Kết quả có dạng `Từ /IPA/ (từ loại): Nghĩa`, nghĩa theo ngữ cảnh của câu
    đang xem.
  - **Thêm vào glossary**: lưu. Nếu vừa bấm Dịch nghĩa thì lưu luôn kết quả đó, không tra lại.
- Từ **đã có**: hộp hiện ngay mục đã lưu (không gửi request nào) và nút **Tra lại** (tra lại rồi ghi đè).
- **Phát âm** đọc từ bằng giọng tiếng Anh (Anh, `en-GB`) có sẵn trên máy, qua `speechSynthesis` của Chrome. Chỉ dùng
  giọng chạy trên máy, không gửi chữ đi đâu, không cần server. Máy chưa có giọng tiếng Anh thì hộp báo cần cài thêm
  giọng trong cài đặt hệ thống.
- Tra từ gọi `POST /lookup` của server local; server dùng key OpenAI đã lưu ở tab **Dịch vụ AI**. Extension không giữ
  key. Server tắt, chưa có key, key sai, hết quota… đều hiện thông báo tiếng Việt trong hộp, và glossary không đổi.

## Glossary của bạn

Các từ đã thêm từ hộp tra từ, lưu trong `chrome.storage.local` của trình duyệt này (khoá `glossary:en-vi`), giữ được
sau khi tải lại trang hay mở lại Chrome. Server không giữ bản nào. Gỡ cài đặt extension thì mất glossary.

- **Khung thuật ngữ** (góc trái phía trên phụ đề, và đầu hộp nổi) hiện các từ trong glossary có trong câu đang phát,
  mỗi dòng `Từ /IPA/ (từ loại): Nghĩa`. Chữ cái đầu được viết hoa, trừ khi từ đã có chữ hoa sẵn ("AI", "iPhone").
  So khớp nguyên từ, không phân biệt hoa thường, nhận cả số nhiều.
- Thêm, tra lại hay xoá một từ thì khung cập nhật ngay trên mọi tab YouTube, không cần tải lại trang.
- Tab **Glossary** của popup: danh sách mới nhất trước, ô **Lọc theo chữ…**, nút xoá từng mục. Không thêm tay ở đây.
- Tối đa 5.000 mục. Vượt mức thì mục lâu không cập nhật nhất bị gỡ, và tab Glossary báo đã gỡ.

## Dịch vụ AI

Tab **Dịch vụ AI** của popup.

- **Key**: mỗi dịch vụ một hàng (OpenAI cho dịch, tra từ và Whisper; Deepgram, Rev.ai, AssemblyAI cho chép lời;
  Google Cloud cho Voice sub).
  - **Lưu** mã hoá key ngay trong popup rồi gửi tới server local; server cất vào kho key của hệ điều hành
    (macOS Keychain, Windows Credential Manager, Secret Service hoặc KWallet). Ô nhập được xoá trắng ngay, hàng chỉ
    hiện dạng che (6 ký tự đầu + `****`). Extension không lưu và không xem lại được key.
  - **Kiểm tra** nhờ server gọi thử dịch vụ.
  - **Xoá** gỡ key khỏi kho key. Key đặt trong `server/.env` vẫn dùng được nhưng không có nút Xoá.
  - Máy chạy server không có kho key (vd. Linux chưa cài Secret Service): tab nêu cách khắc phục và khoá nút **Lưu**;
    **Kiểm tra** vẫn dùng được với key trong `server/.env`.
- **Chép lời**: chọn dịch vụ thử đầu tiên cho video không có phụ đề tác giả, hoặc **Mặc định của server**. Các dịch vụ còn
  lại vẫn dự phòng, dòng **Thứ tự thử** hiện thứ tự đang dùng.
  - Danh sách chỉ gồm dịch vụ có trong `VIETSUB_TRANSCRIBE_PROVIDERS` của server. Dịch vụ chưa có key hiện "chưa có key"
    và không chọn được; lưu key ở hàng tương ứng (Whisper dùng key OpenAI) thì chọn được ngay.
  - Xoá key của dịch vụ đang chọn thì lựa chọn vẫn giữ, tab báo dịch vụ kế tiếp có key sẽ được dùng.
  - Lựa chọn lưu ở server (`PUT /transcriber`), không lưu trong extension; có hiệu lực từ video xử lý sau đó, không cần
    khởi động lại server. Video đã chép lời giữ nguyên. Không lưu được thì ô chọn về giá trị cũ kèm lý do.
  - Server bản cũ chưa hỗ trợ thì nhóm này ẩn đi.
- **Tra từ**: ngôn ngữ đích (hiện có tiếng Việt) và model (để trống là dùng model mặc định của server).
- Server tắt thì tab báo cần chạy server, khoá mọi nút và ô chọn dịch vụ chép lời. Server từ chối extension (thiếu hoặc sai
  `VIETSUB_EXTENSION_ID`) thì tab hiện đúng dòng cần thêm vào `server/.env`.

## Bảng "Kiểm tra bản dịch"

Video có phụ đề từ server local có một vạch nhỏ ở **mép phải** trang (vàng: còn vấn đề, xanh: không có).
Rê chuột vào hiện nút tròn **VI** kèm số mục cần xem; bấm để mở bảng. Cũng mở được từ popup (thẻ video → nút
**Kiểm tra**). Đóng bằng **×** hoặc **Esc**. Bảng không hiện ở chế độ toàn màn hình, và không có với phụ đề nạp tay.

- Tab **Câu (n)** và **Đã bỏ qua (n)**; chip lọc theo loại vấn đề: Từ tiếng Anh, Chữ ngôn ngữ khác, Mất nhãn người
  nói, Độ dài bất thường.
- Mọi số đếm (tiêu đề, badge, tab, chip, popup) tính theo **câu**: một câu còn vấn đề tính là 1, dù có nhiều cụm
  tiếng Anh hay nhiều lý do.
- Mỗi câu: mốc thời gian (bấm để tua video tới câu đó), câu EN, câu VI có tô sáng phần bị báo, lý do.
- Danh sách tính lại theo danh sách cho phép và mục đã bỏ qua hiện hành mỗi lần mở — **$0**.
- Muốn biết nghĩa một từ tiếng Anh thì [bấm từ đó trên phụ đề](#tra-từ-trên-phụ-đề); bảng Kiểm tra không còn thao
  tác glossary.

### Quy ước Accept

Không thao tác nào gửi request ghi hoặc tốn phí khi chưa bấm **Accept**. Bấm một nút thao tác chỉ mở **thanh xác
nhận** ở đáy bảng (nêu thao tác, phạm vi, chi phí ước tính); **Huỷ** thì không có gì xảy ra.

| Nút | Thao tác | Chi phí |
|---|---|---|
| **Dịch lại câu này** / chọn nhiều câu (hoặc **Chọn tất cả (k)**: mọi câu đang hiện theo bộ lọc, vd. bấm chip "Từ tiếng Anh" rồi chọn tất cả) → **Dịch lại k câu** (**Bỏ chọn** để xoá lựa chọn) | dịch lại các câu đã chọn (job, hiện tiến độ; xong thì hiện chi phí thực) | **tốn phí** (ước tính ~2× chi phí dịch trung bình mỗi câu) |
| **Bỏ qua** / **Khôi phục** | ẩn/hiện lại một vấn đề cho riêng video này | $0 |
| **Luôn cho phép** (vấn đề "Từ tiếng Anh") | không báo từ tiếng Anh này cho mọi video (`~/.vietsub/english_allowlist.yaml`); lần dịch sau từ đó được giữ nguyên tiếng Anh, trừ hư từ một chữ như "of", "the" | $0 |

Sau khi dịch lại, phụ đề tự tải lại, không phải tải lại trang.
Trong khi video đang có job (dịch, dịch lại), server từ chối thao tác ghi — bảng báo "Video đang có job chưa xong".

## Cấu trúc

- `api.js` — nơi duy nhất gọi server (kèm header `X-Vietsub-Extension`); `getSubs` đi qua danh sách nguồn đọc: file
  nạp tay (`.srt` hoặc `cues.json`) → server local.
- `background.js` — service worker, chuyển message của content script/popup cho `api.js`; `lookup.js` — tra từ
  (`lookupWord`, `saveLookup`) trong service worker, đổi lỗi thành thông báo tiếng Việt.
- `content.js` + `overlay.css` — nút Vietsub, nút Hộp nổi và nút Voice sub, overlay, chọn từ trên dòng EN, khung thuật ngữ;
  `selectors.js` — mọi selector YouTube.
- `word-lookup.js` — hộp tra từ (dừng/phát video, nút Dịch nghĩa / Thêm vào glossary / Tra lại / Phát âm);
  `speak.js` — phát âm bằng `speechSynthesis`, chỉ giọng chạy trên máy.
- `glossary-store.js` — glossary trong `chrome.storage.local` (thêm/cập nhật, xoá, giới hạn 5.000 mục) và dạng dòng
  `Từ /IPA/ (từ loại): Nghĩa` dùng chung cho overlay, hộp nổi và popup; `langs.js` — cặp ngôn ngữ, giọng đọc.
- `floating.js` — hộp phụ đề nổi (cửa sổ Document Picture-in-Picture): DOM và CSS trong cửa sổ, vòng đồng bộ bằng
  `requestAnimationFrame` của cửa sổ đó; đọc trạng thái phụ đề từ `content.js` mỗi khung hình.
- `voice-file.js` — file giọng Việt: đọc và kiểm file, kho IndexedDB (chỉ popup và service worker dùng), chuyển file sang trang
  theo từng mảnh; `popup-voice.js` — dòng **Giọng Việt** và phần tạo file trong popup.
- `voice-track.js` — Voice sub phát từ file giọng theo video, và chọn giữa phát từ file với đọc từ server; `voice-duck.js` —
  giảm rồi trả âm lượng tiếng gốc, dùng chung với `voice-sub.js`.
- `voice-sub.js` — Voice sub từ server: chọn câu, tải giọng quanh chỗ đang phát, đọc khớp thời gian video, giảm tiếng gốc.
- `cues.js` — hàm thuần (binary search, chọn câu hiển thị cho hộp nổi `captionWindow`, nhóm câu và câu đích cho A/S/D, tách từ trên dòng EN, so khớp
  từ trong glossary, cài đặt, ID video, tên bước job, đọc `.srt` và `cues.json`, ghép track EN/VI).
- `shortcuts.js` — phím tắt A/S/D (bộ nghe `keydown` capture trên `window`, điều kiện bắt phím; câu đích tính bằng
  `sentenceStarts`/`sentenceTarget` của `cues.js`).
- `review.js` — hàm thuần của bảng Kiểm tra (mô tả vấn đề, tô sáng, chi phí, đếm); `panel.js` — bảng Kiểm tra trong
  Shadow DOM.
- `popup.html/js` — ba tab (`popup-tabs.js`); tab Phụ đề: thẻ video của tab đang mở (hỏi content script), khối File phụ
  đề (bản nháp `srtDraft`, Áp dụng ghi `srt:<id>`), tuỳ chọn hiển thị (`chrome.storage.sync`), địa chỉ server
  (`chrome.storage.local`). `popup-glossary.js` — tab Glossary; `popup-keys.js` + `providers.js` — tab Dịch vụ AI
  (mã hoá key bằng Web Crypto trước khi gửi, chọn dịch vụ chép lời).
- `ui.css` — token màu và thành phần kiểu macOS (nút, công tắc, segmented, thanh kéo) của popup.
- `icons/` — icon của extension (xem mục [Icon](#icon)).

## Icon

Icon làm từ ảnh nguồn `icons/source/icon-source.jpeg` (ô xanh "A", ô cam "Ă", hai mũi tên xám). Các PNG đã được
commit nên không cần bước build. Chỉ chạy lại script khi đổi ảnh nguồn hoặc đổi cách cắt:

```sh
sh extension/icons/build-icons.sh   # cần ImageMagick 7: brew install imagemagick
```

Script tách nền trắng thành trong suốt, cắt vuông chung cho mọi cỡ rồi thu nhỏ. Bộ icon là bộ trộn:

| File | Bản | Dùng ở |
|---|---|---|
| `icon-16.png`, `icon-32.png` | bỏ hai mũi tên | thanh công cụ Chrome (`action.default_icon`), cỡ nhỏ của `icons` |
| `icon-popup-64.png` | bỏ hai mũi tên | header popup (hiện 28 × 28, đủ nét ở màn 2x) |
| `icon-48.png`, `icon-128.png` | nguyên gốc | `chrome://extensions`, hộp thoại cài đặt |

Đổi ảnh nguồn thì kiểm lại các biến ở đầu script (màu mũi tên, độ sai lệch) và dòng `alpha:` script in ra: góc phải
là 0, nền hai ô và hai chữ phải là 1.

## Test

```sh
cd extension && node --test
```
