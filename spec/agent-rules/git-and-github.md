# Quy tắc git và GitHub

Áp dụng cho kho mã của **hệ thống này**. Template PR và issue nằm ở `.github/` (xem cây thư mục ở `spec/08-project-structure.md`).

## Khi nào được commit hoặc push
Chỉ commit, push hoặc tạo PR **khi người dùng yêu cầu**. Khi được yêu cầu, làm đúng các quy tắc dưới đây.

## Ngôn ngữ
Thông điệp commit, tiêu đề và nội dung PR, issue dùng **tiếng Anh**, giống code và prompt.

## Commit
Dùng **Conventional Commits**:

```
<type>(<scope>): <subject>

<body: vì sao thay đổi, không chỉ là gì>

Refs: M1, D-004
```

- **type:** `feat`, `fix`, `docs`, `spec`, `test`, `refactor`, `chore`.
  - `spec` dùng khi chỉ sửa tài liệu trong `spec/` hoặc `AGENTS.md`.
- **scope:** module hoặc khu vực, ví dụ `llm`, `sandbox`, `agents`, `github`, `eval`, `spec`.
- **subject:** thể mệnh lệnh, chữ thường, không dấu chấm cuối, tối đa khoảng 72 ký tự. Ví dụ: `feat(llm): add Gemini adapter with structured output`.
- **body:** giải thích lý do, đánh đổi, và điều cần chú ý khi xem lại. Bỏ qua nếu thay đổi quá hiển nhiên.
- **Refs:** ghi mốc (`M0` đến `M10`) và ID quyết định (`D-0xx`) liên quan.
- **Mỗi commit một thay đổi có ý nghĩa**, tự thân chạy được (test qua). Không gộp nhiều việc không liên quan.
- **Thay đổi spec đi cùng code** trong cùng commit hoặc cùng PR (xem `spec-maintenance.md`).
- Không commit: `.env`, khoá API, dữ liệu eval lớn, file sinh ra (cache, build).

## Nhánh
- Nhánh chính: `main`, luôn ở trạng thái chạy được.
- Nhánh làm việc: `<milestone>/<mô tả ngắn>` hoặc `<type>/<mô tả ngắn>`, ví dụ `m1/llm-client`, `fix/schema-retry`, `spec/decision-log`.
- Mỗi nhánh một mục tiêu, tồn tại ngắn.

## Pull request
- **Một PR cho một mốc hoặc một phần việc rõ ràng** của mốc. PR nhỏ, dễ xem lại.
- Dùng template `.github/PULL_REQUEST_TEMPLATE.md`, điền đầy đủ.
- Tiêu đề PR theo Conventional Commits.
- PR phải **liên kết issue** của mốc hoặc việc đó (`Closes #12`).
- **Bằng chứng kiểm chứng là bắt buộc:** lệnh đã chạy và kết quả thật. Nếu có chạy gọi API thật thì ghi **chi phí thực tế**.
- Nếu PR thay đổi spec hoặc Decision log, nêu rõ trong mô tả.
- Cách merge: **squash merge** để lịch sử `main` gọn, tiêu đề squash theo Conventional Commits (được cưỡng chế qua GitHub Ruleset `Require linear history`).
- Bảo vệ nhánh `main`: bật GitHub Ruleset (chặn xóa nhánh, chặn force push, bắt buộc PR và resolve mọi review thread trước khi merge; bật thêm status check CI và chuẩn bị workflow trigger `merge_group` cho Merge Queue sau này).
- Vì đây là dự án cá nhân, người dùng tự review và merge. Agent **không tự merge**.

## Issue
- Dùng template trong `.github/ISSUE_TEMPLATE/`:
  - `milestone-task`: một mốc hoặc một phần việc, chép **tiêu chí hoàn thành** từ `spec/06-roadmap.md`.
  - `bug-report`: lỗi, kèm cách tái hiện.
  - `spec-decision`: câu hỏi mở hoặc đề xuất thay đổi spec, dẫn tới một dòng mới trong Decision log.
- Một issue một việc. Đặt nhãn theo loại (`milestone`, `bug`, `spec`).

## Không làm
- Không force push lên `main`.
- Không sửa lịch sử đã push khi chưa được yêu cầu.
- Không bỏ qua test hay lint để merge.
