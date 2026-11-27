# Design

## Context

- Pipeline hiện là `source → sentences → glossary_llm → translation → cues`. Bước `glossary_llm` sinh **cả** danh sách thuật ngữ **lẫn** tóm tắt chủ đề video. Tóm tắt này được prompt dịch dùng làm ngữ cảnh, nên khi bỏ glossary phải giữ lại phần tóm tắt.
- Glossary đi qua rất nhiều chỗ. Ở server: `glossary.py`, `overrides_writer.py`, `validate.py` (missing terms, gloss issues, locate terms), `review.py`, `review_actions.py`, `resegment.py` (gắn `terms` cho cue), `translate.py` (dịch lại vì thiếu thuật ngữ), `cache.py` (khoá bước), `api.py` (`/reglossary`, `/review/suggest`, `/review/glossary`, allowlist kèm resolve). Ở extension: `cues.js` (`buildGlossaryMap`, `termLines`), `content.js`, `floating.js`, `panel.js`, `review.js`, `api.js`.
- Extension là MV3, JavaScript thuần, không bundler. `api.js` chạy trong service worker và là điểm duy nhất gọi mạng. Content script nói chuyện với nó qua `chrome.runtime` message.
- Change `add-transcribe-providers` (đã merge vào `main` ở 5a6e0da, đã archive) đổi `transcribe.py`, `config.py`, `models.py`, `pipeline.py`, `review.py`, và thêm `DEEPGRAM_API_KEY`, `REVAI_ACCESS_TOKEN`, `ASSEMBLYAI_API_KEY`. Nhánh này đã rebase lên đó.

### Kết quả nghiên cứu: extension có gọi AI trực tiếp được không?

- **Gọi API AI qua HTTP: được.** Service worker của MV3 gọi `fetch` tới mọi host khai báo trong `host_permissions` mà không bị CORS chặn. Content script thì vẫn bị CORS như trang web, nên mọi request phải đi qua service worker. OpenAI nhận request từ service worker bình thường. Anthropic cũng nhận nhưng cần header `anthropic-dangerous-direct-browser-access: true`; dịch vụ này nằm ngoài phạm vi. Tuy làm được, change này **không** gọi thẳng từ extension: key sẽ lộ trong storage và tab Network của DevTools (xem D107).
- **Tạo transcript ngay trong extension: không thực tế.** Pipeline cần file audio của video. yt-dlp và ffmpeg là chương trình native, không chạy được trong extension. Muốn tự lấy luồng audio của YouTube thì phải giải chữ ký và token PO, và cách này dễ hỏng. Thu audio bằng `tabCapture`/offscreen document thì phải phát hết video theo thời gian thực (60–80 phút), sau đó vẫn phải gửi file lên Deepgram/Whisper. Phụ đề có sẵn của YouTube đọc được từ trang, nhưng server đã làm việc đó. Vì vậy transcription vẫn chạy ở server.
- **Chrome built-in AI:** Translator API có từ Chrome 138, và Prompt API (Gemini Nano) dùng được trong extension. Chúng miễn phí và chạy trên máy, nhưng Translator không trả cách đọc, còn Gemini Nano cần phần cứng mạnh (GPU hoặc nhiều RAM) mà máy phổ thông khó đáp ứng. Hướng này để ngoài phạm vi, có thể làm phương án dự phòng sau.

### Kết quả nghiên cứu: các dịch vụ có dịch tiếng Anh sang ngôn ngữ khác không?

| Dịch vụ | Dịch văn bản | Ngôn ngữ đích liên quan | Dùng cho phụ đề được không |
|---|---|---|---|
| OpenAI (LLM) | Có, dịch bằng prompt | Mọi ngôn ngữ mô hình biết (vi, zh, ko, ja, de…) | Có. Đây là cách app đang dịch, giữ được ngữ cảnh, tóm tắt và căn theo câu. Riêng endpoint dịch của Whisper chỉ dịch audio **sang tiếng Anh**, không dùng được. |
| AssemblyAI | Có (Speech Understanding → Translation, 86 ngôn ngữ) | Có `vi`, `zh` (không tách giản thể/phồn thể), `ko`, `ja`, `de` | Khó. Kết quả là **một khối văn bản** theo từng ngôn ngữ, không có timestamp; chỉ tách theo utterance khi bật `speaker_labels` + `match_original_utterance`. Không nhận tóm tắt chủ đề hay quy tắc giữ thuật ngữ, và chỉ dịch được transcript do chính AssemblyAI tạo. |
| Rev.ai | Có tham số `translation` trong job async (từ 01/2024) | Chưa xác minh được danh sách: trang FAQ trả 403. Kết quả tìm kiếm nêu khoảng 11 ngôn ngữ (có ja, ko, de), không thấy Vietnamese | Không. Không chắc có tiếng Việt, và cũng chỉ dịch transcript của Rev. |
| Deepgram | Không có tính năng dịch (changelog đến 08/2026 chỉ có cải tiến chép lời) | — | Không |

Kết luận: dịch câu phụ đề và tra từ (cần IPA, từ loại, nghĩa theo ngữ cảnh) chỉ làm được bằng LLM, tức OpenAI trong danh sách hiện tại. Deepgram, Rev.ai, AssemblyAI chỉ dùng để chép lời. Khi thêm Trung/Hàn/Nhật/Đức, phần dịch vẫn đi qua OpenAI; chỉ cần thêm ngôn ngữ đích vào `langs.js` (D119) và prompt. Không thêm lựa chọn "dịch bằng AssemblyAI".

## Goals / Non-Goals

**Goals:**
- Key không bao giờ xuất hiện dạng gốc trong extension: không trong storage, không trong tab Network, không trong DOM.
- Tra từ chạy với phụ đề từ bất kỳ nguồn nào (server, `.srt`, `cues.json`), miễn server local đang chạy.
- Gỡ glossary khỏi server sạch sẽ: không để lại endpoint hay trường dữ liệu "chết", nhưng vẫn đọc được cache cũ mà không lỗi.
- Định dạng dữ liệu tra từ và glossary sẵn sàng cho ngôn ngữ đích khác mà không cần migrate.

**Non-Goals:**
- Không đổi thuật toán ghép câu, chia cue hay bám khoảng lặng.
- Không tra từ khi server tắt (chấp nhận để đổi lấy việc key không nằm trong trình duyệt). Phát âm và từ đã lưu vẫn dùng được.
- Không cho server dịch sang ngôn ngữ khác tiếng Việt.

## Decisions

