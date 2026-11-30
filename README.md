# VN-Breadth

**Phân tích độ rộng và nhận diện lệch pha thị trường chứng khoán Việt Nam** dựa trên VPBankS NEO API.

> Nguyên mẫu phục vụ học tập và nghiên cứu; **không phải công cụ dự báo giá hoặc khuyến nghị đầu tư**. Không gửi lệnh giao dịch thật.

## Bản bàn giao mã nguồn để chấm đồ án (30/11/2026)

**Chạy bản hiện hành:** `src.data.ws_collector` (NEO WebSocket), giao diện
`src/app/ws_dashboard.py`, PDF `src/reports/premium_report.py` và
Telegram `src.alerts.telegram_assistant` / `src.alerts.telegram_notifier`.
Hai tệp `src/data/collector.py`, `src/app/dashboard.py` là phiên bản REST/
giao diện thử nghiệm trước đây, **không phải lệnh chạy sản phẩm cuối**.
`src/neo_api/README.md` giải thích vì sao phần tích hợp NEO đang đặt
trong `src/data/` để giữ nguyên collector đã kiểm thử.

**Bộ source đủ lớp mã nguồn, nhưng không chứa dữ liệu thị trường riêng từ VPS.**
Giảng viên có thể cài package, chạy tests ngay từ ZIP/GitHub; muốn chạy giao
diện có kết quả NEO thực phải dùng VPS đã được cấp quyền, tự thu dữ liệu bằng
NEO/IP được cấp phép hoặc bộ mẫu hợp pháp. Thư mục `data_sample/` hiện chỉ
có hướng dẫn an toàn, **chưa có SQLite mẫu**. Đừng nhầm chạy được tests với
đã xác nhận WebSocket live. Video/ảnh/PDF phân tích thị trường là minh chứng
riêng; báo cáo cuối kỳ 8–12 trang là tệp nộp riêng.

**Các điểm vào khi bàn giao:**
- Cài: Python 3.12, `.venv/bin/python -m pip install -r requirements.txt`.
  PDF tiếng Việt nên có `fonts-dejavu-core` trên Ubuntu; `Pillow` được
  liệt kê trực tiếp để bot tạo ảnh `/chart`.
- Kiểm thử: `.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q`;
  hai test kiểm tra ảnh/PDF bằng Poppler có thể `skipped` khi không cài
  `pdftotext` / `pdftoppm`.
- Web: `.venv/bin/python -m streamlit run src/app/ws_dashboard.py --server.address 127.0.0.1 --server.port 8502` **chỉ trên máy chưa có systemd web đang chạy**.
- NEO collector: trên VPS dùng `vn-breadth-ws.service`; trên máy mới có
  thể chạy `bash run_collector.sh` sau khi có quyền NEO, không chạy
  đồng thời với service.
- **Mẫu systemd để tái triển khai (không tự cài):**
  `deploy/vn-breadth-ws.service`,
  `deploy/vn-breadth-streamlit.service`,
  `deploy/vn-breadth-retention.service` /
  `deploy/vn-breadth-retention.timer`,
  `deploy/vn-breadth-telegram-assistant.service` và
  `deploy/vn-breadth-telegram.service` /
  `deploy/vn-breadth-telegram.timer`. Đường dẫn trong các file ví dụ
  là `/root/neo-api-project`; cần chỉnh nếu cài máy khác, không ghi
  đè unit của VPS đang hoạt động nếu chưa đối chiếu.
- Hướng dẫn chi tiết: [collector](docs/WS_COLLECTOR_SETUP.md),
  [dashboard](docs/WS_DASHBOARD_SETUP.md),
  [nghiệm thu](docs/DEMO_CHECKLIST_2026-11-27.md),
  [mẫu dữ liệu](data_sample/README.md). Mật khẩu, token, Caddyfile,
  SQLite thật và dữ liệu người dùng không nằm trong repo.


## Vấn đề và người dùng

Người dùng mục tiêu: người học tài chính và nhà đầu tư cá nhân muốn kiểm tra liệu biến động VNINDEX/VN30 có được số lượng cổ phiếu tăng/giảm ủng hộ hay không. VN-Breadth bổ sung chỉ báo tài chính và giải thích thay vì chỉ hiển thị bảng giá.

## Luồng dữ liệu

```text
VPBankS NEO Market Stream (WebSocket, Avro)
  -> src/data/ws_collector.py
  -> SQLite: data/vn_breadth.db  [không đưa lên GitHub]
  -> src/analytics/ws_breadth_analysis.py
  -> Streamlit: src/app/ws_dashboard.py
  -> Báo cáo PDF: src/reports/premium_report.py + pdf_sections.py

VPBankS NEO REST (chỉ để tra danh sách thành phần VNINDEX/VN30)
  -> src/data/neo_universe.py
  -> ws_universe_membership (phân biệt danh sách đăng ký và mã thực nhận)

systemd vn-breadth-retention.timer -> src/data/ws_retention.py
  -> tổng hợp theo ngày -> giữ chi tiết 10 phiên gần nhất
```

### Trường dữ liệu quan trọng

