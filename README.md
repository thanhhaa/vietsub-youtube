# Vietsub

[![CI](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/ci.yml)
[![CodeQL](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/thanhhaa/vietsub-youtube/badge)](https://scorecard.dev/viewer/?uri=github.com/thanhhaa/vietsub-youtube)

Ý nghĩa từng badge: [Kiểm tra bảo mật](#kiểm-tra-bảo-mật).

Tạo phụ đề tiếng Việt chất lượng cao cho video YouTube tiếng Anh (bài giảng công nghệ, giáo dục, nghiên cứu, cả vlog
và nói chuyện đời thường) rồi hiển thị đè lên player YouTube. Bấm một từ tiếng Anh trên phụ đề để **tra nghĩa**, nghe
phát âm và lưu vào **glossary của bạn**; khung thuật ngữ trên video nhắc lại các từ đó mỗi khi chúng xuất hiện.

> Dự án cá nhân, chạy trên máy của chính người dùng. Không có server công cộng; bạn tự dùng API key của mình (OpenAI,
> và tuỳ chọn Deepgram, Rev.ai, AssemblyAI, Google Cloud) và tự trả chi phí gọi API.

## Giới thiệu

Phụ đề tự dịch của YouTube thường dịch ghép chữ thuật ngữ ("gradient descent" → "dốc gradient xuống"), bỏ ý hoặc
ngắt câu sai. Vietsub làm khác:

- **Dịch theo câu có ngữ cảnh**: ghép lại câu tiếng Anh hoàn chỉnh từ transcript rồi mới dịch, dịch sát nội dung
  gốc (không tóm tắt, không thêm hay bỏ ý).
- **Giữ thuật ngữ chuyên ngành bằng tiếng Anh** trong câu tiếng Việt. Mô hình tự chọn danh sách thuật ngữ của từng
  video (bài giảng máy học thường vài chục từ, vlog thường không có từ nào); mọi từ khác được dịch sang tiếng Việt.
- **Tra từ ngay trên video**: bấm một từ hoặc kéo chọn một cụm trên dòng tiếng Anh → nghĩa theo ngữ cảnh câu, IPA
  giọng Anh, từ loại (vd. `Habit /ˈhæb.ɪt/ (n): Thói quen`), nút phát âm bằng giọng có sẵn trên máy.
- **Glossary của bạn** lưu trong trình duyệt, dùng chung cho mọi video. Khung thuật ngữ phía trên phụ đề hiện các từ
  đã lưu ở mọi lần chúng xuất hiện.
- **Voice sub**: nghe bản dịch tiếng Việt đọc theo từng câu, khớp thời gian video, để theo dõi khi không nhìn màn hình
  (xem [Voice sub](#voice-sub)).
- **Kiểm tra bản dịch** bằng code ($0, không gọi model): phát hiện từ tiếng Anh sót lại, chữ ngôn ngữ khác, mất nhãn
  người nói, độ dài bất thường… rồi dịch lại từng câu ngay trên trang video. Thao tác tốn phí luôn cần bấm **Accept**.
- **Video không có phụ đề**: tải audio và chép lời qua API (Deepgram, Rev.ai, AssemblyAI hoặc OpenAI Whisper, tự
  chuyển dịch vụ khi thiếu key hay hết credit; máy không cần GPU), có thời gian từng từ để ngắt câu chính xác. Dịch vụ
  thử đầu tiên chọn được ở tab **Dịch vụ AI** của popup.

### Thành phần

| Thư mục | Vai trò | Công nghệ |
|---|---|---|
| [`server/`](server/README.md) | Pipeline lấy transcript → ghép câu → tóm tắt và danh sách thuật ngữ → dịch → chia cue; tra từ; kho key của hệ điều hành; CLI `vietsub`; API local tại `127.0.0.1:8765`; dashboard | Python 3.11+, uv, FastAPI, yt-dlp, OpenAI SDK, keyring, cryptography |
| [`extension/`](extension/README.md) | Chrome extension: phụ đề song ngữ trên player, tra từ và glossary của bạn, khung thuật ngữ, bảng Kiểm tra bản dịch, hộp phụ đề nổi, Voice sub, nhập key, nạp file `.srt`/`cues.json` và file giọng khi không có server | Manifest V3, JavaScript thuần (không framework, không bundler) |
| [`cloud/`](cloud/README.md) | (Tuỳ chọn) Worker chỉ đọc trên Cloudflare, xem dashboard và tải phụ đề từ mọi nơi | Cloudflare Workers, R2, Access |
| `openspec/` | Spec và lịch sử thay đổi (proposal, design, tasks) theo quy trình [OpenSpec](https://github.com/Fission-AI/OpenSpec) | Markdown |
| `docs/` | Hướng dẫn API key, thiết lập cloud, ghi chú đánh giá chất lượng dịch | Markdown |

```
YouTube ──yt-dlp──▶ server (local) ──OpenAI / ASR API──▶ ~/.vietsub/cache/<video_id>/  (en.srt, vi.srt, cues.json, review.md)
                        │  127.0.0.1:8765          key: kho key của hệ điều hành (hoặc server/.env)
                        ├──▶ Chrome extension (overlay trên player YouTube, tra từ, glossary trong chrome.storage)
                        ├──▶ Dashboard local (/dashboard)
                        └──▶ (tuỳ chọn) Cloudflare R2 ──▶ Worker dashboard
```

## Setup và chạy

### Yêu cầu

- macOS, Windows hoặc Linux. Test tự động chạy trên cả ba; dùng hằng ngày mới chỉ trên macOS.
- [uv](https://docs.astral.sh/uv/) (Python ≥ 3.11 do uv tự tải nếu thiếu) và `ffmpeg` (chỉ cần cho video không có phụ đề
  tác giả):

  | | uv | ffmpeg |
  |---|---|---|
  | macOS ([Homebrew](https://brew.sh)) | `brew install uv` | `brew install ffmpeg` |
  | Windows (winget) | `winget install --id=astral-sh.uv -e` | `winget install --id=Gyan.FFmpeg -e` |
  | Linux (Debian/Ubuntu) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `sudo apt install ffmpeg` |

- Linux: Secret Service (vd. `sudo apt install gnome-keyring`) hoặc KWallet để lưu key từ popup; không có thì đặt key trong
  `server/.env`.
- Google Chrome 116+ (hộp phụ đề nổi cần Document Picture-in-Picture).
- OpenAI API key có bật billing (dịch, tra từ). Tuỳ chọn: key Deepgram, Rev.ai hoặc AssemblyAI để chép lời video không
  có phụ đề; key Google Cloud (`GOOGLE_TTS_API_KEY`), cần cho Voice sub (cách tạo:
  [`docs/api-key.md`](docs/api-key.md#7-key-google-cloud-cho-voice-sub)).
- Node.js ≥ 22.12, chỉ khi chạy test extension hoặc dùng phần `cloud/`.

### 1. Server

```bash
git clone https://github.com/thanhhaa/vietsub-youtube.git
cd vietsub-youtube/server
uv sync                      # tạo .venv và cài phụ thuộc
uv run pytest -q             # mọi test chạy offline, không cần key thật
```

Mac dùng chip Intel: `cryptography` không còn bản dựng sẵn cho máy này nên `uv sync` phải biên dịch, cần OpenSSL
(`brew install openssl`) và mất vài phút ở lần đầu hoặc khi gói đổi phiên bản.

Trên macOS, nên cài Python riêng cho vietsub để key trong Keychain không bị script khác đọc lén (xem
[Rủi ro khi lưu key](#rủi-ro-khi-lưu-key)):

```bash
scripts/setup-python.sh      # trong thư mục server/: Python riêng ở ~/.vietsub/python, ký lại, uv sync
```

Tạo `server/.env` với quyền `600` (Windows: tạo file bằng editor) và đặt ID của extension (lấy ở `chrome://extensions` sau bước 2; tab
**Dịch vụ AI** của popup hiện đúng dòng cần thêm):

```bash
(umask 077; touch .env)      # trong thư mục server/
# mở .env bằng editor, thêm dòng: VIETSUB_EXTENSION_ID=<id của extension>
```

Key nhập ở tab **Dịch vụ AI** của popup (khuyên dùng; server cất vào kho key của hệ điều hành). Cách cũ vẫn dùng được: thêm
`OPENAI_API_KEY=sk-...` vào `server/.env` (chi tiết và các lưu ý an toàn: [`docs/api-key.md`](docs/api-key.md)). Nếu
có cả hai, server dùng key trong kho key.

Có key của nhiều dịch vụ chép lời thì chọn dịch vụ thử đầu tiên ở nhóm **Chép lời** của cùng tab, không cần sửa
`server/.env` hay khởi động lại server (xem [`extension/README.md`](extension/README.md#dịch-vụ-ai)).

Các biến tuỳ chọn (model, ngưỡng cảnh báo chi phí, thư mục xuất, đồng bộ Cloudflare…) liệt kê trong
[`server/.env.example`](server/.env.example) và [`server/README.md`](server/README.md).

Dịch một video bằng dòng lệnh:

```bash
uv run vietsub run "https://www.youtube.com/watch?v=6FkRvTtUc-o"
```

Kết quả nằm trong `~/.vietsub/cache/<video_id>/` và bản sao trong `~/Documents/Vietsub/<video_id>/`. Chi phí tham
khảo: video 61 phút có phụ đề tác giả khoảng $0.16, mất khoảng 3 phút.

Chạy server cho extension và dashboard:

```bash
uv run vietsub serve         # http://127.0.0.1:8765, chỉ nhận kết nối từ máy này
```

Dashboard local: <http://127.0.0.1:8765/dashboard>.

### 2. Chrome extension

1. Mở `chrome://extensions`, bật **Developer mode**.
2. **Load unpacked** → chọn thư mục `extension/`.
3. Bấm biểu tượng extension → tab **Dịch vụ AI** → dán key OpenAI → **Lưu** → **Kiểm tra**.
4. Mở một video YouTube, bấm nút **Vietsub** ở thanh điều khiển player để dịch hoặc bật/tắt phụ đề. Bấm một từ trên
   dòng tiếng Anh để tra nghĩa.

Máy không chạy server: nạp file `cues.json` hoặc `en.srt`/`vi.srt` từ popup của extension, xem
[`extension/README.md`](extension/README.md#nạp-file-phụ-đề-thủ-công).

Test extension:

```bash
cd extension && node --test
```

### Voice sub

Trên video đã dịch, bấm nút **Voice sub** ở thanh điều khiển player để nghe bản dịch tiếng Việt; bấm lần nữa để tắt. Mở
video mới thì Voice sub luôn tắt.

- **Cần key Google Cloud**, nhập ở tab **Dịch vụ AI** hoặc đặt `GOOGLE_TTS_API_KEY` trong `server/.env`; cách tạo:
  [`docs/api-key.md`](docs/api-key.md#7-key-google-cloud-cho-voice-sub).
- **Chi phí:** 30 USD mỗi 1 triệu ký tự, 1 triệu ký tự đầu mỗi tháng miễn phí. Video 10 phút khoảng 0,30 USD, 60–80 phút khoảng
  1,65–1,96 USD, gấp 3–10 lần chi phí dịch. Chỉ tạo giọng cho phần đang nghe; nghe lại không tốn thêm.
- **Chữ của các câu được đọc được gửi tới Google Cloud** Text-to-Speech.
- Tiếng gốc nhỏ lại trong lúc đọc (chỉnh trong popup), và video có thể tự dừng ngắn để chờ đọc xong câu dài.
- **Máy không chạy server:** tạo một file giọng trọn video trên máy có server (popup → **Tạo file giọng Việt**, xem chi phí trước
  khi tạo), tải ở dashboard (link **Giọng**), rồi nạp vào popup ở máy kia. Phát từ file không tốn phí; video không dừng chờ nên giọng
  có thể trễ tới khoảng 2 giây ở đoạn nói dày.
- Phụ đề nạp tay (`.srt`, `cues.json`) cần file giọng thì mới dùng được Voice sub.

Chi tiết: [Voice sub](extension/README.md#voice-sub), [File giọng Việt](extension/README.md#file-giọng-việt).

### 3. Cloud dashboard (tuỳ chọn)

Đồng bộ phụ đề lên Cloudflare R2 và xem dashboard qua Worker được bảo vệ bằng Cloudflare Access. Hướng dẫn từ đầu:
[`docs/cloud-dashboard.md`](docs/cloud-dashboard.md); lệnh build, test, deploy: [`cloud/README.md`](cloud/README.md).

## Rủi ro khi lưu key

Key nhập từ popup nằm trong kho của hệ điều hành, mã hoá trên đĩa theo tài khoản người dùng. Mức bảo vệ trước chương
trình khác chạy cùng tài khoản thì khác nhau:

| Hệ điều hành | Kho key | Chương trình khác của cùng người dùng |
|---|---|---|
| macOS | macOS Keychain | Bị hỏi quyền, nếu server chạy bằng Python riêng (`scripts/setup-python.sh`) |
| Windows | Windows Credential Manager | Đọc được key |
| Linux | Secret Service (GNOME Keyring, KeePassXC…) hoặc KWallet | Thường đọc được key khi kho đã mở khoá |

**Windows và Linux không bảo vệ theo từng chương trình:** không chạy code lạ trên cùng tài khoản, và đặt giới hạn chi
tiêu cho key. Máy không có kho nào ở trên thì server không lưu key (không bao giờ ghi key ra file chữ thường); khi đó
đặt key trong `server/.env`.

- **macOS: Keychain tin theo chương trình, không theo dự án.** Server chạy bằng Python dùng chung (Homebrew, uv mặc định) thì
  mọi script khác chạy bằng cùng Python đó đọc được key mà macOS không hỏi. `scripts/setup-python.sh` cài Python riêng
  cho vietsub; script lạ chạy bằng Python khác sẽ bị macOS hỏi quyền. Server chạy mà chưa có Python riêng thì log và
  tab Dịch vụ AI nhắc. Giới hạn: code độc nhắm đúng vietsub mà gọi thẳng Python riêng đó vẫn đọc được.
- **Khi macOS hỏi quyền Keychain** cho mục `vietsub`, chỉ chọn **Always Allow** nếu chương trình hỏi đúng là Python
  trong `~/.vietsub/python`.
- **`server/.env` là file chữ thường** trên đĩa: dễ lọt vào backup hay bị commit nhầm. Nếu dùng thì giữ quyền `600`.
- **Extension không lưu key** và không bao giờ nhận lại key: popup mã hoá key bằng public key của server trước khi
  gửi, server chỉ trả dạng che (6 ký tự đầu + `****`). Endpoint key, tra từ và Voice sub chỉ nhận request từ đúng
  extension có ID trong `VIETSUB_EXTENSION_ID`.
- **Biện pháp chính vẫn là giới hạn thiệt hại:** dùng key riêng cho dự án, đặt giới hạn chi tiêu ở trang của từng dịch
  vụ, thu hồi key ngay khi nghi lộ.

Phát hiện lỗ hổng bảo mật: báo riêng tư theo [`SECURITY.md`](SECURITY.md), đừng mở issue công khai.

## Kiểm tra bảo mật

Đây là **quét tự động**, không phải audit của chuyên gia. Badge xanh hay điểm cao không có nghĩa là app không có lỗ hổng.

| Kiểm tra | Cho biết | Không cho biết |
|---|---|---|
| [CI](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/ci.yml) | Test của server và extension đạt trên Windows, macOS và Linux, gồm lưu và xoá key giả trong kho key thật của hệ điều hành; test của Worker `cloud/` đạt trên Linux | Không tìm lỗ hổng |
| [CodeQL](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/codeql.yml) (GitHub) | Mã Python, JavaScript và workflow được phân tích ở mỗi pull request, mỗi lần đẩy lên `main` và hằng tuần | Badge xanh chỉ nói lần quét đã chạy xong, không nói là không có cảnh báo |
| [OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/thanhhaa/vietsub-youtube) | Điểm quy trình của repo: quyền workflow, ghim phụ thuộc, bảo vệ nhánh… kèm lý do từng mục | Không chấm chất lượng hay độ an toàn của mã |

- Pull request có cảnh báo CodeQL mức cao trở lên thì không merge được. Chi tiết cảnh báo chỉ người có quyền ghi vào repo xem được.
- Điểm Scorecard thấp ở các mục cần nhiều người (Code-Review, Contributors, Branch-Protection) vì dự án có một người bảo trì.
- [gitleaks](https://github.com/thanhhaa/vietsub-youtube/actions/workflows/gitleaks.yml) quét key lộ trong toàn bộ lịch sử ở mỗi pull request và mỗi lần đẩy lên `main`.

## Giấy phép

Mã nguồn phát hành theo [giấy phép MIT](LICENSE): bạn được dùng, sao chép, sửa, gộp, phát hành lại, cấp phép lại và
dùng cho mục đích thương mại, chỉ cần giữ lại thông báo bản quyền và nội dung giấy phép trong các bản sao.

Thư viện bên thứ ba giữ giấy phép riêng của chúng (yt-dlp: Unlicense; FastAPI, pydantic, PyYAML, jose: MIT; OpenAI
SDK, boto3: Apache-2.0; uvicorn: BSD-3-Clause; keyring: MIT; cryptography: Apache-2.0 / BSD-3-Clause). `ffmpeg` được gọi như chương trình ngoài, không đóng gói trong repo.

Prompt dịch, test, spec và ghi chú đánh giá có trích vài câu ngắn từ hai bài giảng của
[MIT OpenCourseWare](https://ocw.mit.edu/) (video [6FkRvTtUc-o](https://www.youtube.com/watch?v=6FkRvTtUc-o) và
[vidCX_dMCu0](https://www.youtube.com/watch?v=vidCX_dMCu0)), kèm bản dịch tiếng Việt. Các câu trích đó theo giấy phép
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), không theo giấy phép MIT của mã nguồn.

## Lưu ý khi sử dụng

- Tự chịu trách nhiệm tuân thủ [Điều khoản dịch vụ của YouTube](https://www.youtube.com/t/terms) và bản quyền của
  video. Vietsub được viết cho mục đích học tập cá nhân; đừng phát hành lại phụ đề hay audio của video người khác khi
  chưa được phép.
- Gọi API tốn phí theo tài khoản của bạn: dịch và chép lời tính theo video, mỗi lần tra từ là một request ngắn (rất
  nhỏ nhưng không phải $0), Voice sub tính theo số ký tự được đọc. Nên tạo key riêng cho dự án và đặt giới hạn chi tiêu.
- Bố cục bảng Kiểm tra bản dịch và popup được tham khảo cách trình bày của extension
  [Subtitle Overlay](https://kuiperbelt.site/subtitle-overlay/) (Seonghwan Oh). Vietsub không sao chép mã nguồn, hình ảnh
  hay tài nguyên của extension đó và không liên kết với tác giả của nó.
