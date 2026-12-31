# Spec Delta

## MODIFIED Requirements

### Requirement: Header bảo mật của Worker
Mọi phản hồi của Worker SHALL có `X-Robots-Tag: noindex`. Trang `/dashboard` SHALL có cùng `Content-Security-Policy` với dashboard local, nên không tải tài nguyên nào từ máy khác ngoài ảnh thumbnail từ `https://i.ytimg.com`. `/dashboard` và `/videos` có `Cache-Control: private, no-cache`.

#### Scenario: Header của trang
- **WHEN** mở dashboard cloud với tab Network của DevTools
- **THEN** phản hồi `/dashboard` có `X-Robots-Tag: noindex`, `Content-Security-Policy` giống dashboard local, `Cache-Control: private, no-cache`, và mọi request của trang đều tới địa chỉ `workers.dev` của Worker, trừ request ảnh thumbnail tới `https://i.ytimg.com`
