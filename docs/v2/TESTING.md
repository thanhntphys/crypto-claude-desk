# Kiểm tra

```bash
make verify
cd dashboard && npm run build
```

make verify chạy Ruff format check và lint cho Discovery, mypy, TypeScript, toàn bộ pytest và hai tập kiểm thử Node. Tại lần xác minh cuối có 457 pytest, 1 kiểm thử reports và 2 kiểm thử giao diện Discovery qua. Có cảnh báo tương thích TestClient của Starlette với httpx và cảnh báo Node phát hiện kiểu module trong các script test TypeScript. Build Next.js 16.2.6 qua.

- test_data kiểm tra nến, thời gian quan sát, WS, lỗi nguồn, danh sách thành viên, đối chiếu venue, migration, mã không hỗ trợ và phục hồi job.
- test_features và test_eval kiểm tra phép tính, thay đổi tương lai, gap, SL trước, phí và chia thời gian.
- test_models kiểm tra hiệu chuẩn, thay đổi nhãn holdout và chặn duyệt khi thiếu mẫu.
- test_agents và test_operations kiểm tra dữ liệu không đáng tin, schema, giới hạn, ưu tiên mã, vòng worker, phát hiện muộn, sự kiện ví trùng và kill.
- test_replay dùng SQLite tạm với dữ liệu tổng hợp, huấn luyện ba mô hình trên quan hệ được kiểm soát, nạp vai trò champion bằng fixture kiểm thử. Không duyệt mô hình thực. Chạy scanner, inference, 24 báo cáo, kiểm tra rủi ro, chờ lệnh, chốt một phần, mở lại DB, đóng lệnh và chấm kết quả. Hai kho khác nhau về nến tương lai cho ra cùng quyết định, bao gồm dự báo và feature. So sánh ca bỏ lỡ với ca SL trước khi giá tăng. Kiểm tra API, drift và outbox.
- tests/discovery.mjs dưới dashboard kiểm tra lọc, thứ tự số, dữ liệu thiếu và tách kết quả nhiều chiến lược. Kiểm tra HTTP thủ công chạy Next build và FastAPI ở hai cổng loopback tạm. Cả 26 trang trả thành công. Đối chiếu toàn bộ sáu trang scanner với 539 mã trong API. Chưa chạy kiểm thử tương tác bằng trình duyệt trên nhiều kích thước màn hình.

Kết quả test tổng hợp chỉ kiểm tra phần mềm. Kết quả nghiên cứu lịch sử riêng ở [Backtesting](BACKTESTING.md) và [Model cards](MODEL_CARDS.md).
