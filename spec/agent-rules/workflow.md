# Quy trình làm việc theo mốc

## Trước khi viết code
1. Đọc mốc trong `spec/06-roadmap.md` và các file spec liên quan (theo bản đồ trong `AGENTS.md`).
2. Viết **kế hoạch ngắn** gồm: file sẽ tạo hoặc sửa, cách kiểm chứng tiêu chí hoàn thành, giả định đang dùng, câu hỏi còn lại.
3. **Chờ người dùng đồng ý.** Chưa viết code khi chưa có đồng ý.

## Trong khi làm
- Thay đổi nhỏ, dễ xem lại. Không tái cấu trúc rộng ngoài phạm vi mốc.
- Không làm trước phần của mốc sau.
- Không thêm thư viện hoặc tính năng ngoài spec nếu chưa hỏi.
- Nếu gặp chỗ spec không đủ để quyết định, dừng và hỏi (xem `spec-maintenance.md`).

## Kiểm chứng
- Mỗi mốc có tiêu chí hoàn thành trong roadmap. Phải có test hoặc lệnh chạy thử chứng minh từng tiêu chí.
- **Chạy thật và báo kết quả thật**, kể cả khi thất bại. Không báo "đã xong" khi chưa chạy.
- Chạy `ruff` và `pytest` trước khi báo hoàn thành.

## Định nghĩa hoàn thành một mốc
- Đáp ứng tiêu chí hoàn thành của mốc.
- Test liên quan qua, `ruff` sạch.
- Spec và Decision log đã cập nhật nếu có thay đổi.
- Không có khoá API hay bí mật trong code hoặc log.

## Báo cáo cuối mốc
Gồm bốn phần ngắn:
1. Đã làm gì.
2. Kiểm chứng ra sao (lệnh đã chạy, kết quả).
3. Còn tồn đọng gì.
4. Câu hỏi cần người dùng trả lời.

## Git
Chỉ commit hoặc push khi người dùng yêu cầu. Quy tắc commit, nhánh, PR và issue nằm ở `spec/agent-rules/git-and-github.md`.
