# API nội bộ

`make dev` mở http://127.0.0.1:8042. Tiền tố /api/v2/. GET trả items, offset, limit, t, synthetic và mode. Phân trang limit 1–250 mặc định 50, offset từ 0. Có thể truyền symbol cho truy vấn nhật ký và scanner. Cấu trúc từng dòng theo topic, thời gian tính bằng giây. /metrics trả số dòng từng topic. /docs trình bày schema chung.

|GET|Dữ liệu|
|---|---|
|health, health/providers, configuration|Trạng thái scheduler, nguồn, coverage, cấu hình YAML|
|market/overview, market/regime, market/sectors|Tổng quan, regime và ngành|
|scanner/opportunities, scanner/top, scanner/early-momentum, scanner/volume-anomalies, scanner/smart-money, scanner/short-squeeze, scanner/multibagger|Quyết định mới nhất theo mã, bộ lọc và dự báo|
|coins/{symbol}, coins/{symbol}/features, coins/{symbol}/predictions, coins/{symbol}/analysis|Chi tiết mã, ví dụ BTCUSDT|
|watchlist, signals, predictions, decisions, analysis|Nhật ký và danh sách theo dõi|
|rejected-opportunities, missed-opportunities, outcomes, research/audits|Kết quả và chẩn đoán|
|portfolio, risk, paper-trades, orders, fills|Sổ và lệnh mô phỏng|
|backtests, models, models/performance|Thí nghiệm và thẻ mô hình|
|reports/daily, reports/weekly, reports/monthly, alerts|Báo cáo và thông báo|

POST yêu cầu biến DISCOVERY_API_TOKEN đặt trước khi chạy server và header Authorization dạng Bearer. Thiếu token trả 403, sai tham số 422, đường dẫn không có 404. Body tùy chọn gồm tf mặc định 1h, target mặc định up10, cohort mặc định false. Tác vụ chạy đồng bộ.

- scanner/run phân tích dữ liệu đã lưu. Dùng worker để làm mới nguồn.
- backtests chạy benchmark. research/experiments tìm sự kiện growth và đối chiếu.
- models/train tạo challenger. models/evaluate chấm kết quả đến hạn và lập báo cáo tuần.
- paper-trading/start, paper-trading/stop, paper-trading/kill điều khiển duy nhất sổ mô phỏng.

```bash
curl -fsS 'http://127.0.0.1:8042/api/v2/decisions?symbol=BTCUSDT&limit=5'
curl -fsS -X POST -H "Authorization: Bearer $DISCOVERY_API_TOKEN" -H 'Content-Type: application/json' -d '{"tf":"1h"}' http://127.0.0.1:8042/api/v2/scanner/run
```

GET chỉ dành cho người dùng cục bộ, không mở ra Internet. Không đưa token vào URL hoặc biến NEXT_PUBLIC.
