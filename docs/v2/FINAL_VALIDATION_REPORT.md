# Báo cáo kiểm chứng Discovery V2 · 27/12/2026

## 1. Tóm tắt

Đã triển khai các luồng chính của sáu giai đoạn sau kiểm kê trên nhánh feature/trading-desk-v2. Có thể quét, lưu bằng chứng, nghiên cứu và mô phỏng cục bộ. Chưa có cơ sở kết luận tăng lợi nhuận. Chưa đưa mô hình nào vào vai trò champion. Không đặt lệnh thật, gửi thông báo ngoài, push hoặc triển khai dịch vụ.

## 2. So sánh

|Khả năng|Nền sẵn có|Discovery mới|
|---|---|---|
|Phát hiện|Plugin theo yêu cầu, paper screen|Quét danh sách thị trường, WS, lịch watchlist|
|Quyết định|Agent Markdown và ledger paper|Feature, tín hiệu, dự báo theo phiên bản, bằng chứng định lượng, veto|
|Theo dõi|Báo cáo và lệnh|Ghi cả REJECT và NO_TRADE, đánh giá nhiều kỳ hạn và drift|
|Nghiên cứu|Ba baseline và walk-forward cũ|Nhiều mã, kiểm tra chi phí, cohort, hiệu chuẩn và registry|
|Giao diện|Next.js và CLI hiện hữu|Thêm FastAPI, 26 trang và demo cục bộ|

Kiểm kê thấy 0 giao dịch, 0 dự báo và 4 quyết định có cấu trúc trong ledger ban đầu. Không đủ để ước lượng hiệu suất V1.

## 3. Kiến trúc

[Kiến trúc](ARCHITECTURE.md) dùng SQLite WAL, Python, scikit-learn, FastAPI và Next.js hiện hữu. Phân tách quét, chấp thuận, mô phỏng, đánh giá kết quả và nghiên cứu phiên bản sau.

## 4. Tiến độ theo giai đoạn

|Giai đoạn|Chức năng đã thực hiện|
|---|---|
|0|Kiểm kê, khoảng trống, mục tiêu, tiêu chí, trạng thái|
|1|REST, WS, lưu theo thời điểm, kiểm tra chất lượng, scheduler|
|2|Danh mục feature, ngành, regime, 16 detector và MultiBagger|
|3|Nhãn theo đường giá, mô phỏng nhiều mã, bootstrap, tăng trưởng, đối chứng|
|4|18 mục tiêu, chia thời gian, calibration, ranker, registry, cổng duyệt và rollback|
|5|24 vai trò định lượng, schema, bất đồng, mở lại, risk veto và tích hợp prompt|
|6|Sổ mô phỏng, hàng đợi outcome, thống kê bỏ lỡ, drift, báo cáo, API, dashboard, cảnh báo thử|

Phạm vi từng phần còn thiếu nêu ở mục 11 và trong [trạng thái hiện tại](IMPLEMENTATION_STATE.json).

## 5. Tệp thay đổi

Thêm discovery/, config/v2/, tests/discovery/, docs/v2/, Makefile, .env.example, CHANGELOG.md và mã dashboard Discovery. Sửa README.md, .gitignore, pyproject.toml, uv.lock, năm prompt, package.json và sidebar. Danh sách từng tệp nằm trong modified_files của IMPLEMENTATION_STATE.json. Các DB runtime dưới data/discovery/ được bỏ qua trong Git.

## 6. Cơ sở dữ liệu

Schema Discovery v2 độc lập. Tạo bars, journal, jobs, positions, control, due và index. Migration idempotent được kiểm thử, từ chối tệp không tương thích. Không di chuyển hoặc sửa sổ người dùng. Xem [schema](DATABASE_SCHEMA.md).

## 7. Kiểm thử

457 pytest qua, gồm 432 ca cũ. Ruff, mypy, TypeScript, 3 ca Node và build Next.js qua. Smoke test HTTP kiểm tra 26 trang và sáu trang kết quả. Replay tổng hợp kiểm tra cả việc thay dữ liệu tương lai, khớp một phần và phục hồi SQLite. Xem [Testing](TESTING.md) về phạm vi và cảnh báo.

## 8. Dữ liệu thật

- 186.107 nến Binance Spot gồm 32.382 nến ngày trên 25 mã và 153.725 nến giờ trên năm mã. Cửa sổ ngày dài nhất từ 27/12/2022 đến 26/12/2026 theo mốc đóng UTC. HOME có 562 nến ngày, MATIC 625, XMR 422. BTC, ETH, ADA, SOL cùng thiếu một nến giờ. [Chi tiết theo mã](HISTORICAL_RESULTS.json).
- Một vòng REST trên 539 mã Spot USDT mất 188 giây. Tất cả có chất lượng nến giờ ok trong lần kiểm tra. 372 REJECT, 167 NO_TRADE. Watchlist mất 28 giây, phân tích phút 33 giây. Tổng cộng 743 quyết định sau ba lượt, 505 REJECT và 238 NO_TRADE, không phát sinh lệnh. Sau thử nghiệm đã đổi ưu tiên watchlist sang vị thế và điểm số, có kiểm thử riêng. Đã nhận được một nến BTC đóng qua WS. Chưa xác nhận SLA dài hạn.
- Phát hiện 10.117 quan sát tăng trưởng trên nhiều cửa sổ, gồm 249 mốc x2, 28 mốc x5 và 5 mốc x10. Chúng không độc lập và không tương đương cơ hội có thể giao dịch.

## 9. Backtest

