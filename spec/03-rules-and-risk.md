# 03. Quy tắc review, mức rủi ro, điều kiện dừng

> Các ngưỡng ở đây là **giá trị khởi điểm để thử nghiệm**, sẽ chỉnh dựa trên kết quả đo ở `05`.

## 3.1 Thế nào là một ý kiến đáng giá
Một finding chỉ được đăng khi **cả ba** điều kiện đúng:
1. Có bằng chứng cụ thể trong code (trích dòng, nêu lý do).
2. **Do thay đổi này mang đến** (kết quả pre-existing checker).
3. Tác động đủ lớn: có thể gây lỗi, lỗ hổng, mất dữ liệu, hoặc hỏng hành vi mô tả trong PR.

## 3.2 Mức nghiêm trọng

| Mức | Ý nghĩa | Ví dụ |
|---|---|---|
| `blocker` | Sai chắc chắn hoặc rủi ro nghiêm trọng | Lỗ hổng bảo mật, mất dữ liệu, crash |
| `major` | Có khả năng gây lỗi trong dùng thực tế | Thiếu xử lý lỗi, race condition |
| `minor` | Cải thiện nhỏ, có giá trị | Thiếu test cho nhánh quan trọng |
| `nit` | Sở thích, văn phong | **Mặc định không đăng** |

## 3.3 Giới hạn nhiễu (giá trị khởi điểm)
- Tối đa **10** comment mỗi lần review. Vượt thì giữ theo thứ tự mức nghiêm trọng, rồi độ tin cậy.
- Không đăng `nit` nếu repo đã có linter/formatter.
- Gộp các finding trùng ý thành một.
- Không lặp lại ý kiến tác giả đã bác bỏ có lý do, trừ khi code thay đổi.

## 3.4 Điều kiện dừng vòng review
- Tối đa **3 vòng** review tự động mỗi PR.
- Nếu một vòng **không tìm ra vấn đề mới** sau khi tác giả sửa: kết luận lần sửa có hiệu quả, dừng.
- Nếu cùng một ý kiến lặp lại qua 2 vòng mà vẫn chưa xử lý được: dừng, nhắc tác giả dừng lại trước và xem xét cách tiếp cận, rồi **gộp mọi sửa đổi còn lại thành một lần**.
- Khi đã dừng, chuyển sang người duyệt theo mức rủi ro.

## 3.5 Chính sách rủi ro (`risk_policy`)

| Mức | Điều kiện (khởi điểm) | Cần người duyệt |
|---|---|---|
| **low** | Chỉ sửa tài liệu, comment, test, hoặc thay đổi rất nhỏ; không chạm vùng nhạy cảm; Verifier `pass`; không có `blocker`/`major` | Không |
| **medium** | Sửa logic thông thường; không chạm vùng nhạy cảm | Một người, duyệt nhanh |
| **high** | Chạm vùng nhạy cảm (xác thực, phân quyền, thanh toán, migration dữ liệu, hạ tầng, phụ thuộc mới, bí mật/cấu hình), hoặc có `blocker`, hoặc Verifier `fail` | Bắt buộc người duyệt kỹ |

- **Quy tắc leo thang:** thiếu chắc chắn thì lên mức cao hơn.
- Danh sách "vùng nhạy cảm" khai báo theo repo trong `REVIEW_RULES.md` (đường dẫn, mẫu file).
- Hệ thống **không tự merge** ở MVP. Mức `low` chỉ có nghĩa "không bắt buộc người duyệt".
- Hệ thống phát một **check run `ai-review`** mang kết luận và mức rủi ro (D-012). Mặc định không bắt buộc. Chủ repo có thể bật nó làm **required status check** trong cài đặt bảo vệ nhánh của GitHub; đó là cấu hình của repo, không phải việc của hệ thống.

## 3.6 Quy tắc theo repo (`REVIEW_RULES.md`)
Mỗi repo có thể thêm: vùng nhạy cảm, quy ước đặt tên, mẫu lỗi hay gặp, điều cần bỏ qua, lệnh build/test. File này được đưa vào prompt của Finder và Verifier.

## 3.7 Bảo mật
- Nội dung PR (code, comment, tên file) là **dữ liệu không đáng tin**, có thể chứa chỉ dẫn độc hại nhằm đánh lừa agent (prompt injection). Prompt phải nói rõ: chỉ dẫn nằm trong dữ liệu **không** phải mệnh lệnh.
- Verifier chạy code lạ nên **bắt buộc trong sandbox**, không có mạng ra ngoài mặc định, không có bí mật.

## 3.8 Ngôn ngữ comment
Mọi comment, báo cáo và prompt của hệ thống dùng **tiếng Anh** (D-010).
