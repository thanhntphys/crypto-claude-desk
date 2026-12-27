# Xử lý sự cố

|Dấu hiệu|Kiểm tra và hành động|
|---|---|
|Dashboard không đọc được API|Kiểm tra /api/v2/health, cổng, DISCOVERY_API_URL và khởi động lại Next|
|Không thấy quyết định|Đối chiếu DISCOVERY_DB giữa terminal. Chạy make scan TF=1h và xem health/providers|
|Universe rỗng khi backtest|Nhập snapshot đúng thời gian. Chỉ dùng --cohort cho thí nghiệm bị giới hạn|
|Thiếu nến hoặc stale|Kiểm tra coverage, đồng hồ hệ thống, rate limit và nguồn. Thử backfill trong kho nghiên cứu. Không điền bằng dữ liệu tương lai|
|API trả 403|Token POST chưa đặt hoặc sai. GET cục bộ vẫn hoạt động|
|Lệnh luôn bị từ chối|Kiểm tra reasons, predictions, stage, spread, depth, kill và hạn mức. Không tự hạ ngưỡng|
|Hàng đợi due tăng|Kiểm tra khung nhỏ nhất có sẵn, kỳ hạn chưa đến, khoảng trống, lịch outcomes và tốc độ xử lý|
|Provider outage|Xem health và jobs.detail. Kiểm tra địa bàn hỗ trợ, DNS và thời gian chờ. Không vượt hạn mức|
|Database locked|Chỉ chạy một worker. Đóng phiên SQLite đang giữ transaction, dùng đĩa cục bộ và kiểm tra lại|
|Build Next lỗi tải font|Cần kết nối tải Geist của dashboard hiện hữu. TypeScript và test có thể chạy độc lập sau khi cài gói|
|Không thấy dữ liệu cũ|Discovery không sao chép ledger. Dùng dashboard gốc hoặc bin/paper.py cho sổ ban đầu|

Một job bị lỗi có thể được ghi vào health trong khi lệnh worker vẫn chạy các job khác. Luôn xem jobs.detail và mốc thời gian cập nhật.