Trong nhóm nghiên cứu ngày, momentum 1.119 lệnh có lợi nhuận ròng −60,53%, drawdown 64,80%. Tăng gấp đôi chi phí cho kết quả −71,66%. Breakout 480 lệnh đạt +35,63%, drawdown 16,15%. Chỉ số chia đều tái cân bằng 30 ngày +19,60%, drawdown 63,43%. Đây là thí nghiệm toàn mẫu với các mức phân bổ và giả định khác nhau. Không chọn chiến lược chỉ dựa vào số này. Xem [11 phương án và giả định](BACKTESTING.md).

## 10. Đánh giá mô hình

15 challenger và ba mục tiêu thiếu bằng chứng. up10 trên 4.784 dòng test có Brier 0,103957 so với 0,114585 của dự báo tần suất train, ECE 0,029882. up30 đạt 0,035979 so với 0,037495. Dự báo lợi nhuận ròng 7 ngày có MAE 0,078469, kém mức nền 0,077661. x2/x5/x10 không công bố xác suất. Chưa có bằng chứng sử dụng vốn thật. [Bảng đầy đủ](MODEL_CARDS.md).

## 11. Phân loại trạng thái

|Trạng thái|Phạm vi|
|---|---|
|Đã triển khai và kiểm thử|Quét Binance, lưu và đọc lại, feature, mô hình, agent, risk, replay tổng hợp, API và giao diện|
|Chờ tích hợp ngoài|Venue thay thế, dữ liệu tin/ví/vesting xác minh, kiểm thử gửi ngoài|
|Chờ lịch sử|Universe, metadata, depth, delist, sổ V1 đầy đủ|
|Chờ kiểm định thống kê|Chất lượng dự báo thực tế, tác động quy tắc, hiệu quả ròng, x2/x5/x10|
|Thử nghiệm|Điểm heuristic, smart money, matched controls, drift và ngưỡng mô hình|
|Chưa hoàn chỉnh|Tích hợp Futures vào Discovery, PBO/DSR, kiểm thử tải dài ngày, kiểm định tự động từng thay đổi rule|

[Giới hạn chi tiết](KNOWN_LIMITATIONS.md) là một phần của kết quả kiểm chứng.

## 12. Khóa và cấu hình

Không cần khóa cho demo, REST/WS công khai Binance và backtest. Đặt DISCOVERY_API_TOKEN cho POST. Mặc định paper, tắt live, thực thi thật, tự duyệt và gửi thông báo ngoài. Không dùng dịch vụ trả phí.

## 13. Khởi động

Tại thư mục gốc chạy `make install`, `make db-migrate`, `make scan TF=1h` rồi `make worker`. Mở hai terminal khác chạy `make dev` và `make dashboard`. Demo riêng bằng `make demo`. [Hướng dẫn macOS và Linux](OPERATIONS.md).

## 14. Chạy backtest

Sau khi chuẩn bị dữ liệu theo [Operations](OPERATIONS.md), chạy `DISCOVERY_DB=data/discovery/research.sqlite make backtest TF=1d ARGS=--cohort`. Trên máy đã kiểm thử có thể dùng history.sqlite thay cho research.sqlite.

## 15. Huấn luyện

`DISCOVERY_DB=data/discovery/research.sqlite make train TF=1d TARGET=up10 ARGS=--cohort`. Đánh giá bằng `DISCOVERY_DB=data/discovery/research.sqlite make evaluate`. Không cho phép duyệt mô hình cohort.

## 16. Paper

Chạy `make paper-trade` trong cùng môi trường với worker. Dừng nhận lệnh bằng `.venv/bin/python -m discovery stop`. Kill switch bền vững bằng `.venv/bin/python -m discovery kill`. [Cơ chế khớp](PAPER_TRADING.md).

## 17. Dashboard

Mở [Discovery](http://127.0.0.1:3000/discovery/scanner). Xem bản quét thật lưu tại máy bằng `DISCOVERY_DB=data/discovery/universe.sqlite make dev` thay cho API mặc định. Muốn xem mô hình ngày dùng history.sqlite. Dừng server cũ trước khi đổi kho. [API](API_REFERENCE.md).

## 18. Thí nghiệm ưu tiên

Cố định giả thuyết breakout trước khi mở tập chốt. So sánh cùng quy mô rủi ro, mô hình chi phí cao và độ trễ. Kiểm tra calibration theo regime, sai số lợi nhuận ròng, thay đổi từng bộ lọc và số lệnh lỗ phát sinh. Tách sự kiện chồng lấn theo nhóm mã và thời gian.

## 19. Trở ngại

Thiếu danh sách thành viên thị trường theo thời điểm, dữ liệu ngoài sàn có lịch sử xác minh, nhật ký V1 đủ dài và mẫu độc lập ở đuôi phân phối. Các điều kiện này chặn kết luận cải thiện kinh tế và duyệt champion.

## 20. Lộ trình

1. P0 tích lũy snapshot và lịch sử thực thi, kiểm tra độ trễ, dung lượng WAL và phục hồi dài ngày.
2. P1 chuẩn hóa định danh coin, xác minh dữ liệu hủy niêm yết và nguồn bổ sung, lập universe theo từng kỳ.
3. P1 chạy walk-forward danh mục với cùng ngân sách, điều chỉnh nhiều lần thử và khóa holdout.
4. P2 chỉ xem xét duyệt từng mô hình sau kiểm định độc lập và theo dõi paper. Mở rộng Futures mô phỏng sau khi kiểm tra giới hạn liên sổ.
