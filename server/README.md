# vietsub — server

Server Python chạy local, tạo phụ đề tiếng Việt cho video YouTube tiếng Anh và phục vụ Chrome extension.
Thiết kế: [`design.md` của `add-vietsub-mvp`](../openspec/changes/archive/2026-11-13-add-vietsub-mvp/design.md).

## Yêu cầu

- macOS, Windows hoặc Linux, [uv](https://docs.astral.sh/uv/).
- `ffmpeg` — cần cho video không có phụ đề tác giả (nhánh transcription) và để tạo file giọng Việt ([mục 8](#8-file-giọng-việt)).

  | | uv | ffmpeg |
  |---|---|---|
  | macOS ([Homebrew](https://brew.sh)) | `brew install uv` | `brew install ffmpeg` |
  | Windows (winget) | `winget install --id=astral-sh.uv -e` | `winget install --id=Gyan.FFmpeg -e` |
  | Linux (Debian/Ubuntu) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `sudo apt install ffmpeg` |

- Linux: Secret Service (vd. `sudo apt install gnome-keyring`) hoặc KWallet nếu muốn lưu key từ popup. Không có thì
  đặt key trong `server/.env`.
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

Mở `server/.env` bằng editor, thêm `OPENAI_API_KEY=sk-...` và key của dịch vụ transcription muốn dùng
(xem [mục 2.1](#21-dịch-vụ-transcription)). Mọi biến khác (mặc định trong [`.env.example`](.env.example)) là
tuỳ chọn, ví dụ:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `VIETSUB_TRANSLATE_MODEL` | `gpt-5.4-mini` | model dịch và tạo tóm tắt chủ đề + danh sách thuật ngữ giữ nguyên |
| `VIETSUB_TRANSCRIBE_MODEL` | `whisper-1` | model của dịch vụ `whisper` (cần timestamp, xem design D2) |
| `DEEPGRAM_API_KEY`, `REVAI_ACCESS_TOKEN`, `ASSEMBLYAI_API_KEY` | (trống) | key của Deepgram, Rev.ai, AssemblyAI (không có tiền tố `VIETSUB_`, như `OPENAI_API_KEY`). Trống hoặc chỉ có khoảng trắng = chưa cấu hình |
| `GOOGLE_TTS_API_KEY` | (trống) | key Google Cloud, **cần cho Voice sub và cần cho file giọng Việt** ([mục 8](#8-file-giọng-việt)); không có tiền tố `VIETSUB_`. Trống hoặc chỉ có khoảng trắng = chưa cấu hình. Cách tạo và giới hạn key: [`docs/api-key.md`](../docs/api-key.md#7-key-google-cloud-cho-voice-sub) |
| `VIETSUB_TRANSCRIBE_PROVIDERS` | `deepgram,revai,assemblyai,whisper` | dịch vụ transcription được phép dùng và thứ tự thử, phân tách bằng dấu phẩy. Để trống = mặc định; tên lạ hoặc trùng → lỗi khi khởi động. Dịch vụ chọn trong popup được thử trước ([mục 2.1](#21-dịch-vụ-transcription)) |
| `VIETSUB_TRANSCRIBE_MAX_ATTEMPTS` | `5` | số lần gọi tối đa một request khi gặp lỗi tạm thời (chờ 5 s, 15 s, 45 s, 135 s giữa các lần) |
| `VIETSUB_TRANSCRIBE_TIMEOUT_SECONDS` | `600` | thời gian chờ tối đa của mỗi request tới dịch vụ transcription |
| `VIETSUB_ALLOW_AUTO_CAPTIONS` | `false` | cho phép dùng phụ đề tự sinh của YouTube thay vì transcription |
| `VIETSUB_EXTENSION_ID` | (trống) | ID của extension (xem ở `chrome://extensions`). **Cần cho tab "Dịch vụ AI", tra từ, Voice sub và tạo file giọng Việt**: endpoint `/keys*`, `/transcriber`, `/lookup`, `/subs/{id}/voice` và `/subs/{id}/voice-track` chỉ nhận request từ đúng extension này, trống thì luôn 403 (`vietsub serve` cảnh báo). Phụ đề và bảng Kiểm tra không cần biến này. Cài lại extension từ thư mục khác thì ID đổi, phải sửa lại |
| `VIETSUB_COST_WARN_USD` | `2.0` | in cảnh báo khi chi phí một video vượt ngưỡng (không chặn) |
| `VIETSUB_EXPORT_DIR` | `~/Documents/Vietsub` | thư mục xuất: mỗi lần dịch xong / dịch lại câu, server ghi `en.srt`, `vi.srt`, `cues.json` vào `<thư mục>/<video_id>/` để mang sang máy khác mà không phải mở `~/.vietsub` (thư mục ẩn). Đặt trong Google Drive/OneDrive để máy kia có sẵn file. Để trống (`VIETSUB_EXPORT_DIR=`) để tắt |
| `VIETSUB_R2_ACCOUNT_ID`, `VIETSUB_R2_ACCESS_KEY_ID`, `VIETSUB_R2_SECRET_ACCESS_KEY`, `VIETSUB_R2_BUCKET` | (trống) | đủ bốn biến thì bật đồng bộ lên Cloudflare, xem [`docs/cloud-dashboard.md`](../docs/cloud-dashboard.md). Có một phần thì đồng bộ vẫn tắt và `vietsub serve` cảnh báo tên biến còn thiếu |

Kiểm tra biến môi trường shell không ghi đè `.env`: `printenv OPENAI_API_KEY > /dev/null && echo có || echo không`
→ phải ra `không`.

### 2.1 Dịch vụ transcription

Video không có phụ đề tác giả được chép lời bằng dịch vụ đầu tiên dùng được trong
`VIETSUB_TRANSCRIBE_PROVIDERS` (mặc định Deepgram → Rev.ai → AssemblyAI → Whisper). Dịch vụ chọn trong popup, nếu có,
được thử trước (xem [Chọn dịch vụ trong popup](#chọn-dịch-vụ-trong-popup)):

| Dịch vụ | Key | Cách gửi | Giá ước tính (`pricing.yaml`) |
|---|---|---|---|
| `deepgram` (nova-3) | `DEEPGRAM_API_KEY` | nguyên file, một request | 0,0043 USD/phút |
| `revai` (machine, verbatim) | `REVAI_ACCESS_TOKEN` | nguyên file, job bất đồng bộ | 0,00333 USD/phút |
| `assemblyai` (assemblyai-stt-3-7) | `ASSEMBLYAI_API_KEY` | nguyên file, job bất đồng bộ | 0,0035 USD/phút |
| `whisper` (`VIETSUB_TRANSCRIBE_MODEL`) | `OPENAI_API_KEY` (chung với bước dịch) | cắt mảnh < 25 MB, có gợi ý ngữ cảnh | 0,006 USD/phút |

Quy tắc:

- **Thiếu key** → bỏ qua dịch vụ đó, không gửi request.
- **Sai key / key bị thu hồi / hết credit hoặc quota** → chuyển sang dịch vụ kế tiếp và chép lại **toàn bộ** video
  bằng dịch vụ đó. Một video chỉ dùng transcript của đúng một dịch vụ.
- **Lỗi tạm thời** (quá thời gian chờ, lỗi mạng, 5xx, 429 do gọi quá nhanh) → **không** chuyển dịch vụ: chờ rồi gọi
  lại chính dịch vụ đó (có `Retry-After` thì chờ ít nhất bằng giá trị đó), tới `VIETSUB_TRANSCRIBE_MAX_ATTEMPTS` lần
  thì job báo lỗi. Chạy lại job sau đó.
- Lỗi khác (vd. 400 do file hỏng) → job dừng, không chuyển dịch vụ.
- Hết dịch vụ để thử → job báo lỗi liệt kê lý do của từng dịch vụ.
- Rev.ai và AssemblyAI: mã job được lưu ở `audio/<dịch vụ>.job.json` ngay khi gửi xong. Job bị dừng giữa chừng thì
  chạy lại sẽ hỏi tiếp job cũ, không gửi lại audio (tránh trả phí hai lần). Kết quả lưu ở `audio/<dịch vụ>.json`.
- Transcript giữ nguyên dạng nói tắt (gonna, wanna, kinda) và dấu câu của dịch vụ; từ đệm um/uh bị lọc trước khi
  ghép câu.
- `meta.json` ghi `transcriber` (vd. `deepgram/nova-3`) và `transcriber_skipped` (dịch vụ bị bỏ qua kèm lý do
  `missing_key` / `auth` / `no_credit`); `review.md` có dòng "Dịch vụ transcription". Chi phí audio tính theo giá của
  dịch vụ đã dùng.

Đổi thứ tự, đổi lựa chọn trong popup hay thêm key **không** làm video đã chép lời bị coi là cũ. Muốn chép lại một video bằng dịch vụ mới:
`uv run vietsub run <id> --force source` (tốn phí chép lời lẫn dịch lại).

Quay về cách cũ (chỉ Whisper): đặt `VIETSUB_TRANSCRIBE_PROVIDERS=whisper`, không cần sửa code hay cache.

Thử tự chuyển dịch vụ mà không sửa `.env`: biến môi trường của lệnh thắng `.env`, ví dụ (khi Deepgram được thử đầu
tiên, tức popup để "Mặc định của server" hoặc chọn Deepgram)
`DEEPGRAM_API_KEY=invalid uv run vietsub run <id> --force source` → `meta.json` ghi `deepgram: auth` và dùng dịch vụ kế
tiếp.

#### Chọn dịch vụ trong popup

Nhóm **CHÉP LỜI** ở tab **Dịch vụ AI** chọn một dịch vụ để thử đầu tiên; các dịch vụ còn lại giữ thứ tự của
`VIETSUB_TRANSCRIBE_PROVIDERS` và vẫn là dự phòng. Ví dụ chọn Rev.ai với thứ tự mặc định thì server thử Rev.ai →
Deepgram → AssemblyAI → Whisper.

- **Áp dụng**: mọi job bắt đầu sau lúc chọn, và lệnh `vietsub run`, `refresh-stale`; không cần khởi động lại server. Job
  đang chạy giữ thứ tự lúc bắt đầu.
- **Nơi lưu**: `settings.json` cạnh thư mục cache, mặc định `~/.vietsub/settings.json`, nội dung
  `{"transcriber": "revai"}`. Đặt `VIETSUB_CACHE_DIR` ở nơi khác thì file này cũng nằm cạnh thư mục đó, nên lựa chọn cũ
  không còn hiệu lực. Bỏ chọn trong popup hoặc xoá file thì server theo đúng `VIETSUB_TRANSCRIBE_PROVIDERS`.
- **Quan hệ với `VIETSUB_TRANSCRIBE_PROVIDERS`**: biến này quyết định dịch vụ nào được phép, popup chỉ đưa một dịch vụ
  trong đó lên đầu. Lựa chọn không còn trong danh sách, hoặc file hỏng, thì bị bỏ qua: log có cảnh báo kèm đường dẫn file,
  job vẫn chạy theo thứ tự của biến. Lần chọn kế tiếp trong popup ghi lại file.
- **Ép dùng đúng một dịch vụ**: chỉ liệt kê dịch vụ đó, ví dụ `VIETSUB_TRANSCRIBE_PROVIDERS=whisper`. Chỉ đổi thứ tự trong
  biến thì chưa đủ: `deepgram,revai` mà popup đang chọn Rev.ai thì Rev.ai vẫn được thử trước.
- **Có thể trả phí hai lần**: job Rev.ai hoặc AssemblyAI đã gửi audio rồi bị dừng giữa chừng, sau đó chọn dịch vụ khác
  (hoặc đổi thứ tự trong biến) và chạy lại, thì audio được gửi tới dịch vụ mới và tính phí lần nữa.

## 3. Dùng bằng dòng lệnh

```bash
uv run vietsub run "https://www.youtube.com/watch?v=6FkRvTtUc-o"   # URL hoặc ID
uv run vietsub review 6FkRvTtUc-o        # tạo lại review.md từ cache — $0
uv run vietsub export --all              # xuất mọi video đã dịch ra thư mục xuất — $0
uv run vietsub export 6FkRvTtUc-o        # hoặc chỉ một/vài video (URL hoặc ID)
uv run vietsub push --all                # đồng bộ lại mọi video đã dịch lên Cloudflare R2 — $0
uv run vietsub push 6FkRvTtUc-o          # hoặc chỉ một/vài video (URL hoặc ID)
uv run vietsub run 6FkRvTtUc-o --force                # làm lại từ translation: tóm tắt + dịch (không transcription lại)
uv run vietsub run 6FkRvTtUc-o --force=cues           # source | translation | cues
uv run vietsub run 29RNfxge9ws --force=source         # chép lời lại (tốn phí) để có thời gian từng từ
uv run vietsub cleanup-glossary --dry-run             # liệt kê dữ liệu glossary cũ sẽ xoá — $0 (mục 4)
uv run vietsub refresh-stale --dry-run                # liệt kê video có phụ đề cũ kèm chi phí ước tính (mục 4)
```

**Phụ đề cũ và thời gian từng từ** (align-cue-timing). Mỗi bước có phiên bản thuật toán riêng; đổi cách ghép câu
hay chia cue chỉ làm các bước đó (và bước sau) bị coi là cũ, không bao giờ làm bước `source` cũ (không tự chép lời
lại). `vietsub run <id>` không kèm `--force` tự chạy lại từ bước sớm nhất đã cũ.

Video chép lời từ nay có thời gian từng từ (`words` trong `source.json`/`sentences.json`): ranh giới câu và cue
lấy theo thời điểm từ tiếng Anh. Video chép lời trước đó không có `words`: ranh giới câu được ước lượng theo tỉ lệ
ký tự rồi bám vào khoảng lặng trong audio (`audio/silences.json`, ffmpeg, $0). Muốn có thời gian từ cho video cũ thì
chạy `--force=source` như trên (tốn phí transcription, rồi dịch lại vì câu đổi).

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `VIETSUB_SNAP_WINDOW_SECONDS` | `1.0` | chỉ bám ranh giới câu ước lượng vào khoảng lặng có tâm cách mốc tối đa chừng này giây |
| `VIETSUB_SNAP_MIN_SILENCE_SECONDS` | `0.25` | khoảng lặng ngắn hơn thì không tính |
| `VIETSUB_CUE_LINGER_SECONDS` | `0.5` | giữ cue cuối của câu thêm tối đa chừng này giây, không chồng câu sau |

Kết quả nằm trong `~/.vietsub/cache/<video_id>/`: `vi.srt`, `en.srt` (mở bằng VLC cùng file video),
`cues.json` (cho extension), `review.md` (bảng đối chiếu EN/VI kèm cảnh báo, chi phí).

**Thư mục xuất** (`VIETSUB_EXPORT_DIR`, mặc định `~/Documents/Vietsub`): bản sao `en.srt`, `vi.srt`, `cues.json`
theo `<video_id>/`, mở thẳng bằng Finder. Server tự ghi lại sau mỗi lần dịch xong hay dịch lại câu
(ghi nguyên tử, không đụng file khác trong thư mục; sửa tay file trong đó sẽ bị ghi đè lần sau). Không ghi được
(thiếu quyền, ổ chưa gắn…) thì job vẫn xong, server chỉ ghi cảnh báo vào log. Video dịch trước khi có tính năng
này: chạy `uv run vietsub export --all` một lần.

**Đồng bộ lên Cloudflare** (khi đặt đủ bốn biến `VIETSUB_R2_*`, xem [`docs/cloud-dashboard.md`](../docs/cloud-dashboard.md)):
server tự đẩy `en.srt`, `vi.srt`, `cues.json` và danh sách video lên R2 sau mỗi lần dịch xong hay dịch lại câu,
để mở dashboard từ mọi nơi kể cả khi Mac tắt. File giọng `vi.ogg` được đẩy riêng ngay sau khi tạo xong, và `vietsub push`
đẩy lại khi file còn khớp bản dịch. Đẩy thất bại chỉ ghi cảnh báo vào log. `vietsub push`
đồng bộ lại thủ công (video dịch trước khi bật, hoặc sau một lần đẩy lỗi); lệnh không bao giờ xoá gì trên R2.

Chi phí tham khảo (video 61 phút có phụ đề tác giả): ~$0.16, ~3 phút. Video không có phụ đề tác giả cộng thêm
phí transcription theo phút audio (`pricing.yaml`).

## 4. Thuật ngữ giữ nguyên tiếng Anh

Server không còn tạo glossary có nghĩa. Mỗi video có **danh sách giữ nguyên** dùng khi dịch:

- **Tự động**: bước tóm tắt chủ đề (một lần gọi mô hình trên toàn transcript) chọn luôn các thuật ngữ cần giữ tiếng
  Anh, mỗi mục gồm dạng chuẩn, cách viết khác và phiên âm IPA, không có nghĩa. Lưu ở
  `~/.vietsub/cache/<id>/summary.json`, không hiện ở đâu cho người xem và không có trong `/subs`, `cues.json`,
  bản xuất hay R2.
- **Người dùng**: từ trong `~/.vietsub/english_allowlist.yaml` (nút "Luôn cho phép" của bảng Kiểm tra). Danh sách có
  sẵn trong code (`BUILTIN_ALLOW`) không tính vào đây. File này đọc lúc dịch: thêm/gỡ từ **không** làm video nào bị
  coi là cũ, chỉ áp dụng cho lần dịch hoặc dịch lại câu sau đó.

Mỗi câu gửi đi dịch kèm `terms` = các thuật ngữ của danh sách xuất hiện trong câu EN. Bản dịch bỏ mất thuật ngữ thì
giữ nguyên: không dịch lại, không cảnh báo. Tên riêng, từ viết tắt, code, công thức, ký hiệu vẫn giữ tiếng Anh như
trước. Nghĩa của từ người xem tự tra bằng cách bấm từ trên dòng EN của overlay (extension).

### Video dịch trước khi bỏ glossary

Prompt dịch đổi nên mọi video cũ có `stale_from = translation`; phụ đề cũ vẫn hiện bình thường cho tới khi làm mới.
Làm mới video cũ tạo lại tóm tắt + danh sách giữ nguyên từ đầu rồi dịch lại (tốn phí, xấp xỉ chi phí mô hình của lần
dịch trước).

```bash
uv run vietsub cleanup-glossary --dry-run   # in các glossary_llm.json và ~/.vietsub/glossary_overrides.yaml sẽ xoá
uv run vietsub cleanup-glossary             # xoá thật; chạy lại an toàn (báo 0 file)
uv run vietsub refresh-stale --dry-run      # bảng: id, bước cũ, chi phí ước tính, tiêu đề + tổng — $0
uv run vietsub refresh-stale                # hỏi y/N rồi làm mới lần lượt (TỐN PHÍ); --yes để không hỏi
```

- `cleanup-glossary` chỉ xoá `glossary_llm.json` của mọi video và file glossary ghi đè cũ, không đụng `meta.json`,
  bản dịch, `cues.json` hay file nào khác.
- `refresh-stale` làm mới từng video như nút **Làm mới** (không chỉ định bước). Chi phí ước tính lấy từ chi phí mô
  hình của lần dịch trước trong `meta.json`; bước cũ là `source` thì cộng phí audio. Một video lỗi không chặn video
  sau; cuối lệnh in số thành công, số lỗi kèm lý do và chi phí thực tế. Ctrl+C lần đầu: dừng sau video đang chạy.

## Key dịch vụ AI và tra từ (remove-glossary-add-word-lookup)

Key của OpenAI, Deepgram, Rev.ai, AssemblyAI, Google Cloud nhập ở tab **Dịch vụ AI** trong popup. Server cất key vào **kho key của
hệ điều hành** (service `vietsub`, xem bảng dưới); extension không lưu key ở đâu cả. Mọi job, lệnh
`vietsub run`/`refresh-stale`, tra từ và kiểm tra key lấy key theo thứ tự **kho key → `server/.env`**, chụp một lần lúc
bắt đầu job. Key trong `server/.env` hiện ở popup với nguồn "từ `server/.env`" và không xoá được từ popup.

| Hệ điều hành | Kho key | Chương trình khác của cùng người dùng đọc được không |
|---|---|---|
| macOS | macOS Keychain | Bị hỏi quyền, nếu server chạy bằng Python riêng (`setup-python.sh`, xem dưới) |
| Windows | Windows Credential Manager | Đọc được. Windows bảo vệ theo tài khoản, không bảo vệ theo từng chương trình |
| Linux | Secret Service (GNOME Keyring, KeePassXC…) hoặc KWallet | Thường đọc được khi kho đã mở khoá; Linux không bảo vệ theo từng chương trình |

Server không bao giờ ghi key ra file: nếu `keyring` được cấu hình dùng kho khác (`PYTHON_KEYRING_BACKEND`,
`keyringrc.cfg`) hoặc máy không có kho nào ở bảng trên thì `vietsub serve` cảnh báo một lần, popup khoá nút **Lưu**, và
chỉ còn cách đặt key trong `server/.env`. Lỗi kho key trả 503 `{error, message}`: `key_store_unavailable` (không có
kho) hoặc `key_store_error` (kho bị khoá, từ chối hoặc báo lỗi).

Popup mã hoá key trước khi gửi: AES-GCM 256 cho key, khoá AES bọc bằng RSA-OAEP SHA-256 với public key của server
(RSA 3072). Private key chỉ nằm trong bộ nhớ của server và được tạo mới mỗi lần server chạy, không ghi ra kho key hay
đĩa. Mục `transport-private-key` mà phiên bản cũ để lại trong kho key được xoá lúc server khởi động.

**Python riêng cho vietsub (chỉ macOS).** Keychain tin theo *binary Python* đọc mục, không theo dự án. Nếu server chạy bằng Python
dùng chung (Homebrew), một script lạ chạy bằng cùng Python đó, ví dụ repo demo tải từ GitHub, đọc được key mà không
bị hỏi. Vì vậy hãy chạy một lần:

```bash
server/scripts/setup-python.sh   # cài Python vào ~/.vietsub/python, ký lại riêng, tạo lại .venv, uv sync
```

Chạy lại script khi muốn nâng cấp Python. Server chạy bằng Python khác vẫn hoạt động, nhưng log cảnh báo, và
`GET /keys` trả `dedicated_python: false` (ngoài macOS là `null`). Khi macOS hỏi quyền Keychain cho mục `vietsub`, chỉ chọn **Always Allow** nếu
hộp hỏi hiện ngay sau khi bạn vừa chạy script hoặc vừa khởi động server. Nếu không rõ hộp hỏi từ đâu ra thì chọn
**Deny**.

Cách này chỉ chặn script lạ dùng Python khác. Code độc nhắm đúng vietsub vẫn gọi được Python riêng, và vẫn đọc được
`server/.env`. Nên dùng key có giới hạn chi tiêu (project key riêng trên OpenAI, nạp ít credit cho dịch vụ
transcription), và không chạy code lạ trên cùng tài khoản macOS.

Các endpoint dưới đây chỉ nhận request từ đúng extension có ID trong `VIETSUB_EXTENSION_ID`; còn lại trả 403
`{error, message}`, kể cả trang `/dashboard`:

- Có `Origin` thì phải là `chrome-extension://<VIETSUB_EXTENSION_ID>`.
- Thiếu `Origin` (Chrome không gửi `Origin` cho GET/PUT/DELETE của extension) thì phải có header
  `X-Vietsub-Extension: <VIETSUB_EXTENSION_ID>` và không được là request cùng origin (`Sec-Fetch-Site: same-origin`).
- `VIETSUB_EXTENSION_ID` trống thì luôn 403 với `error` là `extension_id_missing`; các trường hợp khác là `forbidden_origin`.

| Method | Path | Mô tả | Chi phí |
|---|---|---|---|
| GET | `/keys` | `{keys: [{provider, present, source, mask, updated_at}], dedicated_python, key_store: {label, available}, default_lookup_model, transcriber}`; `mask` = tối đa 6 ký tự đầu + `****`; `transcriber` = `{selected, order, options: [{name, key_provider}]}`, `selected` là `null` khi theo đúng `VIETSUB_TRANSCRIBE_PROVIDERS` | $0 |
| GET | `/keys/public-key` | `{public_key}` (SPKI base64, đổi sau mỗi lần server khởi động) | $0 |
| PUT | `/keys/{provider}` | `{wrapped_key, iv, ciphertext}` → cất vào kho key; payload hỏng, `provider` lệch hoặc quá 5 phút → 400; lỗi kho key → 503 | $0 |
| DELETE | `/keys/{provider}` | xoá mục trong kho key, trả trạng thái mới (về `.env` nếu có); lỗi kho key → 503 | $0 |
| POST | `/keys/{provider}/verify` | gửi request đọc tới dịch vụ (OpenAI `GET /v1/models`, Deepgram `GET /v1/projects`, Rev.ai `GET …/account`, AssemblyAI `GET /v2/transcript?limit=1`, Google Cloud `GET /v1/voices`) → `{valid, reason, message}`; `reason`: `ok \| no_key \| invalid_key \| api_disabled \| no_credit \| rate_limit \| network \| error` | $0 |
| PUT | `/transcriber` | `{provider}` (tên trong `transcriber.options`, hoặc `null` để bỏ chọn) → lưu dịch vụ chép lời ưu tiên, trả đối tượng `transcriber`; dịch vụ chưa có key vẫn lưu được; tên khác → 422; không ghi được file → 500 `{error: "settings_write_failed", message}` | $0 |
| POST | `/lookup` | `{text, sentence, src: "en", tgt: "vi", model?}` → `{lemma, reading, part_of_speech, meaning, …}`; lỗi → `{error: no_key \| invalid_key \| quota \| rate_limit \| timeout \| bad_response, message}` | tốn phí rất nhỏ (một request ngắn) |
| POST | `/subs/{id}/voice` | `{sid}` → `{sid, mime, audio, cached, usage: {chars, cost_usd}}`; `audio` là base64, `null` khi câu không có lời; 404 khi video chưa dịch hoặc không có câu đó; lỗi → `{error: no_key \| invalid_key \| api_disabled \| no_credit \| rate_limit \| timeout \| bad_response, message}` | tốn phí theo số ký tự khi câu chưa có trong cache |
| GET | `/subs/{id}/voice-track` | `{state: none \| stale \| ready, missing_chars, cost_usd, sentences, job, last_error}`: tình trạng file giọng Việt, số ký tự còn phải đọc và chi phí; `job` là việc tạo file chưa xong hoặc `null`; `last_error` là `{code, message}` của lần tạo gần nhất bị lỗi hoặc `null`; 404 khi không có phụ đề dùng được | $0 |
| POST | `/subs/{id}/voice-track` | `{confirmed_chars}` → `{job_id, status}`, theo dõi bằng `GET /jobs/{job_id}`; 409 `{error: chars_changed \| busy, message}` khi cần đọc nhiều ký tự hơn số đã xác nhận, hoặc video đang có việc khác | tốn phí theo số ký tự chưa có giọng |

Tra từ gọi model trong request (mặc định `VIETSUB_TRANSLATE_MODEL`), timeout 20 giây, không retry; chi phí không ghi
vào `meta.json` của video. Body `POST /jobs` và `/review/retranslate` có trường lạ (vd. `keys`) → 422, và mọi lỗi 422
không lặp lại giá trị đã gửi.

**Voice sub** (add-voice-sub): server lấy chữ của câu từ `cues.json`, bỏ tiếng động trong ngoặc vuông và nhãn người nói, rồi
gửi tới Google Cloud Text-to-Speech (giọng `vi-VN-Chirp3-HD-Achernar`; chờ 20 giây, thử lại một lần khi lỗi mạng, quá giờ hoặc
5xx). Cần `GOOGLE_TTS_API_KEY` hoặc key nhập ở tab "Dịch vụ AI"; không có key thì `vietsub serve` cảnh báo. Giọng đã tạo nằm ở
`~/.vietsub/cache/<id>/voice/<sha256>.ogg`, số ký tự đã gửi thành công ở `voice/usage.json`. Nghe lại không tốn phí; xoá thư mục
`voice/` thì mất cả giọng lẫn số đếm. `cost_usd` ước tính theo mục `speech` của `pricing.yaml`, chưa trừ phần miễn phí hằng tháng,
và không cộng vào `meta.json`; trang `/dashboard` ghi riêng cho video có file giọng ([mục 8](#8-file-giọng-việt)).

## 5. Kiểm tra bản dịch (add-translation-review)

Sau mỗi job, server phát hiện bằng code — **$0, không gọi model** — các vấn đề theo câu: từ tiếng Anh trong câu
VI (trừ thuật ngữ của danh sách tự động của video, từ được cho phép, tên riêng, từ viết tắt, code, ký hiệu), chữ ngôn
ngữ khác (Arabic, Cyrillic, CJK…), mất nhãn người nói, tỉ lệ độ dài thấp. Kết quả nằm trong `meta.warnings`,
`meta.review_open` (số câu còn vấn đề) và trong `review.md`; bảng Kiểm tra của extension tính lại theo danh sách cho
phép hiện hành mỗi lần mở. Riêng câu lẫn chữ ngôn ngữ khác được job tự dịch lại **một lần** (~$0.001/câu).

Mọi thao tác sửa đều do client gửi sau khi người dùng bấm **Accept**:

| Method | Path | Mô tả | Chi phí |
|---|---|---|---|
| GET | `/subs/{id}/review` | báo cáo kiểm tra: `counts`, `open`, `ignored` (đếm theo câu), `sentences[]`, `estimate`, `allowlist`, `builtin_allow`; 404 khi chưa có phụ đề | $0 |
| POST | `/subs/{id}/review/retranslate` | `{ids: [int]}` → job `retranslate` (`{job_id, status}`); 422 id lạ/rỗng, 409 khi video có job chưa xong | tốn phí |
| POST | `/subs/{id}/review/ignore` | `{key, ignored: bool}` → bỏ qua/khôi phục một vấn đề của riêng video này, trả báo cáo mới; 409 khi có job | $0 |
| POST | `/review/allowlist` | `{word}` → `{ok, added}`: luôn cho phép một từ tiếng Anh cho mọi video | $0 |
| DELETE | `/review/allowlist` | `{word}` → `{ok, removed}`: gỡ từ khỏi danh sách cho phép (khớp cả số ít/số nhiều), giữ dòng khác và comment, bản trước lưu ở `.bak` | $0 |

`GET /jobs/{job_id}` trả thêm `kind` (`translate` | `retranslate`).

```bash
uv run vietsub review vidCX_dMCu0                          # review.md có các loại cảnh báo mới — $0
curl -s http://127.0.0.1:8765/subs/vidCX_dMCu0/review | python3 -m json.tool | head -40
```

File liên quan:

- `~/.vietsub/english_allowlist.yaml` — danh sách từ tiếng Anh được phép (YAML: danh sách `- từ`, cho phép comment;
  biến `VIETSUB_ALLOWLIST_PATH`). Chưa có file = danh sách rỗng; nút "Luôn cho phép" tự tạo file. Ngoài ra code có sẵn
  một danh sách từ vay mượn/ký hiệu (`BUILTIN_ALLOW` trong `vietsub/validate.py`: `internet`, `video`, `code`, `vector`,
  tên chữ Hy Lạp…). File sai cú pháp → `GET …/review` trả 500 kèm `đường_dẫn:dòng:cột`.
- `~/.vietsub/cache/<id>/translation.next.json` — bản dịch lại đang dở: bản dịch cũ chỉ bị thay khi bản mới có đủ mọi câu, job lỗi thì
  lần chạy sau dịch tiếp phần còn thiếu. `translation.old.json` là bản dịch cũ được cất khi câu nguồn đổi (vd. chép lời lại); số thứ tự
  câu không còn khớp nên server không tự dùng lại, chỉ để tra cứu.
- `~/.vietsub/cache/<id>/review_state.json` — các vấn đề đã bỏ qua của video (`{"ignored": [khoá]}`); không thuộc khoá
  bước nào, làm lại job không xoá.
- `VIETSUB_SPLIT_TRANSCRIBED_SEGMENTS` (mặc định `true`) — với video transcription, tách segment tại `. ? !` nằm giữa
  segment trước khi ghép câu. Đổi biến này làm bước `sentences` bị coi là cũ; `vietsub run <id>` chạy lại từ đó
  (tốn phí dịch lại, không transcription lại).

## 6. Chạy server cho Chrome extension

```bash
uv run vietsub serve          # http://127.0.0.1:8765 — chỉ nhận kết nối từ máy này
curl http://127.0.0.1:8765/health
```

API: `GET /health`, `POST /jobs {video_id, force?}` (`force`: `source` | `translation` | `cues`, `true` =
`translation`), `GET /jobs/{job_id}`, `GET /subs/{video_id}` (design D14), cùng các endpoint kiểm tra ở mục 5. Server từ chối chạy nếu
`VIETSUB_HOST` không phải loopback. Mọi request phải có `Host` là `127.0.0.1`, `localhost` hoặc `[::1]` (cổng bất kỳ), khác thì
400 `{error: "forbidden_host", message}`: trang web lạ không gọi được server bằng cách trỏ tên miền của nó về `127.0.0.1`.

`GET /subs/{video_id}` trả nội dung `cues.json` cộng trường `stale_from`: tên bước sớm nhất (`source`,
`sentences`, `translation`, `cues`) có kết quả trong cache không còn khớp code và cấu hình hiện tại, hoặc
`null`. Phản hồi không có `glossary`, cue không có `terms`. Mỗi cue có `sid`: `id` của câu trong `sentences.json` sinh ra
cue đó (câu dài chia nhiều cue thì các cue cùng `sid`), extension dùng để tua theo câu (phím A/S/D). Video dịch trước
khi có `sid` vẫn có `sid` trong phản hồi (suy từ `sentences.json` theo thời gian) mà không bị coi là phụ đề cũ. `stale_from` (và `sid` bổ sung cho cache cũ) chỉ có trong phản hồi, không có trong `cues.json` trên đĩa hay ở thư mục xuất; tính nó không gọi
dịch vụ trả phí và không sửa cache. `POST /jobs` không kèm `force` trên video đã có phụ đề: mọi bước còn khớp thì
xong ngay, có bước cũ thì chạy job từ bước đó (nút **Làm mới** của extension).

```bash
curl -s http://127.0.0.1:8765/subs/29RNfxge9ws | python3 -c "import json,sys; print(json.load(sys.stdin)['stale_from'])"
```

## 7. Dashboard

Khi server đang chạy (`uv run vietsub serve`), mở trong trình duyệt:

```
http://127.0.0.1:8765/dashboard
```

Trang liệt kê mọi video trong cache (`VIETSUB_CACHE_DIR`), mới cập nhật nhất ở trên: thời điểm cập nhật, ảnh thumbnail,
tiêu đề (link YouTube) với chấm trạng thái phía trước (xanh lá: xong, xanh dương: đang dịch, đỏ: dở dang), thời lượng, nguồn
transcript, số mục kiểm tra còn mở, bước có kết quả cũ, chi phí và cột **Tải về** (`EN`, `VI`, `JSON` → `en.srt`,
`vi.srt`, `cues.json`, tên file `<tiêu đề> [<id>].vi.srt` giống tên file yt-dlp đặt mặc định; thêm `Audio` → `vi.ogg` khi
video có file giọng còn khớp bản dịch, xem [mục 8](#8-file-giọng-việt)). Có ô tìm theo tiêu đề
hoặc ID, bấm tiêu đề cột để sắp xếp. Cửa sổ hẹp (chia đôi màn hình) thì bảng gọn lại; dưới 720px mỗi video là một thẻ. Trang **chỉ đọc**: không sửa
cache, không tạo job, không gọi dịch vụ AI. Muốn dịch lại hay làm mới thì vẫn dùng extension hoặc CLI. Trang không
tự làm mới; tải lại để xem dữ liệu mới. Đổi `VIETSUB_PORT` thì URL đổi theo.

**Ảnh thumbnail** do trình duyệt tải thẳng từ `https://i.ytimg.com` (máy chủ ảnh của YouTube), không lưu trong cache và
không qua server vietsub. Vì vậy khi mở dashboard, Google thấy địa chỉ IP của bạn và ID của các video đang hiện trên màn
hình (ảnh ở xa chỉ tải khi cuộn tới gần); địa chỉ dashboard không được gửi kèm (không có `Referer`). Đây là tài nguyên
duy nhất trang tải từ máy khác. Video không có ảnh, hoặc máy không có mạng, thì chỗ ảnh là khung trống, phần còn lại
vẫn dùng bình thường.

Dữ liệu dạng JSON: `curl -s http://127.0.0.1:8765/videos | python3 -m json.tool`.
Tải file bằng dòng lệnh: `curl -OJ http://127.0.0.1:8765/videos/<id>/files/vi.srt`.

## 8. File giọng Việt

Một file `vi.ogg` (Ogg Opus, một kênh, 32 kbit/s) chứa giọng đọc của cả video, cùng trục thời gian với video và có sẵn mốc
từng câu, để nghe Voice sub trên máy không chạy server.

**Cần cho file giọng:** `GOOGLE_TTS_API_KEY` (hoặc key nhập ở tab "Dịch vụ AI"; không cần khi mọi câu đã có giọng),
`VIETSUB_EXTENSION_ID` và `ffmpeg`. Thiếu `ffmpeg` thì việc tạo file dừng ngay, trước khi tốn phí.

- **Tạo:** từ popup của extension, với video đã dịch. Server chỉ bắt đầu sau khi bạn xác nhận số ký tự và chi phí, và từ
  chối nếu lúc đó cần đọc nhiều hơn số đã xác nhận. Việc tạo chạy nền; video khác vẫn dịch được, còn dịch chính video đó thì
  phải chờ (409 `busy`).
- **Tải:** link `Audio` ở [dashboard](#7-dashboard), hoặc
  `curl -OJ http://127.0.0.1:8765/videos/<id>/files/vi.ogg`. File giọng không được chép vào thư mục xuất.
- **Chi phí:** theo số ký tự, tính bằng mục `speech` của `pricing.yaml` (30 USD mỗi 1 triệu ký tự: 10.000 ký tự khoảng
  $0.30). Chỉ gửi câu chưa có giọng: câu đã nghe bằng Voice sub, hay đã đọc trong lần tạo bị lỗi trước đó, không tốn phí
  lại. Hai câu giống hệt nhau chỉ tính một lần. Chi phí này không cộng vào `meta.json`;
  dashboard ghi riêng ở cột chi phí của video có link `Audio`, vd. `$0.15 + $0.66`: số sau gồm mọi lần đọc giọng của video, kể
  cả lúc nghe Voice sub.
- **Dung lượng:** khoảng 4 MB cho video 17 phút, 17 MB cho video 72 phút.
- **Thời gian:** server đọc ba câu cùng lúc, rồi ghép. Riêng bước ghép mất khoảng 2 phút với video 72 phút (950 câu); lúc đó
  tiến độ đứng khá lâu trong khoảng 90–100%.
- **Lỗi:** giới hạn tốc độ, quá giờ và phản hồi hỏng được thử lại sau 5, 15 rồi 45 giây. Sai key, API chưa bật và hết hạn mức
  thì dừng ngay. Câu đã đọc vẫn được giữ, sửa lỗi xong tạo lại thì chỉ đọc phần còn thiếu. Mở lại popup vẫn thấy lý do của
  lần lỗi gần nhất, cho tới khi tạo lại hoặc khởi động lại server.
- **File cũ:** chữ được đọc hoặc thời gian của một câu đổi thì link `Audio` biến mất và phải tạo lại. Bỏ qua mục trong bảng
  Kiểm tra không làm file cũ.
- **Cloudflare:** đồng bộ bật thì file được đẩy lên R2 ngay sau khi tạo. Đẩy lỗi chỉ ghi cảnh báo, file trên máy vẫn dùng được;
  dashboard cloud chưa có link `Audio` cho tới khi chạy `uv run vietsub push <id>`. File tạo lúc đồng bộ đang tắt cũng vậy.

File nằm ở `~/.vietsub/cache/<id>/voice/track.ogg`, kèm `track.json` để biết còn khớp bản dịch hay không và
`pushed.json` để biết bản nào đang có trên R2.

## Sự cố thường gặp

- **yt-dlp lỗi sau khi YouTube thay đổi:** `uv lock --upgrade-package yt-dlp && uv sync`.
- **`Không tìm thấy ffmpeg`:** cài theo bảng ở [Yêu cầu](#yêu-cầu); Windows cần mở lại terminal sau khi cài.
- **`Máy này không có kho key mà vietsub dùng được`:** xem bảng kho key ở
  [Key dịch vụ AI và tra từ](#key-dịch-vụ-ai-và-tra-từ-remove-glossary-add-word-lookup).
- **`Chưa cấu hình key cho dịch vụ transcription nào`:** thêm ít nhất một key ở [mục 2.1](#21-dịch-vụ-transcription)
  vào `server/.env`, hoặc kiểm tra `VIETSUB_TRANSCRIBE_PROVIDERS`.
- **`… vẫn lỗi tạm thời sau N lần gọi`:** dịch vụ đang chập chờn; chạy lại job sau (job bất đồng bộ sẽ hỏi tiếp job cũ).
- **Nút Vietsub báo không kết nối được server (`Vietsub ✕`):** kiểm tra `serve` đang chạy và địa chỉ trong popup
  extension khớp `VIETSUB_HOST`/`VIETSUB_PORT` (mặc định `http://127.0.0.1:8765`).
- **Đổi cấu hình rồi chạy lại tốn phí:** xem design D12 — bước nào có cấu hình đổi thì bước đó và các bước sau chạy lại.
