# Vận hành Discovery V2 trên macOS và Linux

Dùng Python 3.11 trở lên qua uv, Node.js 22.18+ hoặc 24, npm và Make. Từ thư mục gốc, kiểm tra `uv --version`, `node --version`, `npm --version` và `make --version`. Lần đầu cần mạng tải gói. Nếu đã sửa thủ công node_modules, lưu lại trước khi chạy npm ci.

## Demo cục bộ

```bash
make demo
```

Demo dùng uv, tạo 4.500 nến ngày tổng hợp trong data/discovery/demo.sqlite và chạy quét, thử huấn luyện, suy luận nghiên cứu, backtest và báo cáo. Không dùng khóa hoặc bật lệnh. Lặp lại giữ các kết quả đã chấm nên resolved có thể bằng 0. Để xem trên trình duyệt, chạy `make install`, sau đó dùng hai terminal.

```bash
DISCOVERY_DB=data/discovery/demo.sqlite make dev
```

```bash
make dashboard
```

Mở [máy quét](http://127.0.0.1:3000/discovery/scanner). Chọn dòng để xem nguồn và lý do. Sắp xếp, lọc trong trang, chuyển trang hoặc bấm Làm mới. Các bảng không có dữ liệu sẽ để trống. Mở [mô hình](http://127.0.0.1:3000/discovery/models) và chọn mô hình phân loại để xem hiệu chuẩn.

## Dữ liệu công khai

Mỗi terminal phải dùng cùng DISCOVERY_DB khi muốn chia sẻ kho. Mặc định là data/discovery/local.sqlite. Biến môi trường được đọc từ shell, .env.example là mẫu. Dừng API demo trước khi chuyển kho.

```bash
make install
make db-migrate
make scan TF=1h SYMBOLS="BTCUSDT ETHUSDT SOLUSDT HOMEUSDT"
.venv/bin/python -m discovery inspect HOMEUSDT
make worker
```

Mở thêm hai terminal chạy `make dev` và `make dashboard`. Dùng `make worker ARGS=--once` nếu chỉ cần một lượt các công việc đến hạn. Dùng Ctrl+C để dừng. Xem http://127.0.0.1:8042/api/v2/health và http://127.0.0.1:8042/metrics. Hướng dẫn mở sổ và dừng khẩn cấp ở [Paper](PAPER_TRADING.md).

## Tái lập nhóm dữ liệu lịch sử

Trong terminal nghiên cứu riêng, chọn tệp mới. Mốc kết thúc 26/12/2026 00:00 UTC là thời điểm đóng nến. Sàn có thể thay đổi lịch sử hoặc từ chối mã đã hủy niêm yết. Xem [dữ liệu đo được](HISTORICAL_RESULTS.json) để đối chiếu.

```bash
export DISCOVERY_DB=data/discovery/research.sqlite
make db-migrate
make backfill TF=1d SYMBOLS="BTCUSDT ETHUSDT SOLUSDT ADAUSDT DOGEUSDT LINKUSDT XRPUSDT BNBUSDT TRXUSDT AVAXUSDT AAVEUSDT DOTUSDT NEARUSDT LTCUSDT ARBUSDT SUIUSDT FETUSDT MATICUSDT LUNAUSDT FTTUSDT XMRUSDT HOMEUSDT ENAUSDT STRKUSDT ZECUSDT" ARGS="--days 1461 --end 1798243200"
make backfill TF=1h SYMBOLS="BTCUSDT ETHUSDT SOLUSDT ADAUSDT HOMEUSDT" ARGS="--days 1461 --end 1798243200"
.venv/bin/python -m discovery coverage
make features TF=1d
make backtest TF=1d ARGS=--cohort
.venv/bin/python -m discovery research --tf 1d --cohort
make train TF=1d TARGET=up10 ARGS=--cohort
make evaluate
make report ARGS="--period weekly"
```

Lặp cho toàn bộ 18 mục tiêu bằng vòng sau.

```bash
for target in down10 drawdown expected_return false_breakout mae mfe profitable stop_first time_to_target tp_first up10 up20 up30 up5 up50 x10 x2 x5
do
  make train TF=1d TARGET="$target" ARGS=--cohort
done
```

Bỏ ARGS=--cohort khi đã nhập danh sách thành viên lịch sử theo [Data providers](DATA_PROVIDERS.md). Huấn luyện dưới chế độ cohort chỉ cho nghiên cứu. Nếu dùng dữ liệu đã tạo tại máy này, `DISCOVERY_DB=data/discovery/history.sqlite make evaluate` đọc kết quả cũ. Kho runtime không đi kèm Git.

## Cấu hình và giám sát

|Tệp dưới config/v2|Nội dung|
|---|---|
|scanner.yaml|Nhà cung cấp, ngưỡng khối lượng và sai lệch, chu kỳ giây, horizons giờ, số mã theo dõi, giới hạn WS, cảnh báo|
|features.yaml|Lookback, ngưỡng, danh mục ngành thủ công|
|strategies.yaml|Phiên bản, ngưỡng stage, hysteresis, cooldown, trọng số và MultiBagger|
|models.yaml|Kỳ hạn, tỷ lệ đích, seed, bằng chứng tối thiểu và cổng duyệt|
|risk.yaml|Vốn mô phỏng, trần danh mục, circuit breaker, kill_switch|
|backtest.yaml|Phí bps, participation, delay, stop, target, số vòng bootstrap|
|agents.yaml|Độ tin cậy tối thiểu và ngân sách LLM bằng 0|

Khởi động lại sau khi sửa cấu hình. Không bật các biến live hoặc auto promotion. Dùng `.venv/bin/python -m discovery alert-test` để tạo payload cục bộ cho dashboard, Telegram, Discord, email và webhook. Đích nhận nằm trong .env.example. Mặc định alerts rỗng. Chỉ lệnh deliver với tag cụ thể, cấu hình kênh tương ứng và bật biến gửi ngoài mới gửi. Worker không tự gửi. Không đưa bí mật vào YAML vì API đọc được cấu hình.
