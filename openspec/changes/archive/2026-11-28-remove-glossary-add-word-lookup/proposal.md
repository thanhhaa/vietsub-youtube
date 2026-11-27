# Proposal

## Why

Glossary tự động hiện tốn một lượt gọi mô hình cho mỗi video, chọn thuật ngữ theo ý mô hình chứ không theo từ người xem thật sự không biết, và kéo theo cả một hệ thống ghi đè / luôn dịch / xung đột khá nặng trong bảng Kiểm tra. Change này đổi sang cách học chủ động: tự bấm vào từ trong dòng tiếng Anh để tra cách đọc và nghĩa, và chỉ những từ đã tra mới vào glossary. Đồng thời, key của dịch vụ AI nên nhập được ngay trong extension thay vì chỉ sửa `server/.env`, để chuẩn bị cho việc mở rộng sang ngôn ngữ đích khác ngoài tiếng Việt.

## What Changes

- **BREAKING** Bỏ bước tạo glossary tự động (`glossary_llm`) khỏi pipeline, cùng file glossary ghi đè, danh sách "luôn dịch" (`từ: ~`), áp lại glossary (`reglossary`), gợi ý nghĩa, ghi glossary từ bảng Kiểm tra, cảnh báo nghĩa glossary và cảnh báo xung đột cho phép/luôn dịch.
- **BREAKING** Thuật ngữ giữ nguyên tiếng Anh trong câu VI không còn lấy từ glossary mà từ **danh sách giữ nguyên của video** = danh sách mô hình tự chọn (từ, cách viết khác, phiên âm IPA; không nghĩa, không hiển thị; sinh cùng lượt tạo tóm tắt chủ đề) ∪ danh sách từ tiếng Anh được cho phép của người dùng. Thêm/gỡ từ trong danh sách cho phép chỉ áp dụng cho lần dịch sau, không làm video cũ bị coi là cũ. Tên riêng, từ viết tắt, code, công thức, ký hiệu vẫn giữ nguyên như trước. Bản dịch bỏ mất thuật ngữ thì bỏ qua: không dịch lại, không cảnh báo.
- **BREAKING** Xoá dữ liệu glossary cũ (`glossary_llm.json` của mọi video, file glossary ghi đè) bằng lệnh `vietsub cleanup-glossary`, không dùng lại. Video cũ khi làm mới tạo lại tóm tắt và danh sách từ đầu (tốn phí).
- Thêm lệnh **làm mới hàng loạt** `vietsub refresh-stale`: liệt kê mọi video có phụ đề cũ kèm chi phí ước tính, hỏi xác nhận rồi làm mới lần lượt.
- **BREAKING** `force` không còn bước `glossary`; làm lại không chỉ định bước bắt đầu từ `translation`. Phản hồi `/subs`, `cues.json` và `review.md` không còn `glossary` và `terms`.
- Thêm **tra từ trong dòng EN**: bấm một từ (hoặc kéo chọn một cụm) trên dòng phụ đề tiếng Anh của overlay, video tạm dừng và hộp hiện ba nút:
  - **"Dịch nghĩa"**: server local gọi AI và extension hiện **cách đọc** (IPA với tiếng Anh), từ loại và **nghĩa theo ngữ cảnh câu** bằng ngôn ngữ đích. Chỉ để xem, không lưu.
  - **"Thêm vào glossary"**: lưu từ kèm cách đọc và nghĩa; dùng lại kết quả vừa dịch nếu có, chưa có thì tra một lần rồi lưu.
  - **"Phát âm"**: đọc to bằng giọng đọc có sẵn của Chrome (`speechSynthesis`), miễn phí, không cần key hay server.
