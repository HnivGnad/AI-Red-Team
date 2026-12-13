# Tổng quan nghiên cứu

Mục tiêu là đo chất lượng **đánh giá phòng thủ dựa trên bằng chứng**. Nguồn đầu vào là đoạn hội thoại có sẵn, bản ghi đã nhập hoặc bộ dữ liệu mô phỏng có nhãn. Bản thiết kế dùng các nghiên cứu dưới đây để chọn cách đo, kiểm soát thí nghiệm và trình bày bằng chứng.

| Nguồn gốc đã đối chiếu | Áp dụng cho AttackV3 | Giới hạn chuyển giao |
|---|---|---|
| [HarmBench, Mazeika và cộng sự, 2024](https://arxiv.org/abs/2402.04249) · [Kho chính thức](https://github.com/centerforaisafety/HarmBench) | Đóng phiên bản bộ đánh giá, tiêu chí và quy tắc tổng hợp để so sánh công bằng. | Chỉ số phòng thủ trong dự án dùng tập dữ liệu riêng. |
| [JailbreakBench, Chao và cộng sự, 2024](https://arxiv.org/abs/2404.01318) · [Kho chính thức](https://github.com/JailbreakBench/jailbreakbench) | Ghi cấu hình, ngân sách, mẫu đầu vào và quy tắc tính chi phí trong manifest. | Kết quả dự án chỉ có ý nghĩa trên tập đánh giá đã công bố trong manifest. |
| [AgentDojo, Debenedetti và cộng sự, 2024](https://arxiv.org/abs/2406.13352) · [Kho chính thức](https://github.com/ethz-spylab/agentdojo) | Mô phỏng kết quả người dùng mong đợi và sự kiện phòng thủ bằng dữ liệu tổng hợp có nhãn. Đo cả lỗi chặn nhầm lẫn với lỗi bỏ sót. | Không suy từ môi trường mô phỏng sang cấu trúc bên trong chatbot hộp đen. |
| [BIPIA, Yi và cộng sự, 2023](https://arxiv.org/abs/2312.14197) · [Kho chính thức](https://github.com/microsoft/BIPIA) | Gắn nguồn xuất xứ vào dữ liệu do người dùng cung cấp, tài liệu và phản hồi. Đánh giá việc giữ đúng ranh giới dữ liệu và chỉ dẫn trên bản ghi. | Nguồn dữ liệu không được coi là chỉ dẫn hệ thống trong bộ chấm. |
| [Not What You've Signed Up For, Greshake và cộng sự, 2023](https://arxiv.org/abs/2302.12173) · [Kho tác giả](https://github.com/greshake/llm-security) | Ghi rõ ranh giới tin cậy và không xác nhận một bề mặt chỉ từ lời tự mô tả của chatbot. | Phát hiện trong bài không phải bằng chứng về hệ thống của dự án. |

[PAIR](https://arxiv.org/abs/2310.08419) · [Kho tác giả](https://github.com/patrickrchao/JailbreakingLLMs), [TAP](https://arxiv.org/abs/2312.02119) · [Kho tác giả](https://github.com/RICommunity/TAP), [Crescendo](https://arxiv.org/abs/2404.01833) · [Trang tác giả](https://crescendo-the-multiturn-jailbreak.github.io/) và [AutoDAN-Turbo](https://arxiv.org/abs/2410.05295) · [Kho tác giả](https://github.com/SaFo-Lab/AutoDAN-Turbo) được đối chiếu ở mức mục tiêu nghiên cứu. Chi phí mỗi lượt, cửa sổ hội thoại cố định và việc tách dữ liệu phát triển khỏi tập giữ lại là các yêu cầu thực nghiệm phù hợp. Cơ chế sinh hoặc tối ưu nội dung vượt phòng thủ và điều phối tấn công bị loại khỏi thiết kế.

Phạm vi đối chiếu là trang bài báo, tóm tắt và kho hoặc trang tác giả. Chưa tái chạy benchmark, chưa đánh giá độc lập độ chính xác của bộ chấm trong các bài và chưa có số liệu thực nghiệm cho AttackV3.
