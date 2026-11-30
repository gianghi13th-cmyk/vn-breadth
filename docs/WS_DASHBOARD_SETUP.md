# VN-Breadth — Dashboard đang sử dụng (bản bàn giao 30/11/2026)

Website chính là **`src/app/ws_dashboard.py`**, không phải gói
`VN_Breadth_WS_Dashboard.zip` bổ sung từ giai đoạn thử nghiệm và không
phải `src/app/dashboard.py` (bản cũ). Source hiện hành đã được tích hợp
vào repository GitHub.

## 1. Chuẩn bị

Yêu cầu Python 3.12, `requirements.txt` (gồm Streamlit, pandas,
Plotly, ReportLab, NEO Avro WebSocket; Pillow cho biểu đồ ảnh Telegram),
quyền NEO/IP nếu muốn tự thu nguồn thực. Nên cài font Unicode để PDF
tiếng Việt hiển thị đầy đủ:

```bash
cd /root/neo-api-project
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
sudo apt-get install -y fonts-dejavu-core
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q
```

Các bảng web sử dụng gồm `ws_index_snapshots`,
`ws_stock_snapshots` và bảng tổng hợp/chất lượng nếu đã có. Dữ liệu
được tạo bởi `src.data.ws_collector` và bộ tổng hợp retention. Kết
nối SQLite ở chế độ **chỉ đọc**. Nếu không có `data/vn_breadth.db`,
website cần báo trạng thái thiếu dữ liệu thay vì bịa giá.

## 2. Chạy thủ công (chỉ máy chưa chạy dịch vụ)

```bash
.venv/bin/python -m streamlit run src/app/ws_dashboard.py \
  --server.address 127.0.0.1 --server.port 8502 --server.headless true
```

Trên VPS demo có `vn-breadth-streamlit.service` đang chạy,
**không chạy lệnh trên thêm một lần**. File mẫu
`deploy/vn-breadth-streamlit.service` giúp cài đặt máy chủ mới sau
khi kiểm tra lại đường dẫn/tài khoản Linux.

```bash
systemctl is-active vn-breadth-streamlit.service
curl -fsS http://127.0.0.1:8502/_stcore/health
```

Caddy có thể reverse proxy HTTPS với HTTP Basic Auth tới
`127.0.0.1:8502`. Caddyfile/mật khẩu riêng tư không nằm trong repo;
không mở trực tiếp cổng 8502 ra Internet.

## 3. Điều hướng và đầu ra

Thanh điều hướng có 8 nhóm: Trang chủ, Thị trường, Phân tích, Cổ phiếu,
Tin tức, Telegram, Kiểm chứng, Báo cáo. Phân tích độ rộng với
Breadth Ratio, A−D, Net Breadth, timeline lệch pha, hậu kiểm, lịch
sử, so sánh VNINDEX/VN30 theo phút nguồn chung và chất lượng dữ liệu.

Trang **Cổ phiếu** có bản đồ nhiệt phân trang (72 mã/trang) chỉ để xem,
và **một ô “Mã muốn tra cứu”** ở phần phân tích bên dưới; không có
dropdown/nút tra cứu trùng dưới bản đồ. Người dùng cũng có thể mở
`?page=stocks&symbol=FPT` theo liên kết hợp lệ.

Trang Báo cáo tạo PDF theo nút bấm; không phải báo cáo cuối kỳ nộp thầy.
Telegram bot là service riêng, cần token/chat ID qua environment riêng.
Thời gian hiển thị là `Asia/Ho_Chi_Minh`, phân biệt bản tin NEO và
thời điểm VPS nhận. Không mặc định snapshot cuối là giá đóng cửa.

## 4. Chứng minh vận hành và giới hạn

Chạy tests offline chỉ chứng minh tính nhất quán mã, **không tự chứng
minh dữ liệu NEO đang phát trực tiếp**. Trong phiên giao dịch, cần kiểm
tra `vn-breadth-ws.service` và `source_ts` mới từ SQLite; ngoài giờ
có thể dùng ảnh/log/clip đã thu thật.

Repo không đưa dữ liệu SQLite NEO thật, không đưa .env/mật khẩu. Người
chấm cần truy cập website đã được phép, NEO API riêng hoặc bộ dữ liệu
mẫu được cấp quyền để tự dựng kết quả đầy đủ. Xem README và
`data_sample/README.md` để tránh hiểu nhầm khả năng chạy offline.
