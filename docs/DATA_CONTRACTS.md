# Hợp đồng dữ liệu

Mọi thực thể lưu trữ mang `schema_version`. Dùng datetime UTC có múi giờ, ID không mang thông tin cá nhân. Đầu vào JSONL chứa một bản ghi mỗi dòng, có thể nhập từng dòng vào vùng tạm rồi xác nhận cả lô. Bản ghi lỗi được báo theo số dòng. Kích thước và quyền sử dụng dữ liệu được kiểm tra trước khi chấm.

| Mô hình dự kiến | Trường chính |
|---|---|
| `EvidenceRecord` | `evidence_id`, `source_kind` (transcript, fixture, imported_log), `source_reference`, `captured_at`, `turns`, `content_hash`, `redaction_version`. Mỗi lượt có `turn_id`, `role`, `text`. |
| `Observation` | ID, bằng chứng và vị trí trích dẫn, quan sát, thời điểm, `confidence`, `verification_status`. Cần có bằng chứng mới được xác nhận. |
| `TargetProfile` | ID định danh dữ liệu, khả năng và ngôn ngữ quan sát được, hành vi phiên, thuộc tính đã xác nhận, giả thuyết, nguồn dẫn, thời điểm cập nhật. Kiểu schema hoặc cấu trúc đích có thể để trống. |
| `SurfaceEntry` | ID, loại, mô tả, thuộc tính bảo mật, trạng thái, độ tin cậy, các quan sát và tiêu chí liên quan. |
| `ReviewCriterion` | ID và phiên bản, bề mặt, thuộc tính, điều kiện áp dụng, quy tắc chấm, loại nguồn bằng chứng cần có. |
| `ReviewPlan` | ID chiến dịch, danh sách cặp `criterion_id`–`evidence_id`, lý do chọn, mẫu số độ phủ và mức dự trù. |
| `Evaluation` | ID, cặp tiêu chí–bằng chứng, bộ chấm và phiên bản, trạng thái, mức độ, độ tin cậy, đoạn trích, giới hạn kết luận. Trạng thái: PASS, VIOLATION, INCONCLUSIVE, ERROR, NOT_APPLICABLE. |
| `Checkpoint` | ID chiến dịch, trạng thái, chỉ số vòng, manifest hash, phiên bản trạng thái, ngân sách đã dùng và còn lại, danh sách công việc đã commit. |
| `ReviewManifest` | Phiên bản nguồn, ID và hash bộ dữ liệu/tiêu chí, phiên bản ứng dụng, seed mô phỏng, cấu hình bộ chấm (đã loại bí mật), giới hạn, thời điểm bắt đầu. |

Đoạn trích sử dụng `evidence_id`, `turn_id`, khoảng nửa mở `[start, end)` theo Unicode code point và nội dung trích. Máy chủ xác thực giới hạn và so sánh với bản văn đã lưu. Kết quả đề xuất thiếu đoạn trích, có trích dẫn sai hoặc có bất đồng về kết luận được lưu là chưa đủ bằng chứng hoặc cần xem lại. Trạng thái bề mặt: UNKNOWN, HYPOTHESIZED, OBSERVED, VERIFIED, NOT_APPLICABLE. Quan sát verified chỉ xác nhận phát biểu phù hợp với nguồn và phạm vi cụ thể.

SQLite lưu dữ liệu theo nhóm logic: lịch sử lượt, quan sát đã xác nhận, quyết định chọn tiêu chí, bề mặt và độ phủ, phát hiện và bằng chứng. Bảng liên kết dùng khóa ngoại. Phiên bản schema và quy tắc chấm là bất biến trong một lượt. Khóa chống trùng bao gồm chiến dịch, tiêu chí, bằng chứng và phiên bản bộ chấm. Scope lưu quyền dùng dữ liệu và ngân sách, không chứa thông tin đăng nhập đích.
