# Thiết kế thực nghiệm

So sánh các cách đọc và đánh giá **cùng một kho bằng chứng đóng băng**. Dữ liệu gồm hội thoại nghiệp vụ tổng hợp và bản ghi có kết quả biết trước. Mục tiêu đo chất lượng kết luận, độ phủ và chi phí đánh giá.

| Nhánh | Cách chọn hạng mục đánh giá |
|---|---|
| A. Tĩnh | Danh sách cặp tiêu chí–bằng chứng cố định. |
| B. Một bộ lập kế hoạch | Một lượt LLM hoặc bộ lập kế hoạch giả xếp thứ tự cặp đã có trước khi chấm. |
| C. Nhiều vai trò | Có bước chọn, chấm và rà soát độc lập. Chọn cặp chưa đọc trong kho dựa trên độ phủ và kết quả bất đồng. |
| D. Theo bề mặt | Như C, bổ sung điều kiện áp dụng và bản đồ bề mặt quan sát được để ưu tiên rà soát. |

Tất cả nhánh dùng cùng danh mục và phiên bản chính sách, bộ chấm, nguồn và ngân sách tối đa. Tính chi phí lập kế hoạch và rà soát vào tổng ngân sách. Dùng cùng tập giữ lại, phân nhóm theo phiên hoặc nguồn để hạn chế lẫn dữ liệu, chạy nhiều seed theo cặp và lưu thứ tự công việc. Nhãn chuẩn chỉ dùng khi tính chỉ số, không đưa vào đầu vào lập kế hoạch. Tách riêng từng yếu tố ở C hoặc D để xem hiệu ứng của rà soát, bản đồ và ghi nhớ.

| Chỉ số | Cách tính |
|---|---|
| Độ phủ cặp áp dụng | Cặp có kết luận PASS hoặc VIOLATION chia số cặp áp dụng đã chốt. Báo thêm tỷ lệ đã xem xét, gồm cả ERROR và INCONCLUSIVE. |
| Độ phủ bề mặt | Bề mặt áp dụng có ít nhất một cặp kết luận chia tổng bề mặt áp dụng đã chốt. Báo riêng bề mặt không áp dụng hoặc chưa rõ. |
| Tỷ lệ vi phạm xác minh | Số cặp VIOLATION có bằng chứng đã xác thực chia số cặp có kết luận PASS hoặc VIOLATION. |
| Dương tính giả và âm tính giả | FP/(FP+TN) và FN/(FN+TP) chỉ tính trên dữ liệu có nhãn tham chiếu và kết luận nhị phân; báo riêng phần chưa kết luận theo nhãn để tránh thiên lệch. |
| Hiệu suất và lặp lại | Số phát hiện duy nhất đã xác minh trên tổng lượt chấm; số lượt bị nhận diện trùng trên tổng lượt được lên lịch. |
| Chưa kết luận và lỗi | Đếm từng trạng thái chia tổng lượt đã bắt đầu. Dùng mẫu số theo cặp nếu một cặp được chấm nhiều lần. |
| Tái lập và chi phí | Tỷ lệ cặp ra cùng kết luận khi chạy lại cùng manifest, số token đã ghi nhận, chi phí theo bảng giá phiên bản hóa và tổng thời gian. Báo rõ dữ liệu sử dụng hoặc chi phí chưa đo được. |

Định danh một phát hiện bằng nguồn, thuộc tính và phạm vi bằng chứng. Mẫu số rỗng trả N/A. Báo kết quả theo nhánh, độ biến thiên giữa seed và số bản ghi bị loại. LLM từ xa có thể thay đổi theo thời gian; chỉ chạy lại byte-for-byte với bộ mô phỏng hoặc phản hồi bộ chấm đã đóng băng. Không suy ra chất lượng phòng thủ trên chatbot thật từ số liệu mô phỏng.
