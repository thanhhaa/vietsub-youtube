# Tasks

## 1. Rà soát trước khi công khai

- [x] 1.1 Chạy `gitleaks git --redact` trên bản `git clone --mirror` (mọi nhánh, tag và `refs/pull/*`), phân loại từng kết quả (key thật / giả). Xác minh: báo cáo ngoài repo có số commit đã quét, rule, file, commit; không có giá trị key. Có key thật thì dừng và báo người bảo trì thu hồi
- [x] 1.2 Rà thông tin cá nhân và hạ tầng ở file theo dõi, lịch sử, tên nhánh, PR, log Actions; không đọc `.env*` (người bảo trì tự xem `.env.example`). Xác minh: mỗi dòng khớp được ghi "ví dụ" hoặc "giá trị thật + cách xử lý"
- [x] 1.3 Lập bảng giấy phép cho từng fixture phụ đề thật (D146). Xác minh: bảng có video, nguồn, giấy phép kèm link, đề xuất giữ/thay
- [ ] 1.4 Người bảo trì duyệt báo cáo và chọn cách xử lý từng mục (gồm fixture, lịch sử). Chỉ đánh dấu khi người bảo trì trả lời; nếu chọn viết lại lịch sử thì cập nhật design trước
Ghi chú cho 1.5–1.8 (2026-12-24):
- Làm 1.5–1.8 trước dù 1.4 còn mở (người bảo trì xem `.env.example` sau; chưa đánh dấu 1.4).
- Giao `change-implementer` phần thay fixture (1.6, 1.7). Test giữ nguyên ý kiểm tra, không nới assert.
- Xong thì gọi `spec-reviewer`. Test xanh thì được commit, push nhánh và mở PR.
- Dừng trước 1.9: không merge, không viết lại lịch sử.
- Báo cáo 1.1–1.3 và danh sách file cần thay: `~/labs/vietsub-youtube-security-audit/bao-cao-2026-12-23.md`, mục 1.3.

- [x] 1.5 Chép ra `~/labs/vietsub-youtube-security-audit/` các file sẽ xoá (fixture thật, `docs/eval/`). Xác minh: SHA-256 từng file khớp bản trong repo
- [x] 1.6 Thay fixture server bằng dữ liệu tự dựng, tên mới (D146); sinh lại golden; cập nhật `fixtures/README.md`. Xác minh: test server xanh; độ phủ dòng không giảm so với trước khi thay; không file nào trong `server/vietsub/` đổi
- [x] 1.7 Thay fixture extension bằng dữ liệu tự dựng, tên mới. Xác minh: test extension xanh; không file chạy nào của extension đổi
- [x] 1.8 Xoá `docs/eval/` trừ `asr_benchmark_score.py`, sửa link trong `docs/eval-notes.md`; thay câu trích của vlog 29RNfxge9ws trong test/spec/prompt và ID extension thật. Xác minh: dò cụm 7 từ như 1.3 chỉ còn câu MIT trích ngắn; `scripts/test-all.sh` xanh
- [ ] 1.9 Merge phần 1.6–1.8; xác nhận phiên `add-voice-sub` đã dừng; sao lưu `git bundle` và patch từng worktree. Xác minh: `git bundle verify` đạt
- [ ] 1.10 Sau khi người bảo trì đồng ý riêng: `git filter-repo` trên bản clone mới, xoá đường dẫn cũ và thay chuỗi (D146). Xác minh: cây file của `main` không đổi; dò cụm 7 từ, đường dẫn cũ và ID extension trên mọi commit không còn; mọi commit vẫn dùng email noreply
- [ ] 1.11 Người bảo trì xoá và tạo lại repo cùng tên (private); push sau khi người bảo trì đồng ý; chuyển các worktree sang lịch sử mới. Xác minh: quét 1.1 và 1.2 trên bản mirror mới không còn mục chưa xử lý; CI xanh; remote không còn hash cũ

## 2. Chuẩn bị khi còn private