- Chỉ số: `index_value` (điểm), `index_percent_change` (% so tham chiếu), `advances`, `declines`, `no_change` (số mã), `total_value` (đồng, giá trị giao dịch lũy kế), `source_ts` và `received_at` (UTC+7).
- Cổ phiếu: `symbol`, `close_price`, `percent_price_change`, `total_trading_volume`, `foreign_net_value`, `received_at` (thời điểm collector nhận, không nhất thiết là thời điểm khớp lệnh).
- Dữ liệu tổng hợp: `ws_daily_index_summary`, `ws_daily_stock_summary` do timer cập nhật sau phiên. **Giá trị cuối ghi nhận không tự động được coi là giá đóng cửa chính thức.**

### Chỉ báo tài chính

1. Breadth Ratio = số mã tăng / (số mã tăng + số mã giảm) × 100%.
2. A–D Difference = số mã tăng − số mã giảm.
3. Net Breadth = (số mã tăng − số mã giảm) / (tăng + giảm + đứng giá) × 100%.
4. A/D Line = cộng dồn A–D cuối mỗi phiên đủ độ phủ trong cửa sổ tối đa 10 phiên (đặt gốc 0 trước phiên đầu).
5. Liquidity Change = % biến động **giá trị giao dịch lũy kế cuối phiên** giữa hai phiên cùng đạt độ phủ sơ bộ, không so với giữa phiên.
6. Lệch pha: dấu biến động chỉ số so tham chiếu trái dấu A–D (tức thời); hoặc mức thay đổi điểm chỉ số và Breadth Ratio trái dấu giữa hai đầu cửa sổ ít nhất 5 phiên đạt độ phủ sơ bộ. Đây là **quy tắc mô tả, không phải kiểm định thống kê hoặc dự báo**.

Các hàm phân tích có xử lý mẫu số 0, dữ liệu thiếu và giá trị không hợp lệ. Độ phủ phiên hiện dùng quy tắc kiểm tra kỹ thuật sơ bộ, **không bảo đảm tất cả phút đều có dữ liệu**.

## Báo cáo PDF phân tích chuyên sâu (đồng bộ dashboard)

**Tải từ trang Báo cáo**: chọn loại báo cáo, bấm **Tạo PDF từ dữ liệu đã chọn** rồi mới bấm nút tải. Cơ chế này tránh tạo lại PDF trên mọi lần web tự làm mới 30 giây, phù hợp VPS 2 GB. Chọn "Báo cáo phân tích chuyên sâu (toàn bộ)" để nhận báo cáo có trang bìa và 11 chương: (1) nhận định điều hành, (2) đồ thị nội phiên, (3) chỉ báo độ rộng, (4) timeline lệch pha, (5) lịch sử, (6) so sánh VNINDEX–VN30, (7) cổ phiếu và độ bao phủ, (8) phân phối/GTGD/NĐTNN, (9) nhật ký hậu kiểm, (10) chất lượng dữ liệu từng chỉ số, (11) phương pháp/giới hạn. Có thể xuất riêng từng phần nâng cao trong dropdown.

Bộ xuất `src/reports/premium_report.py` dùng chung các hàm thuần `src/analytics/ws_deep_analysis.py` với website. Ứng dụng lấy dữ liệu hai chỉ số tại **cùng ngày** và sự kiện của **tối đa 10 ngày được lưu, không vượt quá ngày đã chọn**; cả hai truy vấn SQLite chỉ đọc. Nếu thiếu VN30 hoặc mốc hậu kiểm, PDF nêu rõ thiếu dữ liệu và không tạo số liệu giả. Timeline chỉ nói về mốc quan sát, hậu kiểm là mô tả chứ không phải năng lực dự báo. Bảng giới hạn số dòng để tránh trang gần trống; cảnh báo và phần nội dung của nó được giữ cùng trang.

**Đối soát snapshot trong PDF:** NEO có thể lưu các bản ghi lặp trạng thái trong giờ nghỉ trưa. Báo cáo phân biệt **bản ghi đã lưu** và **phút nguồn duy nhất trong khung quan sát (08:55–11:30, 13:00–15:10, giờ Việt Nam)**; chỉ mẫu trong khung được dùng cho biểu đồ/thống kê nội phiên. Phần kiểm toán và chất lượng dữ liệu công bố cả số bị loại (ngoài khung hoặc trùng phút) thay vì coi đó là số phút mất bản tin. A/D Line luôn ghi rõ giá trị lũy kế và cách đặt gốc khi có dữ liệu. Đây là khung quan sát kỹ thuật, không phải xác nhận giờ khớp lệnh hoặc dữ liệu đóng cửa chính thức.

Kiểm thử gồm `tests/test_premium_report.py`, có trường hợp mẫu lớn với 369 mã và bản tin ghép cặp của VNINDEX/VN30. Để đối chiếu giao diện thực tế, mở PDF vừa xuất trên VPS và rà lại bố cục các trang, đặc biệt khi báo cáo thiếu số liệu.

## Điều hướng gọn: 8 nhóm chính

