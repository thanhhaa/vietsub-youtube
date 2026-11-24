# Vietsub

Tạo phụ đề tiếng Việt chất lượng cao cho video YouTube tiếng Anh (công nghệ, giáo dục, nghiên cứu) và hiển thị
đè lên player YouTube, kèm **khung thuật ngữ** giải thích nghĩa của thuật ngữ chuyên ngành.

> Dự án cá nhân, chạy trên máy của chính người dùng. Không có server công cộng; bạn tự dùng OpenAI API key của mình
> và tự trả chi phí gọi API.

## Giới thiệu

Phụ đề tự dịch của YouTube thường dịch ghép chữ thuật ngữ ("gradient descent" → "dốc gradient xuống"), bỏ ý hoặc
ngắt câu sai. Vietsub làm khác:

- **Dịch theo câu có ngữ cảnh**: ghép lại câu tiếng Anh hoàn chỉnh từ transcript rồi mới dịch, dịch sát nội dung
  gốc (không tóm tắt, không thêm hay bỏ ý).
- **Giữ thuật ngữ học thuật bằng tiếng Anh** trong câu tiếng Việt. Nghĩa dễ hiểu của thuật ngữ hiện ở một khung riêng
  phía trên phụ đề, ở mọi lần thuật ngữ xuất hiện (vd. `gradient descent — phương pháp giảm dần độ dốc`).
- **Glossary cá nhân** dùng chung cho mọi video, sửa được bằng tay hoặc ngay trên trang video.
- **Kiểm tra bản dịch** bằng code ($0, không gọi model): phát hiện từ tiếng Anh sót lại, chữ ngôn ngữ khác, thiếu
  thuật ngữ, câu ngắn bất thường… rồi sửa từng câu ngay trên trang video. Thao tác tốn phí luôn cần bấm **Accept**.
- **Video không có phụ đề**: tải audio và chép lời bằng OpenAI API (máy không cần GPU), có thời gian từng từ để
  ngắt câu chính xác.

### Thành phần

| Thư mục | Vai trò | Công nghệ |
|---|---|---|
| [`server/`](server/README.md) | Pipeline lấy transcript → ghép câu → glossary → dịch → chia cue; CLI `vietsub`; API local tại `127.0.0.1:8765`; dashboard | Python 3.11+, uv, FastAPI, yt-dlp, OpenAI SDK |
| [`extension/`](extension/README.md) | Chrome extension: phụ đề song ngữ trên player, khung thuật ngữ, bảng Kiểm tra bản dịch, hộp phụ đề nổi, nạp file `.srt`/`cues.json` khi không có server | Manifest V3, JavaScript thuần (không framework, không bundler) |
| [`cloud/`](cloud/README.md) | (Tuỳ chọn) Worker chỉ đọc trên Cloudflare, xem dashboard và tải phụ đề từ mọi nơi | Cloudflare Workers, R2, Access |
| `openspec/` | Spec và lịch sử thay đổi (proposal, design, tasks) theo quy trình [OpenSpec](https://github.com/Fission-AI/OpenSpec) | Markdown |
| `docs/` | Hướng dẫn API key, thiết lập cloud, ghi chú đánh giá chất lượng dịch | Markdown |

```
YouTube ──yt-dlp──▶ server (Mac) ──OpenAI API──▶ ~/.vietsub/cache/<video_id>/  (en.srt, vi.srt, cues.json, review.md)
                        │  127.0.0.1:8765
                        ├──▶ Chrome extension (overlay trên player YouTube)
                        ├──▶ Dashboard local (/dashboard)
                        └──▶ (tuỳ chọn) Cloudflare R2 ──▶ Worker dashboard
```

## Setup và chạy

### Yêu cầu

- macOS với [Homebrew](https://brew.sh) (đã dùng trên macOS; Linux có thể chạy được nhưng chưa thử).
- [uv](https://docs.astral.sh/uv/): `brew install uv`. Python ≥ 3.11 do uv tự tải nếu thiếu.
- `ffmpeg` (chỉ cần cho video không có phụ đề tác giả): `brew install ffmpeg`.
- Google Chrome 116+ (hộp phụ đề nổi cần Document Picture-in-Picture).
- OpenAI API key có bật billing.
- Node.js ≥ 22.12, chỉ khi chạy test extension hoặc dùng phần `cloud/`.

### 1. Server

```bash
git clone git@github.com:thanhhaa/vietsub-youtube.git
cd vietsub-youtube/server
uv sync                      # tạo .venv và cài phụ thuộc
uv run pytest -q             # mọi test chạy offline, không cần key thật
```

Tạo `server/.env` với quyền `600` rồi thêm key (chi tiết và các lưu ý an toàn: [`docs/api-key.md`](docs/api-key.md)):

```bash
(umask 077; touch .env)      # trong thư mục server/
# mở .env bằng editor, thêm dòng: OPENAI_API_KEY=sk-...
```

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
3. Mở một video YouTube, bấm nút **Vietsub** ở thanh điều khiển player để dịch hoặc bật/tắt phụ đề.

Máy không chạy server: nạp file `cues.json` hoặc `en.srt`/`vi.srt` từ popup của extension, xem
[`extension/README.md`](extension/README.md#nạp-file-phụ-đề-thủ-công).

Test extension:

```bash
cd extension && node --test
```

### 3. Cloud dashboard (tuỳ chọn)

Đồng bộ phụ đề lên Cloudflare R2 và xem dashboard qua Worker được bảo vệ bằng Cloudflare Access. Hướng dẫn từ đầu:
[`docs/cloud-dashboard.md`](docs/cloud-dashboard.md); lệnh build, test, deploy: [`cloud/README.md`](cloud/README.md).

## Giấy phép

Mã nguồn phát hành theo [giấy phép MIT](LICENSE): bạn được dùng, sao chép, sửa, gộp, phát hành lại, cấp phép lại và
dùng cho mục đích thương mại, chỉ cần giữ lại thông báo bản quyền và nội dung giấy phép trong các bản sao.

Thư viện bên thứ ba giữ giấy phép riêng của chúng (yt-dlp: Unlicense; FastAPI, pydantic, PyYAML, jose: MIT; OpenAI
SDK, boto3: Apache-2.0; uvicorn: BSD-3-Clause). `ffmpeg` được gọi như chương trình ngoài, không đóng gói trong repo.

## Lưu ý khi sử dụng

- Tự chịu trách nhiệm tuân thủ [Điều khoản dịch vụ của YouTube](https://www.youtube.com/t/terms) và bản quyền của
  video. Vietsub được viết cho mục đích học tập cá nhân; đừng phát hành lại phụ đề hay audio của video người khác khi
  chưa được phép.
- Gọi OpenAI API tốn phí theo tài khoản của bạn. Nên tạo key riêng cho dự án và đặt giới hạn chi tiêu.
- Bố cục bảng Kiểm tra bản dịch và popup được tham khảo cách trình bày của extension
  [Subtitle Overlay](https://kuiperbelt.site/subtitle-overlay/) (Seonghwan Oh). Vietsub không sao chép mã nguồn, hình ảnh
  hay tài nguyên của extension đó và không liên kết với tác giả của nó.
