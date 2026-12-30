# Tasks

## 1. Rà soát trước khi công khai

- [x] 1.1 Chạy `gitleaks git --redact` trên bản `git clone --mirror` (mọi nhánh, tag và `refs/pull/*`), phân loại từng kết quả (key thật / giả). Xác minh: báo cáo ngoài repo có số commit đã quét, rule, file, commit; không có giá trị key. Có key thật thì dừng và báo người bảo trì thu hồi
- [x] 1.2 Rà thông tin cá nhân và hạ tầng ở file theo dõi, lịch sử, tên nhánh, PR, log Actions; không đọc `.env*` (người bảo trì tự xem `.env.example`). Xác minh: mỗi dòng khớp được ghi "ví dụ" hoặc "giá trị thật + cách xử lý"
- [x] 1.3 Lập bảng giấy phép cho từng fixture phụ đề thật (D146). Xác minh: bảng có video, nguồn, giấy phép kèm link, đề xuất giữ/thay
- [x] 1.4 Người bảo trì duyệt báo cáo và chọn cách xử lý từng mục (gồm fixture, lịch sử). Chỉ đánh dấu khi người bảo trì trả lời; nếu chọn viết lại lịch sử thì cập nhật design trước
- [x] 1.5 Chép ra `~/labs/vietsub-youtube-security-audit/` các file sẽ xoá (fixture thật, `docs/eval/`). Xác minh: SHA-256 từng file khớp bản trong repo
- [x] 1.6 Thay fixture server bằng dữ liệu tự dựng, tên mới (D146); sinh lại golden; cập nhật `fixtures/README.md`. Xác minh: test server xanh; độ phủ dòng không giảm so với trước khi thay; không file nào trong `server/vietsub/` đổi
- [x] 1.7 Thay fixture extension bằng dữ liệu tự dựng, tên mới. Xác minh: test extension xanh; không file chạy nào của extension đổi
- [x] 1.8 Xoá `docs/eval/` trừ `asr_benchmark_score.py`, sửa link trong `docs/eval-notes.md`; thay câu trích của vlog 29RNfxge9ws trong test/spec/prompt và ID extension thật. Xác minh: dò cụm 7 từ như 1.3 chỉ còn câu MIT trích ngắn; `scripts/test-all.sh` xanh
- [x] 1.9 Merge phần 1.6–1.8; xác nhận phiên `add-voice-sub` đã dừng; sao lưu `git bundle` và patch từng worktree. Xác minh: `git bundle verify` đạt
- [x] 1.10 Sau khi người bảo trì đồng ý riêng: `git filter-repo` trên bản clone mới, xoá đường dẫn cũ và thay chuỗi (D146). Xác minh: cây file của `main` không đổi; dò cụm 7 từ, đường dẫn cũ và ID extension trên mọi commit không còn; mọi commit vẫn dùng email noreply
- [x] 1.11 Người bảo trì xoá và tạo lại repo cùng tên (private); push sau khi người bảo trì đồng ý; chuyển các worktree sang lịch sử mới. Xác minh: quét 1.1 và 1.2 trên bản mirror mới không còn mục chưa xử lý; CI xanh; remote không còn hash cũ

## 2. Chuẩn bị khi còn private

