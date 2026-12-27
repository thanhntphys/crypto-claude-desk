# Phát lại lịch sử

Kết quả nhóm nghiên cứu 25 mã Binance Spot theo nến ngày. Vốn Spot 10.000 USDT mô phỏng. Tín hiệu cuối nến, vào ở open kế tiếp, trượt giá 2 bps, phí taker 10 bps, nửa spread 4 bps mỗi chiều, cộng impact căn bậc hai theo quy mô. Không dùng khối lượng cuối nến khớp để quyết định quy mô. Giới hạn 0,1% quote volume trước đó. Giả định mất hết giá vốn đang mở nếu mất nến hoặc mã ngừng khả dụng. Chạm hai ngưỡng cùng nến xử lý stop trước. Giữ tối đa 168 giờ với chiến lược có thoát theo thời gian.

|Phương án|Mẫu|Lợi nhuận ròng tích lũy|Drawdown lớn nhất|Sharpe năm hóa|
|---|---:|---:|---:|---:|
|BTC|1|11.19%|23.37%|0.302|
|ETH|1|0.16%|17.03%|0.050|
|breakout|480|35.63%|16.15%|0.544|
|double_cost|1119|-71.66%|73.76%|-1.004|
|equal|6|351.37%|56.47%|0.897|
|momentum|1119|-60.53%|64.80%|-0.708|
|nearby|1074|-51.12%|60.21%|-0.523|
|random|1128|-52.70%|57.36%|-0.582|
|rsi|319|-13.27%|23.68%|-0.148|
|thin|1119|-59.08%|64.25%|-0.693|
|universe_index|905|19.60%|63.43%|—|

BTC và ETH mua giữ ở quy mô 9% vốn ban đầu khi đủ dữ liệu. equal là giỏ giới hạn năm mã, mỗi mã 16%, đồng điểm sắp theo mã. universe_index phân bổ 80% đều trên nhóm đủ điều kiện, tái cân bằng sau 30 ngày, không áp trần năm vị thế. Số mẫu riêng cho chỉ số là số lượt điều chỉnh khớp. Các dòng còn lại dùng số lệnh đóng. Không so trực tiếp lợi nhuận giữa các mức phân bổ vốn khác nhau.

momentum dùng ROC 10 nến vượt 3%, nearby tăng lên 4%, thin giảm thanh khoản còn 10%, double_cost nhân đôi chi phí. breakout mua khi vượt đỉnh cửa sổ trước, rsi khi dưới 30. random dùng seed 42. Tối đa 5 vị thế, loại trùng ngành đã biết, ngân sách 9% vốn mỗi vị thế. Đây là baseline nghiên cứu độc lập với bộ duyệt lệnh Discovery. Các dòng dùng toàn mẫu, không phải bằng chứng ngoài mẫu cho chiến lược đã chọn.

Nghiên cứu growth so khớp theo cùng thời điểm, khối lượng, biến động, ngành, dùng vốn hóa và tuổi khi có. Loại cửa sổ chồng lấn trong cùng mã, ngưỡng và kỳ hạn. Không cộng các nhóm như mẫu độc lập. Ước lượng bootstrap dùng 300 lần lấy mẫu khối, độ dài 7 quan sát. Cần kiểm tra lại độ dài khối ở kỳ hạn dài và kiểm soát nhiều lần thử. Xem [lệnh chạy lại](OPERATIONS.md).
