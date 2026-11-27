# Dữ liệu mẫu dùng để tái lập

**Chưa có dữ liệu thị trường thật trong repository.** SQLite gốc
`data/vn_breadth.db` trên VPS và các file JWT/.env không được commit.

Đề cuối kỳ yêu cầu người chấm theo được luồng NEO → lưu trữ → phân tích →
giao diện. Nếu muốn họ chạy web *offline*, cần chuẩn bị một bộ dữ liệu
mẫu sau khi xác minh quyền phân phối lại bản tin VPBankS NEO.

Quy trình an toàn trước khi thêm mẫu:
1. Xác nhận điều khoản NEO cho phép chia sẻ dạng dữ liệu cần nộp,
   kể cả cho bài học thuật. Nếu không, dùng dữ liệu mô phỏng **gắn nhãn
   rõ ràng** hoặc video kết quả thực đã được phép sử dụng.
2. Xuất từ SQLite chỉ những bảng/cột phục vụ demo, tránh `raw_json`,
   token, thông tin tài khoản, địa chỉ IP, chat ID Telegram.
3. Giữ chính xác thời gian có múi giờ, số liệu, mốc thiếu và dấu
   biến động; không làm sạch để có kết quả đẹp.
4. Ghi rõ ngày, nhóm chỉ số, phạm vi, nguồn, số lượng quan sát,
   giới hạn pháp lý và hash file nếu phát hành sample.
5. Kiểm tra cách mở từ bản ZIP sạch theo README, không dùng database
   trên VPS hay `.env` cá nhân.

**Không có sample nào được cung cấp ở đây;** chưa thể tuyên bố website
đã tái lập độc lập mà không có máy chủ đang vận hành.
