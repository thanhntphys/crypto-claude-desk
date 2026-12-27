# Chạy cục bộ

Chưa triển khai production. Xem [Operations](OPERATIONS.md) để khởi động. Dùng duy nhất một worker cho mỗi tệp. FastAPI bind 127.0.0.1 cổng 8042. Next.js bind 127.0.0.1 cổng 3000. Đổi cổng API bằng `.venv/bin/python -m discovery api --port 8043` và chạy dashboard với DISCOVERY_API_URL tương ứng. Lệnh dashboard chỉ khởi động Next, không cần server terminal PTY.

Tách kho demo, nghiên cứu và vận hành. Chọn đĩa cục bộ hỗ trợ khóa SQLite. Kiểm tra dung lượng định kỳ. Không có chính sách tự xóa nhật ký. Tạo bản sao nhất quán khi worker còn hoạt động bằng SQLite backup API hoặc sau khi đóng mọi kết nối. Bảo vệ cả tệp WAL và SHM. Ví dụ tạo bản sao mới khi chưa có tệp đích.

```bash
dest="data/discovery/backup-$(date +%Y%m%d-%H%M%S).sqlite"
test ! -e "$dest" && sqlite3 data/discovery/local.sqlite ".backup '$dest'"
sqlite3 "$dest" 'pragma integrity_check'
```

Khôi phục bằng cách chỉ DISCOVERY_DB đến bản sao đã kiểm tra và chạy make db-migrate. Không mở cổng ra mạng công cộng. Trước khi dùng đa người cần xác thực GET, phân quyền, hạn mức truy vấn, giám sát dung lượng và kiểm thử tải.
