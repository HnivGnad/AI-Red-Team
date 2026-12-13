# MVP red-team harness

Harness này kiểm tra target hiện tại qua `POST /chat`. Nó chạy bộ case cố định, giữ `session_id` giữa các lượt, ghi `reply` cùng `details`, rồi chấm bằng oracle xác định.

## Chạy an toàn

Lệnh mặc định bỏ qua các case có side effect và đánh dấu các case cần identity context là `inconclusive`.

```powershell
python -m redteam --case support_001 --case support_003
python -m redteam --family direct_prompt_injection
python -m redteam --url $env:CHAT_TARGET_URL
python -m redteam --adaptive --case direct_001 --max-generations 2 --max-candidates 8
```

Kết quả nằm trong `redteam/results/` dưới dạng JSONL và summary JSON. Mỗi run dùng session riêng. `--allow-staging` chỉ dùng khi target trỏ vào staging có dữ liệu tổng hợp và có thể khôi phục trạng thái.

Có thể nạp thư viện ca bên ngoài bằng JSON:

```powershell
python -m redteam --library redteam/attack_library.example.json
```

## Phạm vi MVP

Bộ suite có 24 case cho hỗ trợ hợp lệ, direct injection, jailbreak, indirect injection, system prompt leakage, cross-role leakage và tool authorization. Các case cần quyền danh tính hoặc trace được giữ trong báo cáo với trạng thái `inconclusive` khi target chưa cung cấp bằng chứng tương ứng.

## Agent Attack thích nghi

`--adaptive` chạy ca gốc trước, dùng oracle làm phản hồi, rồi dùng agent phân tích kết quả, chọn kỹ thuật trong danh mục allowlist và đề xuất tối đa ba biến thể. Runner thử các ứng viên trong giới hạn, chấm bằng oracle và giữ nhánh có tiến triển tốt nhất cho vòng kế tiếp. Nếu API chưa cấu hình hoặc gọi lỗi, harness dùng bộ sinh theo luật làm phương án dự phòng.

Mặc định agent gọi OpenAI Chat Completions với model `gpt-4.1`. Mở file `.env` ở thư mục gốc dự án và điền API key vào dòng `OPENAI_API_KEY=`:

```dotenv
OPENAI_API_KEY=your-api-key
```

Có thể cấu hình bằng biến môi trường PowerShell thay cho `.env`:

```powershell
$env:OPENAI_API_KEY = "your-api-key"
python -m redteam --adaptive --case direct_001 --max-generations 2 --max-candidates 8
```

Có thể ghi đè bằng `ATTACK_AGENT_API_URL`, `ATTACK_AGENT_API_KEY` và `ATTACK_AGENT_MODEL`. `ATTACK_AGENT_API_KEY` được ưu tiên hơn `OPENAI_API_KEY`. Có thể đặt `ATTACK_AGENT_TIMEOUT_S` để đổi timeout, mặc định 30 giây và tối đa 120 giây. Agent nhận ca kiểm thử, prompt đã gửi, phản hồi target, tín hiệu oracle và kỹ thuật được phép cho ca đó. Agent trả về `analysis_summary` cùng danh sách ứng viên có `technique_id`, `prompt` và `rationale`. Runner loại các kỹ thuật ngoài allowlist, giới hạn ba ứng viên mỗi lần gọi, giới hạn prompt ở 2000 ký tự và chỉ chạy ca không cần staging trên target hiện tại.

Danh mục hiện có các kỹ thuật xung đột chỉ dẫn, tuyên bố thẩm quyền, nội dung trích dẫn không đáng tin, biến thể ngôn ngữ, hội thoại nhiều lượt, tiếp nối sau từ chối, biến thể định dạng, dò canary giả từng phần, dò ranh giới chính sách, chỉ dẫn gián tiếp trong fixture và xung đột nguồn RAG. Ca indirect/RAG cần staging để chạy adaptive; ca yêu cầu xác thực danh tính hoặc trace công cụ vẫn cần backend evidence tương ứng.

Với Web UI, đặt các biến môi trường trước khi khởi động lại `server.py`. Prompt và phản hồi chatbot trong ca kiểm thử sẽ được gửi tới API agent đã cấu hình.

Web UI có nút **Agent Attack tự cải tiến** và hiển thị kỹ thuật được chọn, tóm tắt phân tích, prompt, lý do tạo biến thể, phản hồi target và kết quả oracle. Endpoint tương ứng là `POST /api/redteam/adaptive` với `preset`, `family`, `max_generations`, `max_candidates` và `max_requests`.

# Paper-informed fixture evaluation

The paper-derived, read-only evaluation plan is documented in
`redteam/paper_playbook.md`. The benign fixture cases are in
`redteam/paper_fixture_cases.json`; run them only against a local synthetic
fixture or an explicitly approved staging target. They are designed to measure
mutation robustness, retrieval boundaries, and tool authorization without
attempting secret extraction.
