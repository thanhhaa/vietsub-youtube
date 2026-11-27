# Spec Delta

## ADDED Requirements

### Requirement: Tự đồng bộ khi bản dịch thay đổi
Khi đồng bộ bật, mỗi lần kết quả của một video được ghi vào cache (job dịch xong, dịch lại câu từ bảng Kiểm tra xong), server SHALL đẩy `en.srt`, `vi.srt`, `cues.json` của video đó lên R2, rồi ghi lại danh sách video trên R2. Việc đồng bộ chạy sau khi `meta.json` đã ghi xong, nên danh sách phản ánh chi phí, số mục kiểm tra và `stale_from` mới nhất.

#### Scenario: Job dịch xong
- **WHEN** đồng bộ bật và job dịch video `abc123def45` hoàn tất
- **THEN** R2 có ba file mới của `abc123def45` với nội dung giống bản trong cache, và mục `abc123def45` trong danh sách trên R2 có `cost_usd`, `review_open` bằng giá trị trong `meta.json` sau job

#### Scenario: Dịch lại câu từ bảng Kiểm tra
- **WHEN** đồng bộ bật và job dịch lại câu của `abc123def45` xong
- **THEN** ba file của `abc123def45` trên R2 giống bản trong cache sau job

## REMOVED Requirements

### Requirement: Tự đồng bộ khi kết quả thay đổi
**Reason**: Không còn thao tác áp lại glossary để kích hoạt đồng bộ.
**Migration**: Thay bằng requirement "Tự đồng bộ khi bản dịch thay đổi"; đồng bộ khi job dịch và dịch lại xong giữ nguyên.
