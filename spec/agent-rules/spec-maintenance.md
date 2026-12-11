# Giữ spec đúng và cập nhật

## Nguyên tắc
Spec là nguồn sự thật. Code bám theo spec, không ngược lại.

## Khi spec thiếu hoặc mâu thuẫn
1. **Dừng**, không tự suy diễn hành vi.
2. Nêu rõ: chỗ nào thiếu hoặc mâu thuẫn, các lựa chọn có thể, lựa chọn bạn đề xuất và lý do.
3. Chờ người dùng quyết định.

## Khi người dùng đã quyết định
Trong **cùng lần thay đổi** với code:
1. Thêm hoặc sửa dòng trong Decision log ở `spec/07-open-questions.md` (ID mới theo thứ tự `D-0xx`, trạng thái `Đã chốt`).
2. Sửa các file spec bị ảnh hưởng.
3. Nếu thay đổi chạm cây thư mục thì sửa `spec/08-project-structure.md`.

## Khi code cần khác spec
Không âm thầm đổi spec cho khớp code. Báo người dùng và hỏi: sửa code theo spec, hay sửa spec theo code? Ghi quyết định vào Decision log.

## Phân biệt hai loại "rule"
- **Quy tắc của hệ thống** (review comment thế nào, mức rủi ro, điều kiện dừng): `spec/03-rules-and-risk.md`. Đây là hành vi sản phẩm.
- **Quy tắc làm việc của agent viết code** (thư mục `spec/agent-rules/`): cách bạn làm việc trong dự án này.

Đừng nhầm lẫn hai loại này khi sửa.

## Giữ file nhỏ
Mỗi file spec một chủ đề. Nếu một file phình to, tách thành file con và cập nhật bản đồ trong `AGENTS.md`.
