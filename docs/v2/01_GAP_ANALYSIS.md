# Khoảng trống

|Khả năng|Hiện tại|Điểm yếu|Thay đổi|Lợi ích|Ưu tiên|Kiểm tra|Phụ thuộc|Rủi ro|
|---|---|---|---|---|---|---|---|---|
|Dữ liệu|CCXT theo yêu cầu|Thiếu lịch sử thành viên|Universe và nến theo thời điểm|Tái lập|P0|Thêm mã tương lai|REST|Giới hạn tải|
|Tín hiệu|Chỉ báo từng mã|Thiếu so sánh toàn thị trường|Registry và xếp hạng|Đo độ phủ|P0|Đột biến tương lai|Nến đóng|Thiếu metadata|
|Nghiên cứu|Ba baseline|Thiếu thanh khoản, hủy niêm yết|Mô phỏng nhiều mã|Đo chi phí|P1|Gap và SL trước|Universe|Sai lệch chọn mẫu|
|Dự báo|Phụ thuộc giao dịch|Thiếu hiệu chuẩn|Chia thời gian, challenger|Đánh giá ngoài mẫu|P1|Purge và Brier|Nhãn|Ít sự kiện|
|Tác nhân|Markdown|Trùng bằng chứng|Schema, phản biện và veto|Truy vết|P0|Tin không tin cậy|Feature|Nhiễu|
|Theo dõi|Monitor theo lệnh|Bỏ qua mã bị loại|Chấm mọi quyết định|Phân tích bỏ lỡ|P0|Kiểm tra phản thực|Giá tương lai|Thanh khoản|
|Vận hành|Dashboard và cron|Không thấy drift|API, báo cáo và cảnh báo cục bộ|Quan sát lỗi|P1|API và build|SQLite|Dữ liệu cũ|