- [x] 2.1 Viết `SECURITY.md`, link từ README. Xác minh: có kênh báo riêng tư, phạm vi, phiên bản, giới hạn key ba hệ điều hành; không có email
- [x] 2.2 `.github/workflows/gitleaks.yml` (D147) và cấu hình ngoại lệ nếu cần. Xác minh: quét lịch sử sạch; repo tạm có key OpenAI giả → mã khác 0, output không có chuỗi đó; `test_workflows.py` cấm `secrets.` ở mọi workflow (hiện chỉ kiểm `ci.yml`) và xanh
- [x] 2.3 `.github/dependabot.yml` cho uv, npm (`cloud/`), GitHub Actions, hằng tuần, gộp nhóm. Xác minh: GitHub nhận file không báo lỗi cú pháp
- [x] 2.6 (Làm trước 2.4) Server chỉ nhận `Host` loopback (D163). Xác minh: test `Host: evil.example:8765` tới `GET /videos` và `POST /jobs` → 400, không có job; `127.0.0.1`, `localhost` kèm cổng vẫn chạy; test hợp đồng extension xanh; thử popup và dashboard trên Chrome thật
- [x] 2.7 (Làm trước 2.4) Test giữ việc chặn trang web lạ ở endpoint ghi (`/jobs`, `/review/allowlist`, `/subs/*/review/*`). Xác minh: body JSON thiếu `Content-Type` hoặc `text/plain` → 422; preflight từ origin lạ không được cho phép; không có gì được ghi
- [x] 2.8 (Làm trước 2.4) Sửa tài liệu cho khớp code: `docs/api-key.md` (key đi qua popup, mã hoá, vào kho key), `server/README.md` (thiếu `Origin` thì xét `X-Vietsub-Extension`, D125), link tới `add-vietsub-mvp` đã archive; README clone bằng HTTPS; ghi công MIT OpenCourseWare (CC BY-NC-SA 4.0) cho các câu trích ngắn. Xác minh: đối chiếu từng câu với `api.py`; mọi link nội bộ mở được
- [x] 2.9 (Làm trước 2.4) `asr_base.http_request` và client OpenAI SDK (dịch, Whisper) không đi theo chuyển hướng: 3xx là lỗi của dịch vụ. Trước khi sửa, đối chiếu tài liệu từng dịch vụ xem có endpoint nào trả 3xx hợp lệ. Xác minh: test với hai server local, server đầu trả 302 → server thứ hai không nhận request nào, thông báo lỗi và log không có key
- [x] 2.4 Quét lại như 1.1 và 1.2 ngay trước khi chuyển public, gồm nhánh và PR mở sau lần quét đầu. Xác minh: báo cáo ghi commit mới nhất đã quét của từng ref; không có mục mới chưa xử lý
- [x] 2.5 Người bảo trì tự chuyển repo sang public, bật private vulnerability reporting, secret scanning, push protection, duyệt lần chạy của người ngoài. Hướng dẫn kèm đường dẫn menu. Xác minh: `gh api repos/thanhhaa/vietsub-youtube` cho thấy `private: false` và các mục đã bật

## 3. Quét bởi bên thứ ba (sau khi public)

- [x] 3.1 `.github/workflows/codeql.yml` (D148). Xác minh: ba ngôn ngữ chạy xong trên `main`; test soát workflow xanh
- [x] 3.2 Xử lý cảnh báo CodeQL mức cao trở lên. Xác minh: không còn cảnh báo mở ở mức đó; mục bỏ qua có lý do. Sửa mã chạy thì kèm test
- [x] 3.3 `.github/workflows/scorecard.yml` (D149). Xác minh: `scorecard.dev/viewer` mở được khi chưa đăng nhập và có điểm
- [x] 3.4 Người bảo trì tạo ruleset `main` theo D151. Xác minh: `gh api repos/thanhhaa/vietsub-youtube/rulesets` có đủ điều kiện; một PR thử bị chặn khi CI chưa xong
- [x] 3.6 Xử lý các mục Scorecard hợp lý. Xác minh: danh sách từng mục: đã sửa hoặc lý do không áp dụng

## 4. README

- [x] 4.1 Gắn badge CI, CodeQL, Scorecard và mục "Kiểm tra bảo mật". Xác minh: mở từng link khi chưa đăng nhập; mỗi badge có mô tả và câu giới hạn; `rg -i "chứng nhận an toàn" README.md` không có khẳng định nào

## 5. Thử tay trên Windows

- [x] 5.1 Viết `docs/windows-vm-test.md`: dựng VM (D152) và danh sách thử. Xác minh: có đủ bước cài uv/ffmpeg/Chrome, server, extension, ID extension, lưu/kiểm tra/xoá key, key còn sau khi khởi động lại Windows, tạo phụ đề có và không có phụ đề tác giả, A/S/D, dọn key
- [ ] 5.2 Người bảo trì dựng VM; nếu VirtualBox không chạy thì chọn máy mượn hoặc cloud. Xác minh: Windows 11 mở được Chrome và có snapshot sạch
- [ ] 5.3 Sau khi `add-voice-sub` merge, người bảo trì chạy hết danh sách, gồm cả voice sub. Xác minh: ghi ngày, bản Windows/Chrome, commit, kết quả từng mục; mục key thấy được trong Credential Manager và mất sau khi xoá. Chỉ đánh dấu khi người bảo trì xác nhận
- [ ] 5.4 Cập nhật trạng thái Windows trong README theo kết quả; mục hỏng thì lập change sửa riêng. Xác minh: README khớp kết quả 5.3