### D107. Mọi lần gọi AI đi qua server local; extension không giữ key
Tạo phụ đề, dịch lại, tra từ và kiểm tra key đều là request từ service worker tới server local, không kèm key. Server cất key và là bên duy nhất gọi OpenAI, Deepgram, Rev.ai, AssemblyAI. Extension chỉ chạm vào key một lần, lúc người dùng bấm "Lưu": key được mã hoá bằng public key của server (D124) rồi gửi đi, sau đó ô nhập bị xoá trắng.
- *Phương án khác:* Hybrid (extension giữ key, tra từ gọi thẳng OpenAI). Tra từ chạy được khi server tắt, nhưng key nằm trong `chrome.storage.local` và hiện ở header `Authorization` trong tab Network của service worker. Yêu cầu là xem storage hay Network đều không thấy key, nên bị loại.
- *Phương án khác:* Hybrid có mã hoá key trong storage (AES-GCM, khoá không xuất ra được). Storage chỉ còn chuỗi mã hoá, nhưng header `Authorization` vẫn lộ key gốc mỗi lần tra từ. Bị loại vì cùng lý do.
- *Phương án khác:* chỉ extension. Không làm được với video không có phụ đề (xem phần nghiên cứu).

### D108. Kho key là một interface; bản đầu dùng macOS Keychain qua `keyring`
`server/vietsub/key_store.py` định nghĩa `KeyStore` (`typing.Protocol`) gồm `get(provider) -> SecretStr | None`, `set(provider, value, updated_at)`, `delete(provider)`, `updated_at(provider)`, cùng `get_blob(name)`/`set_blob(name, value)` cho private key của D124. Phần còn lại của server (API, job, tra từ, `transport_crypto.py`) chỉ phụ thuộc vào `KeyStore`, không gọi `keyring` trực tiếp. `Settings` có `key_store: Literal["keychain"] = "keychain"`, và hàm `make_key_store(settings)` chọn bản cài đặt.

Bản cài đặt duy nhất trong change này là `KeychainKeyStore`: dùng thư viện `keyring` (backend macOS Keychain), service `vietsub`, username là id dịch vụ (`openai`, `deepgram`, `revai`, `assemblyai`). Change `deploy-cloudflare` về sau sẽ thêm một bản cài đặt lưu trên Cloudflare: D1 mã hoá hai lớp, khoá chủ trong Secrets Store. Bản đó chỉ cần thêm một giá trị cho `key_store`, không phải sửa nơi gọi. Hàm `resolve(store, settings, provider) -> SecretStr | None` đọc `KeyStore` trước, rồi tới key tương ứng trong `Settings` (từ `server/.env`). Hàm `status()` trả mỗi dịch vụ `{present, source: "keychain" | "env" | None, mask, updated_at}`, trong đó `mask` = tối đa 6 ký tự đầu + `****`. `updated_at` lưu trong một mục Keychain riêng `vietsub-meta`, không ghi ra file. Extension không lưu gì về key; mỗi lần mở tab "Dịch vụ AI", popup gọi `GET /keys`. Cài đặt không bí mật lưu ở `chrome.storage.local` khoá `aiSettings` = `{targetLang, lookupModel}`.
- Test dùng `MemoryKeyStore` (bản cài đặt trong bộ nhớ, chỉ cho test) cho mọi test ngoài `key_store`. Test của `KeychainKeyStore` dùng backend `keyring` giả (fixture `set_keyring`), không đụng Keychain thật.
- *Phương án khác:* gọi `keyring` thẳng ở mọi nơi. Đơn giản hơn chút, nhưng khi lên cloud phải sửa khắp nơi. Bị loại vì đã định làm change cloud riêng.
- *Phương án khác:* server ghi key vào `server/.env`. File chữ thường trên đĩa, dễ lọt vào backup hay commit nhầm, và Claude không được đọc/sửa `.env*`. Bị loại.
- *Phương án khác:* file key mã hoá bằng passphrase. Phải nhập passphrase mỗi lần khởi động server. Keychain đã được khoá theo mật khẩu đăng nhập macOS nên không cần.

**Python riêng cho vietsub (2026-11-26).** Keychain tin theo *chương trình* đọc mục (binary Python và chữ ký code của nó), không theo script hay dự án. Nếu server chạy bằng Python dùng chung (Homebrew hay bản uv mặc định), thì mọi script khác chạy bằng chính Python đó, ví dụ một repo demo tải từ GitHub, cũng đọc được các mục `vietsub` mà không có hộp hỏi. Vì vậy server chạy bằng một bản Python chỉ dành cho vietsub:
- Script `server/scripts/setup-python.sh` cài CPython do uv quản lý (theo `server/.python-version`) vào thư mục riêng `~/.vietsub/python` (`UV_PYTHON_INSTALL_DIR`). Script ký lại binary đó kiểu ad-hoc với identifier `vietsub.python` (`codesign --force --sign - --identifier vietsub.python`), để code hash của nó khác mọi bản Python khác trên máy, kể cả bản uv cùng phiên bản. Sau đó script tạo lại `server/.venv` từ binary này (`uv venv --python <đường dẫn>`, `uv sync`). Script chạy lại nhiều lần được. Nâng cấp Python thì chạy lại script; chữ ký đổi nên macOS hỏi quyền lại một lần.
- `make_key_store()` kiểm tra `sys.executable` (đã giải symlink) có nằm trong `~/.vietsub/python` không. Không nằm trong đó thì server vẫn chạy, nhưng log cảnh báo một lần, kèm lệnh chạy script. `GET /keys` trả thêm `dedicated_python: bool`, để tab "Dịch vụ AI" hiện lời nhắc.
- *Giới hạn:* cách này chỉ chặn script lạ chạy bằng Python khác, là trường hợp phổ biến. Code độc nhắm đúng vietsub mà gọi thẳng `~/.vietsub/python/…/python3` thì Keychain vẫn tin, và nó vẫn đọc được `server/.env`. Biện pháp chính vẫn là key có giới hạn chi tiêu và không chạy code lạ trên tài khoản này (ghi trong README, task 9.2). Keychain so khớp ứng dụng đã ký ad-hoc theo code hash hay theo đường dẫn chưa được kiểm chứng trên máy. Task 4.7 phải xác nhận rằng đọc mục `vietsub` bằng Python Homebrew thì hiện hộp hỏi, còn bằng Python của vietsub thì không.
- *Phương án khác:* đặt ACL của mục thành "Ask for Keychain password". An toàn nhất, nhưng mỗi job hay mỗi lần tra từ đều phải xác nhận, nên job chạy nền bị chặn. Không chọn.

### D109. Danh sách dịch vụ cố định, kiểm tra key qua server
Server có `providers.py` khai báo đúng 4 dịch vụ: `id`, nhãn, loại key, request kiểm tra (đọc, không tốn phí). Request kiểm tra dự kiến: OpenAI `GET /v1/models`, Deepgram `GET /v1/projects`, Rev.ai `GET /speechtotext/v1/account`, AssemblyAI `GET /v2/transcript?limit=1`; phải đối chiếu tài liệu chính thức khi implement. Gọi bằng `urllib` như các adapter ASR. Extension có `providers.js` chỉ chứa id, nhãn và loại key để vẽ tab. `manifest.json` **không** thêm host của dịch vụ AI.

