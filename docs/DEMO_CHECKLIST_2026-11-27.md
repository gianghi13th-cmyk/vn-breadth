# VN-Breadth — nghiệm thu ứng dụng cuối kỳ (27/11/2026)

## 1. Người dùng nhận được gì?

- **Trang chủ**: giải thích vì sao chỉ số xanh chưa chắc đa số mã cùng tăng.
  Tóm tắt VNINDEX và VN30 theo bản tin mới nhất đã lưu, bao gồm điểm đáng
  chú ý khi so trạng thái **cuối mẫu** với **cả mẫu quan sát**.
- **Tổng quan / Diễn biến**: số mã tăng/giảm, Breadth Ratio, A−D,
  các đợt lệch pha, biểu đồ ngắt tại khoảng trống dữ liệu.
- **Cổ phiếu**: một khu vực tra cứu duy nhất; bản đồ nhiệt có phân trang
  mọi mã với % biến động hợp lệ trong nhóm đã chọn; phân tích một mã
  theo nguồn stockInfo thực.
- **Kiểm chứng**: lịch sử lệch pha, hậu kiểm sau 10/15/30 phút, so sánh
  VNINDEX/VN30 tại phút chung và trang chất lượng dữ liệu.
- **Báo cáo PDF**: bản nhanh, chuyên sâu và theo mã, cùng phương pháp
  diễn giải với website.
- **Telegram Market Companion**: cảnh báo theo đăng ký; /brief, /chart,
  /why, /alerts và /stock hoạt động độc lập trong chat. Bot không phát
  link về website, kể cả website được chia sẻ qua HTTPS.

Không khẳng định đủ toàn HOSE, không hiển thị MA20/50/200 thiếu dữ liệu,
không có Buy/Sell/Hold và không suy ra thanh khoản là dòng tiền mới vào.

## 2. Đơn vị giao dịch của nhà đầu tư nước ngoài

Nguồn tài liệu chính thức:
https://neoinvest.vpbanks.com.vn/neo-openapi/docs/streaming/market-stream

Trường stockInfo `foreignNetValue` được mô tả là giá trị mua/bán ròng
nước ngoài. Ví dụ HPG trong tài liệu thể hiện:
`foreignBuyValue=1755220000`,
`foreignSellValue=20262867600`,
`foreignNetValue=-18507647600`.
Điều này khớp quan hệ **giá trị ròng = giá trị mua – giá trị bán**.
Giá cổ phiếu trong ví dụ được thể hiện bằng giá trị đồng Việt Nam,
và giá trị ròng có độ lớn phù hợp với cách hiểu VND.

**Giới hạn:** bảng mô tả chưa ghi đơn vị một cách tường minh riêng cho
`foreignNetValue`. Vì vậy web/PDF ghi rõ việc quy đổi sang tỷ đồng
dựa trên mẫu tham khảo, không tự khẳng định đã xác thực mọi payload.
Trong **Chất lượng dữ liệu**, mở mục kiểm tra mua/bán ròng để kiểm tra
tối đa 25 JSON stockInfo gần nhất **của ngày đã chọn** có thỏa
`foreignNetValue = foreignBuyValue - foreignSellValue` không.
Kiểm tra phép tính không xác nhận đơn vị tiền tệ, đủ dữ liệu hay chính
xác của tất cả cổ phiếu. Nên xác nhận bổ sung với VPBankS nếu công bố
cho đối tượng ngoài phạm vi đồ án.

## 3. Cập nhật và kiểm thử trên VPS

Tại `/root/neo-api-project` trên VPS đã có dịch vụ systemd cho web và bot.
Không khởi động thêm Streamlit thủ công vì sẽ trùng cổng 8502:

```bash
GIT_SSH_COMMAND="ssh -i /root/.ssh/id_ed25519_vn_breadth -o IdentitiesOnly=yes" git pull --ff-only origin main
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -q
sudo systemctl restart vn-breadth-streamlit.service
sudo systemctl restart vn-breadth-telegram-assistant.service
systemctl is-active vn-breadth-streamlit.service vn-breadth-telegram-assistant.service
```

Website được Caddy reverse proxy từ HTTPS sang Streamlit chỉ nghe tại
127.0.0.1:8502. Mật khẩu HTTP Basic Auth lưu bằng hash trong Caddyfile,
không commit mật khẩu hay file cấu hình này vào repo. Phải kiểm tra:

