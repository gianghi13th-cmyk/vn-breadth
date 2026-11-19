"""VN-Breadth: stand-alone, read-only dashboard for persisted NEO WebSocket data.

Run from project root:
  python -m streamlit run src/app/ws_dashboard.py --server.address 127.0.0.1 --server.port 8502

This file does NOT start, stop, or modify the WebSocket collector.
"""
from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "vn_breadth.db"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.analytics.ws_breadth_analysis import (intraday_alignment, multi_session_divergence,
    net_breadth, liquidity_change, session_is_well_covered, cumulative_ad_series)
from src.app.purple_theme import (
    setup_theme, render_header, render_feature_cards, render_footer, section_anchor,
)

STOCK_CONFIG = ROOT / "config" / "vn30_symbols.txt"


def configured_stocks():
    if not STOCK_CONFIG.is_file():
        return ["FPT", "HPG", "VPB"]
    return [line.partition("#")[0].strip() for line in STOCK_CONFIG.read_text(encoding="utf-8").splitlines()
            if line.partition("#")[0].strip()]


def daily_close_rows(index_code):
    return query("""
        WITH ranked AS (
          SELECT trading_date, index_code, minute_bucket, index_value,
                 advances, declines, no_change, total_value, index_percent_change,
                 MIN(minute_bucket) OVER (PARTITION BY trading_date, index_code) AS first_minute,
                 MAX(minute_bucket) OVER (PARTITION BY trading_date, index_code) AS last_minute,
                 COUNT(*) OVER (PARTITION BY trading_date, index_code) AS snapshot_count,
                 ROW_NUMBER() OVER (
                   PARTITION BY trading_date, index_code
                   ORDER BY source_ts DESC, minute_bucket DESC
                 ) AS rk
          FROM ws_index_snapshots
          WHERE index_code = ?
        )
        SELECT trading_date, minute_bucket, index_value, advances,
               declines, no_change, total_value, index_percent_change,
               first_minute, last_minute, snapshot_count
        FROM ranked WHERE rk=1 ORDER BY trading_date
    """, (index_code,))


st.set_page_config(
    page_title="VN-Breadth | Phân tích độ rộng", page_icon="💜",
    layout="wide", initial_sidebar_state="collapsed"
)
setup_theme()


def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Read from a read-only SQLite connection so dashboard cannot change DB."""
    if not DB_PATH.is_file():
        return pd.DataFrame()
    with closing(sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=15)) as con:
        con.execute("PRAGMA busy_timeout=10000")
        return pd.read_sql_query(sql, con, params=params)


def as_float(value):
    return None if value is None or pd.isna(value) else float(value)


def number(value, decimals: int = 2) -> str:
    value = as_float(value)
    return "N/A" if value is None else f"{value:,.{decimals}f}"


def plot_line(df: pd.DataFrame, column: str, label: str, unit: str):
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["plot_time"], y=df[column], name=label,
        mode="lines+markers", line={"width": 2.6, "color": "#6E2A91"},
        marker={"size": 4, "color": "#FF792D"}
    ))
    fig.update_layout(
        height=340, margin={"l": 12, "r": 12, "t": 18, "b": 12},
        xaxis_title="Giờ Việt Nam", yaxis_title=unit,
        hovermode="x unified", showlegend=False,
        plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", font={"color": "#4B2D61"},
        xaxis={"gridcolor": "#F0E7F4"}, yaxis={"gridcolor": "#F0E7F4"},
    )
    return fig


def plot_daily_line(df: pd.DataFrame, column: str, label: str, unit: str):
    """Categorical session dates: never display microsecond ticks for one-day data."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["trading_date"].astype(str), y=df[column],
        name=label, mode="lines+markers",
        line={"width": 2.6, "color": "#6E2A91"},
        marker={"size": 7, "color": "#FF792D"},
    ))
    fig.update_layout(
        height=315, margin={"l": 12, "r": 12, "t": 18, "b": 12},
        xaxis_title="Ngày giao dịch", yaxis_title=unit,
        hovermode="x unified", showlegend=False,
        plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", font={"color": "#4B2D61"},
        xaxis={"gridcolor": "#F0E7F4"}, yaxis={"gridcolor": "#F0E7F4"},
    )
    fig.update_xaxes(type="category")
    return fig


