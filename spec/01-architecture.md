# 01. Kiến trúc

> Mọi mục đánh dấu **[ĐỀ XUẤT]** là gợi ý để thảo luận, chưa phải quyết định.

## Tổng quan luồng

```
                ┌──────────── TRƯỚC PR ─────────────┐
 branch/commit ─►  Verifier agent (sandbox Docker)   │
                │  build · test · chạy thử · báo cáo │
                └──────────────┬─────────────────────┘
                               │ verification report
                               ▼
 PR mở/cập nhật ─► GitHub webhook ─► Orchestrator ─► job queue
                                         │
        ┌────────────────────────────────┼─────────────────────────────┐
        ▼                                ▼                             ▼
  CI collector                     AI review pipeline             Risk classifier
 (đọc kết quả CI)        Finder → Pre-existing checker → Noise filter   (low/med/high)
        │                                │                             │
        └──────────────┬─────────────────┴─────────────────────────────┘
                       ▼
               Review aggregator ─► Comment publisher (GitHub)
                       │
                       ▼
        State store + Metrics log ─► Review scorer (chấm điểm quy trình)
```

## Thành phần

| Thành phần | Trách nhiệm |
|---|---|
| **Webhook receiver** | Nhận sự kiện PR từ GitHub, xác thực chữ ký, đưa vào hàng đợi |
| **Orchestrator** | Điều phối các bước, giữ trạng thái từng PR, áp dụng điều kiện dừng |
| **Sandbox runner** | Chạy lệnh của Verifier trong container cách ly, giới hạn thời gian và tài nguyên |
| **Agents** | Xem `02-agents.md` |
| **LLM layer** | Giao diện chung cho mọi nhà cung cấp, xem `04-llm-provider.md` |
| **GitHub client** | Đọc diff, file, trạng thái CI; đăng comment và check run |
| **State store** | Lưu PR, lần review, ý kiến, phản hồi của tác giả |
| **Metrics log** | Ghi token, chi phí, độ trễ, kết quả từng bước để đánh giá |

## Hai chế độ chạy
- **Cục bộ (CLI):** `review --diff <ref>` đọc diff trên máy, không cần GitHub. Dùng để phát triển và thử nghiệm.
- **GitHub:** chạy theo webhook hoặc GitHub Actions.

Cả hai dùng chung lõi review. Phần tích hợp GitHub chỉ là lớp mỏng bên ngoài.

## Trước PR chạy ở đâu? (câu hỏi mở)
Phần video mình xem được mô tả giai đoạn này là agent độc lập tự kiểm chứng sản phẩm, không nói rõ nó chạy ở đâu, nên đây là lựa chọn của dự án (D-011). Lựa chọn: (a) chạy như một job khi push lên branch, trước khi mở PR; (b) chạy khi mở **draft PR**; (c) chạy cục bộ bằng CLI. **[ĐỀ XUẤT]** làm (c) trước, sau đó (b).

## Tech stack [ĐỀ XUẤT]
- Python 3.12, quản lý bằng `uv`
- `pydantic` cho schema vào/ra của agent
- `FastAPI` cho webhook
- `SQLite` cho state và metrics (đủ cho giai đoạn học)
- Docker cho sandbox
- `pytest`, `ruff`
- Vòng lặp agent **tự viết mỏng** trên lớp LLM chung (lý do ở `04`), không phụ thuộc cứng vào một SDK agent.

## Ràng buộc kỹ thuật
- Mọi đầu ra của agent là **JSON theo schema**, được kiểm tra bằng pydantic, có retry khi sai.
- Mọi lời gọi LLM đi qua `LLMClient`. Cấm gọi SDK nhà cung cấp trực tiếp ngoài lớp adapter.
- Sandbox không có quyền truy cập bí mật của hệ thống. Chỉ mount repo ở chế độ cần thiết.
- Mọi bước ghi log có `run_id` và `pr_id` để truy vết.
