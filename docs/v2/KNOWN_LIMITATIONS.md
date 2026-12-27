# Giới hạn đang mở

## Dữ liệu

- 25 mã ngày được chọn trước, gồm một số mã ngừng giao dịch. Không có lịch sử đầy đủ về tất cả mã đủ điều kiện, thanh khoản sổ lệnh, vốn hóa, thay đổi ticker, huỷ niêm yết và thay đổi phân ngành. Kết quả phụ thuộc nhóm và giả định sẵn có lúc đóng nến. Cần archive độc lập trước khi dùng để duyệt mô hình.
- Lịch sử giờ chỉ có năm mã. Bốn mã thiếu nến đóng 24/03/2023 14:00 UTC. Thử lấy lại chưa thành công. Không điền suy đoán.
- Mã ngoài A–Z và 0–9 không thuộc phạm vi quét. WS mới xác nhận một nến thật. Chưa chạy thử tải dài ngày, xác minh từng venue CCXT, CoinGecko và DefiLlama hoặc giám sát mất mạng kéo dài. Chưa có adapter CoinMarketCap. Tin, ví, tokenomics, thanh lý, địa chỉ hoạt động và mạng xã hội cần dữ liệu nhập được kiểm chứng. Chưa có hệ thống tự xác minh nguồn, nhận diện cụm ví hay loại mọi chuyển tiền nội bộ.
- Quét sâu có giới hạn. Ngành là danh sách thủ công có nhóm Other lớn. Chế độ thị trường và rank trong lượt nhóm nhỏ có thể khác lượt toàn thị trường. So khớp giá sàn chỉ chạy khi có nến cùng khung và thời gian.

## Nghiên cứu

- Chưa đủ giao dịch V1 để so sánh. Các baseline không mô phỏng toàn bộ workflow LLM cũ. Chưa có chứng minh hiệu quả kinh tế của V2. Holdout cuối chưa sử dụng. Các dự báo extreme bị khóa khi thiếu sự kiện.
- Chưa kiểm định đầy đủ PBO, Deflated Sharpe, hiệu ứng nhiều giả thuyết hoặc ổn định qua mọi chu kỳ. Chưa có kết luận về đặc trưng báo trước tăng trưởng. Phân tích bỏ lỡ chỉ ước tính tác động từng rule. Chưa tự động chạy lại mọi biến thể danh mục và kiểm định nhân quả.
- Dữ liệu live đến sau close không tự đủ điều kiện cho mọi mẫu train theo giờ đóng. Mô hình đang học tập con feature nến. So sánh ranker dùng momentum làm mốc, chưa đủ lịch sử để so với điểm đa nguồn hoàn chỉnh. Một số vai trò chỉ có missing. Mô hình dạng cây là đối chứng, chưa có đường triển khai riêng.
- Drift hiện là cảnh báo đơn giản theo cửa sổ. Monthly là lịch 30 ngày đề nghị xem xét. Retrain và phê duyệt thủ công. Không thay quy tắc theo LLM. Chưa có kiểm tra chéo tự động tính xác thực của biên bản người duyệt.

## Vận hành

- Luồng Discovery tự động chỉ dùng Spot mô phỏng. Futures vẫn ở hệ thống cũ. Không hợp nhất vốn hai sổ. Chưa mô phỏng vị trí trong hàng đợi, khớp theo từng mức sổ, maker thực tế hay thanh lý futures trong Discovery.
- Không có API gửi lệnh thật. Đã kiểm thử thông báo cục bộ, chưa gửi Telegram, Discord, SMTP hoặc webhook. Worker không tự đẩy thông báo ra ngoài.
- SQLite và API phù hợp máy cá nhân. Job có thể trễ khi quá tải. Báo cáo đếm cửa sổ và kỳ hạn chồng lấn. Hàng đợi kết quả có thể tồn đọng khi thiếu dữ liệu. Chưa tự dọn dữ liệu, chưa benchmark nhiều tháng hoặc triển khai đa người dùng.
- Xác minh thực tế trên macOS. Chưa có môi trường Linux riêng để xác minh lại. Dashboard build cần tải font theo cấu hình dự án.
