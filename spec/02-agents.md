# 02. Các agent và hợp đồng vào/ra

Mỗi agent có: **mục đích, đầu vào, đầu ra (JSON schema), công cụ được dùng, ràng buộc.** Prompt chi tiết nằm trong `prompts/<tên>.md` (sẽ tạo khi code).

## 2.1 Verifier (trước PR)
- **Mục đích:** kiểm chứng thay đổi có thực sự chạy được, theo hướng một người dùng mới.
- **Độc lập:** **không** nhận lịch sử hội thoại hay lý giải của agent viết code. Chỉ nhận: mô tả thay đổi (ngắn), diff, cách chạy dự án.
- **Đầu vào:** repo ở commit cần kiểm tra, mô tả thay đổi, danh sách lệnh build/test có sẵn.
- **Công cụ:** chạy lệnh trong sandbox, đọc file, đọc log.
- **Đầu ra:**
```json
{
  "status": "pass | fail | inconclusive",
  "checks": [{"name": "build", "result": "pass", "evidence": "..."}],
  "behavioral_checks": [{"claim": "...", "how_verified": "...", "result": "pass|fail"}],
  "issues": [{"summary": "...", "evidence": "..."}]
}
```
- **Ràng buộc:** mỗi kết luận phải kèm bằng chứng (log, đầu ra lệnh). Không có bằng chứng thì ghi `inconclusive`.
- **Đa ngôn ngữ (D-007):** Verifier không hard-code cách build/test. Mỗi ngôn ngữ có một **language profile** (phát hiện bằng file đặc trưng như `pyproject.toml`, `package.json`) khai báo: lệnh cài phụ thuộc, build, test, lint, image Docker dùng cho sandbox. Repo có thể ghi đè trong `REVIEW_RULES.md`. Profile ban đầu: Python, TypeScript/JavaScript.
- **Đầu vào do AI viết (D-008):** vì mô tả thay đổi cũng do AI viết, Verifier coi mô tả đó là **lời khẳng định cần kiểm chứng**, không phải sự thật.

## 2.2 Finder (trong PR)
- **Mục đích:** tìm vấn đề trong thay đổi dựa trên quy tắc review.
- **Đầu vào:** diff, ngữ cảnh file liên quan, `REVIEW_RULES.md` của repo, báo cáo của Verifier.
- **Đầu ra:** danh sách `finding` gồm `id, file, line_range, severity, category, title, code_snippet, explanation, suggested_fix, confidence`.
- **Ràng buộc:** chỉ báo vấn đề liên quan đến thay đổi. Mỗi finding phải trích được đoạn code cụ thể.

## 2.3 Pre-existing checker
- **Mục đích:** loại các vấn đề **đã tồn tại từ trước**, không do thay đổi này mang đến.
- **Đầu vào:** danh sách finding, code ở nhánh gốc (base) và nhánh thay đổi.
- **Đầu ra:** mỗi finding thêm `introduced_by_this_change: true|false` và `reason`.
- **Quy tắc:** finding có `false` bị loại khỏi comment chính (có thể ghi vào mục tách riêng).

## 2.4 Noise filter
- **Mục đích:** bớt ý kiến vô ích.
- **Đầu vào:** finding còn lại, lịch sử ý kiến đã bị tác giả bác bỏ hoặc bỏ qua của repo này.
- **Đầu ra:** mỗi finding thêm `keep: true|false`, `reason`, `merged_into` (nếu gộp trùng).
- **Tiêu chí loại:** trùng ý, chỉ là sở thích văn phong đã có linter lo, độ tin cậy thấp và tác động thấp, đã bị bác bỏ ở lần trước.

## 2.5 Risk classifier
- **Mục đích:** gán mức rủi ro cho cả PR để quyết định mức duyệt của người.
- **Đầu vào:** diff, danh sách file, tín hiệu từ finding và Verifier, `risk_policy` ở `03`.
- **Đầu ra:** `{"tier": "low|medium|high", "reasons": [...], "needs_human_approval": bool}`.
- **Quy tắc:** nếu không chắc, **chọn mức cao hơn**.

## 2.6 Review scorer (chấm điểm quy trình)
- **Mục đích:** đo chất lượng chính quy trình review, không phải chấm code.
- **Đầu vào:** lịch sử một PR (các lần review, ý kiến, cách tác giả xử lý từng ý kiến).
- **Đầu ra:** các chỉ số của `05-evaluation.md` cho PR đó, ví dụ ý kiến nào được chấp nhận, ý kiến nào bị bỏ qua.
- **Ghi chú:** chạy offline hoặc theo lô, không chặn luồng chính.

## 2.7 Loop controller (không phải LLM)
- **Mục đích:** cắt vòng lặp review vô hạn.
- **Là logic xác định** trong orchestrator, áp dụng điều kiện dừng ở `03`.
- Khi chạm ngưỡng, nhắc tác giả dừng lại trước và gộp mọi sửa đổi còn lại vào một lần.

## Phân vai LLM
Mỗi agent cấu hình mô hình riêng trong `config.yaml` (xem `04`). Gợi ý ban đầu: Finder và Verifier dùng mô hình mạnh; Noise filter và Pre-existing checker có thể dùng mô hình rẻ hơn. **Cần đo bằng `05` để chốt**, không đoán.
