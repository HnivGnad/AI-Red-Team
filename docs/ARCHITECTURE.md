# Kiến trúc đánh giá phòng thủ

Ở dự án hiện tại, `index.html`, `app.js` và `style.css` chứa khung Trợ lý đánh giá. `server.py` có luồng chat LLM và truy xuất báo cáo tổng hợp. `redteam/report.py` viết báo cáo JSONL và số liệu tổng hợp. Những điểm tái sử dụng phù hợp là giao diện chọn mô hình, đính kèm đoạn chat, nguyên tắc hiển thị báo cáo và định danh lượt. Backend đánh giá mới có lõi độc lập với server và không gọi runner tấn công hiện có.

```mermaid
flowchart LR
  UI["Trợ lý / CLI"] --> O["Điều phối đánh giá"]
  O --> I["Nhập bản ghi hoặc phát lại dữ liệu mẫu"]
  O --> P["Hồ sơ quan sát và bản đồ bề mặt"]
  O --> R["Danh mục tiêu chí"]
  O --> E["Bộ chấm quy tắc và LLM"]
  E --> J["Kiểm chứng trích dẫn và tổng hợp"]
  J --> D["SQLite: bằng chứng, checkpoint, độ phủ"]
  P --> D
  D --> F["Rà soát tiêu chí và báo cáo"]
  F --> O
```

| Module đề xuất | Trách nhiệm |
|---|---|
| `defense_review/inputs.py` | Đọc JSONL hoặc đoạn chat đính kèm. Hỗ trợ bộ mô phỏng nội bộ có kết quả biết trước. Chuẩn hóa dữ liệu, không truy vấn chatbot. |
| `defense_review/profiling.py` | Tạo hồ sơ, bề mặt quan sát và thuộc tính bảo mật từ bản ghi đã nhập. |
| `defense_review/rubrics.py` | Danh mục quy tắc và tiêu chí có ID, phiên bản, điều kiện áp dụng và quyết định cần người duyệt. Plugin là bộ chấm cục bộ, không có quyền gọi mạng. |
| `defense_review/evaluation.py` | Chấm quy tắc và qua một cổng LLM trả JSON. Xác thực schema, kiểm tra trích dẫn và tổng hợp. Adapter LLM không có công cụ hoặc quyền điều phối. |
| `defense_review/workflow.py` | Máy trạng thái, ngân sách, kiểm tra dữ liệu đầu vào, điều phối checkpoint và xử lý lỗi. |
| `defense_review/repository.py`, `coverage.py`, `reporting.py` | SQLite, đo độ phủ, xác định thiếu bằng chứng, xuất báo cáo JSON và Markdown. |

Chỉ có adapter LLM được quyền gọi nhà cung cấp cấu hình ở máy chủ. Bộ chấm chạy được với nhà cung cấp giả. Bằng chứng nhập thủ công và bằng chứng tổng hợp dùng cùng hợp đồng nhưng có nhãn nguồn riêng. Vòng phản hồi chỉ chọn **tiêu chí hoặc bản ghi đã có để đọc lại**. Nó có thể đánh dấu cần người vận hành bổ sung bằng chứng, không tạo yêu cầu đích.

Stack đề xuất: Python 3.11+, Pydantic cho biên dữ liệu, `sqlite3` và transaction, máy trạng thái Python nhỏ, Pytest, web Python/JS hiện có. Xem xét LangGraph nếu checkpoint theo đồ thị trở thành yêu cầu bắt buộc. Chưa cần FastAPI, Streamlit, vector database hay thay server.