Endpoint mới (đều qua kiểm tra `Origin`, xem D125): `GET /keys` (trạng thái), `GET /keys/public-key`, `PUT /keys/{provider}` (payload mã hoá), `DELETE /keys/{provider}` (chỉ xoá mục Keychain), `POST /keys/{provider}/verify`.
- *Mở rộng về sau:* thêm Claude, Grok, Gemini là thêm một mục vào `providers.py`/`providers.js` và một adapter gọi API ở server. Vì vậy tab tên "Dịch vụ AI" chứ không phải "Khoá AI".

### D110. Tra từ ở server bằng OpenAI với structured output
Endpoint `POST /lookup` nhận `{text, sentence, src, tgt, model?}`, gọi Chat Completions qua `LLMClient` có sẵn với JSON schema `{lemma, reading, part_of_speech, meaning}`. Model là `model` trong request hoặc model dịch mặc định, reasoning effort thấp nhất, timeout 20 giây, không retry. Prompt nằm ở `prompts/lookup.md`, nhận từ/cụm, câu EN đầy đủ, tên ngôn ngữ đích và hệ phiên âm của ngôn ngữ nguồn (`en` → IPA giọng Anh, theo D126). Lỗi trả về dạng `{error: code}` với `code` thuộc `no_key`, `invalid_key`, `quota`, `rate_limit`, `timeout`, `bad_response`. Extension tự thêm `server_down` khi không kết nối được, rồi đổi mã thành thông báo tiếng Việt. Chi phí tra từ không ghi vào `meta.json` của video.
- *Phương án khác:* dùng API từ điển miễn phí (cho IPA) rồi ghép với Chrome Translator. Không cho nghĩa theo ngữ cảnh và tra cụm chuyên ngành kém.

### D126. Phong cách nghĩa trong glossary: ngắn gọn, theo bộ mẫu
Bộ mẫu lấy từ 6 video (`29RNfxge9ws`, `6FkRvTtUc-o`, `Ti5vfu9arXQ`, `2y5NfYwoTeo`, `DFwwahGgRw`, `vlfCjWuv4es`). Mẫu này thay cho kiểu "diễn giải 3–12 từ, nói nó LÀ GÌ" của prompt glossary cũ. Quy tắc rút ra, viết vào `prompts/lookup.md`:
- **Dạng hiển thị:** `<Từ> /<IPA>/ (<từ loại>): <Nghĩa>`, chữ cái đầu của từ và của nghĩa viết hoa. Từ viết tắt và tên riêng giữ nguyên cách viết (`AI`, `ReLU`, `AlexNet`).
- **Nghĩa ngắn:** ưu tiên tên tiếng Việt quen dùng (Habit → Thói quen; Neural network → Mạng nơ-ron; Activation function → Hàm kích hoạt). Thường 1–6 từ, tối đa 12.
- **Hai cách dịch** cách nhau bằng ` / ` khi cả hai đều hay gặp (Self-improvement → Sự phát triển / hoàn thiện bản thân; Bottleneck → Điểm nghẽn / Nút thắt gây chậm trễ).
- **Chú thích ngắn trong ngoặc** chỉ khi tên dịch chưa đủ hiểu (Underworld → Âm phủ / thế giới lòng đất (trong thần thoại); Perfectionism → Chủ nghĩa hoàn hảo (sợ mắc lỗi); AI winter → Mùa đông AI (giai đoạn bị ghẻ lạnh)).
- **Theo ngữ cảnh câu** (Question trong phỏng vấn → Câu hỏi / Đề bài; Compute → Tài nguyên máy tính; Capacity của mô hình → Sức chứa / Số lượng tham số).
- **Tên riêng, model, dataset:** nói nó là gì kèm tên (AlexNet → Mô hình AlexNet; ImageNet → Tập dữ liệu ImageNet). **Từ viết tắt:** dịch nghĩa đầy đủ (AI → Trí tuệ nhân tạo).
- **Không đưa chi tiết riêng của video** (tỉ lệ điểm, tên người nói), vì glossary dùng chung cho mọi video. Mẫu "Problem sets (Bài tập về nhà - chiếm 65%)" chỉ giữ phần "Bài tập về nhà". Mốc lịch sử đúng ở mọi nơi thì được giữ (Perceptron → Mạng nơ-ron đơn giản nhất (1958)).
- **IPA giọng Anh** kiểu Cambridge, tách âm tiết bằng dấu chấm (/ˈhæb.ɪt/, /ˌbæl.əˈriː.nə/); cụm từ phiên âm từng từ (/tɜːn əˈraʊnd/). Điều này chốt luôn câu hỏi Mỹ hay Anh, theo bộ mẫu. `reading` của danh sách thuật ngữ tự động (D115) dùng cùng quy ước.
- **Từ loại** viết tắt tiếng Anh: `n`, `v`, `adj`, `adv`, `phr v`, `prep`, `abbr`… Cụm động từ giữ nguyên cả cụm (Turn around, Let go). Dạng gốc của danh từ là số ít (Tensors → Tensor).

Prompt có 8–10 ví dụ few-shot lấy từ mẫu trên, trộn từ đời thường và thuật ngữ máy học. Schema thêm mô tả cho từng trường. Server không cắt nghĩa dài mà chỉ dựa vào prompt; chất lượng được kiểm bằng tay ở task 7.5 với các từ trong mẫu.
- *Phương án khác:* giữ kiểu diễn giải dài của glossary cũ. Bị loại vì cần ngắn gọn, và khung thuật ngữ hiện nhiều dòng thì nghĩa dài sẽ che video.
- *Phương án khác:* server cắt nghĩa quá 12 từ. Bị loại vì cắt giữa chừng làm sai nghĩa; nghĩa dài là lỗi của prompt.

