# Định lượng cơ hội bị bỏ lỡ

Mỗi quyết định có giá sẽ lên lịch sau 1, 4, 24, 72, 168, 336, 720, 2160, 4320 và 8760 giờ. Kết quả ghi riêng, không sửa snapshot. Nếu thiếu chuỗi liên tục, giữ due và thử lại sau 1 giờ. Ưu tiên nến phút, sau đó khung gốc, giờ và ngày. Dời điểm bắt đầu tới biên nến kế tiếp. Độ trễ từ một phút trở lên không được chấm lỗi dự báo hay kết luận có thể khớp.

So giá mở giả định với giá tham chiếu, xét quote volume, dữ liệu thị trường, chất lượng và chi phí. Đỉnh tăng từ 10%, lệnh giả định ròng dương, chưa thua do SL và có bằng chứng khớp mới được gắn false_rejection. Có thể gồm NO_TRADE. Lệnh không thể kiểm chứng là unverified_execution. Phân tích này dùng barrier cố định và chi phí ước tính, không tái hiện trailing hoặc toàn bộ hạn mức danh mục.

Báo cáo ngày và tuần thống kê theo kỳ hạn và quy tắc. gain và saved là ước tính USDT trên các sự kiện chồng lấn, không cộng thành PnL. sole_rule_net và additional_losses chỉ dùng trường hợp bị đúng một rule loại. Đây là giả thuyết cần chạy lại với các vị thế cạnh tranh trong từng fold. Không tự nới hạn mức.

`.venv/bin/python -m discovery research --tf 1d --cohort` so growth với nhật ký. Cần có lịch sử quét cùng giai đoạn và snapshot để phân biệt chưa phát hiện, muộn hơn 25% kỳ hạn, xếp sau hạng 10 và bị lọc. Thiếu dữ liệu quan sát thì ghi unobserved. Dùng decision_id để truy ngược thời điểm, dữ liệu, agent và lý do từ chối.
