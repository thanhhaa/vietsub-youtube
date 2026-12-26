# Spec Delta

## MODIFIED Requirements

### Requirement: Báo lỗi nguồn rõ ràng
Khi không lấy được transcript từ bất kỳ nguồn nào, hệ thống SHALL kết thúc với lỗi có thông điệp nêu nguyên nhân. Khi YouTube tạm chặn (HTTP 429 hoặc đòi xác nhận không phải bot), thông điệp SHALL nói đúng điều đó và hướng dẫn chờ hoặc đổi mạng, không hướng dẫn nâng cấp công cụ.

#### Scenario: Video không tồn tại hoặc riêng tư
- **WHEN** ID video không tồn tại hoặc video ở chế độ riêng tư
- **THEN** quá trình kết thúc với lỗi nêu rằng không truy cập được video
- **AND** không có lần gọi dịch vụ trả phí nào

#### Scenario: YouTube tạm chặn mạng
- **WHEN** YouTube đòi xác nhận không phải bot khi lấy thông tin video, hoặc trả 429 khi tải phụ đề hay audio
- **THEN** thông điệp nói YouTube đang tạm chặn mạng này, khuyên chờ rồi thử lại hoặc đổi mạng, và không nhắc nâng cấp `yt-dlp`
- **AND** không có lần gọi dịch vụ trả phí nào