### D111. Chọn từ bằng span riêng cho từng từ, không dùng text selection của trình duyệt
Khi vẽ dòng EN, `content.js` tách câu thành token (từ và phần không phải từ). Mỗi từ là một `<span>` có `pointer-events: auto`, còn phần còn lại của overlay vẫn `pointer-events: none`. `mousedown` trên span thì bắt đầu chọn, di chuột qua các span cùng cue thì mở rộng vùng chọn, `mouseup` thì mở hộp tra từ với ba nút "Thêm vào glossary", "Dịch nghĩa", "Phát âm". Hộp giữ kết quả "Dịch nghĩa" gần nhất của từ đang chọn trong bộ nhớ, để "Thêm vào glossary" dùng lại mà không gọi AI lần nữa. Từ đã có trong glossary thì hộp hiện ngay mục đã lưu, kèm "Tra lại" và "Phát âm". Mọi sự kiện chuột trên span đều gọi `stopPropagation` và `preventDefault`, để player YouTube không phát/dừng và không hiện thanh điều khiển. Hộp tra từ là phần tử con của overlay, chỉ gán nội dung qua `textContent`, và đóng bằng Esc, bấm ra ngoài hoặc nút ×. Video bị dừng khi hộp mở, và chỉ phát tiếp khi trước đó nó đang phát (lưu lại `wasPlaying`).
- *Phương án khác:* dùng `window.getSelection()` trên văn bản overlay. Player YouTube bắt `mousedown` để kéo/tua, và overlay đang không nhận chuột, nên cách này không ổn định.

### D122. Phát âm bằng `speechSynthesis` của trình duyệt
Content script gọi `window.speechSynthesis.speak(new SpeechSynthesisUtterance(text))` với `lang = "en-GB"` (lấy theo `src` qua `langs.js`, thêm trường `ttsLang`), tốc độ 0.9. Giọng được chọn bằng `getVoices()`: ưu tiên `en-GB` (khớp IPA giọng Anh của D126), rồi tới mọi giọng `en-*`; không có thì báo lỗi trong hộp. `getVoices()` có thể trả rỗng lúc đầu, nên phải chờ sự kiện `voiceschanged` tối đa 1 giây. Bấm lại khi đang đọc thì `cancel()` rồi đọc lại. Cú bấm nút là thao tác của người dùng nên Chrome cho phát âm thanh. Không qua service worker, không gọi mạng.
- *Phương án khác:* OpenAI TTS. Giọng tự nhiên hơn nhưng tốn phí mỗi lần và cần key; chọn giọng Chrome.

### D123. Làm mới hàng loạt bằng lệnh `vietsub refresh-stale`
Lệnh quét cache, lấy mọi video có `stale_from` khác `null`, rồi in bảng: id, tiêu đề, bước cũ, chi phí ước tính. Chi phí ước tính lấy từ chi phí mô hình (không gồm audio) của lần dịch trước trong `meta.json`, vì độ dài transcript không đổi. Bước cũ là `source` thì cộng thêm phí audio theo số phút và giá của dịch vụ transcription đã dùng. Lệnh in tổng chi phí, hỏi `y/N`, và chỉ chạy khi người dùng gõ `y` hoặc có `--yes`. `--dry-run` chỉ in bảng.
- Các video chạy **lần lượt**, mỗi video là một lần chạy pipeline không chỉ định bước, giống nút "Làm mới". Key lấy từ `server/.env`.
- Video lỗi thì ghi lại rồi chạy video kế tiếp. Cuối lệnh in số video thành công, lỗi và tổng chi phí thực tế.
- Ctrl+C thì dừng sau video đang chạy; video đó vẫn tiếp tục được nhờ cache theo bước.
- *Phương án khác:* nút trong popup hoặc dashboard. Lệnh CLI đơn giản hơn, xem trước được toàn bộ chi phí, và không giữ popup mở suốt nhiều giờ.

### D112. Glossary của người dùng ở `chrome.storage.local`, mỗi cặp ngôn ngữ một khoá
Khoá `glossary:en-vi` chứa map `normKey → entry`. `normKey` là chữ thường, khoảng trắng gộp lại. Entry gồm `{term, src, tgt, lemma, reading, pos, meaning, context, videoId, addedAt, updatedAt}`. Giới hạn 5000 mục, quá thì bỏ mục có `updatedAt` cũ nhất. Ước tính khoảng 2–3 MB, dưới quota 10 MB của `storage.local`, và vẫn chừa chỗ cho phụ đề nạp tay. Content script và hộp nổi nghe `chrome.storage.onChanged` để vẽ lại khung thuật ngữ.
- *Phương án khác:* lưu glossary ở server (YAML). Glossary sẽ không có khi server tắt, mà tra từ thì phải chạy được khi không có server.
- *Phương án khác:* dùng IndexedDB. Dung lượng lớn hơn nhưng API phức tạp hơn, và cả service worker lẫn content script đều phải mở DB riêng. 5000 mục là đủ.

### D113. So khớp từ của glossary trong câu EN ở `cues.js`
Mỗi mục được biên dịch thành một regex và cache lại: `(?<![\p{L}\p{N}])` + các từ nối bằng `\s+` + `(?:s|es)?` ở cuối + `(?![\p{L}\p{N}])`, với cờ `iu`. Hàm `glossaryLines(cue, glossary)` trả các mục theo thứ tự xuất hiện trong câu, không trùng. Hàm thay cho `buildGlossaryMap`/`termLines` và dùng chung cho overlay lẫn hộp nổi.
- *Phương án khác:* lemmatize đầy đủ (ví dụ "ran" → "run"). Cách này cần thư viện NLP, quá nặng cho JavaScript thuần không bundler.

### D114. Bỏ bước `glossary_llm`, thêm bước nội bộ `summary`
`STEPS = (source, sentences, summary, translation, cues)`. Bước `summary` gọi mô hình một lần trên transcript, trả về tóm tắt chủ đề **và danh sách thuật ngữ giữ nguyên tự động** (D115), rồi ghi `summary.json` = `{summary, keep_terms: [{en, aliases, reading}]}`. Không dùng lại gì từ `glossary_llm.json` cũ: video cũ khi làm mới sẽ tạo tóm tắt và danh sách mới (chấp nhận tốn phí), và file cũ bị xoá (D121). Bước `summary` ánh xạ ra tên ngoài là `translation` (cho `stale_from` và `force`), nên spec chỉ thấy các bước `source`, `sentences`, `translation`, `cues`. Khoá của bước `translation` bỏ phụ thuộc vào glossary. Prompt dịch đổi nên mọi video cũ sẽ có `stale_from = translation`, và người dùng tự chọn có làm mới hay không (không tự dịch lại).
- *Phương án khác:* bỏ hẳn tóm tắt, chỉ dùng tiêu đề video. Rẻ hơn, nhưng mất ngữ cảnh chủ đề, mà benchmark trước đây cho thấy ngữ cảnh này giúp dịch thuật ngữ nhất quán.
- *Phương án khác:* giữ khoá `translation` cũ để video cũ không bị báo "cũ". Bị loại vì như vậy `stale_from` báo sai: câu VI cũ được dịch bằng prompt có glossary, khác prompt mới.

### D115. Danh sách thuật ngữ giữ nguyên = tự động (B) ∪ danh sách cho phép (C)
Chọn phương án B + C (các phương án đã xét ở cuối mục).