```bash
curl -fsS http://127.0.0.1:8502/_stcore/health
# Không cung cấp tài khoản: HTTPS nên trả 401.
curl -sS -o /dev/null -w '%{http_code}\n' https://42-96-12-204.sslip.io
systemctl is-active caddy vn-breadth-streamlit.service
sudo ss -ltnp | grep ':8502'
```

Từ thiết bị ngoài VPS, kiểm tra màn hình đăng nhập và thử mở các trang;
không gửi thông tin đăng nhập trong video hoặc log. Chỉ xem HTTP 401 từ
VPS chưa chứng minh mọi thiết bị bên ngoài truy cập thành công.
Cổng 8502 không được public. Không chạy hai Streamlit trên cùng cổng.
Kiểm tra dịch vụ thu thập:
```bash
sudo systemctl status vn-breadth-ws.service --no-pager -l
sudo journalctl -u vn-breadth-ws.service -n 40 --no-pager
```
Không chia sẻ token, file env hoặc thông tin riêng khi gửi nhật ký.

Kiểm tra số bản tin mỗi ngày trực tiếp từ SQLite (chỉ đọc):
```bash
.venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path
db=Path("data/vn_breadth.db")
if not db.is_file():
    raise SystemExit("Chưa thấy data/vn_breadth.db")
with sqlite3.connect(f"file:{db.resolve()}?mode=ro",uri=True) as con:
    for row in con.execute(
        """SELECT trading_date,index_code,COUNT(*),MAX(source_ts),
                  MAX(received_at)
           FROM ws_index_snapshots
           GROUP BY trading_date,index_code
           ORDER BY trading_date DESC,index_code LIMIT 12"""
    ):
        print(row)
PY
```

Với ngày 27/11/2026, nếu đã có phiên và collector hoạt động, có thể
xuất hiện bản tin mới của VNINDEX/VN30 đến khoảng cuối phiên.
Nhưng **nhiều bản ghi không đồng nghĩa WebSocket đang online**: cần
xem tiến trình và đối chiếu source_ts/received_at. Ngoài giờ giao dịch,
mốc cuối phiên còn lưu không phải lỗi realtime.

## 4. Nghiệm thu chức năng

1. **Home:** cùng ngày 27/11 (nếu có dữ liệu), kiểm tra giờ nguồn và
   điểm nhấn. Thử ngày cũ và trường hợp thiếu cả một chỉ số.
2. **Overview / Market:** tính lại Breadth Ratio từ `A/(A+D)`,
   không lấy `A/(A+D+N)`. Xem nhận định cả phiên và phút nguồn thiếu.
3. **Stocks:** chọn mã FPT, ABT; chọn trang cuối bản đồ nhiệt; đổi mã
   chỉ có một bộ biểu đồ. Thử tra cứu trực tiếp trên web, sau đó đối
   chiếu nội dung `/stock FPT` trong Telegram (bot không gửi link web).
4. **Quality:** so nguồn, mốc thu, số bản ghi trùng và tính nhất quán
   các trường mua/bán ròng nước ngoài.
5. **PDF:** chọn cùng ngày/chỉ số/nhóm, so điểm, % đổi, A−D,
   số bản tin hợp lệ và lời giải thích với website.
6. **Telegram:** thử `/start`, `/brief VNINDEX`, `/chart VN30`,
   `/stock FPT`, `/why VN30`, `/watchlist` và `/quality`.
   Đảm bảo website không còn mô tả `/open` là link công khai.
   Thông báo tự động chỉ đến người đã đăng ký, khi timer hoạt động.
7. **VPS:** kiểm tra RAM/CPU, hoạt động collector, trạng thái Streamlit,
   quyền dữ liệu NEO và không lộ secrets.

8. **Nộp đồ án:** PDF phân tích phiên do web xuất **không thay thế**
   báo cáo cuối kỳ 8–12 trang khuyến nghị theo đề. Chuẩn bị báo cáo
   thiết kế sản phẩm riêng, ZIP/đường dẫn nguồn và bản ghi demo.
   Rà lại tài liệu có thể công bố và quyền phân phối lại dữ liệu NEO.

Chỉ sau nghiệm thu trên VPS mới có thể khẳng định đã kiểm chứng
vận hành thực tế; GitHub CI là kiểm thử offline.
