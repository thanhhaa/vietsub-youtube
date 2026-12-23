# platform-support Specification

## Purpose
Xác định các hệ điều hành vietsub hỗ trợ, hành vi khác nhau theo hệ điều hành, và cách kiểm tra tự động để thay đổi trên máy Mac không làm hỏng Windows hay Linux.

## Requirements

### Requirement: Kiểm tra tự động trên ba hệ điều hành
Mỗi pull request và mỗi lần đẩy lên `main` SHALL chạy toàn bộ test của server và extension trên Ubuntu, Windows và macOS, cùng test của cloud trên Ubuntu. Một test hỏng trên bất kỳ hệ điều hành nào SHALL làm lần kiểm tra thất bại.

#### Scenario: Lỗi chỉ xảy ra trên Windows
- **WHEN** một pull request làm một test hỏng chỉ trên Windows
- **THEN** job Windows đỏ, job Ubuntu và macOS vẫn chạy tới hết

#### Scenario: Pull request không lỗi
- **WHEN** một pull request không làm hỏng test nào
- **THEN** job của cả ba hệ điều hành xanh

### Requirement: Kiểm tra kho key thật
Kiểm tra tự động SHALL chạy test lưu, đọc, xoá key với kho key thật trên cả ba hệ điều hành bằng key giả. Trên máy người dùng, lệnh test mặc định MUST NOT đụng kho key thật. Test SHALL dùng tên mục riêng ngẫu nhiên và dọn mục đó kể cả khi lỗi.

#### Scenario: Chạy test mặc định trên máy phát triển
- **WHEN** người dùng chạy `uv run pytest` trên Mac
- **THEN** không mục Keychain nào được đọc, tạo hay xoá

#### Scenario: Ubuntu không có kho key
- **WHEN** test chạy trên Ubuntu không có phiên D-Bus
- **THEN** test xác nhận server báo `key_store_unavailable`, lấy public key vẫn được và không file nào chứa key giả

### Requirement: Kiểm tra tự động dùng quyền tối thiểu
Kiểm tra tự động MUST NOT dùng key thật hay secret của repo, và SHALL chỉ có quyền đọc nội dung repo. Mọi action bên ngoài SHALL được ghim theo commit SHA đầy đủ.

#### Scenario: Soát workflow
- **WHEN** test đọc mọi file workflow trong repo
- **THEN** mọi dòng `uses:` tới action ngoài có SHA 40 ký tự, quyền mặc định chỉ là đọc nội dung và workflow CI không tham chiếu `secrets.`

### Requirement: Gợi ý cài ffmpeg theo hệ điều hành
Khi thiếu `ffmpeg`, server SHALL gợi ý lệnh cài phù hợp: Homebrew trên macOS, winget trên Windows, trình quản lý gói trên Linux.

#### Scenario: Thiếu ffmpeg trên Windows
- **WHEN** server chạy trên Windows, không tìm thấy `ffmpeg`
- **THEN** thông báo lỗi có lệnh `winget install` và không có `brew`

### Requirement: CLI in được tiếng Việt
Các lệnh `vietsub` SHALL in được tiếng Việt khi output là console hoặc được chuyển hướng ra file trên cả ba hệ điều hành, kể cả khi bảng mã mặc định không phải UTF-8.

#### Scenario: Chuyển hướng output trên Windows
- **WHEN** chạy `vietsub --help` với output chuyển hướng và bảng mã mặc định là cp1252
- **THEN** lệnh thoát với mã 0 và output là UTF-8 có đủ dấu tiếng Việt
