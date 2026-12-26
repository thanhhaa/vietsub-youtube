# Chính sách bảo mật

## Báo lỗ hổng

Báo riêng tư qua GitHub: tab **Security** của repo → **Report a vulnerability**, hoặc mở thẳng
[biểu mẫu báo lỗ hổng](https://github.com/thanhhaa/vietsub-youtube/security/advisories/new). Đừng mở issue công khai cho lỗ
hổng chưa sửa.

Nên ghi: cách tái hiện, hệ điều hành, phiên bản Chrome, commit đang dùng và hậu quả. **Không gửi API key thật** hay nội dung
`server/.env`; nếu key đã lộ thì thu hồi ở trang của dịch vụ trước.

Đây là dự án cá nhân, không có cam kết thời gian phản hồi và không có tiền thưởng.

## Phiên bản được hỗ trợ

Chỉ commit mới nhất của nhánh `main`. Bản sửa không được đưa về commit cũ.

## Phạm vi

Trong phạm vi:

- `server/`: API local tại `127.0.0.1`, kho key, việc gọi dịch vụ ngoài bằng key của người dùng, dashboard.
- `extension/`: Chrome extension, gồm luồng nhập key và việc hiển thị phụ đề hay file người dùng nạp.
- `cloud/`: Worker chỉ đọc trên Cloudflare.
- `.github/`: workflow kiểm tra tự động.

Ví dụ đáng báo: trang web lạ gọi được server local, key xuất hiện trong log hay phản hồi, key được gửi tới địa chỉ không phải
của dịch vụ, chèn được mã vào trang YouTube hoặc dashboard, đọc được dữ liệu trên Worker khi chưa đăng nhập.

Ngoài phạm vi:

- Lỗ hổng của YouTube, Chrome, hệ điều hành hay dịch vụ AI; hãy báo cho bên đó.
- Lỗ hổng của thư viện phụ thuộc mà không khai thác được qua Vietsub.
- Tình huống kẻ tấn công đã chạy được chương trình dưới tài khoản của người dùng, trừ khi vượt qua bảo vệ ghi ở mục dưới.
- Server bị người dùng tự đưa ra mạng (proxy, tunnel, port forwarding).

## Giới hạn bảo vệ key

Key nhập từ popup nằm trong kho key của hệ điều hành. Kho mã hoá key trên đĩa theo tài khoản người dùng, nhưng mức bảo vệ trước
chương trình khác chạy cùng tài khoản thì khác nhau:

| Hệ điều hành | Kho key | Chương trình khác của cùng người dùng |
|---|---|---|
| macOS | macOS Keychain | Bị hỏi quyền, nếu server chạy bằng Python riêng (`server/scripts/setup-python.sh`). Chạy bằng Python dùng chung thì script khác dùng cùng Python đó đọc được key mà không bị hỏi |
| Windows | Windows Credential Manager | Đọc được key |
| Linux | Secret Service hoặc KWallet | Thường đọc được key khi kho đã mở khoá |

Key đặt trong `server/.env` là chữ thường trên đĩa ở cả ba hệ điều hành. Các giới hạn này đã biết, không cần báo. Biện pháp chính là
dùng key riêng cho dự án và đặt giới hạn chi tiêu; chi tiết ở [README](README.md#rủi-ro-khi-lưu-key).
