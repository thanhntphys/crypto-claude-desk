# Phân tích theo vai trò

24 vai trò deterministic chia sẻ cùng snapshot, mỗi vai trò trả một Report Pydantic. Chạy `.venv/bin/python -c 'from discovery.agents import ROLES,Report; print(ROLES,Report.model_json_schema())'` để xem nguồn, chiều tác động, hệ số chuẩn hóa và schema chính xác.

Điểm của từng vai trò là trung bình các yếu tố đã chia theo thang đo và chặn ở ±1. Thiếu toàn bộ yếu tố cho signal missing. Phiếu trái chiều ghi vào disagreements. fuse dùng trực tiếp các nhóm feature, mỗi nhóm một trọng số, cộng dự báo đã duyệt và trừ chi phí, bất định, tập trung. Phiếu lặp không được cộng thêm. Một số nhóm vẫn có thể tương quan. Không dùng đồng thuận để vượt veto.

Lớp này tách khỏi bảy agent Claude hiện hữu. LLM budget mặc định 0. Vai trò backtesting cần bằng chứng OOS có thể liên kết được, có thể trả missing. Vai trò missed chỉ dùng outcome đã quan sát.
