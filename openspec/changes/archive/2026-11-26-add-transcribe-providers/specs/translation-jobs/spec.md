# Spec Delta

## MODIFIED Requirements

### Requirement: Ghi nhận chi phí
Hệ thống SHALL ghi vào metadata của mỗi video: model đã dùng, nguồn transcript, dịch vụ transcription đã dùng (nếu có) cùng lý do bỏ qua các dịch vụ đứng trước, tổng token đầu vào, token đầu vào được cache, token đầu ra, số phút audio đã transcription và chi phí ước tính bằng USD theo bảng giá cấu hình. Chi phí audio SHALL tính theo giá của dịch vụ transcription đã dùng.

#### Scenario: Xem chi phí sau khi dịch
- **WHEN** một video được dịch xong
- **THEN** metadata có chi phí ước tính lớn hơn 0 và các số token khớp tổng của mọi lần gọi mô hình trong job

#### Scenario: Chi phí audio theo dịch vụ đã dùng
- **WHEN** một video 10 phút được chép lời bằng Deepgram và bảng giá ghi Deepgram 0,0043 USD/phút
- **THEN** metadata ghi dịch vụ transcription là Deepgram và phần chi phí audio là 0,043 USD

#### Scenario: Video chép lời trước thay đổi này
- **WHEN** metadata của một video chép lời trước thay đổi này không có tên dịch vụ transcription
- **THEN** chi phí audio của video đó được tính theo giá Whisper như trước
