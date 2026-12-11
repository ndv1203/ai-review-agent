# 06. Lộ trình

Mỗi mốc có **tiêu chí hoàn thành** kiểm chứng được. Làm theo thứ tự, không nhảy cóc.

| Mốc | Nội dung | Hoàn thành khi |
|---|---|---|
| **M0** | Khung dự án, cấu hình, ghi log, CLI `review --diff` đọc được một diff | Chạy được lệnh, in được diff đã phân tích |
| **M1** | `LLMClient` + adapter đầu tiên (**Gemini**) + structured output + metrics | Một lời gọi trả về dữ liệu đúng schema, ghi đủ token và chi phí |
| **M2** | Finder chạy trên diff cục bộ | Báo cáo finding hợp lệ trên vài diff mẫu |
| **M3** | Pre-existing checker + Noise filter | Có thể loại bớt ý kiến; số liệu trước/sau lọc được ghi lại |
| **M4** | Eval harness + bộ dữ liệu nhỏ | Xuất được bảng chỉ số cho một cấu hình |
| **M5** | Adapter thứ hai và thứ ba + chế độ benchmark | So sánh được ít nhất 2 mô hình theo cùng bộ dữ liệu |
| **M6** | Risk classifier + chính sách rủi ro | Phân loại đúng trên bộ PR có nhãn theo ngưỡng đặt ra |
| **M7** | Verifier + sandbox Docker (trước PR) | Verifier chạy build/test trong sandbox và trả báo cáo có bằng chứng |
| **M8** | Tích hợp GitHub (webhook, đọc PR, đăng comment) | Mở PR trên repo thử thì nhận được review tự động |
| **M9** | Loop controller + điều kiện dừng | Không bị lặp quá số vòng; có ghi nhận khi dừng |
| **M10** | Review scorer + báo cáo chất lượng quy trình | Chấm điểm được một loạt PR đã qua review |

## Sau MVP (chưa lên kế hoạch)
Lúc merge (kiểm tra kết hợp nhiều PR), sau merge (feature flag, rollout, rollback), giao diện theo dõi.

## Ghi chú thứ tự
Mình đặt đánh giá (M4) **trước** tích hợp GitHub (M8) để có thước đo sớm. Nếu bạn muốn thấy kết quả trên GitHub sớm hơn, có thể đưa M8 lên trước, đổi lại ban đầu sẽ chưa có số liệu.