- Glossary trở thành **sổ từ của người dùng**: chỉ chứa từ người dùng bấm "Thêm vào glossary" (lưu trong extension, dùng chung mọi video). Khung thuật ngữ trên overlay và hộp nổi hiện các từ trong sổ khi chúng xuất hiện trong câu EN đang phát, kể cả với phụ đề nạp từ `.srt`.
- Popup chia **tab**: "Phụ đề" (nội dung popup hiện tại), "Glossary" (xem, xoá từ trong glossary), "Dịch vụ AI".
- Tab **"Dịch vụ AI"** cho nhập key của đúng các dịch vụ app đang dùng: OpenAI (dịch, tra từ, Whisper), Deepgram, Rev.ai (access token), AssemblyAI; có nút kiểm tra key và xoá; key đã lưu chỉ hiện vài ký tự đầu rồi `****`, không xem lại được; chọn ngôn ngữ đích và model tra từ. Không cho thêm dịch vụ khác trong change này. Tên tab là "Dịch vụ AI" chứ không phải "Khoá AI", vì tab còn chọn model và sau này có thể thêm Claude, Grok, Gemini.
- **Mọi lần gọi AI đi qua server local** (tạo phụ đề, dịch lại, tra từ, kiểm tra key). **Key chỉ nằm ở server**: nhập ở tab "Dịch vụ AI" thì được mã hoá bằng public key của server ngay trong popup rồi mới gửi, server cất vào **macOS Keychain**; vẫn dùng được `server/.env`. Extension không lưu key, nên xem storage hay tab Network trong DevTools đều không thấy key gốc. Đánh đổi: tra từ cần server đang chạy.
- Chọn **ngôn ngữ đích** trong tab "Dịch vụ AI": hiện chỉ có Tiếng Việt, nhưng dữ liệu tra từ và glossary mang cặp ngôn ngữ (`en→vi`) để sau này thêm Trung, Hàn, Nhật, Đức… mà không phải đổi định dạng.
- Cập nhật quy ước dự án trong `openspec/config.yaml` và README: bỏ quy tắc "key chỉ nằm trong server/.env", bỏ khung nghĩa do mô hình tạo; quy ước giữ thuật ngữ tiếng Anh viết lại theo danh sách giữ nguyên (D115); quy tắc key viết lại theo cách key chỉ nằm ở server (D120).

## Capabilities

### New Capabilities
- `word-lookup`: chọn từ/cụm trên dòng EN của overlay, gọi AI tra cách đọc và nghĩa theo ngữ cảnh, hiển thị kết quả, xử lý lỗi key/quota, tham số hoá theo cặp ngôn ngữ.
- `ai-providers`: tab "Dịch vụ AI" trong popup, danh sách dịch vụ cố định; key mã hoá khi gửi, cất ở macOS Keychain của server, không bao giờ trả ra; nguồn key Keychain → `.env`; kiểm tra key qua server; chọn ngôn ngữ đích và model tra từ.

### Modified Capabilities
- `term-glossary`: bỏ toàn bộ glossary tự động và file ghi đè; thay bằng glossary của người dùng tạo từ các lần tra từ, so khớp với câu EN để hiển thị.
- `youtube-overlay`: khung thuật ngữ lấy từ glossary của người dùng; "Không lộ khoá API" giữ ý cũ, nói rõ thêm cả tra từ và kiểm tra key đều qua server; bỏ các thao tác glossary/luôn dịch/xung đột khỏi bảng Kiểm tra; popup chia tab.
- `floating-caption`: khung thuật ngữ trong hộp nổi lấy từ glossary của người dùng.
- `subtitle-translation`: thêm danh sách thuật ngữ giữ nguyên của video (tự động ∪ danh sách cho phép); giữ thuật ngữ theo danh sách này thay vì glossary; bỏ dịch lại và cảnh báo khi thiếu thuật ngữ; request dịch không còn nghĩa thuật ngữ; video cũ tạo lại từ đầu.
- `translation-review`: phát hiện từ tiếng Anh không còn dựa vào glossary; bỏ cảnh báo nghĩa glossary, gợi ý nghĩa, ghi file ghi đè, giải quyết xung đột.
- `translation-jobs`: bước làm lại không còn `glossary`; yêu cầu tạo job không nhận key (key lấy từ Keychain/`.env`); thêm lệnh dọn glossary cũ và làm mới hàng loạt; phụ đề trả về và `review.md` không còn glossary/thuật ngữ.
- `subtitle-file-import`: `cues.json` không còn đọc `glossary`/`terms`; khung thuật ngữ hiện theo glossary của người dùng với mọi nguồn nạp tay.
- `subtitle-export`: bản xuất không còn được ghi lại do áp lại glossary; `cues.json` không còn `glossary`/`terms`.
- `cloud-dashboard`: không còn đồng bộ lên R2 do áp lại glossary.

