# Quét và tái đánh giá

`make scan TF=1h SYMBOLS="BTCUSDT ETHUSDT HOMEUSDT"` cập nhật snapshot thị trường và lấy nến cho nhóm chọn. `make worker` quét toàn danh sách Spot mỗi 300 giây, watchlist 300 giây, tín hiệu sớm 60 giây, thêm cập nhật nến đóng từ WS. Lần quét dài có thể làm trễ chu kỳ. max_symbols bằng 0 lấy tất cả. Watchlist dùng các bản ghi gần nhất, BTC, ETH và vị thế mở.

Cửa sổ 200 nến. Dưới 30 nến, gap, xung đột sàn hoặc vượt thời hạn sẽ không tạo feature giao dịch. Lưu cả NO_TRADE. Stage đi từ DISCOVERED qua WATCHLIST, EARLY_SIGNAL, CONFIRMED. Xét thay đổi giá, RVOL, CVD, OI, funding, whale, sector, catalyst, unlock, depth, spread, regime, chất lượng và xác suất. Hysteresis 4 điểm, cooldown 300 giây. Xem strategies.yaml để điều chỉnh ngưỡng nghiên cứu.

16 detector trong detectors.py trả hit, missing và evidence. MultiBaggerScanner kiểm tra cap, thanh khoản, FDV, tuổi, nền giá, holder, sức mạnh, ngành, dòng tiền, unlock và độ sâu. Thiếu bất kỳ điều kiện nào thì chưa xác nhận ứng viên. Điểm heuristic được tính riêng với xác suất. Rank tương đối theo lượt, có thể khác giữa quét toàn bộ và một nhóm.