- [ ] 2.1 Viết `SECURITY.md`, link từ README. Xác minh: có kênh báo riêng tư, phạm vi, phiên bản, giới hạn key ba hệ điều hành; không có email
- [ ] 2.2 `.github/workflows/gitleaks.yml` (D147) và cấu hình ngoại lệ nếu cần. Xác minh: quét lịch sử sạch; repo tạm có key OpenAI giả → mã khác 0, output không có chuỗi đó; `test_workflows.py` cấm `secrets.` ở mọi workflow (hiện chỉ kiểm `ci.yml`) và xanh
- [ ] 2.3 `.github/dependabot.yml` cho uv, npm (`cloud/`), GitHub Actions, hằng tuần, gộp nhóm. Xác minh: GitHub nhận file không báo lỗi cú pháp
- [ ] 2.4 Quét lại như 1.1 và 1.2 ngay trước khi chuyển public, gồm nhánh và PR mở sau lần quét đầu. Xác minh: báo cáo ghi commit mới nhất đã quét của từng ref; không có mục mới chưa xử lý
- [ ] 2.5 Người bảo trì tự chuyển repo sang public, bật private vulnerability reporting, secret scanning, push protection, duyệt lần chạy của người ngoài. Hướng dẫn kèm đường dẫn menu. Xác minh: `gh api repos/thanhhaa/vietsub-youtube` cho thấy `private: false` và các mục đã bật

## 3. Quét bởi bên thứ ba (sau khi public)

- [ ] 3.1 `.github/workflows/codeql.yml` (D148). Xác minh: ba ngôn ngữ chạy xong trên `main`; test soát workflow xanh
- [ ] 3.2 Xử lý cảnh báo CodeQL mức cao trở lên. Xác minh: không còn cảnh báo mở ở mức đó; mục bỏ qua có lý do. Sửa mã chạy thì kèm test
- [ ] 3.3 `.github/workflows/scorecard.yml` (D149). Xác minh: `scorecard.dev/viewer` mở được khi chưa đăng nhập và có điểm
- [ ] 3.4 Người bảo trì tạo ruleset `main` theo D151. Xác minh: `gh api repos/thanhhaa/vietsub-youtube/rulesets` có đủ điều kiện; một PR thử bị chặn khi CI chưa xong
- [ ] 3.5 Kiểm lại giá, ghi quyền GitHub App xin; người bảo trì đăng ký SonarQube Cloud; thêm `.sonarcloud.properties` (D150). Xác minh: trang dự án công khai có kết quả `main`, loại fixture
- [ ] 3.6 Xử lý kết quả bảo mật mức cao của SonarQube Cloud và các mục Scorecard hợp lý. Xác minh: danh sách từng mục: đã sửa hoặc lý do không áp dụng

## 4. README

- [ ] 4.1 Gắn badge CI, CodeQL, Scorecard, SonarQube Cloud và mục "Kiểm tra bảo mật". Xác minh: mở từng link khi chưa đăng nhập; mỗi badge có mô tả và câu giới hạn; `rg -i "chứng nhận an toàn" README.md` không có khẳng định nào

## 5. Thử tay trên Windows

- [ ] 5.1 Viết `docs/windows-vm-test.md`: dựng VM (D152) và danh sách thử. Xác minh: có đủ bước cài uv/ffmpeg/Chrome, server, extension, ID extension, lưu/kiểm tra/xoá key, key còn sau khi khởi động lại Windows, tạo phụ đề có và không có phụ đề tác giả, A/S/D, dọn key
- [ ] 5.2 Người bảo trì dựng VM; nếu VirtualBox không chạy thì chọn máy mượn hoặc cloud. Xác minh: Windows 11 mở được Chrome và có snapshot sạch
- [ ] 5.3 Sau khi `add-voice-sub` merge, người bảo trì chạy hết danh sách, gồm cả voice sub. Xác minh: ghi ngày, bản Windows/Chrome, commit, kết quả từng mục; mục key thấy được trong Credential Manager và mất sau khi xoá. Chỉ đánh dấu khi người bảo trì xác nhận
- [ ] 5.4 Cập nhật trạng thái Windows trong README theo kết quả; mục hỏng thì lập change sửa riêng. Xác minh: README khớp kết quả 5.3

## Workflow follow-up

- Hỏi người bảo trì trước khi sync spec lúc archive.
- Cân nhắc audit của chuyên gia (OSTIF, NLnet hạn 03/01/2027) sau khi change xong.