**Nguồn tự động (B).** Prompt của bước `summary` (`prompts/summary.md`, viết lại từ `prompts/glossary.md`) giữ nguyên phần tiêu chí "Chọn thuật ngữ nào" và danh sách KHÔNG chọn của prompt glossary cũ, vì đó là phần đã được tinh chỉnh qua benchmark. Prompt bỏ trường `vi` cùng mọi hướng dẫn về nghĩa, và bỏ mục "Thuật ngữ đã chốt". Prompt thêm yêu cầu phiên âm IPA cho từng mục (theo cùng giọng với tra từ, xem Open Questions). Structured output: `{summary: str, keep_terms: [{en: str, aliases: [str], reading: str}]}`. `reading` được lưu để dùng về sau; change này chưa hiển thị nó ở đâu. Danh sách này chỉ nằm trong `summary.json`; `/subs`, `cues.json`, export và R2 không có nó.

**Nguồn người dùng (C).** Lúc dịch, server đọc file danh sách cho phép (`allowlist_path`, mặc định `~/.vietsub/english_allowlist.yaml`, chính là file bảng Kiểm tra đang dùng). `BUILTIN_ALLOW` **không** tính vào nguồn này vì đó là từ thông dụng được phép, không phải thuật ngữ cần giữ.

**Ghép và dùng.** Với mỗi câu, server tìm các thuật ngữ của hai nguồn xuất hiện trong câu EN, dùng lại hàm so khớp hiện có (`locate_terms`/`find_terms`, khớp nguyên từ, không phân biệt hoa thường, nhận số nhiều -s/-es và `aliases`). Kết quả đưa vào trường `terms` của câu trong payload; chỉ cần `en` và cách viết trong câu gốc, không cần nguồn. **Bản dịch bỏ mất thuật ngữ thì bỏ qua** (quyết định thiết kế): không dịch lại, không ghi cảnh báo. `translate.py` xoá vòng dịch lại vì thiếu thuật ngữ, và `validate.py` xoá `missing_terms`.

Quy tắc 3–4 của `prompts/translate.md` giữ ý cũ nhưng viết lại câu chữ: bỏ "nghĩa đã hiện ở khung giải thích riêng", và "glossary" đổi thành "danh sách giữ nguyên". Request không còn khối glossary có nghĩa. Vòng tự dịch lại khi có chữ của ngôn ngữ khác giữ nguyên.

**Bảng Kiểm tra.** Phát hiện "từ tiếng Anh" coi danh sách tự động của video là ngoại lệ, giống allowlist nhưng chỉ cho video đó. Không còn loại vấn đề "thiếu thuật ngữ" ở đâu cả (`meta.json`, `review.md`, bảng Kiểm tra).

**Khoá cache.** Danh sách tự động là đầu ra của bước `summary`, nên đổi nó thì `translation` bị coi là cũ (phụ thuộc có sẵn). Danh sách cho phép **không** nằm trong khoá: thêm/gỡ từ không làm video nào bị báo cũ. Từ mới chỉ có hiệu lực ở lần dịch hoặc dịch lại câu sau đó.
- *Phương án khác:* đưa vào khoá phần giao giữa danh sách cho phép và transcript của video. Chính xác hơn, nhưng bấm "Luôn cho phép" trong bảng Kiểm tra của một video sẽ làm chính video đó bị báo cũ, dù câu VI đã giữ đúng từ đó. Bị loại.

**Các phương án đã xét:** A. mô hình dịch tự quyết từng câu (không nhất quán giữa các cụm); B. chỉ tự động; C. chỉ danh sách cho phép (video đầu dịch hết, thêm từ phải dịch lại). B + C cho kết quả nhất quán ngay từ đầu, mà người dùng vẫn bổ sung được.

### D116. Gỡ chức năng glossary ở review và API
Xoá các endpoint `/subs/{id}/reglossary`, `/subs/{id}/review/suggest`, `/subs/{id}/review/glossary`; gọi tới chúng sẽ trả 404. `POST /review/allowlist` bỏ các tham số `resolve`/`videoId`. Các model báo cáo bỏ `glossary`, `excluded`, `conflicts`. `Meta` đọc `meta.json` cũ thì bỏ qua `glossary_warnings` và cảnh báo `missing_terms` (dùng `extra="ignore"` và lọc theo loại khi load). Xoá `glossary.py`, `overrides_writer.py`, `prompts/suggest_meaning.md`; `prompts/glossary.md` được viết lại thành `prompts/summary.md`. Các hàm còn dùng (`find_terms` dùng cho allowlist hay tách từ) chuyển sang `validate.py`.
- *Phương án khác:* giữ endpoint nhưng trả 410 Gone. Chỉ có một client là extension của chính dự án, nên không cần.

### D117. Job dùng key theo thứ tự Keychain → `.env`
Lúc bắt đầu job (cả job dịch lại câu và lệnh CLI), server lấy key của từng dịch vụ bằng `key_store.resolve()`, tạo một bản `Settings` riêng bằng `model_copy(update=...)` rồi truyền cho `Pipeline` và bộ chọn dịch vụ transcription của `add-transcribe-providers`. Key được chụp một lần cho cả job, nên đổi key giữa chừng không ảnh hưởng job đang chạy. Body `POST /jobs` và `POST /subs/{id}/review/retranslate` dùng `extra="forbid"`, nên gửi kèm trường `keys` sẽ bị 422. `JobView`, `meta.json` và log không bao giờ có key; lỗi từ SDK được làm sạch trước khi lưu.
- *Phương án khác:* extension gửi key kèm mỗi job (thiết kế Hybrid cũ). Bị loại theo D107.

### D124. Mã hoá key trên đường từ popup tới server
Lần đầu chạy `serve`, server tạo cặp khoá RSA 3072 bit và cất private key (PEM) trong Keychain, mục `vietsub` / `transport-private-key`. `GET /keys/public-key` trả public key dạng SPKI base64. Khi bấm "Lưu", `popup-keys.js` làm theo Web Crypto:
1. Tạo khoá AES-GCM 256 bit ngẫu nhiên và IV 12 byte.
2. Mã hoá `{provider, key, ts}` bằng khoá AES đó.
3. Bọc khoá AES bằng RSA-OAEP SHA-256 với public key của server.
4. Gửi `{wrapped_key, iv, ciphertext}` (base64) tới `PUT /keys/{provider}`.

