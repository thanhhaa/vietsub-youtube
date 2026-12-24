# Proposal

## Why

Người dùng cần có bằng chứng từ bên thứ ba, có link xem được, rằng mã nguồn đã được kiểm tra bảo mật. Các dịch
vụ phù hợp (OpenSSF Scorecard, CodeQL, SonarQube Cloud) miễn phí cho repo public, nhưng repo đang private, chưa có quy trình
báo lỗ hổng và lịch sử chưa được rà trước khi công khai.

## What Changes

- Rà repo trước khi công khai: key lộ trong toàn bộ lịch sử, thông tin cá nhân/hạ tầng, nội dung có bản quyền (phụ đề YouTube
  trong fixture và `docs/eval/`), PR và log Actions. Người bảo trì duyệt báo cáo rồi **tự** chuyển repo sang public.
- Thay phụ đề thật bằng dữ liệu tự dựng, xoá `docs/eval/`, viết lại lịch sử git và tạo lại repo GitHub (D146).
- `SECURITY.md`: phạm vi, cách báo riêng tư, phiên bản được hỗ trợ, giới hạn bảo vệ key theo hệ điều hành.
- CI quét key bằng gitleaks; bật secret scanning và push protection của GitHub.
- CodeQL cho Python, JavaScript và workflow; OpenSSF Scorecard có công bố kết quả; SonarQube Cloud; Dependabot.
- README có badge kèm mục "Kiểm tra bảo mật" nói rõ mỗi badge chứng minh gì và không chứng minh gì.
- Thử tay trên Windows 11 trong VM: cài, popup lưu key, tạo phụ đề, dọn key.

## Capabilities

### New Capabilities
- `security-assurance`: kiểm tra bảo mật tự động, kênh báo lỗ hổng, điều kiện công khai mã nguồn và cách trình bày kết quả cho người dùng.

### Modified Capabilities

Không có.

## Ngoài phạm vi

- Audit do chuyên gia (OSTIF, NLnet, OTF) và chi phí của nó; OpenSSF Best Practices (tự khai).
- Đưa extension lên Chrome Web Store, ký bản phát hành, SBOM.
- Đạt một mức điểm Scorecard cụ thể; dự án một người sẽ mất điểm ở mục như Code-Review.
- Sửa kho key và CI ba hệ điều hành: change `add-cross-platform-key-store` (phải xong trước).
- Thử tay trên Linux desktop.

## Impact

- **Repo:** `SECURITY.md`, `README.md`, `.github/workflows/{gitleaks,codeql,scorecard}.yml`, `.github/dependabot.yml`,
  `.gitleaks.toml` nếu cần, `.sonarcloud.properties`; `docs/windows-vm-test.md`.
- **Cài đặt GitHub (người bảo trì làm):** chuyển public, ruleset của `main`, secret scanning, push protection, private vulnerability
  reporting, quyền GitHub App của SonarQube Cloud (chỉ repo này).
- **Công khai:** mã, lịch sử, PR, issue, artifact OpenSpec và log Actions đều đọc được; bản người khác đã tải không thu hồi được.
- **Chi phí:** 0 USD cho các dịch vụ trên khi repo public. Không đổi mã chạy của server và extension.