Thanh trên hiển thị **Trang chủ · Thị trường · Phân tích · Cổ phiếu · Tin tức · Telegram · Kiểm chứng · Báo cáo**, vẫn có nút chuyển chế độ Light/Dark. Khi mở một nhóm có nhiều chức năng, thanh phụ bên dưới cho phép chuyển đúng trang con:

- **Thị trường**: Tổng quan `?page=overview`, Diễn biến `?page=market`, Chỉ báo `?page=indicators`.
- **Phân tích**: Lịch sử nhiều phiên `?page=history`, So sánh VNINDEX–VN30 `?page=comparison`.
- **Tin tức**: RSS có nguồn và thời điểm đăng `?page=news`.
- **Telegram**: hướng dẫn bot độc lập và nút mở chat `?page=telegram`.
- **Kiểm chứng**: Nhật ký tín hiệu `?page=events`, Điều tra lệch pha `?page=investigation`, Chất lượng dữ liệu `?page=quality`.
- **Hỗ trợ**: vẫn hoạt động tại `?page=support`, chỉ dẫn link từ footer thay vì chiếm chỗ trên menu.

Các trang cũ, PDF, CSV và tham số `theme=light/dark` được giữ nguyên; việc thu gọn menu **không gộp nhiều biểu đồ vào cùng một lần tải trang**.

## Sáu tính năng phân tích chuyên sâu (2026-11-23)

Website vẫn dùng Streamlit, SQLite ở chế độ **chỉ đọc**, cùng collector hiện tại. Không cần chuyển sang Vercel hoặc cài collector mới.

| Tính năng | Trang truy cập | Phạm vi và kết quả |
|---|---|---|
| 1. Nhận định thị trường tự động | **Tổng quan** | Đối chiếu dấu biến động chỉ số với A−D, giải thích Breadth Ratio và Net Breadth, trích số liệu nguồn và nêu giới hạn. |
| 2. Timeline cảnh báo lệch pha | **Diễn biến** | Biểu đồ điểm chỉ số và Breadth Ratio có dấu **◆ cam** (chỉ số tăng, A−D âm) và **■ vàng** (chỉ số giảm, A−D dương) trực tiếp ở đúng phút nguồn đã lưu. Di chuột để xem bằng chứng; khi Phát diễn biến, dấu chỉ hiện cùng mốc tương ứng. Timeline bên dưới vẫn tách đợt khi đổi trạng thái, nguồn cách >5 phút hoặc qua nghỉ trưa; bảng và CSV. **Dấu đơn lẻ chỉ là mốc quan sát, không phải xác nhận Telegram đã phát cảnh báo; khoảng từ đầu đến cuối không chứng minh tín hiệu liên tục.** |
| 3. Phân phối cổ phiếu | **Cổ phiếu** | Histogram % thay đổi, heatmap nhiều trang (tối đa 72 mã/trang, xem được tất cả mã có % hợp lệ đã lưu), top giá trị giao dịch tích lũy, mua/bán ròng khối ngoại theo mã; chỉ tính tập có bản tin và trường hợp lệ. |
| 4. Trung tâm chất lượng | **Chất lượng** | Bảng ngày/chỉ số, đánh giá độ phủ sơ bộ, số khoảng nguồn cách >5 phút theo buổi, mốc nhận mới nhất, CSV. **Không khẳng định kết nối socket chỉ qua SQLite.** |
| 5. So sánh VNINDEX–VN30 | **So sánh** | Lọc toàn phiên/sáng/chiều/khung giờ riêng; ghép **đúng phút có dữ liệu ở cả hai**; biểu đồ % thay đổi so tham chiếu và Breadth Ratio, bảng và CSV. Không nội suy phút thiếu. |
| 6. Nhật ký & hậu kiểm | **Kiểm chứng** | Ghi đợt lệch pha, xem dữ liệu cùng ngày hoặc tối đa 10 ngày đang giữ, hậu kiểm điểm chỉ số tại mốc +10/+15/+30 phút (dung sai nguồn +5 phút), bảng và CSV. **Chỉ thống kê mô tả trong mẫu, không phải độ chính xác dự báo.** |

Giao diện có điều hướng độc lập, biểu tượng vector, Light/Dark, biểu đồ tương tác Plotly. Các chức năng PDF/CSV cũ tiếp tục hoạt động. Cần kiểm chứng trên dữ liệu thực tối thiểu 5 phiên (ưu tiên 10), vì mẫu ít không cho phép kết luận tính dự báo của các tín hiệu. Hệ thống không gửi lệnh giao dịch.

### Hướng dẫn kiểm tra nhanh sáu chức năng

1. Chạy dashboard; mở **Tổng quan**, chọn ngày VN30 và đối chiếu A−D với số mã tăng/giảm; lưu ý có thể A−D bằng 0 trong khi chỉ số vẫn biến động.
2. Qua **Diễn biến**, xem các điểm timeline, thử thay đổi ngày; tải CSV và đối chiếu mốc nguồn với SQLite.
3. Qua **Cổ phiếu**, kiểm tra mẫu hợp lệ, ba tab heatmap/thanh khoản/dòng tiền; không đánh đồng thiếu bản tin với không giao dịch.
4. Qua **Chất lượng**, kiểm tra phiên khởi động trễ và khoảng nghỉ trưa; lưu ý trạng thái mất kết nối thực tế chỉ có thể kiểm tra nhật ký collector trên VPS.
5. Qua **So sánh**, chọn sáng/chiều/tùy chỉnh; đảm bảo chỉ hiển thị những phút chung giữa VNINDEX và VN30.
6. Qua **Kiểm chứng**, so tín hiệu tại t với bản tin thực sau t+15 phút; các trường hợp thiếu mốc phải hiện chưa đủ quan sát.

