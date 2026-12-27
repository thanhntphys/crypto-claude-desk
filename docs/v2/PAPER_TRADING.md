# Vòng đời mô phỏng

```bash
make db-migrate
make paper-trade
make worker
```

Lệnh start chỉ bật sổ nghiên cứu trong DB đã chọn. Khi chưa có đủ champion, số lệnh mới dự kiến bằng 0. Để ngừng nhận lệnh mới, dùng terminal khác với cùng DISCOVERY_DB và chạy `.venv/bin/python -m discovery stop`. Lệnh advance xử lý các nến đã lưu. Kiểm tra qua portfolio, paper-trades, orders và fills trên API.

Sổ Spot ghi nhận vốn khởi tạo một lần. Lệnh được duyệt đặt chỗ PENDING, chờ phút kế tiếp, kiểm tra lại tín hiệu, phiên bản, sổ lệnh, sai lệch giá tối đa 1% và rủi ro. Quá 300 giây hủy chờ. Đóng theo barrier ưu tiên stop, gap theo giá mở, chốt nửa ở +15% nếu chưa chạm barrier, sau đó trailing 5% theo close, thoát theo thời gian 168 giờ. Mỗi phút có cursor chống ghi hai lần. Thiếu phút thì ghi health và đợi phục hồi. Mức phí và trượt giá là giả định, mô hình partial không tái tạo hàng đợi khớp thực.

Discovery chỉ tự sinh lệnh Spot mô phỏng. Lệnh Futures, đòn bẩy và funding theo sổ riêng vẫn dùng [paper CLI hiện có](../v2.vi.md). Không chuyển tiền, khóa, vị thế hay lệnh giữa hai sổ. Fee helper hỗ trợ maker, taker và funding giả định cho nghiên cứu. Luồng khớp Discovery dùng taker.
