# Design

## Context

Xem proposal.md - Why. Hiện trạng đo lại ngày 2026-12-23, sau khi `add-cross-platform-key-store` merge (PR #4):

- Repo `thanhhaa/vietsub-youtube` private, có `LICENSE` MIT, có `.github/workflows/ci.yml` (D142) và
  `server/tests/test_workflows.py` soát workflow. Remote có 5 nhánh và 5 `refs/pull/*`, gồm PR #5 đã đóng.
- Mọi commit và dòng co-author dùng email noreply.
- Quét sơ bộ `gitleaks git --redact` trên mọi nhánh và `refs/pull/*`: 7 cảnh báo `generic-api-key`, đều ở file test và có
  dấu hiệu là key giả; task 1.1 phải xác nhận từng cái.
- `workers.dev` hoặc `cloudflareaccess` có ở 10 file theo dõi, nhiều nhất là `docs/cloud-dashboard.md` (13 dòng); chưa phân
  loại đâu là ví dụ, đâu là giá trị thật. Đường dẫn thư mục home của máy và địa chỉ Gmail: không có. File `.env*` không
  được kiểm.
- `server/tests/fixtures` và `extension/tests/fixtures` có phụ đề thật: 6FkRvTtUc-o (MIT OpenCourseWare), zjkBMFhNj_g
  (10 phút đầu, tự sinh) và 29RNfxge9ws, kèm phản hồi ASR. `yt-dlp` không trả giấy phép cho cả ba video.
- Máy phát triển chạy macOS trên Intel; Docker có sẵn, chưa có phần mềm VM.

Nguồn: [giá Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) (runner chuẩn miễn phí cho repo
public); [code scanning](https://docs.github.com/en/code-security/code-scanning/introduction-to-code-scanning/about-code-scanning)
(repo private cần license); [Scorecard](https://github.com/ossf/scorecard);
[SonarQube Cloud](https://www.sonarsource.com/plans-and-pricing/sonarcloud/) (miễn phí cho repo public có giấy phép OSI).

## Goals / Non-Goals

**Goals:** mỗi khẳng định trong README có link kiểm chứng; không công khai thứ chưa rà; công cụ quét không thêm quyền hay secret.

**Non-Goals:** chứng minh app không có lỗ hổng; tối đa điểm Scorecard.

## Decisions

### D145. Rà soát là cổng, người bảo trì tự bấm chuyển public
Claude chạy quét và viết báo cáo vào thư mục ngoài repo (không commit). Người bảo trì duyệt từng mục rồi tự đổi visibility. Claude
không chạy `gh repo edit --visibility`. Viết lại lịch sử, xoá nhánh, xoá fixture chỉ làm khi người bảo trì chọn.
Quét trên bản `git clone --mirror`, vì `refs/pull/*` (kể cả PR đã đóng) cũng thành public mà bản clone thường không có.
Quét lại ngay trước khi chuyển public, vì change khác vẫn đẩy commit sau lần quét đầu.
Lựa chọn viết lại lịch sử phải chốt trước khi change khác (`add-voice-sub`) có commit: mọi hash đổi, và GitHub vẫn giữ
`refs/pull/*` cũ nên phải tạo lại repo.
- *Phương án khác:* tạo repo public mới với một commit. Không lộ lịch sử, nhưng mất lịch sử PR và phải giữ đồng bộ hai repo.
  Giữ làm phương án dự phòng nếu lịch sử có thứ không xoá sạch được.

### D146. Bỏ hết nội dung video thật, viết lại lịch sử (2026-12-24)
Báo cáo 1.3 tìm thấy lời thoại thật của 5 video ở fixture và `docs/eval/`. Hai bài MIT là CC BY-NC-SA 4.0 (ghi trong mô tả
video, không có ở trường `license` của `yt-dlp`), ba video còn lại không cho phân phối lại. Mục tiêu là để repo chỉ có một
giấy phép:
- Mọi fixture lấy từ video thay bằng dữ liệu tự dựng cùng cấu trúc, **đặt tên file mới** để lọc lịch sử theo đường dẫn cũ không
  xoá nhầm. File golden sinh từ dữ liệu mới bằng mã hiện tại, trong commit không đổi mã chạy.
- Dữ liệu tự dựng giữ các ca mà bản thật đang phủ: event json3 chồng thời gian và `aAppend`, tag âm thanh, nhãn người nói,
  không dấu câu, từ đệm, dạng nói tắt, thời gian từng từ, khoảng lặng.
- `docs/eval/` xoá khỏi repo và lịch sử, trừ `asr_benchmark_score.py`; giữ `docs/eval-notes.md`, sửa các link tới file đã xoá.
- Giữ câu trích ngắn của bài MIT trong `translate.md`, spec và test, vì đổi câu trong prompt là đổi hành vi dịch. Thay mọi câu
  trích từ vlog 29RNfxge9ws, câu trích ngắn của zjkBMFhNj_g và ID extension thật, cả ở lịch sử. Câu ví dụ từ vlog trong
  `translate.md` cũng thay; prompt nằm trong khoá cache nên video đã dịch sẽ có `stale_from = translation` (làm mới thì tốn phí
  dịch lại, không chép lời lại).

Thứ tự: sao lưu ra ngoài repo → thay trên nhánh này, test xanh, merge → `git filter-repo` trên bản clone mới (xoá theo đường dẫn,
thay chuỗi) → quét lại → người bảo trì xoá và tạo lại repo cùng tên, vẫn private → push → các worktree chuyển sang lịch sử mới.
`refs/pull/*`, nội dung PR #1–#6 và log Actions cũ mất theo repo cũ. Viết lại, xoá repo và push cần người bảo trì đồng ý riêng ngay
trước khi chạy, và phiên `add-voice-sub` phải dừng, không có commit chưa chuyển.

Bổ sung 2026-12-25, sau review độc lập: bỏ thêm hai câu trích ngắn còn sót và vài chi tiết cá nhân trong tài liệu, cả ở lịch
sử. Vì vậy cây file của `main` mới khác `85252f2` ở 12 dòng tài liệu; mã chạy và test không đổi.
- *Phương án khác:* giữ phần MIT kèm ghi công. Hợp lệ, nhưng repo có hai giấy phép và phần đó cấm thương mại. Bị loại.
- *Phương án khác:* chỉ thay ở `main`. Bản cũ vẫn đọc được trong lịch sử và `refs/pull/*`. Bị loại.

### D147. gitleaks bằng binary ghim phiên bản
Workflow tải bản phát hành cố định, kiểm SHA-256 rồi chạy `gitleaks git --redact`. Ngoại lệ theo fingerprint hoặc chuỗi giả cụ
thể. Quét lịch sử không đọc `.env` trên đĩa. Khi public bật thêm secret scanning và push protection của GitHub.
- *Phương án khác:* `gitleaks-action`. Thêm một action bên ngoài, tài khoản tổ chức cần license; binary là đủ. Bị loại.

### D148. CodeQL dùng file workflow, thêm sau khi public
`codeql.yml` cho `python`, `javascript-typescript`, `actions`; `security-events: write` ở job. Thêm sau khi public vì code scanning
trên repo private cần license trả phí.
- *Phương án khác:* default setup (một nút bấm). Ít bảo trì hơn nhưng không có file để soát và không có badge workflow. Bị loại.

### D149. Scorecard công bố kết quả
`scorecard.yml` chạy khi đẩy `main`, hằng tuần và khi đổi bảo vệ nhánh; `publish_results: true`, `id-token: write` ở job. Job chỉ
có các bước Scorecard cho phép. Badge dùng `api.scorecard.dev`, link tới `scorecard.dev/viewer`.
- *Phương án khác:* OpenSSF Best Practices. Tự khai nên không phải bên khác kiểm. Ngoài phạm vi.

### D150. Không dùng SonarQube Cloud (2026-12-28)
CodeQL đã đáp ứng yêu cầu "Phân tích mã bởi bên thứ ba"; Scorecard cho trang kết quả công khai. SonarQube Cloud miễn phí với repo
public có giấy phép OSI, nhưng GitHub App của nó xin đọc email tài khoản và quyền ghi `checks`, `statuses`, `pull_requests`,
`security_events` (`gh api apps/sonarqubecloud`). Lợi ích thêm (bộ quy tắc thứ hai, một badge) không đáng với quyền đó.
Đánh đổi: trang cảnh báo chi tiết của CodeQL chỉ người có quyền ghi vào repo xem được; người ngoài chỉ thấy badge và lần chạy workflow.
- *Phương án khác:* Automatic Analysis của SonarQube Cloud. Có trang kết quả mã công khai, nhưng cần các quyền trên. Bị loại.
- *Phương án khác:* Snyk. Nguồn tra được mâu thuẫn về hạn mức miễn phí; trùng với Dependabot + CodeQL. Bị loại.

### D151. Ruleset `main` phù hợp dự án một người
Bắt buộc PR, CI ba hệ điều hành, gitleaks, CodeQL; cấm force push và xoá. Không bắt buộc người duyệt vì chỉ có một người.
- *Phương án khác:* bắt buộc một người duyệt để tăng điểm. Người bảo trì không merge được PR của mình. Bị loại.

### D152. VM Windows bằng VirtualBox và bản thử 90 ngày
[Windows 11 Enterprise Evaluation](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise) x64, 6 GB RAM, 2 CPU,
đĩa 80 GB. Chụp snapshot sạch trước khi cài. Dùng key thử có giới hạn chi tiêu thấp, thu hồi sau khi xong. Chưa kiểm chứng
VirtualBox trên macOS 26 của máy này.
- *Phương án khác:* máy Windows mượn hoặc VM Windows trên cloud theo giờ. Dùng khi VirtualBox không chạy được.
- *Phương án khác:* chỉ dựa vào CI. CI không kiểm popup và Chrome thật.

### D163. Server local chỉ nhận `Host` loopback
Trang web lạ có thể trỏ tên miền của nó về `127.0.0.1` (DNS rebinding); khi đó CORS không chặn vì trình duyệt coi là cùng origin.
Middleware từ chối (400) mọi `Host` ngoài `127.0.0.1`, `localhost`, `[::1]`, áp dụng cho mọi đường dẫn, chạy trước CORS.
- *Phương án khác:* bắt buộc `Origin` hoặc `X-Vietsub-Extension` ở mọi endpoint. Chặt hơn nhưng hỏng trang `/dashboard`. Bị loại.

## Risks / Trade-offs

- [Công khai không đảo ngược được] → D145; báo cáo trước, người bảo trì tự bấm.
- [Dữ liệu tự dựng không có hết điểm lạ của dữ liệu thật] → giữ các ca liệt kê ở D146; so độ phủ dòng trước và sau khi thay.
- [Viết lại lịch sử làm mất việc của change khác] → sao lưu `git bundle` và patch của từng worktree trước khi chạy.
- [Dịch vụ ngoài trả 302 làm `urllib` gửi header chứa key sang host khác; OpenAI SDK cũng mặc định đi theo chuyển hướng] →
  không đi theo chuyển hướng ở cả hai (task 2.9). Tài liệu các dịch vụ không ghi 3xx nào là phản hồi hợp lệ (đọc 2026-12-25;
  chưa đọc được trang của Deepgram `GET /v1/projects` và AssemblyAI `GET /v2/transcript`, chỉ dùng để kiểm tra key).
- [Badge bị hiểu là chứng nhận an toàn] → yêu cầu "Trình bày kết quả trung thực".
- [Điểm Scorecard ban đầu thấp trông xấu] → gắn badge sau khi sửa mục hợp lý; giải thích mục không áp dụng cho dự án một người.
- [PR từ người lạ chạy mã trong CI] → yêu cầu duyệt lần chạy của người đóng góp ngoài; CI không có secret; không dùng `pull_request_target`.
- [Điều kiện miễn phí của dịch vụ thay đổi] → kiểm lại trang giá ngay trước khi đăng ký.
- [Log Actions cũ lộ ra khi public] → CI không có secret; báo cáo rà cả log.

## Migration Plan

1. Xong `add-cross-platform-key-store`. 2. Nhóm 1–2 khi còn private; viết lại lịch sử và tạo lại repo (D146) trước nhóm 2. 3. Người bảo trì chuyển public. 4. Nhóm 3–4. 5. Task
5.1, 5.2 làm được bất cứ lúc nào sau bước 1; 5.3 chạy sau khi `add-voice-sub` merge để thử tay Windows một lần cho cả hai. Quay lại: gỡ workflow và badge được; việc công khai thì không.