Server giải mã bằng thư viện `cryptography`, rồi kiểm tra `provider` khớp đường dẫn và `ts` lệch không quá 5 phút để chặn phát lại. Sau đó cất key vào Keychain và trả về `status()` của dịch vụ đó. Biến chứa key trong popup được xoá ngay sau khi mã hoá. Mã hoá lai (AES cho dữ liệu, RSA chỉ bọc khoá AES) để không vướng giới hạn độ dài của RSA, vì key OpenAI có thể dài hơn 160 ký tự.
- *Phương án khác:* gửi JSON chữ thường qua loopback. Body hiện nguyên key trong tab Network. Bị loại.
- *Phương án khác:* HTTPS cho localhost bằng chứng chỉ tự ký. Phức tạp (phải tin chứng chỉ trong Chrome) mà tab Network vẫn hiện body trước khi mã hoá TLS, nên không giải quyết được yêu cầu.

### D125. Chỉ origin của extension được gọi endpoint key và tra từ
Thêm dependency FastAPI `require_extension_origin`, gắn vào mọi endpoint `/keys*` và `/lookup`. CORS hiện có chỉ chặn trình duyệt đọc phản hồi; còn kiểm tra này chặn luôn việc thực hiện thao tác, kể cả từ trang `/dashboard` của chính server. Dependency nhận request khi:
- có header `Origin` và nó đúng bằng `chrome-extension://<extension_id>`; hoặc
- không có `Origin`, có header `X-Vietsub-Extension` đúng bằng `<extension_id>`, và `Sec-Fetch-Site` khác `same-origin`.

Nhánh thứ hai cần vì Chrome **không gửi `Origin`** cho GET/PUT/DELETE từ service worker có `host_permissions` (chỉ POST có). Chạy thử trên máy thật, `GET /keys` luôn bị 403 khi chỉ kiểm tra `Origin`. Trang web khác không giả được nhánh này:
- header tự đặt buộc trình duyệt gửi preflight CORS, mà CORS chỉ cho origin của extension;
- request cross-origin của trang web luôn có `Origin`;
- trang `/dashboard` (cùng origin) bị loại nhờ `Sec-Fetch-Site: same-origin`.

`VIETSUB_EXTENSION_ID` trống → 403 `extension_id_missing`, `vietsub serve` cảnh báo lúc khởi động; sai origin hoặc header → 403 `forbidden_origin`, server log lý do (không log giá trị header). Popup chỉ đúng dòng `VIETSUB_EXTENSION_ID=<chrome.runtime.id>` cần thêm.
- *Phương án khác:* token chia sẻ giữa extension và server. Phải có bước ghép cặp và chỗ cất token trong extension. Kiểm tra `Origin` đủ cho server chỉ nghe loopback. Ra Internet thì không đủ, vì ngoài trình duyệt ai cũng giả được `Origin`. Change `deploy-cloudflare` sẽ thay bằng đăng nhập thật (Cloudflare Access hoặc Google OAuth).

### D118. Popup chia tab, giữ bố cục cũ trong tab "Phụ đề"
Thêm thanh tab vào `header` của `popup.html`. Ba `<section role="tabpanel">` dùng chung một trang (không tách file HTML), để state của tab "Phụ đề" (file đang chọn, kết nối server) không mất khi đổi tab. Tab đang chọn lưu ở `chrome.storage.local` khoá `popupTab`. Kích thước popup giữ nguyên 760 × <600 px. Tab "Dịch vụ AI" và "Glossary" có code riêng trong `popup-keys.js` và `popup-glossary.js` để `popup.js` (773 dòng) không phình thêm.
- *Phương án khác:* đặt cài đặt AI ở trang `options_page` riêng. Người dùng sẽ phải mở thêm một trang, trong khi họ đã yêu cầu "thêm tab cho menu".

### D119. Tham số hoá theo cặp ngôn ngữ ngay từ đầu
`langs.js` khai báo `TARGET_LANGS = {vi: {label: "Tiếng Việt", promptName: "tiếng Việt"}}` và `READING_SYSTEMS = {en: "IPA"}`. Ngôn ngữ nguồn hiện cố định là `en`. Request tra từ, entry glossary và khoá lưu trữ đều mang `src`/`tgt`. Muốn thêm tiếng Trung/Hàn/Nhật/Đức làm ngôn ngữ đích thì chỉ cần thêm một dòng vào `TARGET_LANGS`. Thêm ngôn ngữ nguồn mới thì thêm hệ phiên âm (pinyin, romaji, romanization).
- *Phương án khác:* chỉ hard-code tiếng Việt, khi nào cần thì refactor. Sau này sẽ phải migrate dữ liệu glossary đã lưu.

### D120. Cập nhật quy ước dự án
Sửa `openspec/config.yaml` theo đúng các đoạn dưới đây. Phần khác của file giữ nguyên.

**1. Mục "Kiến trúc", dòng phụ thuộc của server.** Thêm `keyring`, `cryptography`, và `boto3` (đã dùng từ `add-cloud-dashboard` nhưng chưa ghi):
```yaml
    Phụ thuộc: yt-dlp, openai (SDK chính thức), pydantic, pydantic-settings, PyYAML,
    boto3 (đồng bộ R2), keyring (kho key), cryptography (giải mã key gửi từ extension).
```

**2. Mục "Quy ước nội dung phụ đề".** Thay ba gạch đầu dòng đầu (giữ thuật ngữ, khung nghĩa, cách diễn giải) bằng đoạn dưới; gạch "Dịch sát nội dung gốc" giữ nguyên:
```yaml
  - Câu phụ đề tiếng Việt giữ nguyên tiếng Anh cho: thuật ngữ trong danh sách giữ nguyên
    của video (mô hình tự chọn ∪ danh sách cho phép của người dùng), tên riêng, từ viết tắt,
    code, công thức, ký hiệu. Mọi từ khác dịch sang tiếng Việt.
  - Khung thuật ngữ (góc trái, phía trên phụ đề) chỉ hiện từ trong glossary của người dùng
    (từ đã bấm "Thêm vào glossary"), ở mọi lần từ đó xuất hiện trong câu EN,
    dạng "<Từ> /<IPA>/ (<từ loại>): <Nghĩa>", vd. "Habit /ˈhæb.ɪt/ (n): Thói quen".
    Không còn glossary do mô hình tạo.
  - Nghĩa trong glossary ngắn gọn, theo ngữ cảnh câu: ưu tiên tên tiếng Việt quen dùng
    (thường 1–6 từ, tối đa 12), có thể ghi hai cách dịch cách nhau " / ", chỉ thêm chú
    thích ngắn trong ngoặc khi tên dịch chưa đủ hiểu; không chứa chi tiết riêng của một
    video. Vd. "Self-improvement: Sự phát triển / hoàn thiện bản thân",
    "Underworld: Âm phủ / thế giới lòng đất (trong thần thoại)",
    "Gradient descent: Thuật toán giảm đạo hàm".
  - Cách đọc là IPA giọng Anh, tách âm tiết bằng dấu chấm (vd. /ˌbæl.əˈriː.nə/);
    từ loại viết tắt tiếng Anh (n, v, adj, adv, phr v).
```

