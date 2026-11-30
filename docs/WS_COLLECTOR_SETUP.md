# VN-Breadth — NEO WebSocket collector (bản bàn giao 30/11/2026)

Đây là hướng dẫn của **phiên bản WebSocket đang dùng**. Không chạy
`src/data/collector.py` để demo hệ thống mới: đó là mã REST đời đầu
và dùng bảng khác với website hiện hành.

## 1. Tệp chính và nguồn

- `src/data/ws_collector.py`: kết nối NEO Market Stream WSS, đồng bộ schema
  Avro, nhận `marketInfo`, `stockInfo`, `marketSession`.
- `src/data/neo_universe.py`: REST theo quyền NEO để lấy danh sách thành
  phần VNINDEX/VN30; khi REST lỗi dùng danh sách cache đã xác minh hoặc
  watchlist dự phòng, **không tự chế mã**.
- `data/vn_breadth.db`: SQLite tại VPS, không được commit.
- `deploy/vn-breadth-ws.service`: mẫu dịch vụ VPS.
- `config/vn30_symbols.txt`: watchlist dự phòng khi không lấy được
  danh sách từ NEO.

Collector giữ `ws_index_snapshots` theo **phút nguồn**, giữ
`ws_stock_snapshots` theo **bucket 5 phút thời gian nhận**, và lưu
`ws_market_sessions`. Không nhầm thời điểm nhận stockInfo với thời
điểm khớp lệnh tại sở giao dịch. Các trường chính gồm điểm, biến động,
số mã tăng/giảm/đứng giá, giá trị giao dịch tích lũy và thời gian.
Không gửi bất kỳ lệnh mua/bán nào.

## 2. Cài đặt sạch (Ubuntu, Python 3.12)

```bash
cd /root/neo-api-project
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q
```

Cần quyền truy cập NEO/IP phù hợp để nhận dữ liệu thực; cấu hình
`VPBANKS_USERNAME` và `VPBANKS_PASSWORD` trong `.env` **riêng**, không
đưa vào GitHub. Không có dữ liệu lịch sử thật kèm theo mã nguồn.

**Trên VPS đang hoạt động:** không cài/chạy một collector thứ hai.
Kiểm tra bằng:

```bash
systemctl is-active vn-breadth-ws.service
sudo systemctl status vn-breadth-ws.service --no-pager -l
sudo journalctl -u vn-breadth-ws.service -n 50 --no-pager
```

**Trên VPS mới**, sau khi tự điều chỉnh đường dẫn và người dùng trong file
mẫu nếu cần, có thể cài dịch vụ:

```bash
sudo cp deploy/vn-breadth-ws.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now vn-breadth-ws.service
```

Nếu muốn chạy thủ công trên một máy **không có dịch vụ đang hoạt động**,
dùng `bash run_collector.sh` (chạy đúng `src.data.ws_collector`).
Dừng bằng Ctrl+C. Script kiểm tra service và không khởi động trùng khi
service đang chạy.

## 3. Kiểm tra SQLite bằng quyền đọc

```bash
.venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path
db = Path('data/vn_breadth.db').resolve()
if not db.is_file():
    raise SystemExit('Chưa có SQLite: cần kết nối NEO trong phiên hoặc xem video demo')
with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as c:
    for name in ('ws_index_snapshots','ws_stock_snapshots','ws_market_sessions'):
        print(name,c.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0])
    for r in c.execute("""
        SELECT trading_date,index_code,COUNT(*),MAX(source_ts)
        FROM ws_index_snapshots
        GROUP BY trading_date,index_code
        ORDER BY trading_date DESC,index_code
        LIMIT 20
    """):
        print(r)
PY
```

Cần xem log có **WSS connected**, **SCHEMA SYNC OK**, và
**Saved batches** rồi đối chiếu `source_ts` tăng trong phiên. Chỉ riêng
`systemctl active` không chứng minh nguồn realtime.

## 4. Giờ, lỗi và giới hạn

Collector dự kiến hoạt động **thứ Hai–thứ Sáu, 08:55–15:10**, múi giờ
`Asia/Ho_Chi_Minh`; chưa tự nhận diện toàn bộ ngày nghỉ lễ. Nó xử lý
đứt kết nối bằng tái kết nối, bỏ các payload sai ngày/thiếu dữ liệu
thiết yếu, ghi đè snapshot trùng chỉ khi nguồn mới không cũ hơn.
Không nội suy phút không nhận được và không lấy giá đóng cửa giả.

`src/data/ws_retention.py` là bước **riêng**, chỉ chạy sau phiên:
kiểm tra không thay đổi bằng
`.venv/bin/python -m src.data.ws_retention --sessions 10`.
Các mẫu `deploy/vn-breadth-retention.service` và `.timer`
chạy `--apply` lúc 16:30 giờ Việt Nam để giữ tối đa 10 phiên có
**cả VNINDEX và VN30** trong dữ liệu chi tiết, lưu tổng hợp ngày và
nén dữ liệu cũ. Không tự bật timer mới nếu VPS đã có timer đang chạy.

Người nhận mã nguồn cần có quyền NEO phù hợp; ZIP công khai không chứa
SQLite nguồn hay các giá trị xác thực. Đọc thêm README và
`docs/DEMO_CHECKLIST_2026-11-27.md`.
