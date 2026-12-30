# Proposal

## Why

Người dùng cần có bằng chứng từ bên thứ ba, có link xem được, rằng mã nguồn đã được kiểm tra bảo mật. Các dịch
vụ phù hợp (OpenSSF Scorecard, CodeQL) miễn phí cho repo public, nhưng repo đang private, chưa có quy trình
báo lỗ hổng và lịch sử chưa được rà trước khi công khai.

## What Changes

- Rà repo trước khi công khai: key lộ trong toàn bộ lịch sử, thông tin cá nhân/hạ tầng, nội dung có bản quyền (phụ đề YouTube
  trong fixture và `docs/eval/`), PR và log Actions. Người bảo trì duyệt báo cáo rồi **tự** chuyển repo sang public.
- Thay phụ đề thật bằng dữ liệu tự dựng, xoá `docs/eval/`, viết lại lịch sử git và tạo lại repo GitHub (D146).
- `SECURITY.md`: phạm vi, cách báo riêng tư, phiên bản được hỗ trợ, giới hạn bảo vệ key theo hệ điều hành.
- CI quét key bằng gitleaks; bật secret scanning và push protection của GitHub.
- CodeQL cho Python, JavaScript và workflow; OpenSSF Scorecard có công bố kết quả; Dependabot.
- Server chỉ nhận `Host` loopback (D163) và không đi theo chuyển hướng khi gọi dịch vụ ngoài bằng key.
- README có badge kèm mục "Kiểm tra bảo mật" nói rõ mỗi badge chứng minh gì và không chứng minh gì.
- `docs/windows-vm-test.md`: cách dựng VM và danh sách thử tay trên Windows 11.

## Capabilities

### New Capabilities
- `security-assurance`: kiểm tra bảo mật tự động, kênh báo lỗ hổng, điều kiện công khai mã nguồn và cách trình bày kết quả cho người dùng.

### Modified Capabilities

Không có.

## Ngoài phạm vi

- SonarQube Cloud (D150).
- Audit do chuyên gia (OSTIF, NLnet, OTF) và chi phí của nó; OpenSSF Best Practices (tự khai).
- Đưa extension lên Chrome Web Store, ký bản phát hành, SBOM.
- Đạt một mức điểm Scorecard cụ thể; dự án một người sẽ mất điểm ở mục như Code-Review.
- Sửa kho key và CI ba hệ điều hành: change `add-cross-platform-key-store` (phải xong trước).
- Chạy danh sách thử trên Windows: change `test-windows-manually`.
- Thử tay trên Linux desktop.

## Impact

- **Repo:** `SECURITY.md`, `README.md`, `.github/workflows/{gitleaks,codeql,scorecard}.yml`, `.github/dependabot.yml`,
  `.gitleaks.toml` nếu cần; `docs/windows-vm-test.md`.
- **Mã chạy:** `server/vietsub/` (`api.py`, `asr_base.py`, `llm.py`, `transcribe.py`) và `cloud/src/worker.js` (cảnh báo CodeQL). Không đổi mã
  chạy của extension.
- **Cài đặt GitHub (người bảo trì làm):** chuyển public, ruleset của `main`, secret scanning, push protection, private vulnerability
  reporting.
- **Công khai:** mã, lịch sử, PR, issue, artifact OpenSpec và log Actions đều đọc được; bản người khác đã tải không thu hồi được.
- **Chi phí:** 0 USD cho các dịch vụ trên khi repo public.
