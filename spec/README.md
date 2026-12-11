# AI Review Agent: bộ spec (v0.2, bản nháp để thảo luận)

Hệ thống AI agent review code do AI viết, lấy cảm hứng từ bài *"How the Claude Code team does code review"* (Anthropic).

## Cách dùng bộ spec này (spec-driven)
1. **Spec là nguồn sự thật.** Code phải bám theo spec. Khi muốn đổi hành vi, sửa spec trước rồi mới sửa code.
2. **Mọi quyết định lớn ghi vào `07-open-questions.md`** (mục Decision log). Không quyết định ngầm trong code.
3. Mỗi file nhỏ, một chủ đề, để agent viết code chỉ cần đọc đúng file liên quan.

## Mục lục

| File | Nội dung | Trạng thái |
|---|---|---|
| `MASTER-PROMPT.md` | Prompt nền giao cho agent viết code | Nháp |
| `00-vision-and-scope.md` | Mục tiêu, phạm vi, nguyên tắc | Nháp |
| `01-architecture.md` | Kiến trúc, luồng dữ liệu, tech stack | Nháp |
| `02-agents.md` | Vai trò và hợp đồng vào/ra của từng agent | Nháp |
| `03-rules-and-risk.md` | Quy tắc review, mức rủi ro, điều kiện dừng | Nháp |
| `04-llm-provider.md` | Lớp trừu tượng đa LLM | Nháp |
| `05-evaluation.md` | Cách đo chất lượng và so sánh mô hình | Nháp |
| `06-roadmap.md` | Các mốc làm việc | Nháp |
| `07-open-questions.md` | Câu hỏi mở và nhật ký quyết định | Cần bạn duyệt |
| `08-project-structure.md` | Cây thư mục dự án và cách bắt đầu | Nháp |
| `agent-rules/*.md` | Quy tắc làm việc của agent viết code (workflow, coding-standards, llm-usage, security, spec-maintenance, git-and-github) | Nháp |
| `../.github/` (thư mục gốc dự án) | Template PR và issue (milestone, bug, spec-decision) | Nháp |
| `../AGENTS.md` (thư mục gốc dự án) | Điều phối: bản đồ trỏ tới các file trên | Nháp |

## Thứ tự đọc đề xuất
`00` → `01` → `07` (chốt các câu hỏi mở) → `02`, `03`, `04` → `05`, `06`. Cuối cùng là `MASTER-PROMPT.md`.

## Phạm vi MVP
**Trước PR** (agent độc lập tự kiểm chứng thay đổi) và **trong PR** (AI review, lọc nhiễu, phân loại rủi ro), trên GitHub, hỗ trợ nhiều LLM. Giai đoạn lúc merge và sau merge nằm ngoài MVP.
