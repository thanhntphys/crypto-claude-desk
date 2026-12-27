# Nguồn và thời gian quan sát

|Nguồn|Phạm vi|Thiếu hoặc lỗi|
|---|---|---|
|[Binance Spot REST](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/market)|exchangeInfo, klines, ticker 24h và depth 20 mức|Ghi health, thử lại, tôn trọng Retry-After, chặn dữ liệu cũ|
|[Binance WS](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/ws-streams/~)|kline 1m đã đóng cho watchlist|Kết nối lại với backoff, REST tìm gap|
|[Binance USD-M](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data)|Trạng thái perpetual, OI, funding, mark, long/short, taker|Có thể bị giới hạn theo vùng. CVD phái sinh là chênh lệch taker của một nến|
|CoinGecko, DefiLlama|Vốn hóa và cung của nhóm ID cấu hình, BTC dominance, stablecoins|Hạn mức công khai, bỏ qua trường thiếu|
|CCXT|Bybit, OKX, KuCoin, MEXC Spot, OHLCV|Chưa xác minh trực tuyến từng sàn, thiếu trường sâu sẽ cấm mở vị thế|

Chỉ lấy cặp USDT mã ASCII chữ hoa và số. Đổi scanner.provider để thu thập venue khác. Với hai nến cùng mã, khung và giây đóng, chênh lệch trên max_venue_difference sẽ chặn chất lượng. Phải tự đối chiếu định danh token khi trùng ticker. Nến lịch sử giả định có ngay khi đóng. Nến live dùng giờ nhận. Dữ liệu quá khứ không lấy metadata hôm nay làm lịch sử.

Nhập tệp JSONL bằng `.venv/bin/python -m discovery listings --file listings.jsonl` hoặc `.venv/bin/python -m discovery import --file events.jsonl`. Ví dụ định dạng **tổng hợp**, không dùng trong kho thật.

```json
{"symbol":"TESTUSDT","provider":"binance","status":"TRADING","t":1700000000,"available_at":1700000060,"listed":1700000000,"tick":0.01,"step":1,"min_order":10}
{"symbol":"TESTUSDT","source":"fixture","published":1700000000,"event_time":1700000000,"available_at":1700000120,"verified":false,"reliability":0.6,"url":"https://example.org/event","horizon_hours":24,"fields":{"category":"upgrade","catalyst":0.4,"scheduled_at":1700003600}}
```

Dòng đầu thuộc listings. Dòng sau thuộc events. Trạng thái gồm TRADING, SUSPENDED, DELISTED, RENAMED với successor, MISSING. Không tự nối hai chuỗi giá đổi mã. Tin dùng thời điểm công bố sự kiện đã biết, scheduled_at có thể ở tương lai. Bản sửa phải ghi thời điểm quan sát mới. Người nhập chịu trách nhiệm về nguồn và cờ verified. Chỉ số tin, mạng xã hội, unlock, thanh lý, dòng tiền và ví dùng whitelist trong features.EXTERNAL. whale_net cần transaction_id và transfer_type deposit, withdrawal hoặc trade. Không tự suy ra chủ ví hoặc độ tin cậy từ bài viết.
