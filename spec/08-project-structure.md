# 08. Cấu trúc thư mục dự án và cách bắt đầu

> Cây thư mục là **[ĐỀ XUẤT]**. Agent viết code phải bám theo; nếu cần đổi thì ghi vào Decision log ở `07`.

## Cây thư mục

```
ai-review-agent/
├── AGENTS.md                  # điều phối: bản đồ trỏ tới các file con (ngắn)
├── README.md                  # hướng dẫn chạy, viết khi có code
├── pyproject.toml             # quản lý bằng uv
├── .env.example               # tên biến môi trường, KHÔNG chứa khoá thật
├── .gitignore                 # phải có .env
├── config.yaml                # mô hình theo vai trò, ngưỡng, giới hạn token
├── models.yaml                # khả năng và giá của từng mô hình
├── REVIEW_RULES.md            # quy tắc review của repo đích (mẫu)
│
├── .github/
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── ISSUE_TEMPLATE/
│       ├── config.yml
│       ├── milestone-task.md
│       ├── bug-report.md
│       └── spec-decision.md
│
├── spec/                      # nguồn sự thật
│   ├── README.md
│   ├── 00-vision-and-scope.md
│   ├── 01-architecture.md
│   ├── 02-agents.md
│   ├── 03-rules-and-risk.md   # quy tắc của HỆ THỐNG (hành vi sản phẩm)
│   ├── 04-llm-provider.md
│   ├── 05-evaluation.md
│   ├── 06-roadmap.md
│   ├── 07-open-questions.md
│   ├── 08-project-structure.md
│   ├── MASTER-PROMPT.md
│   └── agent-rules/           # quy tắc làm việc của AGENT VIẾT CODE
│       ├── workflow.md
│       ├── coding-standards.md
│       ├── llm-usage.md
│       ├── security.md
│       ├── spec-maintenance.md
│       └── git-and-github.md
│
├── prompts/                   # prompt của từng agent trong hệ thống, bằng tiếng Anh
│   ├── verifier.md
│   ├── finder.md
│   ├── preexisting.md
│   ├── noise_filter.md
│   ├── risk_classifier.md
│   └── review_scorer.md
│
├── src/ai_review/
│   ├── cli.py                 # lệnh: review, verify, eval
│   ├── config.py              # đọc config.yaml, models.yaml
│   ├── schemas.py             # schema pydantic vào/ra của agent
│   ├── orchestrator/          # điều phối, loop controller, điều kiện dừng
│   ├── agents/                # verifier, finder, preexisting, noise, risk, scorer
│   ├── llm/
│   │   ├── client.py          # LLMClient (giao diện chung)
│   │   ├── types.py           # Message, ToolSpec, LLMResponse
│   │   └── adapters/          # google.py (làm trước), anthropic.py, openai.py, ...
│   ├── sandbox/
│   │   ├── runner.py          # chạy lệnh trong Docker
│   │   └── profiles/          # language profile: python.yaml, typescript.yaml
│   ├── github/                # webhook, client, đăng comment và check run
│   ├── store/                 # SQLite: PR, lần review, ý kiến
│   └── metrics/               # ghi token, chi phí, độ trễ
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── eval/
│   ├── datasets/              # PR có lỗi cài sẵn, PR sạch, nhãn đáp án
│   └── runs/                  # kết quả theo run_id (không commit nếu lớn)
│
└── docker/
    └── sandbox/               # Dockerfile cho sandbox theo ngôn ngữ
```

## Hai loại "rule", đừng nhầm
- `spec/03-rules-and-risk.md`: quy tắc **của hệ thống** (review comment thế nào, mức rủi ro, điều kiện dừng).
- `spec/agent-rules/`: quy tắc **làm việc của agent viết code** (quy trình, chuẩn code, cách dùng LLM, an toàn, bảo trì spec).

## `AGENTS.md` là người điều phối
`AGENTS.md` ở thư mục gốc **ngắn**, chỉ có: việc đầu tiên mỗi phiên, bản đồ "làm việc gì thì đọc file nào", sáu quy tắc không được vi phạm, và cách báo cáo cuối mốc. Chi tiết nằm ở `spec/agent-rules/*`. Khi một file phình to, tách thành file con và cập nhật bản đồ. Agent chỉ đọc file liên quan đến việc đang làm.

Dự án dùng `AGENTS.md` làm file hướng dẫn duy nhất, không cần `CLAUDE.md`, để không phụ thuộc vào một công cụ cụ thể.

## Cách bắt đầu (làm một lần)

1. **Tạo thư mục dự án** `ai-review-agent/` rồi chạy `git init`.
2. **Giải nén file zip** vào thư mục này. Cấu trúc trong zip đã khớp với cây ở trên: `AGENTS.md` và `.github/` nằm ở gốc, các file còn lại nằm trong `spec/`. Agent chỉ đọc được file nằm trong thư mục nó làm việc nên bước này bắt buộc.
3. **Tạo `.env`** (không commit) chứa khoá Gemini, ví dụ `GEMINI_API_KEY=...`. Tên biến cụ thể sẽ chốt ở M1.
4. **Mở agent viết code trong thư mục gốc** rồi dán phần prompt trong `spec/MASTER-PROMPT.md`.
5. Agent sẽ trả lời bằng hiểu biết, chỗ thiếu trong spec và kế hoạch M0. Bạn duyệt rồi mới cho viết code.

Các phiên sau, agent tự đọc `AGENTS.md` nên bạn chỉ cần nói "tiếp tục mốc hiện tại" hoặc nêu mốc cụ thể.

## Ghi chú
- `REVIEW_RULES.md` ở thư mục gốc là **mẫu** để thử hệ thống. Khi review repo khác, mỗi repo đó có file riêng của nó (xem `03`).
- Thư mục `eval/datasets/` sẽ được tạo ở mốc M4, chưa cần có từ đầu.
