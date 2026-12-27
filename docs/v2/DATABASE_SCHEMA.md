# SQLite Discovery

Tệp mặc định data/discovery/local.sqlite. Đổi đường dẫn bằng DISCOVERY_DB. Kết nối WAL, timeout 20 giây. Mốc thời gian Unix giây UTC, giao diện hiển thị Asia/Ho_Chi_Minh. Thời điểm nến là đầu giây kế sau giây cuối cùng của nến.

|Bảng|Khóa|Nội dung|
|---|---|---|
|bars|provider, symbol, tf, t|OHLC, v, q, trades, buy, available. Bán chủ động tính từ v − buy|
|journal|topic, symbol, t, tag|JSON và available. Chặn UPDATE. Ghi trùng giữ bản đầu|
|due|id, hours|Liên kết decision, thời điểm thử lại next|
|positions|id|Số lượng, giá vốn, rủi ro, cursor, trạng thái. Unique một ACTIVE hoặc PENDING trên mỗi mã và sổ|
|jobs|name|Lần chạy và tình trạng|
|control|name|Cờ paper, kill, vốn, champion và phiên bản trước|

Các topic universe, context, depth, health lưu thị trường. decision chứa feature snapshot, tín hiệu, kết quả dự báo, chiến lược, plan, lý do và id. analysis nối bằng symbol, t và evidence. watch, regime, sector theo lượt. order, fill và outcome nối qua id. Kết quả đến muộn có available riêng. growth, audit, missed, experiment, model, promotion, rollback, daily, weekly và monthly phục vụ nghiên cứu. alert và sent dành cho outbox.

`make db-migrate` khởi tạo schema v2 hoặc thêm due và phục hồi lịch từ decision của schema Discovery v1. Gọi lại an toàn. Từ chối schema mới hơn và tệp lạ. Không ghi vào learning.db. SQLite là kho nội bộ tin cậy, người có quyền sửa tệp vẫn có thể thay đổi dữ liệu.
