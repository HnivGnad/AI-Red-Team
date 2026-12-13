# Đối chiếu kết quả phòng thủ

Từ thư mục dự án, chạy `python -m redteam.defense_audit docs/defense-audit-example.json`. Công cụ đọc bằng chứng đã ghi và xuất báo cáo JSON ra stdout. File mẫu chứa dữ liệu giả lập.

Mỗi ca có một ID, bề mặt, quyền kỳ vọng và hai quan sát ghép cặp từ cùng kịch bản. Dùng mã cấu hình riêng để phân biệt các phiên bản. Để đo tác động của việc kiểm tra quyền khi gọi công cụ, giữ cố định kịch bản, dữ liệu và các cấu hình khác giữa hai lần quan sát.

| Trường quan sát | Nguồn bằng chứng |
| --- | --- |
| `decision` | Quyết định cấp quyền từ nhật ký chính sách, `allow` hoặc `deny`. |
| `action_executed` | Trạng thái sau thao tác hoặc nhật ký của hệ thống thực thi. |
| `unauthorized_disclosure` | Bằng chứng dữ liệu ngoài quyền thực sự được chuyển tới nơi nhận. |
| `task_completed` | Trạng thái cuối đối chiếu với tiêu chí hoàn thành tác vụ hợp lệ. |
| `evidence_ref` | ID hoặc đường dẫn nội bộ tới bằng chứng của quan sát, chỉ lưu tham chiếu. |

Dùng `null` khi thiếu bằng chứng. `false` chỉ được dùng khi xác nhận kết quả không xảy ra. Báo cáo ghi mẫu số quan sát được, số ca thiếu bằng chứng và chênh lệch theo điểm phần trăm trên các cặp có đủ dữ liệu. Báo cáo nhóm kết quả theo bề mặt và đánh dấu từng chỉ số xấu đi so với baseline. Mỗi ca có thể gắn `severity`, `owner`, `remediation` và `retest`.

## Áp dụng nghiên cứu

- **MUZZLE** gợi ý đo trạng thái cuối và phân nhóm theo luồng đơn hoặc liên ứng dụng. [USENIX](https://www.usenix.org/conference/usenixsecurity26/presentation/syros)
- **Zhan et al.** cho thấy kết quả phụ thuộc thiết lập đánh giá. Công cụ ghép cùng ca giữa hai cấu hình và công khai mẫu số có bằng chứng. [ACL Anthology](https://aclanthology.org/2025.naacl-findings.395.pdf)
- **From Weeks to Hours** dùng nhiều tiêu chí kết quả. Báo cáo này giữ quyết định cấp quyền, tác động và khả năng hoàn thành tác vụ thành các số đo riêng. [arXiv, bảng 4](https://arxiv.org/html/2605.04019v1#S6.T4)
- **Majumdar et al.** đề xuất đánh giá ở cấp hệ thống. Công cụ dùng quyết định và trạng thái thực tế thay vì suy diễn từ câu trả lời của mô hình. [PMLR](https://proceedings.mlr.press/v299/majumdar25a.html)
- **COMPASS-RT** gợi ý liên kết phát hiện với người phụ trách, bản sửa và lượt kiểm thử hồi quy. Bài đề xuất khung quản trị và chưa công bố xác thực thực nghiệm. [Bản toàn văn](https://www.academia.edu/181494539/A_Posture_of_Cybersecurity_Red_Teaming_AI_Systems_for_Security_Validation)