@st.fragment(run_every="30s")
def dashboard():
    render_header()
    render_feature_cards()
    st.caption(
        "Nguồn: VPBankS NEO Market Stream → Avro → SQLite. "
        "Dữ liệu trên trang tự làm mới mỗi 30 giây khi trang đang mở; "
        "mỗi ngày chỉ có dữ liệu thực tế đã lưu, không mô phỏng số liệu."
    )
    if not DB_PATH.is_file():
        st.error(f"Chưa thấy SQLite tại: {DB_PATH}")
        return

    try:
        daily = query("""
            SELECT trading_date, COUNT(DISTINCT index_code) AS indices,
                   COUNT(*) AS snapshots,
                   MIN(minute_bucket) AS first_minute,
                   MAX(minute_bucket) AS last_minute
            FROM ws_index_snapshots
            GROUP BY trading_date
            ORDER BY trading_date DESC
        """)
    except sqlite3.Error as exc:
        st.error(f"Không đọc được bảng ws_index_snapshots: {exc}")
        return

    if daily.empty:
        st.info("Collector chưa lưu dữ liệu chỉ số. Kiểm tra nhật ký dịch vụ WebSocket.")
        return

    dates = daily["trading_date"].tolist()
    days_both = int((daily["indices"] >= 2).sum())
    # Heuristic quality check, NOT a guarantee that every minute was collected.
    def appears_well_covered(row):
        first, last = str(row["first_minute"])[11:16], str(row["last_minute"])[11:16]
        return row["indices"] >= 2 and first <= "09:30" and last >= "14:45" and row["snapshots"] >= 280
    daily["coverage_proxy"] = daily.apply(appears_well_covered, axis=1)
    n_covered = int(daily["coverage_proxy"].sum())
    st.caption(
        f"**{len(dates)} ngày có dữ liệu**, **{days_both} ngày có đủ hai chỉ số**, "
        f"**{n_covered} ngày đạt tiêu chí bao phủ gần trọn phiên (ước lượng)**. "
        "Mục tiêu nghiên cứu: >=5 phiên, ưu tiên >=10 phiên. "
        "Không đánh đồng số bản ghi với số phiên; phiên thiếu dữ liệu được đánh dấu."
    )
    section_anchor("vn-chat-luong", "CHẤT LƯỢNG DỮ LIỆU")
    with st.expander("Chất lượng dữ liệu theo phiên", expanded=(n_covered == 0)):
        coverage = daily[["trading_date", "indices", "snapshots", "first_minute", "last_minute", "coverage_proxy"]].copy()
        coverage["coverage_proxy"] = coverage["coverage_proxy"].map({True: "Ước lượng đủ", False: "Chưa đủ / cần rà soát"})
        st.dataframe(coverage.rename(columns={"trading_date":"Ngày", "indices":"Số chỉ số", "snapshots":"Snapshots", "first_minute":"Đầu", "last_minute":"Cuối", "coverage_proxy":"Độ phủ"}),
                     hide_index=True, width="stretch")
        st.caption("Tiêu chí nội bộ: đủ hai chỉ số, mốc đầu <=09:30, mốc cuối >=14:45, >=280 snapshots tổng. "
                   "Đây chỉ là kiểm tra sơ bộ, chưa thay thế kiểm tra lỗ hổng thời gian và độ đúng của dữ liệu.")

    left, right = st.columns(2)
    with left:
        chosen_date = st.selectbox("Ngày giao dịch", dates, key="ws_date")
    with right:
        chosen_index = st.selectbox(
            "Chỉ số", ["VNINDEX", "VN30"], key="ws_index"
        )

    try:
        df = query("""
            SELECT trading_date, index_code, minute_bucket, source_ts,
                   received_at, index_value, index_change,
                   index_percent_change, advances, declines, no_change,
                   total_volume, total_value, market_status
            FROM ws_index_snapshots
            WHERE trading_date = ? AND index_code = ?
            ORDER BY minute_bucket
        """, (chosen_date, chosen_index))
    except sqlite3.Error as exc:
        st.error(f"Không đọc được dữ liệu chỉ số: {exc}")
        return

    if df.empty:
        st.warning(f"Không có bản ghi {chosen_index} cho ngày {chosen_date}.")
        return

    numeric_fields = [
        "index_value", "index_change", "index_percent_change",
        "advances", "declines", "no_change", "total_volume", "total_value"
    ]
    for field in numeric_fields:
        df[field] = pd.to_numeric(df[field], errors="coerce")
    df["plot_time"] = pd.to_datetime(df["minute_bucket"], errors="coerce", utc=True)
    df["plot_time"] = df["plot_time"].dt.tz_convert(TZ)
    if df["plot_time"].isna().all():
        st.error("Không đọc được định dạng minute_bucket; cần kiểm tra dữ liệu thời gian.")
        return

    denominator = df["advances"] + df["declines"]
    df["breadth_ratio"] = (df["advances"] / denominator.where(denominator != 0)) * 100
    df["ad_difference"] = df["advances"] - df["declines"]
    df["net_breadth"] = df.apply(
        lambda r: net_breadth(r["advances"], r["declines"], r["no_change"]), axis=1
    )
    df = df.sort_values("plot_time")
    last = df.iloc[-1]

    section_anchor("vn-tong-quan", "TỔNG QUAN THỊ TRƯỜNG")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Điểm chỉ số", number(last["index_value"]))
    k2.metric("Biến động so với tham chiếu", "N/A" if pd.isna(last["index_percent_change"]) else f'{last["index_percent_change"]:+.2f}%')
    k3.metric("Breadth Ratio", "N/A" if pd.isna(last["breadth_ratio"]) else f'{last["breadth_ratio"]:.1f}%')
    k4.metric("A − D", "N/A" if pd.isna(last["ad_difference"]) else f'{int(last["ad_difference"]):+,d}')

    st.metric("Net Breadth (%)", "N/A" if pd.isna(last["net_breadth"]) else f'{last["net_breadth"]:+.2f}%')
    st.caption("Net Breadth = (mã tăng − mã giảm) / (mã tăng + mã giảm + mã đứng giá) × 100%.")
    st.caption(
        f"Nguồn {chosen_index}: {last['source_ts']} | "
        f"Collector nhận: {last['received_at']} | "
        f"Số snapshot đang xem: {len(df)}"
    )
    alignment, reason = intraday_alignment(last["index_percent_change"], last["advances"], last["declines"])
    if alignment == "lech_pha":
        st.warning("**Cảnh báo lệch pha tại thời điểm quan sát:** " + reason)
    else:
        st.info("**Đối chiếu tại thời điểm quan sát:** " + reason)
    st.caption("Lệch pha tức thời so sánh biến động so với tham chiếu và A−D; không phải tín hiệu mua/bán.")
    try:
        latest_src = datetime.fromisoformat(str(last["source_ts"]))
        if latest_src.tzinfo is None:
            latest_src = latest_src.replace(tzinfo=TZ)
        elapsed = (datetime.now(TZ) - latest_src.astimezone(TZ)).total_seconds() / 60
        is_today = chosen_date == datetime.now(TZ).date().isoformat()
        clock_now = datetime.now(TZ)
        is_market_hours = clock_now.weekday() < 5 and 9 <= clock_now.hour < 15
        if is_today and is_market_hours and elapsed > 10:
            st.warning(f"Dữ liệu nguồn có thể đã cũ: lần cuối ~{elapsed:.0f} phút trước.")
    except (ValueError, TypeError):
        pass

    section_anchor("vn-du-lieu", "DỮ LIỆU THEO THỜI GIAN")
    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.subheader("Diễn biến điểm chỉ số")
        st.plotly_chart(plot_line(df, "index_value", "Điểm", "Điểm"), width="stretch")
    with chart_right:
        st.subheader("Breadth Ratio theo thời gian")
        st.plotly_chart(plot_line(df, "breadth_ratio", "Breadth Ratio", "%"), width="stretch")
    with st.expander("Biểu đồ Net Breadth theo phút"):
        st.plotly_chart(plot_line(df, "net_breadth", "Net Breadth", "%"), width="stretch")

    section_anchor("vn-lich-su", "LỊCH SỬ 5–10 PHIÊN")
    st.subheader("Độ rộng theo ngày và phân kỳ qua nhiều phiên")
    try:
        hist = daily_close_rows(chosen_index)
        if not hist.empty:
            # Do not leak observations after the date selected by the user.
            hist = hist.loc[hist["trading_date"] <= chosen_date].copy()
            for col in ["index_value", "advances", "declines", "no_change", "total_value"]:
                hist[col] = pd.to_numeric(hist[col], errors="coerce")
            hist["complete_session"] = hist.apply(
                lambda r: session_is_well_covered(r.to_dict()), axis=1
            )
            denom = (hist["advances"] + hist["declines"]).replace(0, float("nan"))
            hist["breadth_ratio"] = 100 * hist["advances"] / denom
            hist = hist.dropna(subset=["index_value", "breadth_ratio"])
            complete_hist = hist.loc[hist["complete_session"]].copy()
            session_points = complete_hist[["trading_date", "index_value", "breadth_ratio"]].to_dict("records")
            analysis = multi_session_divergence(session_points, min_sessions=5)
            if analysis["status"] == "chua_du_phien":
                st.info(f"Đang thu thập: {analysis['sessions']}/5 phiên cho phân tích xu hướng 5 phiên. "
                        "Không suy đoán phân kỳ dài hạn khi chưa đủ dữ liệu.")
            elif analysis["status"] == "phan_ky_diem_dau_cuoi":
                st.warning("**Khác hướng giữa hai đầu 5 phiên:** " + analysis["message"])
            else:
                st.info("**So sánh hai đầu 5 phiên:** " + analysis["message"])
            st.caption("Phân kỳ nhiều phiên chỉ dùng các ngày đạt tiêu chí độ phủ sơ bộ (mốc đầu ≤09:30, mốc cuối ≥14:45, ≥140 snapshot/chỉ số). "
                       "Đây không phải xác nhận dữ liệu hoàn hảo.")
            st.caption("Phân kỳ nhiều phiên hiện là phép so sánh thay đổi giữa phiên đầu và cuối trong cửa sổ 5 phiên có dữ liệu; "
                       "không phải kiểm định thống kê hay dự báo. Nếu dữ liệu ngày bị thiếu, cần xem bảng chất lượng phiên phía trên.")
            if len(hist) >= 2:
                hleft, hright = st.columns(2)
                with hleft:
                    st.plotly_chart(
                        plot_daily_line(hist, "index_value", "Điểm cuối quan sát", "Điểm"),
                        width="stretch"
                    )
                with hright:
                    st.plotly_chart(
                        plot_daily_line(hist, "breadth_ratio", "Breadth Ratio cuối quan sát", "%"),
                        width="stretch"
                    )
            else:
                st.info("Mới có 1 ngày dữ liệu: chưa đủ ít nhất 2 ngày để vẽ xu hướng nhiều phiên.")
            section_anchor("vn-chi-bao", "CHỈ BÁO TÀI CHÍNH")
            st.subheader("Chỉ báo tài chính mở rộng (phiên đủ độ phủ)")
            series = cumulative_ad_series(complete_hist.to_dict("records"), max_sessions=10)
            if series:
                ad_hist = pd.DataFrame(series)
                st.metric("A/D Line tích lũy (10 phiên gần nhất đủ độ phủ)",
                          f'{int(ad_hist.iloc[-1]["ad_line"]):+,d}')
                if len(ad_hist) >= 2:
                    st.plotly_chart(
                        plot_line(ad_hist.assign(plot_time=ad_hist["trading_date"]),
                                  "ad_line", "A/D Line", "Số mã tích lũy"),
                        width="stretch"
                    )
                else:
                    st.info("Cần từ 2 phiên đủ độ phủ để vẽ A/D Line theo thời gian.")
                st.caption("A/D Line cộng (mã tăng − mã giảm) tại quan sát cuối của mỗi phiên đủ độ phủ; "
                           "đặt gốc bằng 0 trước phiên đầu trong tối đa 10 phiên đang giữ.")
            else:
                st.info("A/D Line: chưa có phiên đạt độ phủ sơ bộ.")
            if len(complete_hist) >= 2:
                current, previous = complete_hist.iloc[-1], complete_hist.iloc[-2]
                lc = liquidity_change(current["total_value"], previous["total_value"])
                st.metric("Biến động giá trị giao dịch so với phiên trước",
                          "N/A" if lc is None else f"{lc:+.2f}%")
                st.caption(f"So sánh hai quan sát cuối của phiên đủ độ phủ "
                           f'{previous["trading_date"]} và {current["trading_date"]}; '
                           "không so dữ liệu giữa phiên với cuối phiên.")
            else:
                st.info("Biến động thanh khoản: cần 2 phiên đủ độ phủ có giá trị giao dịch hợp lệ.")
            with st.expander("Bảng tổng hợp cuối quan sát theo ngày"):
                st.dataframe(hist.rename(columns={"trading_date":"Ngày", "minute_bucket":"Phút nguồn", "index_value":"Điểm", "advances":"Tăng", "declines":"Giảm", "breadth_ratio":"Breadth Ratio (%)", "complete_session":"Đạt độ phủ sơ bộ"}), hide_index=True, width="stretch")
    except (sqlite3.Error, ValueError) as exc:
        st.warning(f"Không dựng được biểu đồ lịch sử: {exc}")

    section_anchor("vn-do-rong", "ĐỘ RỘNG THỊ TRƯỜNG")
    st.subheader("Số mã tăng, giảm và đứng giá")
    counts = go.Figure()
    for field, name in (("advances", "Tăng"), ("declines", "Giảm"), ("no_change", "Đứng giá")):
        palette = {"advances": "#7D43A1", "declines": "#D64E64", "no_change": "#FF9B52"}
        counts.add_trace(go.Bar(x=df["plot_time"], y=df[field], name=name,
                                marker_color=palette[field]))
    counts.update_layout(
        height=330, barmode="group", hovermode="x unified",
        margin={"l": 12, "r": 12, "t": 18, "b": 12},
        xaxis_title="Giờ Việt Nam", yaxis_title="Số mã",
        plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", font={"color": "#4B2D61"},
        xaxis={"gridcolor": "#F0E7F4"}, yaxis={"gridcolor": "#F0E7F4"}
    )
    st.plotly_chart(counts, width="stretch")
    st.caption("Công thức: Breadth Ratio = A / (A + D) × 100%; A − D = số mã tăng − số mã giảm. Mã đứng giá không nằm trong mẫu số.")

    section_anchor("vn-thanh-khoan", "THANH KHOẢN & DỮ LIỆU GỐC")
    st.subheader("Thanh khoản và dữ liệu gốc")
    tv = as_float(last["total_value"])
    st.metric("Giá trị giao dịch tích lũy", "N/A" if tv is None else f"{tv / 1e9:,.2f} tỷ đồng")
    shown = df[["minute_bucket", "index_value", "index_percent_change",
                "advances", "declines", "no_change", "breadth_ratio",
                "total_volume", "total_value", "source_ts"]].copy()
    shown = shown.rename(columns={
        "minute_bucket": "Phút", "index_value": "Điểm", "index_percent_change": "% thay đổi",
        "advances": "Tăng", "declines": "Giảm", "no_change": "Đứng giá",
        "breadth_ratio": "Breadth Ratio (%)", "total_volume": "KL giao dịch",
        "total_value": "GT giao dịch (đồng)", "source_ts": "Thời gian nguồn"
    })
    st.dataframe(shown.iloc[::-1], hide_index=True, width="stretch")

    section_anchor("vn-co-phieu", "CỔ PHIẾU THEO RỔ CHỈ SỐ")
    st.subheader("Cổ phiếu thuộc VNINDEX / VN30 theo WebSocket")
    st.caption("Nguồn danh sách: NEO /stock/stockDetailByIndex. Mã VN30 là nhóm con của VNINDEX; một mã chỉ subscribe một lần.")
    try:
        # A dated membership snapshot lets us distinguish today's verified list
        # from a stale cached list or a static pilot watchlist.
        try:
            groups = query("""
                SELECT symbol, in_vnindex, in_vn30, as_of_date, source
                FROM ws_universe_membership
                WHERE as_of_date = (
                    SELECT MAX(as_of_date) FROM ws_universe_membership WHERE as_of_date <= ?
                ) ORDER BY symbol
            """, (chosen_date,))
        except sqlite3.Error:
            groups = pd.DataFrame()

        if chosen_index == "VN30":
            group_choice = "Riêng VN30"
            st.caption("Bảng cổ phiếu đang lọc tự động theo **VN30**.")
        else:
            group_choice = st.selectbox(
                "Nhóm cổ phiếu",
                ["Toàn bộ VNINDEX", "VNINDEX ngoài VN30"],
                key="ws_stock_group_vnindex"
            )
        known = not groups.empty
        selected_symbols = None
        universe_day = None
        source = "Không rõ"
        if known:
            universe_day = str(groups.iloc[0]["as_of_date"])
            source = str(groups.iloc[0]["source"])
            if group_choice == "Riêng VN30":
                selected_symbols = set(groups.loc[groups["in_vn30"] == 1,"symbol"].astype(str))
            elif group_choice == "VNINDEX ngoài VN30":
                selected_symbols = set(groups.loc[(groups["in_vnindex"] == 1) & (groups["in_vn30"] == 0),"symbol"].astype(str))
            else:
                selected_symbols = set(groups.loc[groups["in_vnindex"] == 1,"symbol"].astype(str))
            if universe_day != chosen_date:
                st.warning(f"Danh sách thành phần gần nhất từ {universe_day}, không phải ngày {chosen_date}; số lượng chỉ mang tính tham khảo.")
            else:
                st.caption(f"Danh sách thành phần đã lưu ngày {universe_day} | Nguồn: {source}")
        else:
            st.warning("Chưa có danh sách thành phần đầy đủ được xác minh. Bảng bên dưới chỉ gồm các mã WebSocket đã ghi, KHÔNG phải toàn bộ VNINDEX/VN30.")

        stocks = query("""
            WITH ranked AS (
              SELECT symbol, received_at, close_price, percent_price_change,
                     total_trading_volume, foreign_net_value,
                     ROW_NUMBER() OVER (
                       PARTITION BY symbol ORDER BY received_at DESC, minute_bucket DESC
                     ) AS rk
              FROM ws_stock_snapshots WHERE observed_date = ?
            )
            SELECT symbol, received_at, close_price, percent_price_change,
                   total_trading_volume, foreign_net_value
            FROM ranked WHERE rk=1 ORDER BY symbol
        """, (chosen_date,))
        if selected_symbols is not None and not stocks.empty:
            stocks = stocks[stocks["symbol"].isin(selected_symbols)].copy()
        expected_count = len(selected_symbols) if selected_symbols is not None else None
        if expected_count:
            st.metric("Số mã có dữ liệu / danh sách thành phần", f"{len(stocks):,} / {expected_count:,}")
            if len(stocks) < expected_count:
                st.info("Một số mã chưa phát bản tin hoặc không được cấp dữ liệu; đây không phải bằng chứng đã thu đủ toàn rổ.")
        elif known:
            st.metric("Số mã có dữ liệu", len(stocks))
        else:
            st.metric("Số mã đang có bản ghi", len(stocks))
        pdf_stock_rows = stocks.to_dict('records') if not stocks.empty else []
        if stocks.empty:
            st.info("Chưa có bản ghi cổ phiếu thuộc nhóm lọc trong ngày.")
        else:
            stocks["percent_price_change"] = pd.to_numeric(stocks["percent_price_change"], errors="coerce")
            stocks["foreign_net_value"] = pd.to_numeric(stocks["foreign_net_value"], errors="coerce")
            rank = st.radio("Sắp xếp bảng cổ phiếu", ["Theo mã", "% thay đổi", "Giá trị ròng NĐTNN"], horizontal=True)
            if rank == "% thay đổi":
                stocks = stocks.sort_values("percent_price_change", ascending=False)
            elif rank == "Giá trị ròng NĐTNN":
                stocks = stocks.sort_values("foreign_net_value", ascending=False)
            stocks_shown = stocks.rename(columns={
                "symbol": "Mã", "received_at": "Lần nhận cuối",
                "close_price": "Giá", "percent_price_change": "% thay đổi",
                "total_trading_volume": "Tổng KL", "foreign_net_value": "GT ròng NĐTNN (đồng)"
            })
            st.dataframe(stocks_shown, hide_index=True, width="stretch")
            st.download_button("Xuất bảng cổ phiếu CSV", data=stocks_shown.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"vn_breadth_{group_choice}_{chosen_date}.csv", mime="text/csv")

        section_anchor("vn-pdf", "TẢI BÁO CÁO")
        st.subheader("Xuất báo cáo phân tích PDF")
        st.caption(
            "Chọn xuất toàn bộ hoặc theo từng phần. Báo cáo lấy dữ liệu SQLite "
            "của ngày/chỉ số/nhóm cổ phiếu đang chọn và ghi rõ các giới hạn chất lượng."
        )
        report_options = {
            "Báo cáo tổng hợp (toàn bộ)": "full",
            "1. Tổng quan thị trường và cảnh báo": "overview",
            "2. Chỉ báo tài chính và độ rộng": "indicators",
            "3. Lịch sử 5–10 phiên": "history",
            "4. Cổ phiếu và chất lượng dữ liệu": "stocks",
        }
        report_label = st.selectbox(
            "Nội dung PDF cần xuất",
            list(report_options), key="ws_report_section"
        )
        report_section = report_options[report_label]
        if report_section in ("history", "indicators"):
            st.caption(
                "Phân tích nhiều phiên chỉ dùng ngày đạt độ phủ thời gian sơ bộ. "
                "Nếu chưa đủ phiên, PDF sẽ giải thích thay vì tạo kết luận giả."
            )
        from src.reports.pdf_sections import build_section_pdf
        report_history_df = daily_close_rows(chosen_index)
        report_history = report_history_df.loc[
            report_history_df["trading_date"] <= chosen_date
        ].to_dict("records") if not report_history_df.empty else []
        catalog_info = {"expected": expected_count, "as_of": universe_day, "source": source}
        pdf_bytes = build_section_pdf(
            section=report_section,
            index_code=chosen_index, trading_date=chosen_date,
            index_rows=df.to_dict("records"), history_rows=report_history,
            stock_rows=pdf_stock_rows, membership=catalog_info
        )
        st.download_button(
            "📄 Tải PDF: " + report_label,
            data=pdf_bytes,
            file_name=f"VN_Breadth_{chosen_index}_{chosen_date}_{report_section}.pdf",
            mime="application/pdf",
            key=f"ws_pdf_{chosen_date}_{chosen_index}_{group_choice}_{report_section}"
        )
    except (sqlite3.Error, ValueError, RuntimeError, ImportError, OSError) as exc:
        st.error(f"Không chuẩn bị được bảng cổ phiếu / báo cáo PDF: {exc}")

    st.caption(
        "Chỉ phục vụ nghiên cứu học thuật, không phải khuyến nghị đầu tư. "
        "Các ngày thiếu giờ đầu/cuối được đánh dấu; 10-11h sáng không đồng nghĩa dữ liệu đóng cửa. "
        "StockInfo dùng thời điểm máy nhận vì feed chưa cung cấp giờ nguồn."
    )
    render_footer()


dashboard()