Kiểm thử chức năng bằng `tests/test_ws_deep_analysis.py` và `tests/test_ws_advanced_pages.py` cùng bộ test hiện có; quy trình GitHub Actions tự chạy `compileall` + `unittest` mỗi lần push.

## Yêu cầu và cài đặt

- Python 3.12 (hoặc phiên bản tương thích với dependencies); Linux/Ubuntu cho dịch vụ systemd.
- Quyền VPBankS NEO API và IP whitelist phù hợp với tài khoản được cấp quyền.
- Không commit `.env`, JWT, cơ sở dữ liệu hoặc backup.

```bash
cd /root/neo-api-project
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Tạo `.env` riêng từ `.env.example` và nhập thông tin được VPBankS cấp, giữ file này chỉ trên máy chủ. **Không sao chép credential vào repository hoặc video demo.**

### Chạy Dashboard

```bash
.venv/bin/python -m streamlit run src/app/ws_dashboard.py \
  --server.address 127.0.0.1 --server.port 8502 --server.headless true
```

Chạy thủ công như trên chỉ dành cho phát triển. Trên VPS demo hiện có,
Streamlit được quản lý bằng `vn-breadth-streamlit.service`; **không chạy
lệnh trên thêm một lần** khi systemd đang phục vụ cổng 8502. Website có
thể xem qua VS Code Remote-SSH Port Forward hoặc qua Caddy HTTPS với
HTTP Basic Auth. Caddy là reverse proxy tới `127.0.0.1:8502`; không
mở trực tiếp cổng 8502. Không chia sẻ mật khẩu Caddy trong mã nguồn,
README, ảnh chụp hoặc video. Trước khi cho người khác xem phải kiểm tra
phạm vi được phép công bố dữ liệu VPBankS NEO.

Kiểm tra vận hành trên VPS:

```bash
systemctl is-active caddy vn-breadth-streamlit.service
curl -fsS http://127.0.0.1:8502/_stcore/health
# 401 khi chưa nhập mật khẩu là hành vi mong đợi của HTTPS Basic Auth.
curl -sS -o /dev/null -w '%{http_code}\n' https://42-96-12-204.sslip.io
sudo ss -ltnp | grep ':8502'
```

Địa chỉ `sslip.io` là DNS bên thứ ba dùng cho demo; đừng coi đó là
tên miền do dự án sở hữu hoặc bảo đảm hoạt động vĩnh viễn.

### Thu thập nền (triển khai VPS hiện có)

```bash
systemctl status vn-breadth-ws.service --no-pager
journalctl -u vn-breadth-ws.service -n 40 --no-pager
systemctl list-timers --all vn-breadth-retention.timer
journalctl -u vn-breadth-retention.service -n 25 --no-pager
```

Collector theo lịch thứ Hai–thứ Sáu, 08:55–15:10 giờ Việt Nam; bộ retention chạy lúc 16:30, giữ chi tiết 10 phiên **có đủ hai chuỗi chỉ số**, lưu tổng hợp ngày và nén bản ghi chi tiết hết hạn. Không xóa database trong khi đang thu thập.

Chạy retention **kiểm tra không ghi dữ liệu**:

```bash
.venv/bin/python -m src.data.ws_retention --sessions 10
```

### Xuất PDF trên website (đối chiếu với phân tích hiện tại)

Tại trang **Báo cáo**, chọn ngày, VNINDEX/VN30 và nhóm cổ phiếu. Có:

- **Bản tin nhanh theo phiên:** bản PDF cô đọng cho người mới, dựa trên cùng
  `market_story()` như phần diễn giải của website và Telegram, gồm mốc cuối,
  chỉ số, số mã tăng/giảm, lệch pha quan sát, các điểm nên kiểm tra tiếp.
- **Báo cáo chuyên sâu:** các chương về độ rộng, diễn biến nội phiên, lịch sử
  đủ độ phủ, phân loại lệch pha, hậu kiểm, so sánh chỉ số, phân phối mã và
  chất lượng dữ liệu; cho phép chọn thêm một mã cổ phiếu làm phần phụ lục.
- **Phân tích một mã cổ phiếu:** chọn mã có stockInfo đã lưu và xem cùng
  `stock_story()` như trang tra cứu: mức giá NEO, biến động so tham chiếu,
  đối chiếu chỉ số tại mốc nguồn không nhìn trước (tối đa 5 phút), thanh
  khoản/khối ngoại lũy kế, biểu đồ mốc 5 phút có ngắt khoảng thiếu dữ liệu.
- **Từng chương riêng:** dành cho người chỉ cần biểu đồ, lịch sử, bản đồ
  biến động, hậu kiểm hoặc chất lượng dữ liệu.

Bản đồ màu trong PDF chỉ là **mẫu mã NEO đã thu thập**, không đại diện vốn
hóa hay toàn HOSE. Phần giải thích và định dạng số Việt Nam được đồng bộ
với website. Không có mục MA Participation vì chưa đủ giá đóng cửa lịch sử.
Nguồn chính là bản tin NEO lưu trong SQLite, chỉ đọc; PDF không lấy giá giả
hay khẳng định là báo giá realtime. Tệp PDF này **không thay thế** báo cáo
cuối kỳ 8–12 trang phải nộp cho giảng viên.

Đối chiếu trước khi phát hành: chọn cùng ngày/chỉ số/mã trên website và PDF,
so điểm chỉ số, phần trăm biến động, độ rộng, số mã tăng/giảm, số phút nguồn,
thời gian nguồn và kết quả hậu kiểm; kiểm tra PDF trên màn hình ở cả chế độ
có đủ/thiếu dữ liệu.

### Kiểm thử

```bash
.venv/bin/python -m compileall -q src
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
```

Một số kiểm thử có thể cần cấu hình và thư viện ngoài. Khi kiểm thử môi trường VPS, không in JWT, username/password hoặc bản ghi tài khoản riêng.

## Tệp chính

| Đường dẫn | Vai trò |
|---|---|
| `src/data/ws_collector.py` | Kết nối WebSocket, giải mã Avro, ghi SQLite |
| `src/data/neo_universe.py` | Danh sách VNINDEX/VN30 theo NEO REST |
| `src/data/ws_retention.py` | Tổng hợp ngày và vòng đời dữ liệu |
| `src/analytics/ws_breadth_analysis.py` | Công thức và nhận diện lệch pha |
| `src/app/ws_dashboard.py` | Giao diện dữ liệu WebSocket, bộ lọc, CSV, PDF |
| `src/reports/pdf_sections.py` | Điều phối bản tin nhanh, bản Full, từng phần hoặc theo mã |
| `src/reports/premium_report.py` | Bộ dựng báo cáo PDF đang sử dụng |
| `src/reports/pdf_report.py` | Hàm nền PDF và tương thích từ giai đoạn trước |
| `run_collector.sh` | Chạy thử **WebSocket** đúng module trên máy không có dịch vụ |
| `deploy/` | File mẫu systemd của web, collector, retention và Telegram |
| `tests/` | Kiểm thử độc lập |
| `docs/` | Hướng dẫn triển khai |

## Detect → Explain → Verify · Mở rộng có kiểm chứng

**Đã bổ sung vào source:** thống nhất phút quan sát giữa web và PDF, không nối
đường qua giờ nghỉ trưa/gap; thẻ Market Breadth Health giải thích bằng số liệu;
màn hình điều tra một đợt lệch pha với hậu kiểm +10/+15/+30 phút;
trang RSS tin tức có nguồn và mốc công bố; Telegram notifier tự chọn bật
và chống gửi lặp.

Mục MA Participation đã được bỏ khỏi website vì dự án chưa có giá đóng cửa
theo ngày đủ 20/50/200 phiên cho từng mã. Hàm tính toán MA thuần chỉ còn
lưu để tương thích và kiểm thử nội bộ; không hiện trong menu.
Các trang đang dùng dữ liệu NEO đã lưu: độ rộng, so sánh chỉ số, tra cứu
cổ phiếu, hậu kiểm sự kiện, tin RSS có nguồn, kiểm chứng dữ liệu và PDF.
Telegram phát cảnh báo cho người tự đăng ký khi dịch vụ hoạt động.
Tín hiệu chỉ mang tính mô tả, không phải dự báo hoặc khuyến nghị giao dịch.

Hướng dẫn triển khai, cấu hình bảo mật và kiểm thử:
[docs/INVESTIGATION_NEWS_ALERTS.md](docs/INVESTIGATION_NEWS_ALERTS.md).

## Hạn chế và nguyên tắc khoa học

- Lịch sử ít phiên không đủ căn cứ để ước lượng khả năng dự báo; **không trình bày tín hiệu như tiên đoán**.
- Thành phần VNINDEX/VN30 có thể thay đổi; số mã được đăng ký không đồng nghĩa mã đã phát bản tin và lưu dữ liệu.
- Dữ liệu đầu ngày, cuối ngày, nguồn WebSocket và chất lượng các phút phải được kiểm tra; đặc biệt ngày thu thập một phần không đủ điều kiện so sánh thanh khoản cuối phiên.
- Không cộng dồn các `total_value` của snapshot; đây đã là số lũy kế.
- Khi giao dịch ít, một số mã không có bản tin, không đồng nghĩa mã không giao dịch.
- Trước khi nộp: thu thập và kiểm chứng >=5 phiên (ưu tiên 10), chạy tests, ghi log và hình ảnh bằng chứng, thực hiện video demo, viết báo cáo độc lập và cung cấp nguồn dữ liệu/phương pháp.

### Trải nghiệm Telegram lần đầu

Nhấn **Start** trong chat riêng với bot để mở thông điệp chào mừng
chi tiết bằng tiếng Việt: giới thiệu VN-Breadth, nguồn VPBankS NEO,
khái niệm độ rộng và lệch pha, chức năng các lệnh và lưu ý về độ trễ.
Bot đồng thời hiển thị bàn phím lệnh hai cột: `/watch VNINDEX`,
`/watch VN30`, `/why`, `/brief`, `/chart`, `/alerts`,
`/watchlist`, `/mute ALL`, `/help` và `/start`.
Ngoài bàn phím, có thể gõ `/stock FPT`, `/market`, `/compare` và `/news`. Nhấn /start lại bất cứ lúc nào để mở hướng dẫn.
Xem tài liệu triển khai Telegram để áp dụng cập nhật lên VPS hiện tại.

## Telegram Assistant: tra cứu hai chiều (tùy chọn)

Ngoài timer cảnh báo lệch pha 5 phút/lần, dự án có dịch vụ Telegram
**tương tác** độc lập. Với token/chat ID được lưu an toàn trên VPS,
người sử dụng có thể gửi các lệnh /market, /breadth [VNINDEX|VN30],
/alerts [VNINDEX|VN30], /news [từ khóa], /help và /start.
Kết quả là dữ liệu WebSocket đã lưu hoặc tiêu đề RSS dẫn nguồn;
không tự phát lệnh đầu tư, không coi dữ liệu cũ là trực tiếp và
không khẳng định quan hệ nhân quả giữa tin tức với giá.

Dịch vụ này chưa được bật chỉ bởi cập nhật GitHub. Xem các bước cài
systemd trong [hướng dẫn Telegram](docs/INVESTIGATION_NEWS_ALERTS.md#6-telegram-interactive-assistant-new-explicitly-enabled).

## Kết nối Telegram Assistant với website

Trang mới **Telegram** ngay trên thanh điều hướng và thẻ giới thiệu tại
trang chủ kết nối trực tiếp với bot (deep link Telegram /start). Người dùng
có thể bấm theo đúng nhu cầu: /market, /breadth VNINDEX/VN30, /compare,
/alerts, /news, /quality hoặc /status. Telegram trước tiên chào mừng và
tóm tắt tính năng được chọn, rồi có bàn phím lệnh sử dụng tiếp.

Dịch vụ bot tự lấy **username công khai** qua Telegram getMe, lưu ở
data/telegram_bot_public.json (được .gitignore, không chứa Token/Chat ID).
Website chỉ đọc tệp công khai đó để dựng link t.me an toàn, không đụng đến
Telegram secret. Nếu chưa cấu hình, trang Telegram vẫn cung cấp hướng dẫn.
Bot mặc định nhận lệnh trong chat riêng từ người dùng có liên kết bot; chỉ các tài khoản chủ động gửi `/watch` mới được gửi cảnh báo định kỳ (tối đa 20 người đăng ký).

Xem [hướng dẫn kết nối web–Telegram](docs/INVESTIGATION_NEWS_ALERTS.md#7-vn-breadth--telegram-website-integration-2026-11-23)
để cập nhật trên VPS và kiểm tra thực tế. Lệnh `/website` nay chỉ
hướng dẫn sử dụng chức năng ngay trong Telegram, không gửi link web.

## Telegram bot for public private-chat queries

Telegram Assistant now accepts /start and read-only market queries in
one-to-one private chats from anyone who has the public t.me bot link.
Replies are routed to each requesting chat, not to the administrator.
Groups/channels are ignored. The bot uses bounded in-memory quotas
(10 commands/user and 90 bot commands/minute) to protect the shared VPS.
The scheduled notifier retains the original admin recipient and also sends to other private chats that explicitly opt in with `/watch` (up to 20 unique subscribers). No public user is auto-subscribed.

Interactive access mode is public by default after deployment. To restore
single-operator restriction, set VNBREADTH_TELEGRAM_ACCESS_MODE=private
in the existing private systemd environment file and restart the service.
New Telegram users are not subscribed to automatic alerts.

NEO API market-data redistribution rights were not confirmed in the
public documentation. Verify relevant terms before promoting the
public bot as a market data distribution service. More details in
docs/INVESTIGATION_NEWS_ALERTS.md section 9.

## Rich VN-Breadth market analysis

The Overview page and Telegram /market, /breadth and /alerts now explain
financial observations in readable Vietnamese with concrete numbers:
index vs reference, advances/declines, A−D, Breadth Ratio, intraday
recorded states, the strongest recorded divergence episode, gaps and
limitations. Overview includes a source-minute state distribution chart
and a formula glossary. /compare clarifies index breadth differences.

RSS adds three original publisher feeds (CafeF, VnEconomy, BNEWS/TTXVN)
alongside VnExpress and Vietstock; items remain source-attributed links.

Telegram also supports /chart VNINDEX and /chart VN30. Only explicit
`/chart` requests trigger an image; `/market`, `/breadth` and
`/alerts` send text analysis, not automatic chart attachments. PNGs are generated from
persisted minute records with Pillow, using no external chart host or
invented interpolation. If chart rendering is unavailable, text remains
usable and server logs identify the missing dependency.

See docs/INVESTIGATION_NEWS_ALERTS.md section 10 for detailed notes.

## Near-realtime verification versus archived market data

The NEO WebSocket collector is an always-on background systemd service
vn-breadth-ws.service, designed to subscribe during the trading observation
window and persist the latest source snapshot about every 10 seconds.
The Streamlit dashboard uses a 30-second fragment refresh; Telegram bot
queries persisted SQLite on each message. These are near-realtime views
of received source data, **not guaranteed tick-by-tick exchange feeds**.

Both web and Telegram /status now distinguish: recently saved observations
during a market session, stale in-session data, lunch and off-session hours.
The latest snapshot at 15:05 viewed at 21:21 is not evidence of a broken
WebSocket: outside trading hours no new intraday updates are expected.

To **verify** collection on VPS while the market is actually trading:

    systemctl is-active vn-breadth-ws.service
    sudo journalctl -u vn-breadth-ws.service --since '15 minutes ago' -l --no-pager

Look for WSS connected, SCHEMA SYNC OK, Saved batches (index > 0),
and check newer source_ts/received_at values in data/vn_breadth.db.
An active service by itself does NOT establish a working socket or live
subscription; session freshness, logs and a moving SQLite source timestamp
are needed to demonstrate receiving data. When the exchange is closed,
use stored timestamps and logs from the active session, not stale-time
alarms relative to 21:00.

Real-time requirement caveat: this design documents WebSocket ingestion,
near-real-time persistence and refresh, but not direct tick-by-tick display.
Match the lecturer's exact acceptable latency and proof requirements before
claiming full realtime compliance.

## Individual stock lookup and companion alerts (2026-11-23)

**Website, Stocks tab:** Search by validated stock symbol (FPT, HPG, VCB,
etc.) for **actually saved** NEO WebSocket stockInfo observations. No
fallback invented quotes, no arbitrary REST fetch and no implication that
the collector holds every listed stock. The stock view includes price,
percentage change vs reference, cumulative traded volume/value, foreign
net trading value when present, a five-minute-observation chart which
breaks across large gaps and lunch, and detailed Vietnamese explanation.
Market comparison only uses the **latest index source snapshot not after
the actual stock reception timestamp, no more than 5 minutes older**.
The comparison is a percentage-point difference, NOT alpha, causal
attribution, forecast or a same-trade-time claim. NEO's stockInfo
closePrice may mean latest matched price during a session, not official
closing price. The stock chart is not a candle chart.

**Telegram Market Companion (no public website required):** The main
two-column keyboard emphasizes `/watch VNINDEX|VN30` (opt-in),
`/brief VNINDEX|VN30`, `/chart VNINDEX|VN30`, `/why VNINDEX|VN30`,
`/alerts VNINDEX|VN30`, `/watchlist` and `/mute ALL`. A validated
`/stock FPT` reads a bounded set of previously stored stock snapshots
directly from SQLite in **read-only mode**, with matching *same-day*
VNINDEX observations for a non-predictive comparison. Missing symbols
receive an explicit no-data explanation, not an invented quote.
Telegram photo charts are sent only for explicit `/chart ...` requests.
The legacy `/open` and `/website` commands return bot-native guidance
and never require HTTPS or generate a public website link.

Subscriber preferences are in data/telegram_subscriptions.db, created
locally with file mode 0600, and contain only numeric Telegram private-chat
IDs and selected indices. Strict sender==chat validation is applied before
any command can change a preference. Up to 20 unique subscriber accounts
may opt in for this class-project service. After a user opts in, the
existing vn-breadth-telegram.timer (if ENABLED and RUNNING) sends eligible
divergence alerts and after-session summaries to the opted-in chats;
each chat+notice has its own deduplication record. Guests receive no pushes
by default. The original admin notifications continue independently.
Blocked chats are removed from subscriptions.

The Streamlit process still listens on **127.0.0.1:8502 only**. The
optional Caddy HTTPS reverse proxy can make the dashboard reachable
from outside the VPS **behind HTTP Basic Auth**, while the SQLite file
and Python app remain on the VPS. The HTTPS route is for the lecturer's
authenticated demo, not a public data redistribution service.
**Telegram never needs to link back to the website**: /chart, /brief,
/why, /alerts and /stock work directly in the bot. A public bot's
t.me deep link on the authenticated website is independent of the
website's access policy.

Deployment: `git pull --ff-only origin main`, run
`.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q`,
then restart **the existing** services with
`sudo systemctl restart vn-breadth-telegram-assistant.service` and
`sudo systemctl restart vn-breadth-streamlit.service`. Do not start
a second interactive Streamlit process. The one-way timer reads the
new code on its next invocation. Check
`systemctl status vn-breadth-telegram.timer` and
`journalctl -u vn-breadth-telegram.service` to verify push delivery.
Test first with two different real private Telegram accounts; offline tests
cannot verify live Bot API, source data, email/IP/data-redistribution rights.

Do not grant unbounded notification subscriptions or expose NEO credentials.
Confirm the market-data redistribution license before sharing raw NEO
observations with website visitors or a public bot. For assessment,
the **market analysis PDF** generated in Streamlit is distinct from
the **8–12 A4 page final course report**. Use
`report/FINAL_REPORT_OUTLINE.md` and
`docs/DEMO_CHECKLIST_2026-11-27.md` as an evidence checklist.
The current repo does not include a real historical SQLite dataset;
an authorized, sanitized sample or a clearly marked offline demo
must be added before claiming independent offline reproducibility.

## Trang chủ tập trung vào vấn đề và lợi ích

VN-Breadth giúp kiểm tra chỉ số tăng/giảm có đi cùng số mã tăng/giảm hay
không, thay vì chỉ hiển thị bảng giá. Trang chủ giải thích ngắn gọn cho
nhà đầu tư cá nhân và người học tài chính; điều hướng đến Tổng quan,
Cổ phiếu, Kiểm chứng, Chất lượng dữ liệu và Telegram Companion.

Trang chủ giờ có bảng điểm nhấn riêng cho VNINDEX và VN30 của phiên gần
nhất đã lưu từ NEO. Các mốc nguồn, số mã tăng/giảm và trạng thái được
tính từ SQLite, không lấy báo giá giả hay tự nhận là realtime.

Bản đồ nhiệt cổ phiếu đang có được cải thiện: hiển thị mã cùng % biến
động trên ô, xếp hạng cổ phiếu tăng/giảm và giá trị giao dịch lũy kế
cao nhất trong **mẫu đã thu**. Mục tra cứu mã xuất hiện duy nhất ở phần phân tích chi tiết bên dưới.
Không suy diễn rằng ô bằng nhau tương ứng vốn hóa hoặc rằng mẫu là
toàn bộ cổ phiếu HOSE.

Liên kết cũ đến MA Participation chuyển sang trang phân tích lịch sử
để người dùng không gặp trang trống. Chức năng cốt lõi không đòi hỏi
có file lịch sử MA hoặc nguồn giá khác ngoài dữ liệu thu thập.

### Bản đồ nhiệt cổ phiếu và tra cứu ngay tại chỗ

Bản đồ nhiệt trang **Cổ phiếu** lấy đúng một bản tin stockInfo cuối cùng
của từng mã đã nhận, theo ngày và nhóm danh sách (toàn bộ VNINDEX,
VNINDEX ngoài VN30, hoặc VN30) đang chọn. Chỉ các mã có trường phần trăm
biến động hợp lệ và mã chứng khoán an toàn mới xuất hiện trên bản đồ.
Không suy luận rằng mã thiếu dữ liệu là không giao dịch.

Các mã được sắp theo **giá trị tuyệt đối** của phần trăm biến động
(giảm -6,98% đứng trước tăng +4,11%); không phải giá trị vốn hóa.
Bản đồ hiển thị **72 mã mỗi trang** và có thể chọn mọi trang để duyệt
đầy đủ tất cả mã hợp lệ trong mẫu, chứ không cắt mất các mã còn lại.
Ô màu bằng nhau, không thể hiện tỷ trọng chỉ số.

Bản đồ nhiệt **chỉ hiển thị và phân trang**, không có thêm danh sách
chọn mã hoặc nút mở phân tích trùng lặp. Muốn xem mã cụ thể, người
dùng nhập vào ô **Mã muốn tra cứu** trong khu vực **Tra cứu và phân tích
một mã cổ phiếu** nằm ngay bên dưới. Đây là ô nhập mã **duy nhất** trên
trang, hiển thị giá, thanh khoản, khối ngoại, biểu đồ và bối cảnh
VNINDEX/VN30 (SQL có tham số).
Liên kết `?page=stocks&symbol=FPT` từ Telegram hoặc người dùng vẫn
mở cùng khu vực phân tích đó. Không tự mở báo cáo của mã ngẫu nhiên
khi vừa vào trang. Các ô trên bản đồ nhiệt hiện chỉ có chức năng
trực quan hóa, không phải nút bấm chọn mã.

### Telegram: cảnh báo khác với bản tin sau phiên (27/11/2026)

Bot có hai loại thông báo, cùng dùng dữ liệu NEO đã lưu:

- **Cảnh báo lệch pha trong phiên:** thông báo đợt chỉ số/độ rộng
  đi ngược chiều theo điều kiện hệ thống đã có, dẫn tới nhật ký.
- **Bản tin sau phiên 15:15–16:00:** gửi một lần mỗi chỉ số/ngày,
  giải thích mục đích theo dõi độ rộng, diễn biến ở mốc cuối
  so với các mốc nguồn trong phiên và cách kiểm tra tiếp.
  Đây **không phải cảnh báo bất thường**.

Tỷ lệ mã tăng trung bình theo các bản tin không có nghĩa là tỷ lệ
cổ phiếu tăng liên tục cả ngày. Bot dùng cùng phân tích với website/PDF,
gợi ý /why, /alerts hoặc /chart để kiểm chứng thêm, không thay thế biểu đồ chi tiết
và không đưa ra khuyến nghị mua/bán. Bộ gửi định kỳ vẫn tuân theo
đăng ký nhận tin, ledger chống gửi trùng và timer cũ.