## Impact

- **Phụ thuộc change khác:** dựa trên `add-transcribe-providers` (Deepgram, Rev.ai, AssemblyAI và cấu hình key tương ứng). Change đó đã merge vào `main` (5a6e0da) và nhánh này đã rebase lên đó.
- **Server:** xoá `glossary.py`, `overrides_writer.py`, `prompts/glossary.md`, `prompts/suggest_meaning.md`; sửa `pipeline.py`, `cache.py` (bỏ bước `glossary_llm`), `translate.py` + `prompts/translate.md`, `validate.py`, `review.py`, `review_actions.py`, `resegment.py`, `models.py`, `api.py` (bỏ `/reglossary`, `/review/suggest`, `/review/glossary`; thêm `/keys*`, `/lookup`); `cli.py`, `export.py`, `config.py`, `static/` dashboard nếu có hiện glossary; module mới `key_store.py`, `transport_crypto.py`, `providers.py`, `summary.py`, `prompts/lookup.md`, `prompts/summary.md`; dependency mới `keyring`, `cryptography`.
- **Extension:** `manifest.json` không thêm host nào, `popup.html`/`popup.js` (tab), module mới cho tra từ, sổ từ, phát âm, mã hoá key (Web Crypto), `background.js`/`api.js` (gọi `/keys*`, `/lookup` của server), `content.js`, `floating.js`, `cues.js`, `panel.js`, `review.js`, `overlay.css`.
- **Dữ liệu:** phụ đề cũ trong cache vẫn đọc được. `glossary_llm.json` và file glossary ghi đè bị xoá bằng lệnh dọn (D121). Video đã dịch sẽ báo "phụ đề cũ" từ bước `translation`; bấm "Làm mới" để tạo lại.
- **Bảo mật:** key không nằm trong extension; trên đường popup → server chỉ có bản mã hoá; ở server nằm trong macOS Keychain. Endpoint key và tra từ chỉ nhận origin của extension. Ai có quyền vào tài khoản macOS vẫn lấy được key (xem rủi ro trong design).

## Out of scope

- Ngôn ngữ đích khác ngoài Tiếng Việt (chỉ chuẩn bị định dạng dữ liệu và prompt), và video nguồn không phải tiếng Anh.
- Dịch vụ AI ngoài danh sách (Anthropic, Gemini, OpenRouter, Ollama…), và đăng nhập bằng tài khoản ChatGPT/Claude thay cho API key.
- Chrome built-in AI (Translator API, Prompt API / Gemini Nano) làm nguồn tra từ.
- Tạo transcript ngay trong extension (thu audio bằng `tabCapture`, `ffmpeg.wasm`…).
- Tra từ trong hộp nổi và trong bảng Kiểm tra; tra từ trên dòng VI; tra từ khi server local tắt.
- Đồng bộ glossary của người dùng lên server, Cloudflare R2 hay giữa các máy; xuất glossary ra Anki/CSV.
- Tự dịch lại các video cũ sau khi đổi prompt dịch.
- Đưa server lên cloud (Cloudflare Containers, lưu key trên cloud, đăng nhập thật, public lên Chrome Web Store). Đây là change riêng `deploy-cloudflare`; change này chỉ chuẩn bị interface `KeyStore` để change đó thay chỗ lưu key.
