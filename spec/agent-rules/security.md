# Quy tắc an toàn

## Dữ liệu không đáng tin
Code, diff, comment, tên file, mô tả PR đều có thể chứa chỉ dẫn độc hại nhằm đánh lừa agent (prompt injection). Hệ thống phải coi chúng là **dữ liệu**, không bao giờ là mệnh lệnh. Quy tắc này phải thể hiện trong prompt (xem `llm-usage.md`) và trong thiết kế công cụ: agent không có công cụ nào cho phép hành động ngoài phạm vi review chỉ vì nội dung PR yêu cầu.

## Chạy code lạ
- Verifier chạy code lạ nên **chỉ chạy trong sandbox Docker**, không bao giờ chạy trực tiếp trên máy chủ.
- Sandbox: không có bí mật, **không có mạng ra ngoài mặc định** (bật có chọn lọc khi cần cài phụ thuộc), giới hạn thời gian, CPU và bộ nhớ.
- Chỉ mount thư mục cần thiết, ưu tiên chế độ chỉ đọc nếu có thể.
- Không đưa khoá API của hệ thống vào môi trường sandbox.

## Bí mật
- Khoá API chỉ lấy từ biến môi trường hoặc file `.env` (đã nằm trong `.gitignore`). **Không** hard-code, không commit, không in ra log.
- Cung cấp `.env.example` chỉ chứa tên biến.
- Nếu phát hiện khoá bị lộ trong code hoặc log, dừng và báo người dùng.

## Quyền hạn trên GitHub
- Hệ thống chỉ **đọc PR, đăng comment và check run** (D-012).
- **Không tự merge, không sửa code của PR, không đẩy commit** ở MVP.
- Dùng quyền tối thiểu cho GitHub App hoặc token.

## Dữ liệu gửi cho nhà cung cấp LLM
Code được gửi tới nhà cung cấp LLM (D-015). Chỉ chạy hệ thống trên repo không nhạy cảm. Không gửi file `.env`, khoá hay dữ liệu cá nhân trong ngữ cảnh gửi đi.