**3. Mục "Quy ước code".** Thay hai dòng "Không gọi mạng thật…" và "API key chỉ nằm trong server/.env…" bằng:
```yaml
  - Không gọi mạng thật trong unit test (OpenAI, Deepgram, Rev.ai, AssemblyAI, YouTube, R2)
    — mock tại ranh giới; không đụng Keychain thật (dùng MemoryKeyStore hoặc backend
    keyring giả); ở extension mock fetch, chrome.* và speechSynthesis.
  - API key / access token chỉ nằm ở server, lưu qua interface KeyStore (hiện là macOS
    Keychain, nhập qua tab "Dịch vụ AI") hoặc trong server/.env; thứ tự dùng: KeyStore
    rồi .env.
  - Extension không lưu key và không bao giờ nhận lại key. Key người dùng nhập được mã hoá
    bằng public key của server ngay trong popup trước khi gửi. Server chỉ trả dạng che
    (tối đa 6 ký tự đầu + ****).
  - Mọi request tới dịch vụ AI (dịch, chép lời, tra từ, kiểm tra key) đi qua server local;
    extension không gọi thẳng host của dịch vụ AI. Endpoint quản lý key và tra từ chỉ nhận
    origin của extension.
  - Không commit key; không ghi key vào log, cache, meta.json, file xuất, R2 hay phản hồi API.
```
Cập nhật README (gốc, `server/`, `extension/`) cho khớp.
- *Phương án khác:* để quy ước cũ lại và chỉ ghi chú ngoại lệ. Bị loại vì các change sau sẽ đọc phải quy ước sai.

### D121. Xoá dữ liệu glossary cũ, làm lại từ đầu
Bỏ hẳn dữ liệu glossary cũ, không giữ để tương thích. Thêm lệnh `vietsub cleanup-glossary`:
- Xoá `glossary_llm.json` trong thư mục cache của mọi video, và file glossary ghi đè (mặc định `~/.vietsub/glossary_overrides.yaml`).
- `--dry-run` chỉ in danh sách sẽ xoá. Lệnh in số file đã xoá và bỏ qua file không tồn tại (chạy lại nhiều lần vẫn an toàn).
- Không xoá `meta.json`, `translation*.json`, `cues.json` hay bất kỳ file nào khác. Video cũ vẫn xem được phụ đề cũ cho đến khi bấm "Làm mới".
- Bỏ `overrides_path` khỏi `Settings`; đường dẫn mặc định của file ghi đè chỉ còn nằm trong lệnh dọn này.

Lệnh chạy một lần lúc triển khai (Migration Plan bước 4). Sau đó server không còn biết tới `glossary_llm.json`: bước `summary` không đọc nó, và `stale_from` của video cũ là `translation` vì thiếu `summary.json`.
- *Phương án khác:* tự xoá khi server khởi động. Bị loại vì xoá dữ liệu nên chạy bằng một lệnh chủ ý, có `--dry-run` để xem trước.

### D127. Prompt cho video đời thường; hư từ không vào danh sách giữ nguyên
Bổ sung sau khi xem thử video vlog 29RNfxge9ws (2026-11-27): 32/113 câu VI còn từ tiếng Anh ("comfort", "desperation", "version of myself", "of"). Có ba nguyên nhân:
1. **Prompt `summary.md` chỉ viết cho bài giảng.** Với vlog, mô hình vẫn chọn từ đời thường làm thuật ngữ ("grief", "self-improvement", "ballerina", "wounded"…).
   - Sửa: thêm bước "Trước hết xác định loại video" ở đầu mục "Chọn thuật ngữ nào". Bài giảng chuyên ngành vẫn chọn đầy đủ theo tiêu chí cũ (nhắc rõ "loss", "weight"…). Video đời thường chỉ chọn thuật ngữ chuyên ngành thật, thường 0–3 từ, được phép trả rỗng; chủ đề chính hay từ trong tiêu đề không vì thế mà thành thuật ngữ.
   - Tóm tắt viết hoàn toàn bằng tiếng Việt, không chèn "(grief)".
   - Phần tiêu chí và danh sách KHÔNG chọn của D115 giữ nguyên.
2. **Prompt `translate.md` dạy ngược.** Ví dụ "Đúng" ở quy tắc 2 giữ "linear classifier" mà không nói rằng nó có trong `terms`, và quy tắc 4 chỉ có ví dụ máy học.
   - Sửa: ghi rõ `terms` của ví dụ đó.
   - Thêm ví dụ từ đời thường, từ cảm xúc và hư từ ("comfort" → "sự an ủi", "my younger self" → "tôi của ngày trước").
   - Thêm bước tự rà trước khi trả về, và nói rằng từ tiếng Anh trong tóm tắt không phải danh sách giữ nguyên.
3. **Hư từ trong danh sách cho phép thành thuật ngữ bắt buộc.** Danh sách cho phép của người dùng có "of", nên theo D115 mọi câu có "of" đều bị yêu cầu giữ "of".
   - Sửa: `terms.keep_list` bỏ hư từ một chữ (`FUNCTION_WORDS`: mạo từ, giới từ, liên từ, đại từ, trợ động từ) ở cả hai nguồn.
   - Từ đó vẫn được phép (bảng Kiểm tra không báo), chỉ không bị ép giữ. Cụm nhiều chữ ("out of") không bị ảnh hưởng.

Đo trên 29RNfxge9ws (chỉ đọc cache, `gpt-5.4-mini`, bỏ "of" khỏi danh sách cho phép): số câu còn từ tiếng Anh giảm từ 32–39 xuống 6/113, và `keep_terms` rỗng. Bài giảng 6FkRvTtUc-o giữ được 50–74 thuật ngữ, so với 57–68 của prompt cũ. Một bản nháp đặt quy tắc đời thường áp cho mọi video đã làm bài giảng mất "loss", "weight", "gradient" (chỉ còn 31–46 mục), nên quy tắc này chỉ áp cho nhánh video đời thường. Chi tiết trong `docs/eval-notes.md`.
- *Phương án khác:* tự dịch lại một lần câu có cờ `english_word`. Để cho change "Làm lại…" sau.
- *Phương án khác:* không đưa danh sách cho phép vào `terms` nữa. Bị loại vì đổi phương án B + C đã chọn; chỉ chặn hư từ là đủ.

