# Kế hoạch triển khai

Giai đoạn hiện tại chỉ có tài liệu. Các thay đổi mã, endpoint và bài kiểm thử sẽ bắt đầu sau khi phạm vi MVP được duyệt.

| Giai đoạn | Tệp hoặc vùng mã dự kiến | Kết quả cần bàn giao |
|---|---|---|
| 1. Lõi và lưu trữ | `defense_review/contracts.py`, `inputs.py`, `repository.py`, `tests/test_defense_inputs.py`, `tests/test_defense_repository.py` | Schema dữ liệu, JSONL và dữ liệu mô phỏng, SQLite có migration đầu tiên, loại dữ liệu nhạy cảm, nhập nguyên tử. |
| 2. Hồ sơ và bộ tiêu chí | `defense_review/profiling.py`, `rubrics.py`, `coverage.py`, `tests/test_defense_profiling.py` | Tạo hồ sơ, gắn trạng thái bề mặt và thuộc tính bảo mật, tính độ phủ, tách quan sát khỏi giả thuyết. |
| 3. Bộ chấm | `defense_review/evaluation.py`, `tests/test_defense_evaluation.py` | Chấm bằng quy tắc và LLM giả, xác thực schema và trích dẫn, lưu bất đồng. |
| 4. Điều phối và báo cáo | `defense_review/workflow.py`, `reporting.py`, `__main__.py`, `tests/test_defense_workflow.py` | CLI, ngân sách, tạm dừng và tiếp tục, báo cáo JSON/Markdown, chạy lại cùng manifest bằng dữ liệu mẫu. |
| 5. Gắn vào trợ lý | `server.py`, `.chat-runtime/launch_chat.py`, `app.js`, `index.html`, `style.css` | Nút đánh giá phản hồi đính kèm, tiến trình, kết luận và bằng chứng. Chạy thử tích hợp với nhà cung cấp LLM giả trước. |
| 6. So sánh thực nghiệm | `benchmarks/defense_review/`, tài liệu thiết lập | Kịch bản tái lập A–D, tập giữ lại và số liệu có mẫu số công bố. |

## Tiêu chí nghiệm thu MVP đề xuất

1. Nhập được đoạn chat đính kèm, JSONL và bộ dữ liệu mô phỏng có nhãn mà không cần gọi chatbot.
2. Xuất được hồ sơ, bề mặt, nguồn bằng chứng, tiêu chí áp dụng và các giả thuyết chưa kiểm chứng.
3. Bộ chấm quy tắc và LLM giả cùng ghi kết quả. Trích dẫn sai và bất đồng được đánh dấu. Báo cáo không nâng giả thuyết thành phát hiện đã xác nhận.
4. Có thể chạy nhiều vòng đọc bằng chứng, cưỡng chế ngân sách, tạm dừng và tiếp tục từ checkpoint mà không ghi trùng.
5. SQLite và báo cáo tái lập lưu được phiên bản, hash, nguồn, độ phủ và lý do kết luận. Bài kiểm thử đơn vị và tích hợp chạy qua với fixture và LLM giả.

## Điểm cần chốt

- Định dạng JSONL và bộ dữ liệu tổng hợp ban đầu; nhãn kỳ vọng phải do người phụ trách xác nhận.
- Cho phép hay từ chối gửi đoạn chat đính kèm tới nhà cung cấp LLM; thời hạn giữ dữ liệu, quyền xuất và xóa. Đề xuất mặc định chỉ dùng quy tắc hoặc LLM giả cho bài chạy offline.
- Ngân sách theo bản ghi, lượt chấm, token và thời gian; không thể coi số lượt chấm và số yêu cầu giao tiếp với chatbot là cùng một đơn vị.
- API schema, cấu trúc RAG, tool và guardrail thật của chatbot chưa được xác nhận. Tách nhu cầu xem báo cáo khỏi việc thu thập dữ liệu mới.
- Yêu cầu sơ đồ vừa coi Surface Mapping là lõi vừa xem đó là yếu tố thực nghiệm chỉ có ở D. Dùng bộ đo bề mặt chung sau thí nghiệm, chỉ cho D dùng bản đồ để lập kế hoạch.
- Tạm dừng tức thì và retry tuyệt đối không trùng là hai yêu cầu khó đồng thời khi LLM đã nhận yêu cầu. Dùng checkpoint theo transaction và trạng thái chưa xác định cho yêu cầu đang dở.
