# Di chuyển tăng dần

1. Đối chiếu [kiểm kê](00_CURRENT_SYSTEM_AUDIT.md) với nhánh đang dùng. Repo đã có lớp paper V2 trước Discovery.
2. Giữ nguyên sổ data/db/learning.db, plugin Claude và các báo cáo người dùng. Cài bằng make install. Không trỏ DISCOVERY_DB vào sổ cũ.
3. Tạo kho riêng bằng make db-migrate. Chạy make demo và make verify rồi mới thu thập dữ liệu công khai. Kiểm tra coverage trước khi học.
4. Mở Discovery trong sidebar. Các prompt đọc bằng CLI khi có sẵn. Chưa có đồng bộ hai chiều hay chuyển các vị thế cũ.
5. Để quay lại, dừng worker, API và tiến trình dashboard mới. Đặt DISCOVERY_ENABLED=false trong shell nếu cần vô hiệu hóa truy cập Discovery. Dùng lại lệnh plugin và [sổ paper ban đầu](../v2.vi.md). Giữ nguyên các tệp dữ liệu để kiểm toán.
