# vietsub — server

Server Python chạy local, tạo phụ đề tiếng Việt cho video YouTube tiếng Anh và phục vụ Chrome extension.
Thiết kế: `openspec/changes/add-vietsub-mvp/design.md`.

## Yêu cầu

- macOS, [Homebrew](https://brew.sh), [uv](https://docs.astral.sh/uv/) (`brew install uv`).
- `ffmpeg` — chỉ cần cho video không có phụ đề tác giả (nhánh transcription):

  ```bash
  brew install ffmpeg
  ```

- OpenAI API key (xem bước 2).

## 1. Cài đặt

```bash
cd server
uv sync                # tạo .venv, cài phụ thuộc (Python ≥ 3.11 do uv tự tải nếu thiếu)
uv run pytest -q       # kiểm tra: mọi test chạy không cần mạng và không cần key thật
```

## 2. Cấu hình `.env`

Làm theo [`docs/api-key.md`](../docs/api-key.md) — tóm tắt:

```bash
(umask 077; touch .env)     # trong thư mục server/, quyền 600
```

Mở `server/.env` bằng editor, thêm `OPENAI_API_KEY=sk-...`. Mọi biến khác (mặc định trong
[`.env.example`](.env.example)) là tuỳ chọn, ví dụ:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `VIETSUB_TRANSLATE_MODEL` | `gpt-5.4-mini` | model dịch và tạo glossary |
| `VIETSUB_TRANSCRIBE_MODEL` | `whisper-1` | model transcription (cần timestamp, xem design D2) |
| `VIETSUB_ALLOW_AUTO_CAPTIONS` | `false` | cho phép dùng phụ đề tự sinh của YouTube thay vì transcription |
| `VIETSUB_EXTENSION_ID` | (trống) | không bắt buộc — extension gọi server qua service worker có `host_permissions` nên không bị CORS chặn; chỉ đặt nếu muốn origin `chrome-extension://<id>` được CORS cho phép |
| `VIETSUB_COST_WARN_USD` | `2.0` | in cảnh báo khi chi phí một video vượt ngưỡng (không chặn) |

Kiểm tra biến môi trường shell không ghi đè `.env`: `printenv OPENAI_API_KEY > /dev/null && echo có || echo không`
→ phải ra `không`.

## 3. Dùng bằng dòng lệnh

```bash
uv run vietsub run "https://www.youtube.com/watch?v=6FkRvTtUc-o"   # URL hoặc ID
uv run vietsub review 6FkRvTtUc-o        # tạo lại review.md từ cache — $0
uv run vietsub reglossary 6FkRvTtUc-o    # áp lại glossary ghi đè — $0
uv run vietsub run 6FkRvTtUc-o --force                # làm lại từ glossary (không transcription lại)
uv run vietsub run 6FkRvTtUc-o --force=translation    # source | glossary | translation | cues
```

Kết quả nằm trong `~/.vietsub/cache/<video_id>/`: `vi.srt`, `en.srt` (mở bằng VLC cùng file video),
`cues.json` (cho extension), `review.md` (bảng đối chiếu EN/VI kèm thuật ngữ, cảnh báo, chi phí).

Chi phí tham khảo (video 61 phút có phụ đề tác giả): ~$0.16, ~3 phút. Video không có phụ đề tác giả cộng thêm
phí transcription theo phút audio (`pricing.yaml`).

## 4. Glossary cá nhân

`~/.vietsub/glossary_overrides.yaml` — dùng chung cho mọi video, ưu tiên cao nhất:

```yaml
gradient descent: phương pháp giảm dần độ dốc, chỉnh tham số ngược hướng gradient để giảm sai số
loss: {vi: hàm mất mát, đo mức sai lệch giữa dự đoán và giá trị đúng, aliases: [loss function]}
model: ~          # không phải thuật ngữ — luôn dịch sang tiếng Việt
```

Sửa xong: `vietsub review <id>` để xem, `vietsub reglossary <id>` để áp vào phụ đề (cả hai $0).
Muốn thuật ngữ mới vào cả prompt dịch: `vietsub run <id> --force`.

## 5. Chạy server cho Chrome extension

```bash
uv run vietsub serve          # http://127.0.0.1:8765 — chỉ nhận kết nối từ máy này
curl http://127.0.0.1:8765/health
```

API: `GET /health`, `POST /jobs {video_id, force?}`, `GET /jobs/{job_id}`, `GET /subs/{video_id}`,
`POST /subs/{video_id}/reglossary` (design D14). Server từ chối chạy nếu `VIETSUB_HOST` không phải loopback.

## Sự cố thường gặp

- **yt-dlp lỗi sau khi YouTube thay đổi:** `uv lock --upgrade-package yt-dlp && uv sync`.
- **`Không tìm thấy ffmpeg`:** `brew install ffmpeg`.
- **Nút Vietsub báo không kết nối được server (`Vietsub ✕`):** kiểm tra `serve` đang chạy và địa chỉ trong popup
  extension khớp `VIETSUB_HOST`/`VIETSUB_PORT` (mặc định `http://127.0.0.1:8765`).
- **Đổi cấu hình rồi chạy lại tốn phí:** xem design D12 — bước nào có cấu hình đổi thì bước đó và các bước sau chạy lại.
