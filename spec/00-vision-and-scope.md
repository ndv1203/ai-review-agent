# 00. Tầm nhìn và phạm vi

## Vấn đề
Khi AI viết phần lớn code, số PR tăng rất nhanh. Review từng dòng bằng người không còn khả thi. **Thời gian và sự chú ý của con người là nguồn lực khan hiếm nhất.**

## Mục tiêu
Giảm tối đa thời gian review của người mà **không làm tăng** số lần revert hay sự cố, bằng cách:
- Có agent **độc lập** kiểm chứng thay đổi trước khi mở PR.
- Có AI review nhiều bước, **ít ý kiến nhưng đáng giá**.
- Có phân loại rủi ro để **người chỉ duyệt phần rủi ro cao**.
- **Đo được** chất lượng của chính quy trình review, và so sánh nhiều LLM.

## Mục tiêu dự án (giả định, cần xác nhận)
Học và thử nghiệm, chạy trên repo thử. Ưu tiên đơn giản, dễ quan sát, dễ thay mô hình. Chưa cần đa người dùng hay thanh toán.

## Trong phạm vi MVP
- Nền tảng: **GitHub** (GitHub App hoặc Actions).
- **Trước PR:** Verifier agent chạy build/test/chạy thử trong sandbox và báo cáo.
- **Trong PR:** thu kết quả CI, AI review (tìm vấn đề, kiểm tra vấn đề có sẵn từ trước, lọc nhiễu), phân loại rủi ro, đăng comment.
- **Đa LLM:** mỗi vai trò agent cấu hình được mô hình riêng.
- **Evaluation harness** cơ bản.

## Ngoài phạm vi MVP
- Giai đoạn lúc merge (merge queue, test kết hợp nhiều PR).
- Giai đoạn sau merge (feature flag, rollout, rollback).
- Agent tự viết code hoặc tự sửa PR.
- Giao diện web, đa người dùng, thanh toán.

## Nguyên tắc thiết kế
1. **Ít mà chất:** mỗi comment phải đáng để người đọc. Thà bỏ sót ý nhỏ còn hơn làm nhiễu.
2. **Độc lập:** agent kiểm chứng không dùng chung bối cảnh với agent viết code.
3. **Có thể đo:** mọi bước ghi log đủ để chấm điểm quy trình review.
4. **Không phụ thuộc một LLM:** mọi lời gọi LLM đi qua một lớp trừu tượng.
5. **Người chịu trách nhiệm cuối:** hệ thống đề xuất và phân loại, không thay người quyết định ở mức rủi ro cao.
6. **Có đường dừng:** review không được lặp vô hạn (xem `03`).
