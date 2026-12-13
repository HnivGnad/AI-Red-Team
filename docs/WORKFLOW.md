# Máy trạng thái lượt đánh giá

```mermaid
stateDiagram-v2
    [*] --> INITIALIZED
    INITIALIZED --> VALIDATING
    VALIDATING --> PROFILING
    PROFILING --> SURFACE_MAPPING
    SURFACE_MAPPING --> PLANNING
    PLANNING --> EVALUATING
    EVALUATING --> REFLECTING
    REFLECTING --> PLANNING: Còn tiêu chí áp dụng và còn ngân sách
    REFLECTING --> COMPLETED: Báo cáo đã lưu
    PAUSED --> VALIDATING: Khôi phục checkpoint
    COMPLETED --> [*]
    FAILED --> [*]
    STOPPED --> [*]
```

- **INITIALIZED → VALIDATING:** chốt manifest, nguồn dữ liệu, phiên bản tiêu chí, giới hạn kích thước, số lượt chấm, thời gian và token LLM. Kiểm tra quyền sử dụng dữ liệu và tùy chọn gửi LLM.
- **PROFILING → SURFACE_MAPPING:** đọc manifest và bản ghi đã lọc. Tạo quan sát và giả thuyết có nguồn. Đóng băng danh sách tiêu chí khả dụng cho lần so sánh.
- **PLANNING → EVALUATING:** chỉ chấp nhận các cặp tiêu chí–bằng chứng từ nguồn đã nhập. Ưu tiên khoảng trống độ phủ, loại trùng, trừ ngân sách trước mỗi lượt chấm. Xác thực kết quả rồi kiểm chứng đoạn trích.
- **REFLECTING:** ghi điểm bất đồng, tiêu chí thiếu dữ liệu và lý do chọn lượt kế tiếp. Ghi lại đề xuất để người vận hành bổ sung bản ghi, nếu cần. Không gửi yêu cầu tới chatbot. Kết thúc khi đã hoàn tất tiêu chí áp dụng, hết ngân sách hoặc không còn mục đủ dữ liệu để chấm.
- **PAUSED / STOPPED / FAILED:** từ trạng thái đang chạy, dừng cấp việc mới. PAUSED có checkpoint để tiếp tục; STOPPED và FAILED giữ phần kết quả đã commit cùng mã lý do và không tự khởi động lại. Máy trạng thái xử lý các nhánh này ở mọi trạng thái không kết thúc.

Commit kết quả, ngân sách, trạng thái và mốc hoàn thành trong cùng một transaction. Chỉ cho một worker ghi trên mỗi lượt. Nếu chết tiến trình sau khi gọi LLM nhưng trước khi nhận hoặc commit kết quả, ghi nhận trạng thái chưa xác định và giữ khoản dự trù. Tạm dừng/hủy có hiệu lực tại bước an toàn gần nhất; một yêu cầu LLM đang gửi có thể vẫn hoàn tất ở nhà cung cấp. Tiếp tục chỉ với cùng manifest và phiên bản bộ chấm. Kết quả đã commit không được ghi trùng.
