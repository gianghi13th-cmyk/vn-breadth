# Đề cương báo cáo đồ án cá nhân VN-Breadth

**Phân biệt:** Tệp `VN_Breadth_<INDEX>_<DATE>_full.pdf` do website xuất là
**báo cáo phân tích một phiên giao dịch**; không phải **báo cáo cuối kỳ**
giải thích cách xây dựng, kiểm thử và vận hành hệ thống.

Nguồn đối chiếu: đề gốc `261BFF401101_261BFF401102_GPMUD1_DETHICUOIKY_DOAN.docx`,
mục 10–12 (đặc biệt khuyến nghị 8–12 trang A4, chưa tính phụ lục).
Không tự tạo kết quả tài chính hoặc bằng chứng vận hành giả.

## Bố cục đề xuất (8–12 trang nội dung chính)

1. **Tóm tắt điều hành (~0,5 trang):** câu hỏi liệu VNINDEX/VN30 có
   được số mã tăng/giảm đồng thuận; người dùng; NEO API là dữ liệu lõi;
   kết quả thực tế đã kiểm tra và giới hạn.
2. **Vấn đề và nhu cầu (~0,5–1 trang):** tại sao chỉ số biến động
   không cho biết mức lan tỏa; ví dụ quan sát có mốc giờ và dữ liệu
   thật, không diễn giải lệch pha như tín hiệu dự báo.
3. **Thiết kế kiến trúc (~1 trang):** sơ đồ
   NEO WebSocket → Avro/collector → SQLite →
   (i) Python analytics → Streamlit → Caddy HTTPS + mật khẩu,
   (ii) Telegram assistant và notifier timer,
   (iii) PDF generator. Nêu luồng chỉ-đọc và nơi lưu secrets.
4. **Nguồn NEO và xử lý dữ liệu (~1–1,5 trang):** tên luồng/endpoint,
   loại bản tin, 3+ biến chính, schema timestamp Asia/Ho_Chi_Minh,
   bảng dữ liệu và các bước kiểm tra trùng, thiếu, khoảng nghỉ trưa,
   phân biệt thời gian NEO vs thời gian nhận. Thông tin số lượng bản
   tin phải truy vấn lại từ SQLite thật tại ngày chọn.
5. **Chỉ báo và logic tài chính (~1–1,5 trang):** Breadth Ratio =
   A/(A+D)×100%; A−D; Net Breadth; điều kiện lệch pha; cách phân đợt;
   ngưỡng đánh giá độ phủ; hậu kiểm 10/15/30 phút và giới hạn.
   Giải thích vì sao đếm mã không đo trọng số vốn hóa.
6. **Sản phẩm & luồng người dùng (~1 trang):** hình chụp homepage, một
   biểu đồ, tra cứu mã và báo cáo PDF; Telegram /start,
/brief, /chart, /why, /stock và đăng ký /watch. Nêu công dụng
   của từng màn hình. Chỉ chụp ảnh sau khi code triển khai đúng phiên bản.
7. **Kiểm thử và kết quả (~1–1,5 trang):** bảng bằng chứng:
   - GitHub Actions: commit SHA, số test pass/skip ngày kiểm tra
   - SQLite: số mốc lưu / mốc hợp lệ theo VNINDEX và VN30
   - Đối chiếu tay 1–2 timestamp: A, D, N → Breadth Ratio và A−D
   - Web/PDF/Telegram: cùng ngày, chỉ số, mốc nguồn và số liệu
   - Thử mạng ngoài VPS qua HTTPS, mã HTTP 401 nếu chưa xác thực,
     login, xem biểu đồ và xuất PDF
   - Trường hợp lỗi: DB thiếu, trùng phút, A+D=0,
     dừng nguồn, ngoài giờ, bot không có dữ liệu
   **Không ghi “realtime đang kết nối” chỉ dựa vào SQLite hoặc CI.**
8. **Giới hạn & sử dụng có trách nhiệm (~0,5–1 trang):** quyền
   phân phối lại dữ liệu NEO, không nhúng token, dữ liệu không đều,
   ảnh hưởng của thiếu phiên, 2 vCPU/2GB, giới hạn người nhận,
   mô hình chỉ mô tả, không đặt lệnh thật, không khuyến nghị.
9. **Hướng phát triển (~0,5 trang):** đối soát đa phiên, xác thực
   nguồn realtime nếu quyền API cho phép, cải thiện demo offline,
   thống kê trên mẫu đủ dài; phân biệt đã làm và dự kiến.
10. **Kết luận (~0,5 trang):** giá trị người dùng và bằng chứng
    kỹ thuật/tài chính thực tế đã kiểm tra.

## Phụ lục nộp kèm (không tính vào 8–12 trang chính)

- Sơ đồ bảng SQLite, từ điển dữ liệu và vài hàng dữ liệu **được phép công bố**.
- Công thức và chú giải ký hiệu, mã nguồn GitHub/ZIP, README.
- Bảng test và ảnh trạng thái systemd **đã che token, mật khẩu, IP riêng tư**.
- Link HTTPS có xác thực và thông tin mở trang trao đổi **riêng** với giảng viên;
  không điền mật khẩu vào file nộp công khai.
- Video `MSSV_HoTen_Demo.mp4` (nếu chọn trình diễn dự phòng).
- PDF phân tích VNINDEX/VN30 xuất mới từ giao diện là **minh chứng đầu ra**,
  không thay thế báo cáo này.

## Trước khi viết kết quả

- [ ] Đã xác nhận `git rev-parse --short HEAD` trên VPS và trên GitHub trùng nhau.
- [ ] Đã chạy unittest trực tiếp trên VPS sau khi cập nhật.
- [ ] Đã chạy thử từ thiết bị **không dùng VS Code Port Forward**.
- [ ] Đã xuất lại PDF của **cùng ngày** với ảnh website và `/brief`.
- [ ] Đã xem trực quan PDF: trang bìa, các bảng, đồ thị, dấu tiếng Việt,
      đặc biệt mốc thiếu nguồn và phần phương pháp.
- [ ] Đã đối soát công thức và mốc nguồn bằng SQL thực.
- [ ] Đã chụp/ghi màn hình minh chứng bot và WebSocket collector.
- [ ] Đã kiểm tra giới hạn sử dụng và quyền phân phối dữ liệu NEO.
- [ ] Đã chuẩn bị dữ liệu demo được phép dùng hoặc kế hoạch ghi hình thay thế.
- [ ] Đã chọn đúng tên file nộp `MSSV_HoTen_...` theo đề.

Không điền ví dụ thống kê tổng hợp của ngày 23/11 vào phần kết quả
ngày 27/11; mỗi hình/bảng phải có ngày và nguồn tương ứng.
