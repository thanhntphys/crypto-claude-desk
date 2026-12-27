# Chốt rủi ro độc lập

Stage A ghi nhận tín hiệu kể cả khi thiếu mô hình. Stage B yêu cầu CONFIRMED, mô hình được duyệt cho up10, down10 và expected_return, kết quả đầy đủ, uncertainty tối đa 0,2, xác suất up10 từ 0,55, down10 dưới 0,5 và ước tính ròng dương. Điều kiện discovery không thể cấp quyền giao dịch.

Spot kế thừa POLICIES của paper_engine. Long 1x, SL 8–15%, RR sau chi phí từ 3, tối đa 5 vị thế, 25% mỗi vị thế và 80% tổng. risk.yaml thắt chặt thêm. Ngân sách mất tối đa 0,5% vốn cho một lệnh theo stop và chi phí dự kiến, 5% cho cả sổ. Kích thước lấy min giữa ngân sách, trần danh mục, độ sâu, participation, rủi ro và trần tương quan. Làm tròn xuống step, kiểm tra tick và min_order khi khớp. Gap có thể gây thiệt hại vượt ước tính.

Tạm ngừng mở mới nếu PnL 24h cộng PnL chưa thực hiện xuống −2% vốn, drawdown từ đỉnh vốn đã thực hiện đạt 10%, có ba lần thoát lỗ liên tục hoặc stress giảm 20% vượt 6% vốn. Dữ liệu giá cũ, thiếu spread hay depth, thanh khoản thấp, biến động bất thường, lỗi sàn và rủi ro funding/unlock quan sát được có thể phủ quyết. Thiếu lịch sử tương quan được coi như tương quan cao. Kiểm tra lại ngay trước khớp.

`.venv/bin/python -m discovery kill` chặn mở mới, hủy chờ và giữ khóa bền vững. Vị thế đang mở vẫn được theo dõi. Chỉ phục hồi sau kiểm tra thủ công trên bản sao. Không có endpoint bỏ khóa. Sổ cũ quản lý độc lập, chưa hợp nhất giới hạn giữa hai cơ sở dữ liệu.
