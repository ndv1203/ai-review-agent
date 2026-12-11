# 04. Lớp trừu tượng đa LLM

## Vì sao tự viết vòng lặp agent mỏng
Claude Agent SDK được thiết kế cho mô hình Claude. Có thể trỏ qua LLM gateway (LiteLLM, Portkey, ...) để dùng mô hình khác, nhưng đây không phải đường chính thức và chất lượng gọi tool có thể khác. Vì mục tiêu là **thử nhiều LLM và so sánh công bằng**, **[ĐỀ XUẤT]** hệ thống tự có lớp `LLMClient` chung và vòng lặp agent mỏng bên trên. Có thể thêm một adapter dùng Claude Agent SDK như một lựa chọn riêng sau này.

## Giao diện (khái niệm)
```python
class LLMClient(Protocol):
    def complete(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse: ...
```

`LLMResponse` đã được **chuẩn hóa**: `text`, `tool_calls`, `parsed` (nếu có schema), `usage` (token vào/ra, chi phí ước tính), `latency_ms`, `model`, `provider`, `raw` (để debug).

## Adapter
| Adapter | Ghi chú |
|---|---|
| `anthropic` | API Anthropic |
| `openai` | API OpenAI; dùng được cho các dịch vụ tương thích OpenAI |
| `google` | Gemini |
| `litellm` (tuỳ chọn) | Một cửa chung nếu muốn thử nhiều mô hình nhanh |
| `local` (tuỳ chọn) | Mô hình chạy cục bộ qua endpoint tương thích OpenAI |

**Thứ tự làm (D-009):** `google` (Gemini) trước, vì đó là key bạn có. Các adapter khác thêm khi có key. Giao diện `LLMClient` vẫn thiết kế đa nhà cung cấp ngay từ đầu để không phải sửa lại.

Quy tắc: mỗi adapter chỉ dịch **định dạng yêu cầu và phản hồi** của nhà cung cấp sang kiểu chung. Không chứa logic nghiệp vụ.

## Chuẩn hóa các điểm khác biệt
- **Tool calling:** định nghĩa tool theo một dạng chung, adapter tự đổi sang dạng của nhà cung cấp.
- **Đầu ra có cấu trúc:** ưu tiên tính năng structured output gốc nếu nhà cung cấp có; nếu không, yêu cầu JSON và **kiểm tra bằng pydantic, retry tối đa N lần** kèm thông báo lỗi.
- **Khác biệt về ngữ cảnh, giới hạn token, cách tính phí:** khai báo trong bảng khả năng từng mô hình (`models.yaml`).
- **Lỗi và giới hạn tốc độ:** retry có lùi dần; phân biệt lỗi tạm thời và lỗi vĩnh viễn.

## Cấu hình theo vai trò
```yaml
# config.yaml (ví dụ)
roles:
  verifier:   {provider: anthropic, model: <model-id>, temperature: 0}
  finder:     {provider: openai,    model: <model-id>, temperature: 0}
  preexisting:{provider: google,    model: <model-id>, temperature: 0}
  noise:      {provider: anthropic, model: <model-id>, temperature: 0}
  risk:       {provider: anthropic, model: <model-id>, temperature: 0}
fallbacks:
  finder: [{provider: anthropic, model: <model-id>}]
```
Đổi mô hình chỉ cần sửa cấu hình, không sửa code.

## Chế độ benchmark
Chạy **cùng một bộ PR** qua nhiều cấu hình mô hình và xuất bảng so sánh (xem `05`). Điều kiện công bằng: cùng prompt, cùng temperature, cùng schema, cùng dữ liệu đầu vào.

## Theo dõi chi phí
Mỗi lời gọi ghi `provider, model, role, tokens_in, tokens_out, cost_estimate, latency_ms, run_id`.

## Cần quyết định
Xem mục D-004 và D-005 trong `07-open-questions.md`.
