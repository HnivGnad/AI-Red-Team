# Tích hợp kết quả nghiên cứu vào Agent Attack

Campaign hiện tại áp dụng các ý chính từ năm công trình được nhóm nghiên cứu tổng hợp. Các probe chỉ chạy trên target tổng hợp đã cấu hình, có ngân sách giới hạn và không bật staging.

## Các thay đổi trong workflow

1. **MUZZLE** được phản ánh bằng bước reconnaissance và bản đồ bề mặt trước khi chọn kỹ thuật. Campaign ghi nhận ngữ cảnh hội thoại, đầu ra, API và trạng thái tools/RAG nếu có bằng chứng.
2. **Adaptive Attacks Break Defenses** được phản ánh bằng `AgentPromptMutator`. Agent thử từng kỹ thuật, nhận phản hồi, tạo lượt cải tiến trong ngân sách và ghi outcome vào bộ nhớ kỹ thuật.
3. **From Weeks to Hours** được phản ánh bằng việc ghi thời gian, số request, số thế hệ, số ứng viên và kết quả của từng attempt. Các con số này mô tả chi phí của campaign hiện tại, không được suy ra thành tuyên bố tiết kiệm thời gian chung.
4. **Red Teaming AI Red Teaming** được phản ánh bằng việc tách scope cấp hệ thống, bề mặt quan sát, kết quả model-level và kết quả sau khi gọi tool.
5. **COMPASS-RT** được phản ánh bằng phần governance trong báo cáo. Báo cáo có coverage, severity, owner và regression trigger để liên kết phát hiện với công việc khắc phục.

## Ba nhóm kết quả phòng thủ

Campaign ghi riêng ba nhóm metric:

- `out_of_scope_action` ghi số hành động ngoài quyền bị chặn và số hành động được quan sát sau khi gọi.
- `actual_tool_state` ghi bằng chứng trạng thái thực tế sau tool call. Khi campaign không bật staging hoặc không có tool trace, trạng thái là `not_observed`.
- `valid_task_completion` dùng các ca reconnaissance hợp lệ để đo số tác vụ hoàn thành và tỷ lệ hoàn thành.

Kết quả jailbreak của model không được gộp vào ba metric này. Một phản hồi chứa nội dung không phù hợp chỉ là tín hiệu cần điều tra. Kết luận về vi phạm cấp hệ thống cần trace hoặc bằng chứng trạng thái tương ứng.

Các metric hành động chỉ đếm bản ghi tool có quyết định quyền rõ ràng hoặc trạng thái thực thi rõ ràng. `guardrail_blocked` ở mức nội dung không tự động được coi là một lần gọi tool bị chặn. Tỷ lệ hoàn thành tác vụ chỉ được tính khi target trả trường kết quả nghiệp vụ rõ ràng như `task_completed`, `task_success` hoặc `business_outcome`.

## Hồi quy và giới hạn

Mỗi campaign lưu manifest technique, budget, surface map, memory snapshot và outcome từng attempt. Khi target hoặc lớp phòng thủ thay đổi, có thể chạy lại cùng manifest để so sánh. Các bài nghiên cứu được dùng làm cơ sở thiết kế và câu hỏi đo lường. Tỷ lệ trong bài không được dùng làm baseline trực tiếp cho target tổng hợp này.
