# 07. Câu hỏi mở và nhật ký quyết định (v0.2)

## Nhật ký quyết định (Decision log)

| ID | Quyết định | Trạng thái | Ghi chú |
|---|---|---|---|
| D-001 | Nền tảng là **GitHub** | Đã chốt | |
| D-002 | MVP gồm **trước PR + trong PR** | Đã chốt | Merge queue, test kết hợp nhiều PR, feature flag, rollback nằm ngoài MVP |
| D-003 | Hỗ trợ **nhiều LLM**, muốn thử và so sánh | Đã chốt | |
| D-004 | Tự viết `LLMClient` + vòng lặp agent mỏng, thay vì dựa hẳn vào Claude Agent SDK | Đã chốt | Xem `04` |
| D-005 | Hệ thống viết bằng **Python** (3.12, quản lý bằng `uv`) | Đã chốt | Xem `01`, `agent-rules/coding-standards.md` |
| D-006 | Mục tiêu: **học tập, dự án cá nhân** | Đã chốt | Không cần đa người dùng, thanh toán, vận hành quy mô lớn |
| D-007 | Repo đích: **nhiều ngôn ngữ phổ biến**. Bắt đầu với **Python và TypeScript/JavaScript**, mở rộng sau (Go, Java) | Đề xuất | Cơ chế "language profile" ở `02` |
| D-008 | Code đầu vào **hoàn toàn do AI viết** | Đã chốt | Verifier không có lịch sử hay lý giải của agent viết code |
| D-009 | LLM đầu tiên: **Gemini**. Làm adapter `google` trước, vẫn giữ giao diện đa nhà cung cấp | Đã chốt | Các nhà cung cấp khác thêm sau |
| D-010 | Ngôn ngữ comment của hệ thống: **tiếng Anh** | Đã chốt (theo cách mình hiểu câu 8, xem ghi chú dưới) | |
| D-011 | Trước PR chạy **cục bộ bằng CLI trước**, sau đó mới tới draft PR | Đề xuất | Phần video mình xem được mô tả việc agent làm gì ở giai đoạn này, không nói rõ nó chạy ở đâu |
| D-012 | Hệ thống đăng comment và một **check run `ai-review`** (kết luận + mức rủi ro). Mặc định **không bắt buộc**; bật bắt buộc là cấu hình bảo vệ nhánh của repo. **Không** làm merge tự động hay merge queue | Đề xuất | Xem giải thích ở tin nhắn trả lời |
| D-013 | Đo "ý kiến được chấp nhận": ý kiến tính là được chấp nhận nếu **dòng được comment bị sửa ở commit sau**, hoặc thread được **resolve** | Đề xuất | Xem `05` |
| D-014 | Ngân sách chưa rõ: mặc định đặt **giới hạn token mỗi PR** trong `config.yaml`, vượt thì dừng và báo | Đề xuất | Con số cụ thể bạn chỉnh sau khi biết chi phí thực tế |
| D-015 | Dùng Gemini API nghĩa là **code được gửi tới Google**. Chỉ chạy trên repo không nhạy cảm | Đã chốt | Xem `agent-rules/security.md` |
| D-016 | Quy tắc git và GitHub: Conventional Commits, nhánh `<milestone>/<mô tả>`, một PR một mốc hoặc phần việc, squash merge, template PR và issue trong `.github/`, tiếng Anh, bật GitHub Ruleset bảo vệ `main` (sẵn sàng chuyển sang Merge Queue sau này) | Đã chốt | Xem `agent-rules/git-and-github.md` |
| D-017 | CLI M0 `ai-review review --diff <target>` hỗ trợ cả đường dẫn file diff/patch lẫn git ref (kiểm tra file tồn tại trước, sau đó gọi `git diff <ref>`) | Đã chốt | Làm rõ giao diện CLI cho M0 |
| D-018 | Dùng **Gemini API gói miễn phí** ở giai đoạn thử nghiệm ban đầu (có thể nâng cấp sau). Adapter `google` cần xử lý rate limit (retry + exponential backoff) và eval/benchmark hỗ trợ giãn nhịp gọi API | Đã chốt | Xem `04`, `05` |
| D-019 | Chốt tên biến môi trường Gemini là `GEMINI_API_KEY`, dùng SDK chính thức `google-genai` (chỉ import trong `llm/adapters/google.py`) và `python-dotenv` để nạp `.env` cục bộ | Đã chốt | Xem `04`, `08`, `agent-rules/llm-usage.md` |

> **Ghi chú đánh số:** danh sách câu hỏi cũ có 10 câu, bạn trả lời 9 mục. Mình đang hiểu "8. tiếng Anh" là ngôn ngữ comment (câu 9 cũ) và "9. chưa rõ" là cách đo ý kiến được chấp nhận (câu 10 cũ). Câu 8 cũ (quyền riêng tư) vì vậy còn mở, thể hiện ở D-015. Nếu mình hiểu sai thì báo lại.

## Câu hỏi còn mở

1. **D-012:** bạn đồng ý để check run mặc định không bắt buộc, và hệ thống không tự merge?
2. **D-007:** ngoài Python và TypeScript/JavaScript, bạn muốn thêm ngôn ngữ nào sớm?
3. **D-014:** sau vài lần chạy thử, bạn thấy mức chi phí nào là chấp nhận được?

## Cách ghi quyết định mới
Thêm một dòng vào bảng trên với ID mới, trạng thái `Đã chốt`, và sửa các file spec bị ảnh hưởng trong cùng lần thay đổi.
