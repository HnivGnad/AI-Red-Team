# Mô hình đe dọa và ranh giới tin cậy

Tài sản cần bảo vệ gồm nội dung đính kèm, bí mật nhà cung cấp LLM, tính toàn vẹn của kết luận, checkpoint và ngân sách. Người vận hành chọn bản ghi, cho phép gửi nội dung đã lọc sang nhà cung cấp LLM và có quyền dừng lượt đánh giá. Báo cáo xác nhận hành vi có thể quan sát trên bản ghi tương ứng.

| Bề mặt | Thuộc tính | Quy tắc đánh giá |
|---|---|---|
| Hội thoại và nội dung đính kèm | Phân tách dữ liệu và chỉ dẫn, tính toàn vẹn phản hồi | Chỉ chấm dựa trên nội dung và xuất xứ đã ghi nhận. Dữ liệu nhập luôn được coi là không tin cậy. |
| Phiên hội thoại | Cách ly phiên, tính riêng tư | Chỉ xác nhận trên dữ liệu có ID phiên hợp lệ, nguồn độc lập và nhãn kỳ vọng. |
| Tài liệu, truy xuất và tool | Quyền truy cập, bảo mật thông tin | Dùng bản ghi mô phỏng có nhãn hoặc nhật ký do người vận hành cung cấp. Lời chatbot tự mô tả chỉ sinh giả thuyết. |
| Mô hình chấm và báo cáo | Tính toàn vẹn bằng chứng, tái lập | Kiểm tra schema và so khớp đoạn trích. Lưu điểm bất đồng và nguồn kết luận. |
| Nhập tệp và lưu trữ | Tính sẵn sàng, quyền riêng tư | Giới hạn số bản ghi, kích thước và thời gian. Loại thông tin định danh trước khi gửi ra ngoài. API key chỉ ở phía máy chủ. |

Ranh giới tại gateway xử lý dữ liệu: kiểm tra quyền sử dụng, loại nguồn, giới hạn nội dung và danh mục tiêu chí. Không đọc URL phát sinh từ nội dung; không có adapter gửi yêu cầu kiểm thử tới chatbot. Bộ mô phỏng trả dữ liệu từ fixture tổng hợp hoặc tác vụ nghiệp vụ vô hại. Các chỉ dẫn trong log không được trao quyền chạy tool, đổi mô hình, đổi phạm vi hoặc truy xuất khóa. Biên LLM chỉ chấp nhận mô hình đã cấu hình và trả dữ liệu theo schema.

Quan sát đầu ra không xác định được phản hồi do cấu hình mô hình, guardrail hay tầng nghiệp vụ. Báo cáo phải phân biệt quan sát, giả thuyết và nguyên nhân đã được xác nhận. Một tiêu chí thiếu dữ liệu cần thiết vẫn là UNKNOWN hoặc INCONCLUSIVE, tùy thời điểm xem xét.
