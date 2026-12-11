# 05. Đánh giá chất lượng và so sánh mô hình

Không đo thì không biết quy trình review có tốt không, cũng không biết mô hình nào hợp vai trò nào.

## Bộ dữ liệu thử
- **Tập PR có lỗi cài sẵn (seeded bugs):** lấy các PR thật hoặc tự tạo, chèn lỗi đã biết (logic, bảo mật, thiếu xử lý lỗi, race condition). Mỗi PR có nhãn đáp án.
- **Tập PR sạch:** để đo tỉ lệ báo nhầm.
- **Tập vấn đề có sẵn từ trước:** để đo pre-existing checker.
- Bắt đầu nhỏ (khoảng 20 đến 30 PR) và tăng dần.

## Chỉ số

| Chỉ số | Cách tính | Ý nghĩa |
|---|---|---|
| **Recall lỗi cài sẵn** | lỗi tìm thấy / tổng lỗi cài | Có bỏ sót không |
| **Precision ý kiến** | ý kiến đúng / tổng ý kiến đăng | Có nhiễu không |
| **Tỉ lệ báo nhầm trên PR sạch** | ý kiến đăng trên PR sạch | Độ ồn |
| **Độ chính xác pre-existing** | phân loại đúng / tổng | Lọc "vấn đề có sẵn" có tốt không |
| **Tỉ lệ ý kiến được chấp nhận** | ý kiến tác giả sửa theo / tổng đăng | Giá trị thực tế |
| **Số vòng review trung bình** | vòng / PR | Có kéo dài không |
| **Tỉ lệ vòng không tìm ra gì mới sau khi sửa** | | Lần sửa có hiệu quả không |
| **Độ chính xác phân loại rủi ro** | so với nhãn người gán | Có đẩy đúng PR lên người duyệt không |
| **Chi phí và độ trễ mỗi PR** | từ metrics log | Có kinh tế không |

## So sánh mô hình
- Chạy cùng bộ dữ liệu qua các cấu hình trong `config.yaml`.
- Xuất bảng: hàng là cấu hình (mô hình theo vai trò), cột là các chỉ số ở trên cộng chi phí.
- **Chạy lại nhiều lần** nếu mô hình có tính ngẫu nhiên, báo cáo giá trị trung bình và độ dao động.
- Ưu tiên so sánh theo **từng vai trò** (ví dụ chỉ thay mô hình của Finder, giữ nguyên các vai khác) để biết mô hình nào tốt ở đâu.

## Cách đo "ý kiến được chấp nhận" (D-013)
Một ý kiến tính là **được chấp nhận** nếu một trong hai điều xảy ra:
1. **Dòng được comment bị thay đổi** ở một commit sau comment.
2. Thread comment được **resolve** trên GitHub.

Cách này chỉ là xấp xỉ, vì code có thể đổi vì lý do khác. Với bộ dữ liệu có nhãn (PR có lỗi cài sẵn) thì dùng nhãn làm chuẩn, cách đo này dùng cho PR thật về sau.

## Chấm điểm bằng LLM
Nếu dùng LLM để chấm ý kiến, phải:
- Dùng mô hình **khác** với mô hình đang bị đánh giá khi có thể.
- Kiểm tra ngẫu nhiên một phần bằng người để hiệu chỉnh.

## Quy trình
`eval run --config <file> --dataset <dir>` → kết quả lưu theo `run_id` → `eval compare <run_a> <run_b>`.
