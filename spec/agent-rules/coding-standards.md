# Chuẩn viết code

Áp dụng cho code của **hệ thống này** (không phải repo mà hệ thống review).

## Ngôn ngữ và công cụ
- Python 3.12, quản lý bằng `uv`.
- `pydantic` cho schema, `FastAPI` cho webhook, `SQLite` cho lưu trữ, `pytest` cho test, `ruff` cho lint và format.
- Có type hint cho mọi hàm công khai.

## Quy ước
- Định danh, comment trong code, thông điệp log và prompt dùng **tiếng Anh**.
- Mỗi module một trách nhiệm. Theo đúng cây thư mục ở `spec/08-project-structure.md`.
- Hàm ngắn, tên rõ nghĩa. Không để mã chết hay phần bị comment bỏ lại.
- **Không hard-code** tên mô hình, ngưỡng, đường dẫn: đặt trong `config.yaml` hoặc `models.yaml`.
- Mọi đầu ra của agent đi qua schema pydantic. Không dùng dict thô cho dữ liệu có cấu trúc.

## Xử lý lỗi và log
- Lỗi phải rõ nguyên nhân và có ngữ cảnh. Không nuốt lỗi im lặng.
- Phân biệt lỗi tạm thời (retry được) và lỗi vĩnh viễn.
- Mọi bước ghi log có `run_id` và `pr_id`.
- Log không chứa khoá API hay nội dung bí mật.

## Test
- Test đơn vị cho logic xác định (loop controller, risk policy, parse schema).
- Test tích hợp cho adapter LLM dùng **bản giả (mock)** theo mặc định. Test gọi API thật phải được đánh dấu riêng và chỉ chạy khi người dùng cho phép, vì tốn tiền.
- Mỗi lỗi sửa xong nên có test tái hiện.