### D128. Bước tóm tắt hiện riêng trên thanh tiến độ
Bổ sung sau khi xem lại chi phí (2026-11-27): bước glossary cũ đã bỏ, nhưng bước `summary` (D114, D115) vẫn gọi mô hình một lần trên toàn transcript và phải xong thì mới dịch được câu đầu tiên. Pipeline báo tiến độ của bước này dưới tên `translation`, nên popup đứng ở "dịch 0%" trong lúc chờ tóm tắt.
- Sửa: pipeline báo `stage = "summary"` trước `_step_summary`, rồi mới chuyển sang `translation`. `STAGE_SPANS` dành 0,17–0,20 cho `summary`; `translation` còn 0,20–0,97. Nhãn bước: "tóm tắt chủ đề" ở extension, "Tóm tắt chủ đề" ở CLI. Lỗi ở bước tóm tắt giờ báo đúng bước `summary`.
- `stale_from` không đổi: bên ngoài vẫn báo `translation` khi `summary` cũ (`EXTERNAL_STEP_NAMES`, task 2.1), vì làm lại từ `translation` tạo lại cả tóm tắt. Tên bước `summary` chỉ xuất hiện trong tiến độ job.
- Không làm nhanh hơn, chỉ cho thấy đúng máy đang làm gì.
- *Phương án khác:* dịch các câu đầu song song với bước tóm tắt. Để cho change sau vì đổi thiết kế D115: các câu dịch trước khi có danh sách giữ nguyên có thể mất thuật ngữ.

### D129. "Chọn tất cả" trong bảng Kiểm tra
Bổ sung sau nghiệm thu 10.2 (2026-11-28): sau khi làm mới 29RNfxge9ws, bảng Kiểm tra còn 8 câu đều giữ "self-improvement" (`keep_terms` rỗng, bước dịch tự giữ từ trong tiêu đề). Muốn sửa phải tích 8 ô rồi mới bấm "Dịch lại 8 câu"; dễ hiểu nhầm là phải dịch lại 8 lần.
- Sửa: thanh hành động ở đáy tab "Câu" có nút **"Chọn tất cả (k)"**, chọn mọi câu đang hiện theo chip lọc (`review.selectAllInfo`). Nút hiện khi có ít nhất 2 câu đang hiện và còn câu chưa chọn. Sau đó vẫn là một lần "Dịch lại k câu", một lần Accept, một job. Lời nhắc dịch lại (D33) đã nêu từ tiếng Anh cần dịch cho từng câu.
- *Phương án khác:* thêm ví dụ từ ghép ("self-improvement") vào `translate.md`. Bị loại vì đổi prompt làm mọi video thành phụ đề cũ và phải trả phí làm mới lại.
- *Phương án khác:* tự dịch lại một lần câu có cờ ngay sau khi dịch. Để cho change "Làm lại…" sau.

## Risks / Trade-offs

- [Ai có quyền vào tài khoản macOS của bạn vẫn lấy được key] Keychain mở khoá theo mật khẩu đăng nhập, và key nằm trong bộ nhớ tiến trình Python khi đang dùng. → Không tránh được với bất kỳ cách nào có gọi API; mức này tương đương mọi ứng dụng desktop giữ key.
- [Keychain hỏi quyền "python wants to use your confidential information" khi binary Python đổi, ví dụ sau khi chạy lại `setup-python.sh` để nâng cấp] → Ghi trong README: chỉ chọn "Always Allow" khi hộp hỏi hiện đúng lúc vừa chạy script và đường dẫn là `~/.vietsub/python`. Lỗi đọc Keychain được trả thành thông báo rõ ràng, không làm sập server.
- [Script lạ chạy bằng cùng Python với server đọc được key mà không có hộp hỏi] → Python riêng cho vietsub (D108). Phần còn lại (code độc nhắm đúng vietsub) chỉ giảm được bằng key có giới hạn chi tiêu và không chạy code lạ trên cùng tài khoản.
- [Tra từ không chạy khi server tắt] → Chấp nhận. Hộp tra từ báo cần chạy server; phát âm và từ đã lưu vẫn dùng được.
- [Mất private key trong Keychain (xoá nhầm)] → Server tạo cặp khoá mới lúc khởi động; popup luôn lấy public key mới trước mỗi lần lưu nên không lệch. Key dịch vụ đã cất không phụ thuộc cặp khoá này.
- [Bấm từ trên overlay đụng với cử chỉ của player YouTube (bấm để dừng, bấm đúp để toàn màn hình)] → `stopPropagation` trên span; kiểm tra tay ở cả chế độ thường, rạp hát và toàn màn hình.
- [Mọi video cũ hiện "phụ đề cũ" từ bước `translation`] → Đó là trạng thái đúng. Popup đã có sẵn dòng báo phụ đề cũ và nút "Làm mới" (requirement "Báo phụ đề cũ trong popup" và "Làm mới phụ đề cũ" của `youtube-overlay`), nên không cần nút mới. Làm mới là lựa chọn của người dùng, không tự dịch lại. Làm mới video cũ tốn phí tạo tóm tắt + danh sách và phí dịch; chi phí ước tính hiện sẵn trước khi bấm.
- [Bỏ glossary có thể làm thuật ngữ dịch kém nhất quán giữa các cụm] → Tóm tắt chủ đề và câu ngữ cảnh vẫn còn. Review "từ tiếng Anh" bắt chỗ sót; chất lượng sẽ đánh giá lại bằng `review.md` trên 2–3 video đã dùng để benchmark.
- [Tên model mặc định hoặc structured output thay đổi phía OpenAI] → Model chỉnh được trong tab "Dịch vụ AI"; lỗi schema có thông báo riêng.

## Migration Plan

1. ~~Merge `add-transcribe-providers` vào `main`, rồi rebase nhánh~~ Đã xong (rebase lên 5a6e0da, 644 test server và 108 test extension xanh). Trước khi implement: pull `main` và rebase lại lần nữa.
2. Implement theo `tasks.md`; server và extension có thể làm song song sau nhóm 1.
3. Triển khai: `server/scripts/setup-python.sh` (Python riêng cho vietsub, tạo lại `.venv` và `uv sync`), khởi động lại `uv run vietsub serve` (lần đầu tạo cặp khoá trong Keychain), reload extension ở `chrome://extensions`, nhập key ở tab "Dịch vụ AI" hoặc để nguyên `server/.env`.
4. Dữ liệu cũ: chạy `uv run vietsub cleanup-glossary --dry-run`, người dùng xem danh sách, rồi chạy không có `--dry-run` để xoá `glossary_llm.json` của mọi video và file glossary ghi đè (D121). Không dùng lại gì từ dữ liệu cũ.
5. Rollback: `git revert` rồi reload. Code cũ đọc cache mới thì thấy thiếu `glossary_llm.json` và sẽ tạo lại glossary khi làm mới video; `summary.json` thừa không gây lỗi. File glossary ghi đè đã xoá thì không lấy lại được (code cũ coi như file rỗng).

## Open Questions


- Có cần giới hạn số dòng của khung thuật ngữ khi câu chứa quá nhiều từ đã tra không? Chờ dùng thực tế rồi quyết định.