## Workflow follow-up

- Sau khi `add-voice-sub` merge, propose change sửa lỗi riêng (2026-12-25): `_AsyncProvider._wait` không có hạn chót nên job
  kẹt chặn cả hàng đợi; `ValidationError` từ `OpenAILLM.parse` làm hỏng cả job dịch thay vì thử lại; `JobManager.submit` không
  có khoá nên hai yêu cầu cùng lúc tạo hai job.
- 2.3: GitHub báo `dependabot.yml` hợp lệ trên `main` và mở PR #2–#4 ngày 2026-12-26.
- 2.6: đã thử trên Chrome thật ngày 2026-12-26: `Host` lạ → 400, dashboard và tab Dịch vụ AI của popup chạy như trước.
- 3.2: CodeQL #9 (`js/polynomial-redos`, `worker.js`) đã sửa kèm test; #10 (`js/incomplete-multi-character-sanitization`,
  `cues.js`) bỏ qua là false positive: chữ cue chỉ vào DOM qua `textContent`/`createTextNode`, `manifest.test.js` giữ điều
  kiện này. #9 đóng trên `main` ngày 2026-12-28.
- 3.2: hai cảnh báo mức trung bình `py/stack-trace-exposure` (#7, #8, `api.py`) là báo nhầm: `/lookup` và `/subs/*/voice` chỉ trả câu
  thông báo viết sẵn, không có stack trace. Vẫn mở trên GitHub.
- 3.5: bỏ ngày 2026-12-28, không dùng SonarQube Cloud (D150); giữ nguyên số của 3.6.
- 3.4: ruleset `main` bật ngày 2026-12-28, thêm check `cloud` ngoài D151; PR #11 bị chặn khi CI đang chạy, mở lại khi CI xanh.
- 3.6: Scorecard v5.7.0 chấm 6.6/10 ở commit `9313c87` ngày 2026-12-28. Chín mục đạt 10: Dependency-Update-Tool, Security-Policy,
  Dangerous-Workflow, Token-Permissions, Pinned-Dependencies, Binary-Artifacts, Vulnerabilities, License,
  CI-Tests. Còn lại:
  - Branch-Protection 3: phần thiếu cần người duyệt thứ hai, không áp dụng cho dự án một người (D151). Riêng "nhánh phải cập nhật với
    `main` trước khi merge" không cần người duyệt: đã bật ngày 2026-12-28.
  - Code-Review 0, Contributors 0: dự án một người.
  - Maintained 0: repo tạo lại ngày 2026-12-25, Scorecard chỉ chấm repo trên 90 ngày; tự hết từ cuối tháng 3/2027 nếu còn hoạt động.
  - SAST 7: CodeQL đã chạy ở mọi PR; phần thiếu là các commit có trước CodeQL, tự tăng theo PR mới.
  - Fuzzing 0: chưa làm. Scorecard không nhận thư viện fuzz của Python; thêm `fast-check` chỉ để lấy điểm thì không đáng.
  - CII-Best-Practices 0: tự khai, ngoài phạm vi (D149).
  - Packaging, Signed-Releases không chấm: chưa phát hành gói nào (ngoài phạm vi).
  - Ngoài bảng điểm: Dependabot alerts và security updates bật ngày 2026-12-28, chưa có cảnh báo nào.
- 5.2–5.4: tạm hoãn ngày 2026-12-28, chưa dựng VM. README giữ nguyên trạng thái Windows cho tới khi thử tay xong. Khi làm 5.4, bổ sung
  vào README cách cài Git và tạo `.env` trên Windows (đã có trong `docs/windows-vm-test.md`).
- Hỏi người bảo trì trước khi sync spec lúc archive.
- Cân nhắc audit của chuyên gia (OSTIF, NLnet hạn 03/01/2027) sau khi change xong.
