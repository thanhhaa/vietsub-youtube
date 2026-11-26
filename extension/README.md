# Vietsub — Chrome extension

Hiển thị phụ đề tiếng Việt từ server vietsub chạy local lên player YouTube (design D15).

## Cài đặt

1. Chạy server: `cd server && uv run vietsub serve` (xem `server/README.md`).
2. Chrome → `chrome://extensions` → bật **Developer mode** → **Load unpacked** → chọn thư mục `extension/`.
3. Mở một video YouTube: nút **Vietsub** nằm bên phải thanh điều khiển của player.

Server chạy cổng khác `8765` (`VIETSUB_PORT`) → bấm biểu tượng extension, mở khu **Server**, sửa thành
`http://127.0.0.1:<cổng>` rồi **Lưu**. Chỉ nhận địa chỉ trên máy này (`127.0.0.1` / `localhost`).

Máy không chạy server: dùng [Nạp file phụ đề thủ công](#nạp-file-phụ-đề-thủ-công).

## Popup

Bấm biểu tượng extension. Popup rộng 760px, hai cột, hiện đủ nội dung không phải cuộn: cột trái là **thẻ video** và
**Server**, cột phải là **Hiển thị** và **Vị trí và nền** (công tắc, segmented control, thanh kéo kiểu macOS; tự theo
chế độ sáng/tối của hệ điều hành).

### Thẻ video

Trạng thái của video trong tab đang mở — đúng như nút Vietsub trên player đang thể hiện (popup hỏi content
script mỗi giây, nên tiến độ dịch tự cập nhật khi popup đang mở).

| Dòng | Nội dung |
|---|---|
| Trạng thái | Đang kiểm tra / Chưa có phụ đề / Đang xử lý — 42% (kèm bước: lấy transcript, dịch…) / Đang bật / Đang tắt / Lỗi / Không kết nối được server (kèm lệnh khởi động server) |
| Video | ID video |
| Nguồn | nơi lấy phụ đề + số cue: **Server local** (server vietsub trên máy này), **File .srt** (nạp tay, kèm tên file EN/VI) hoặc **File cues.json** (nạp tay, kèm tên file) |

| Nút | Khi nào | Tác dụng |
|---|---|---|
| **Tắt** / **Bật** | video đã có phụ đề | như bấm nút Vietsub trên player; popup không có nút dịch — dịch video vẫn bắt đầu từ nút trên player |
| **Kiểm tra** (kèm "n mục cần xem") | phụ đề từ server local | mở bảng Kiểm tra bản dịch trên trang |
| **Tải lại trang** | tab mở trước khi extension được cài/tải lại (chưa có content script) | tải lại trang video |
| **Tải cues.json** | phụ đề từ server local | lưu `cues.json` của video vào thư mục tải về (`<video_id>.cues.json`) để nạp ở dòng **Đầy đủ** trên máy khác |
| **Làm mới** (kèm dòng "⚠ Phụ đề tạo bằng phiên bản cũ (từ bước …) — làm mới có thể tốn phí.") | phụ đề từ server local được tạo bằng phiên bản cũ (server trả `stale_from`) | bấm là đồng ý chi phí: server chạy lại từ bước đã cũ (bước Ghép câu trở đi thường chỉ tốn phí dịch lại, không chép lời lại). Trong lúc chạy, thẻ và nút Vietsub hiện tiến độ, phụ đề cũ vẫn hiện trên video; xong thì phụ đề mới thay vào, không cần tải lại trang. Lỗi (vd. API key hết hạn) → thẻ ghi "Làm mới thất bại: …", phụ đề cũ giữ nguyên. Phụ đề nạp tay không bao giờ có dòng này |
| **Đóng hộp nổi** | hộp phụ đề nổi đang mở (thẻ ghi "Hộp nổi: đang mở") | đóng hộp, phụ đề hiện lại trên video. Khi hộp đóng, thẻ chỉ có dòng hướng dẫn bấm nút **Hộp nổi** trên player — popup không mở được hộp (xem [Hộp phụ đề nổi](#hộp-phụ-đề-nổi)) |

Ngoài trang xem video, thẻ chỉ có dòng nhắc mở một video YouTube (không có khối File phụ đề); các tuỳ chọn hiển thị
vẫn dùng được.

### File phụ đề

Nằm ngay dưới thẻ video, gồm hai dòng **Tiếng Anh** / **Tiếng Việt** (file `.srt`), chữ "hoặc", rồi dòng **Đầy đủ**
(file `cues.json`) — xem [Nạp file phụ đề thủ công](#nạp-file-phụ-đề-thủ-công).

### Server

Địa chỉ server và kết quả kiểm tra kết nối. Đã kết nối thì khu này thu gọn (bấm để mở); không kết nối được thì
tự mở kèm lệnh khởi động server. Khi đã kết nối, khu này có thêm dòng **Thư mục xuất** (nơi server ghi `en.srt`, `vi.srt`,
`cues.json` theo `<video_id>/`, hoặc "tắt"; rê chuột để xem đường dẫn đầy đủ).

## Nạp file phụ đề thủ công

Xem phụ đề Vietsub khi **không có server**, bằng một trong hai nguồn:

- **`cues.json`** (dòng **Đầy đủ**, nên dùng): có cả phụ đề EN, VI **và khung thuật ngữ**. Lấy trên máy có server
  bằng một trong hai cách, không cần mở `~/.vietsub` (thư mục ẩn):
  - **Thư mục xuất** `~/Documents/Vietsub/<video_id>/cues.json` (đổi bằng `VIETSUB_EXPORT_DIR` trong `server/.env`,
    xem [server/README](../server/README.md)) — server tự ghi mỗi lần dịch xong/sửa. Đặt thư mục này trong Google
    Drive/OneDrive thì máy kia có sẵn file;
  - nút **Tải cues.json** trên thẻ video (khi phụ đề lấy từ server local) → file `<video_id>.cues.json` vào thư mục
    tải về.

  Mang file sang máy kia (USB, AirDrop, Drive…) rồi nạp trên đúng video `<video_id>` (tên file không quan trọng).
- **`en.srt` / `vi.srt`** (dòng **Tiếng Anh** / **Tiếng Việt**): cùng thư mục xuất, hoặc file `.srt` từ nguồn khác.
  Không có khung thuật ngữ (file `.srt` không mang glossary).

Mỗi video chỉ dùng **một** nguồn: áp dụng `cues.json` thì thay hoàn toàn cặp `.srt` đang dùng, và ngược lại.

1. Mở video trên YouTube → popup. Khối **FILE PHỤ ĐỀ** nằm ngay dưới thẻ video.
2. Dòng **Tiếng Anh** / **Tiếng Việt**: bấm **Chọn file…**. Nạp một hoặc cả hai đều được. Mỗi dòng hiện tên file, nhãn
   **chưa áp dụng**, số cue, khoảng thời gian và chữ của cue đầu (chữ lỗi font nghĩa là file không phải UTF-8; rê chuột
   để xem 2 dòng đầu), hoặc lỗi nếu file không đọc được. Nút **×** bỏ riêng file đó.

   Hoặc dòng **Đầy đủ**: chọn `cues.json`. Dòng hiện tên file, nhãn **chưa áp dụng**, "n cue · m thuật ngữ" (kèm số
   cue hỏng bị bỏ qua nếu có). File không phải `cues.json`, hoặc `cues.json` của video khác (dòng báo ID video của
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
  `cues.json` và mất khung thuật ngữ. Áp dụng `vi.srt` thì chỉ còn dòng VI (không giữ EN từ `cues.json`).
- Không nhận kéo thả vào popup (bấm sang Finder/Explorer là popup đóng).

- Đọc được: UTF-8 (có/không BOM), xuống dòng `\n` hoặc `\r\n`, mili giây sau `,` hoặc `.`, cue nhiều dòng; thẻ
  `<i>`, `<b>`, `<font>`, `{\an8}` bị bỏ. Khối hỏng bị bỏ qua (dòng file báo số khối bỏ qua).
- Hai file có ranh giới cue khác nhau vẫn ghép đúng: tại mỗi thời điểm, dòng EN là cue EN đang chạy, dòng VI là cue
  VI đang chạy. Chỉ nạp một file thì chỉ có một dòng.
- Lưu theo ID video trong `chrome.storage.local` của máy đang dùng, còn sau khi tải lại trang và mở lại Chrome.
- **Ưu tiên hơn server:** video đã nạp tay luôn dùng bản nạp tay, kể cả khi server đang chạy và có phụ đề, cho tới
  khi bấm **Gỡ file**. Thẻ video ghi nguồn **File .srt** hoặc **File cues.json**. Video khác không bị ảnh hưởng.
- **Khung thuật ngữ** chỉ có với `cues.json` (theo `terms` của từng cue và `glossary` trong file; tắt bằng tuỳ chọn
  khung thuật ngữ như thường), không có với `.srt`. Thuật ngữ là bản chụp lúc copy file: sửa glossary trên máy có
  server không tự cập nhật sang máy kia — copy lại `cues.json` rồi nạp lại.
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
| Khung thuật ngữ | bật/tắt | bật |
| Ẩn phụ đề gốc của YouTube | bật/tắt | bật |
| **Khoảng cách đáy** | 2–40% chiều cao player | 4% |
| **Độ mờ nền** | 0% (không nền) – 100% (nền đặc), bước 5 | 75% |

- **Khoảng cách đáy** đo từ đáy player tới đáy vùng phụ đề, theo % chiều cao player, nên vị trí tương đối giữ nguyên ở
  chế độ mặc định, chế độ rạp và toàn màn hình. Khung thuật ngữ luôn nằm ngay phía trên vùng phụ đề.
- Khi thanh điều khiển của YouTube **đang hiện**, phụ đề không xuống thấp hơn 13% chiều cao (tối thiểu 64px) để không bị
  thanh điều khiển che; khi thanh ẩn, phụ đề về đúng khoảng cách đã chọn. Với mặc định 4%, vị trí giống hệt trước khi có
  thanh kéo.
- **Độ mờ nền** áp cho nền sau chữ phụ đề và khung thuật ngữ; màu chữ không đổi. Hộp thông báo (lỗi, server không chạy)
  luôn có nền đặc.
- Kéo thanh trượt thì overlay đổi ngay trong lúc kéo: popup gửi giá trị thẳng tới trang video, chưa ghi gì. Chỉ khi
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
- **Khung thuật ngữ** ở đầu hộp (viền vàng), phía trên câu đang nói, liệt kê thuật ngữ của câu đó, mỗi dòng
  `thuật ngữ — nghĩa`.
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

## Bảng "Kiểm tra bản dịch"

Video có phụ đề từ server local có một vạch nhỏ ở **mép phải** trang (vàng: còn vấn đề, xanh: không có).
Rê chuột vào hiện nút tròn **VI** kèm số mục cần xem; bấm để mở bảng. Cũng mở được từ popup (thẻ video → nút
**Kiểm tra**). Đóng bằng **×** hoặc **Esc**. Bảng không hiện ở chế độ toàn màn hình, và không có với phụ đề nạp tay.

- Tab **Câu (n)**, **Glossary (n)**, **Đã bỏ qua (n)**; chip lọc theo loại vấn đề: Từ tiếng Anh, Chữ ngôn ngữ khác,
  Mất nhãn người nói, Thiếu thuật ngữ, Độ dài bất thường.
- Mọi số đếm (tiêu đề, badge, tab, chip, popup) tính theo **mục**: một câu hoặc một thuật ngữ còn vấn đề tính là 1,
  dù có nhiều cụm tiếng Anh hay nhiều lý do. Tiêu đề = Câu + Glossary.
- Mỗi câu: mốc thời gian (bấm để tua video tới câu đó), câu EN, câu VI có tô sáng phần bị báo, lý do.
- Danh sách tính lại theo glossary ghi đè, danh sách cho phép và mục đã bỏ qua hiện hành mỗi lần mở — **$0**.
- **Dải cảnh báo xung đột** (dưới header, ở mọi tab): một từ vừa nằm trong danh sách cho phép
  (`english_allowlist.yaml`) vừa có `từ: ~` trong file ghi đè (kể cả dạng số ít/số nhiều, vd. `parameters` /
  `parameter: ~`) — thường do sửa tay. Khi đó danh sách cho phép đang thắng (từ không bị báo). Mỗi xung đột một
  dòng, hai lựa chọn qua Accept: **Giữ luôn dịch** (gỡ khỏi danh sách cho phép) / **Giữ cho phép** (gỡ `từ: ~`).
  Dải không tính vào số mục cần xem. Từ có sẵn của hệ thống (vd. `video`, `internet`) không tính là xung đột.

### Quy ước Accept

Không thao tác nào gửi request ghi hoặc tốn phí khi chưa bấm **Accept**. Bấm một nút thao tác chỉ mở **thanh xác
nhận** ở đáy bảng (nêu thao tác, phạm vi, chi phí ước tính); **Huỷ** thì không có gì xảy ra.

| Nút | Thao tác | Chi phí |
|---|---|---|
| **Dịch lại câu này** / chọn nhiều câu → **Dịch lại k câu** (**Bỏ chọn** để xoá lựa chọn) | dịch lại các câu đã chọn (job, hiện tiến độ; xong thì hiện chi phí thực) | **tốn phí** (ước tính ~2× chi phí dịch trung bình mỗi câu) |
| **Thêm vào glossary** → **Gợi ý nghĩa (tốn phí)** | mô hình gợi ý nghĩa, hiện trong ô sửa được; chưa ghi gì | **tốn phí** (nhỏ) |
| **Thêm vào glossary** → tự gõ nghĩa → **Lưu vào glossary** | ghi `cụm: nghĩa` vào file ghi đè rồi áp lại glossary | $0 |
| **Lưu nghĩa** (tab Glossary) | sửa nghĩa của thuật ngữ trong file ghi đè | $0 |
| **Luôn dịch** / **Loại trừ** | ghi `từ: ~` — không còn là thuật ngữ, luôn dịch sang tiếng Việt (câu đã dịch cần **Dịch lại**) | $0 |
| **Loại trừ thuật ngữ** (mục "Thiếu thuật ngữ") | ghi `thuật ngữ: ~` — bỏ thuật ngữ glossary bị báo nhầm (vd. `Go` khớp động từ "go"); xác nhận nêu số câu đang báo thiếu, mọi câu đó hết báo; nghĩa ghi đè cũ (nếu có) bị thay | $0 |
| **Bỏ qua** / **Khôi phục** | ẩn/hiện lại một vấn đề cho riêng video này | $0 |
| **Luôn cho phép** | không báo từ tiếng Anh này cho mọi video (`~/.vietsub/english_allowlist.yaml`) | $0 |
| **Luôn cho phép** một từ đang có `từ: ~` | xác nhận nêu xung đột; Accept ghi vào danh sách cho phép **và** gỡ mục `từ: ~` (kể cả dạng số ít/số nhiều) khỏi file ghi đè (có `.bak`), rồi áp lại glossary của video đang xem | $0 |
| **Luôn dịch** / **Loại trừ** / **Loại trừ thuật ngữ** một từ đang được cho phép | xác nhận nêu xung đột; Accept ghi `từ: ~` **và** gỡ từ đó khỏi danh sách cho phép (có `.bak`). Từ có sẵn của hệ thống không gỡ được — xác nhận nêu "vẫn không bị báo" | $0 |
| **Giữ luôn dịch** / **Giữ cho phép** (dải cảnh báo xung đột) | như hai dòng trên, cho xung đột đã có sẵn trong file | $0 |

Sau thao tác làm đổi bản dịch hoặc glossary, phụ đề và khung thuật ngữ tự tải lại, không phải tải lại trang.
Trong khi video đang có job (dịch, dịch lại, gợi ý), server từ chối thao tác ghi — bảng báo "Video đang có job chưa xong".
Khi một thao tác ghi cả hai file mà file thứ hai lỗi, file thứ nhất được khôi phục — không file nào bị đổi.

## Cấu trúc

- `api.js` — nơi duy nhất gọi server; `getSubs` đi qua danh sách nguồn đọc: file nạp tay (`.srt` hoặc `cues.json`) → server local.
- `background.js` — service worker, chuyển message của content script/popup cho `api.js`.
- `content.js` + `overlay.css` — nút Vietsub và nút Hộp nổi, overlay, khung thuật ngữ; `selectors.js` — mọi selector YouTube.
- `floating.js` — hộp phụ đề nổi (cửa sổ Document Picture-in-Picture): DOM và CSS trong cửa sổ, vòng đồng bộ bằng
  `requestAnimationFrame` của cửa sổ đó; đọc trạng thái phụ đề từ `content.js` mỗi khung hình.
- `cues.js` — hàm thuần (binary search, chọn câu hiển thị cho hộp nổi `captionWindow`, thuật ngữ, cài đặt, ID video, tên bước job, đọc `.srt` và `cues.json`, ghép track EN/VI).
- `review.js` — hàm thuần của bảng Kiểm tra (mô tả vấn đề, tô sáng, payload, chi phí, đếm, so khớp dạng từ và xung
  đột); `panel.js` — bảng Kiểm tra trong Shadow DOM.
- `popup.html/js` — thẻ video của tab đang mở (hỏi content script), khối File phụ đề (bản nháp `srtDraft`, Áp dụng ghi
  `srt:<id>`), tuỳ chọn hiển thị (`chrome.storage.sync`), địa chỉ server (`chrome.storage.local`).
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
