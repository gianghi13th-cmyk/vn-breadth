"""VN-Breadth: stand-alone, read-only dashboard for persisted NEO WebSocket data.

Run from project root:
  python -m streamlit run src/app/ws_dashboard.py --server.address 127.0.0.1 --server.port 8502

This file does NOT start, stop, or modify the WebSocket collector.
"""
from __future__ import annotations

import hashlib
import json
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
    setup_theme, render_header, render_home_hero, render_home_intro,
    render_feature_cards, render_page_intro, render_support_page, render_footer,
    normalise_theme, PAGES, VALID_PAGES,
)
from src.app.ws_advanced_pages import (
    render_market_insight, render_timeline, render_stock_distribution,
    render_quality_hub, render_comparison, render_event_validation,
)
from src.analytics.ws_product_features import market_minutes, line_points
from src.analytics.ws_deep_analysis import DIVERGENT, STATE_NAMES, market_state
from src.analytics.ws_realtime_status import source_freshness, source_age_label
from src.analytics.ws_coverage_sql import DAILY_COVERAGE_SQL
from src.app.ws_product_pages import (
    render_health_card, render_investigation, render_news_page,
)
from src.app.ws_home_snapshot import render_home_snapshot
from src.app.telegram_page import render_telegram_page, render_telegram_teaser
from src.app.ws_stock_lookup import render_stock_lookup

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
setup_theme(normalise_theme(st.query_params.get("theme", "light")))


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
    return ("N/A" if value is None else
            f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", "."))


def report_evidence_signature(*row_sets):
    """Detect in-place revisions to PDF inputs without regenerating the PDF.

    Snapshot counts and last index source time alone miss updated stock prices,
    VN30 source rows, historical market data, and corrected prior minutes. Hash
    only the already-fetched report inputs: no SQLite writes or new API calls.
    Small streaming chunks avoid constructing an additional giant JSON string.
    """
    digest = hashlib.blake2b(digest_size=16)
    for position, rows in enumerate(row_sets):
        digest.update(f"DATASET:{position};ROWS:{len(rows)};".encode("ascii"))
        for row in rows:
            digest.update(json.dumps(
                row, sort_keys=True, ensure_ascii=False,
                default=str, separators=(",", ":"),
            ).encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()


def chart_theme() -> dict:
    """Theme-aware Plotly colors (keeps charts legible in Light and Dark)."""
    if normalise_theme(st.query_params.get("theme", "light")) == "dark":
        return {
            "paper": "#281936", "grid": "#4B365C", "text": "#F0E2F6",
            "line": "#D8A7FF", "marker": "#FFB17E",
            "hover": "#38244B", "menu": "#38244B", "stroke": "#694C7B",
        }
    return {
        "paper": "#FFFFFF", "grid": "#F0E7F4", "text": "#4B2D61",
        "line": "#6E2A91", "marker": "#FF792D",
        "hover": "#F9F0FD", "menu": "#F4ECF8", "stroke": "#E4D4EA",
    }


def plot_line(df: pd.DataFrame, column: str, label: str, unit: str):
    palette = chart_theme()
    fig = go.Figure()
    # Plot the same qualified source minutes as the timeline/PDF. No new API
    # fetch or write is needed; old SQLite sessions work without migration.
    points = market_minutes(df.to_dict("records"))
    xs, ys = line_points(points, column)
    show_divergence = column in ("index_value", "breadth_ratio")
    markers = {"size": 4, "color": palette["marker"]}
    hovertext = None
    colors = sizes = symbols = None
    if show_divergence:
        colors, sizes, symbols, hovertext = [], [], [], []
        observed = iter(points)
        for stamp, value in zip(xs, ys):
            if stamp is None:
                # Inserted source gap: keep all point metadata aligned with the
                # Plotly x/y arrays, including playback frames.
                colors.append(palette["marker"])
                sizes.append(4)
                symbols.append("circle")
                hovertext.append("")
                continue
            row = next(observed)
            state = market_state(row)
            highlighted = state in DIVERGENT and value is not None
            colors.append(
                "#FF853A" if highlighted and state == "up_divergent" else
                "#E4B14B" if highlighted else palette["marker"]
            )
            sizes.append(10 if highlighted else 4)
            symbols.append(
                "diamond" if highlighted and state == "up_divergent" else
                "square" if highlighted else "circle"
            )
            if highlighted:
                advances, declines = int(row["advances"]), int(row["declines"])
                hovertext.append(
                    f"{STATE_NAMES[state]} · mốc quan sát (không phải lịch sử gửi cảnh báo)"
                    f"<br>Mã tăng/giảm: {advances}/{declines}; "
                    f"A−D: {advances - declines:+d} mã"
                )
            else:
                hovertext.append(STATE_NAMES[state])
        markers = {
            "size": sizes, "color": colors, "symbol": symbols,
            "line": {"color": palette["paper"], "width": 1},
        }
    trace_settings = (
        {"text": hovertext,
         "hovertemplate": "%{x|%H:%M} · %{y:.2f} " + unit
                          + "<br>%{text}<extra></extra>"}
        if show_divergence else {}
    )
    fig.add_trace(go.Scatter(
        x=xs, y=ys, name=label, connectgaps=False,
        mode="lines+markers", line={"width": 2.7, "color": palette["line"]},
        marker=markers, **trace_settings,
    ))
    fig.update_layout(
        height=340, margin={"l": 12, "r": 12, "t": 18, "b": 12},
        xaxis_title="Giờ Việt Nam", yaxis_title=unit,
        hovermode="x unified", showlegend=False,
        plot_bgcolor=palette["paper"], paper_bgcolor=palette["paper"],
        font={"color": palette["text"], "family": "Montserrat, Segoe UI, sans-serif"},
        hoverlabel={"bgcolor": palette["hover"], "font": {"color": palette["text"]}},
        xaxis={"gridcolor": palette["grid"], "showspikes": True,
               "spikecolor": palette["marker"], "spikemode": "across"},
        yaxis={"gridcolor": palette["grid"]},
    )
    if column == "breadth_ratio":
        fig.update_yaxes(range=[0, 100])
    return add_chart_playback(
        fig, xs, ys, marker_colors=colors, marker_sizes=sizes,
        marker_symbols=symbols, hovertexts=hovertext,
    )


def plot_daily_line(df: pd.DataFrame, column: str, label: str, unit: str):
    """Categorical session dates: never display microsecond ticks for one-day data."""
    palette = chart_theme()
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["trading_date"].astype(str), y=df[column],
        name=label, mode="lines+markers",
        line={"width": 2.7, "color": palette["line"]},
        marker={"size": 7, "color": palette["marker"]},
    ))
    fig.update_layout(
        height=315, margin={"l": 12, "r": 12, "t": 18, "b": 12},
        xaxis_title="Ngày giao dịch", yaxis_title=unit,
        hovermode="x unified", showlegend=False,
        plot_bgcolor=palette["paper"], paper_bgcolor=palette["paper"],
        font={"color": palette["text"], "family": "Montserrat, Segoe UI, sans-serif"},
        hoverlabel={"bgcolor": palette["hover"], "font": {"color": palette["text"]}},
        xaxis={"gridcolor": palette["grid"], "showspikes": True,
               "spikecolor": palette["marker"], "spikemode": "across"},
        yaxis={"gridcolor": palette["grid"]},
    )
    fig.update_xaxes(type="category")
    return add_chart_playback(fig, df["trading_date"].astype(str), df[column])


def add_chart_playback(
    fig: go.Figure, x_values, y_values, max_frames: int = 26, *,
    marker_colors=None, marker_sizes=None, marker_symbols=None, hovertexts=None,
):
    """Reveal only real observed points, including any divergence annotations.

    All metadata must be sliced with the source x/y values in each frame:
    a signal detected later in the day must NOT appear ahead of playback.
    At most 26 frames keeps the browser payload bounded.
    """
    xs, ys = list(x_values), list(y_values)
    n = min(len(xs), len(ys))
    if n < 3:
        return fig
    annotated = marker_colors is not None
    if annotated and not all(
        arr is not None and len(arr) == len(xs)
        for arr in (marker_colors, marker_sizes, marker_symbols, hovertexts)
    ):
        raise ValueError("Marker annotations must align with each source x/y position")
    frame_ends = sorted({max(1, round(n * step / min(max_frames, n)))
                         for step in range(1, min(max_frames, n) + 1)})
    frames = []
    for end in frame_ends:
        marker_data = (
            {"marker": {"color": marker_colors[:end],
                        "size": marker_sizes[:end],
                        "symbol": marker_symbols[:end]},
             "text": hovertexts[:end]}
            if annotated else {}
        )
        frames.append(go.Frame(
            name=f"t-{end}",
            data=[go.Scatter(x=xs[:end], y=ys[:end], **marker_data)],
            traces=[0],
        ))
    fig.frames = frames
    palette = chart_theme()
    fig.update_layout(
        margin={"l": 12, "r": 12, "t": 68, "b": 12},
        updatemenus=[dict(
            type="buttons", direction="left",
            x=1, xanchor="right", y=1.17, yanchor="top",
            bgcolor=palette["menu"], bordercolor=palette["stroke"],
            font={"color": palette["text"], "size": 11},
            showactive=False,
            buttons=[
                dict(label="Phát diễn biến", method="animate",
                     args=[None, dict(frame=dict(duration=90, redraw=False),
                                      transition=dict(duration=0),
                                      fromcurrent=False, mode="immediate")]),
                dict(label="Dừng", method="animate",
                     args=[[None], dict(frame=dict(duration=0, redraw=False),
                                        transition=dict(duration=0), mode="immediate")]),
            ],
        )],
    )
    return fig


def render_source_update_status(last, chosen_date, chosen_index):
    """Show actual stored-source freshness, never fake a socket heartbeat."""
    now = datetime.now(TZ)
    result = source_freshness(last,now)
    if result["source"] is None:
        st.warning("Chưa xác định được giờ nguồn của dữ liệu gần nhất.")
        return
    if chosen_date != now.date().isoformat():
        st.caption(
            f"🗓 Đang xem phiên lịch sử {chosen_date} của {chosen_index}. "
            f"Bản tin cuối trong mẫu: {result['source_label']}. "
            "Không phải giá realtime của ngày hiện tại."
        )
        return
    message = (
        f"**{chosen_index} — {result['title']}** · "
        f"Bản tin nguồn {result['source_label']} "
        f"({source_age_label(result)}). "
        + result["detail"]
    )
    if result["state"] == "fresh":
        st.success(message)
    elif result["state"] in ("stale","invalid","missing"):
        st.warning(message)
    else:
        st.info(message)
    st.caption(
        "Luồng thiết kế: NEO WebSocket → bộ thu thập → SQLite (~10 giây/lần) "
        "→ web tự làm mới (~30 giây/lần). Đây là độ mới của dữ liệu lưu, "
        "không xác nhận WebSocket đang kết nối. "
        "Kiểm tra tiến trình trên VPS: vn-breadth-ws.service."
    )


def render_overview(df: pd.DataFrame, last, chosen_date: str, chosen_index: str):
    st.subheader("Tóm tắt phiên được chọn")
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
        f"Số phút nguồn trong khung quan sát: {len(df)}"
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

    st.caption("Tất cả chỉ số phản ánh lần quan sát cuối của ngày được chọn; không mặc định là giá đóng cửa nếu phiên thiếu dữ liệu.")
    render_market_insight(df, last,
                          normalise_theme(st.query_params.get("theme", "light")))
    render_health_card(df)


def render_market(df: pd.DataFrame, last):
    st.subheader("Biểu đồ trong phiên")
    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.subheader("Diễn biến điểm chỉ số")
        st.plotly_chart(plot_line(df, "index_value", "Điểm", "Điểm"), width="stretch")
    with chart_right:
        st.subheader("Breadth Ratio theo thời gian")
        st.plotly_chart(plot_line(df, "breadth_ratio", "Breadth Ratio", "%"), width="stretch")
    with st.expander("Biểu đồ Net Breadth theo phút"):
        st.plotly_chart(plot_line(df, "net_breadth", "Net Breadth", "%"), width="stretch")

    st.caption(
        "Dấu ◆ màu cam: chỉ số tăng nhưng số mã giảm nhiều hơn; "
        "dấu ■ màu vàng: chỉ số giảm nhưng số mã tăng nhiều hơn. "
        "Di chuột vào dấu để xem A−D và số mã tăng/giảm. "
        "Mỗi dấu là một mốc nguồn có dữ liệu, kể cả mốc đơn lẻ; "
        "KHÔNG đồng nghĩa Telegram đã gửi cảnh báo (cần ít nhất 2 mốc liên tiếp). "
        "Đường biểu đồ ngắt qua nghỉ trưa hoặc khoảng thiếu trên 5 phút."
    )
    st.caption("Tương tác: rê chuột để đọc mốc nguồn, kéo để phóng to; "
               "Phát diễn biến chỉ lần lượt hiện các quan sát đã lưu.")

    st.subheader("Số mã tăng, giảm và đứng giá")
    counts = go.Figure()
    for field, name in (("advances", "Tăng"), ("declines", "Giảm"), ("no_change", "Đứng giá")):
        palette = {"advances": "#7D43A1", "declines": "#D64E64", "no_change": "#FF9B52"}
        counts.add_trace(go.Bar(x=df["plot_time"], y=df[field], name=name,
                                marker_color=palette[field]))
    palette = chart_theme()
    counts.update_layout(
        height=330, barmode="group", hovermode="x unified",
        margin={"l": 12, "r": 12, "t": 18, "b": 12},
        xaxis_title="Giờ Việt Nam", yaxis_title="Số mã",
        plot_bgcolor=palette["paper"], paper_bgcolor=palette["paper"],
        font={"color": palette["text"]},
        hoverlabel={"bgcolor": palette["hover"], "font": {"color": palette["text"]}},
        xaxis={"gridcolor": palette["grid"]}, yaxis={"gridcolor": palette["grid"]}
    )
    st.plotly_chart(counts, width="stretch")
    st.caption("Công thức: Breadth Ratio = A / (A + D) × 100%; A − D = số mã tăng − số mã giảm. Mã đứng giá không nằm trong mẫu số.")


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
    render_timeline(df, normalise_theme(st.query_params.get("theme", "light")))



def render_history_or_indicators(df: pd.DataFrame, last, chosen_index: str,
                                 chosen_date: str, page: str):
    if page == "indicators":
        k1, k2, k3 = st.columns(3)
        k1.metric("Breadth Ratio (%)", "N/A" if pd.isna(last["breadth_ratio"]) else f'{last["breadth_ratio"]:.2f}%')
        k2.metric("Net Breadth (%)", "N/A" if pd.isna(last["net_breadth"]) else f'{last["net_breadth"]:+.2f}%')
        k3.metric("Chênh lệch số mã A − D", "N/A" if pd.isna(last["ad_difference"]) else f'{int(last["ad_difference"]):+,d}')
        st.caption("Breadth Ratio = mã tăng / (mã tăng + mã giảm) × 100%; Net Breadth tính thêm mã đứng giá trong mẫu số.")
        left, right = st.columns(2)
        with left:
            st.subheader("Breadth Ratio trong phiên")
            st.plotly_chart(plot_line(df, "breadth_ratio", "Breadth Ratio", "%"), width="stretch")
            st.caption("◆ Cam / ■ Vàng: mốc lệch pha quan sát; không mặc nhiên là cảnh báo Telegram đã gửi.")
        with right:
            st.subheader("Net Breadth trong phiên")
            st.plotly_chart(plot_line(df, "net_breadth", "Net Breadth", "%"), width="stretch")
        st.subheader("Chỉ báo mở rộng trên phiên đủ độ phủ")
    else:
        st.subheader("Độ rộng theo ngày và xu hướng giữa các phiên")

    try:
        hist = daily_close_rows(chosen_index)
        if hist.empty:
            st.info("Chưa có dữ liệu lịch sử của chỉ số đã chọn.")
            return
        # Do not leak observations after the date selected by the user.
        hist = hist.loc[hist["trading_date"] <= chosen_date].copy()
        for col in ["index_value", "advances", "declines", "no_change", "total_value"]:
            hist[col] = pd.to_numeric(hist[col], errors="coerce")
        hist["complete_session"] = hist.apply(
            lambda r: session_is_well_covered(r.to_dict()), axis=1
        )
        denominator = (hist["advances"] + hist["declines"]).replace(0, float("nan"))
        hist["breadth_ratio"] = 100 * hist["advances"] / denominator
        hist = hist.dropna(subset=["index_value", "breadth_ratio"])
        complete_hist = hist.loc[hist["complete_session"]].copy()

        if page == "history":
            session_points = complete_hist[["trading_date", "index_value", "breadth_ratio"]].to_dict("records")
            analysis = multi_session_divergence(session_points, min_sessions=5)
            if analysis["status"] == "chua_du_phien":
                st.info(f"Đang thu thập: {analysis['sessions']}/5 phiên cho phân tích xu hướng 5 phiên. "
                        "Không suy đoán phân kỳ dài hạn khi chưa đủ dữ liệu.")
            elif analysis["status"] == "phan_ky_diem_dau_cuoi":
                st.warning("**Khác hướng giữa hai đầu 5 phiên:** " + analysis["message"])
            else:
                st.info("**So sánh hai đầu 5 phiên:** " + analysis["message"])
            st.caption("Phân kỳ nhiều phiên chỉ dùng các ngày đạt tiêu chí độ phủ sơ bộ "
                       "(mốc đầu ≤09:30, mốc cuối ≥14:45, ≥140 snapshot/chỉ số). "
                       "Đây không phải xác nhận dữ liệu hoàn hảo.")
            st.caption("So sánh thay đổi giữa phiên đầu và cuối cửa sổ 5 phiên; "
                       "không phải kiểm định thống kê, dự báo hoặc khuyến nghị đầu tư.")
            if len(hist) >= 2:
                left, right = st.columns(2)
                with left:
                    st.subheader("Điểm chỉ số theo ngày")
                    st.plotly_chart(plot_daily_line(hist, "index_value", "Điểm cuối quan sát", "Điểm"), width="stretch")
                with right:
                    st.subheader("Breadth Ratio theo ngày")
                    st.plotly_chart(plot_daily_line(hist, "breadth_ratio", "Breadth Ratio cuối quan sát", "%"), width="stretch")
            else:
                st.info("Cần ít nhất hai ngày dữ liệu để vẽ xu hướng nhiều phiên.")
            with st.expander("Bảng tổng hợp quan sát cuối theo ngày"):
                st.dataframe(
                    hist.rename(columns={
                        "trading_date": "Ngày", "minute_bucket": "Phút nguồn",
                        "index_value": "Điểm", "advances": "Tăng",
                        "declines": "Giảm", "breadth_ratio": "Breadth Ratio (%)",
                        "complete_session": "Đạt độ phủ sơ bộ",
                    }),
                    hide_index=True, width="stretch",
                )
        else:
            series = cumulative_ad_series(complete_hist.to_dict("records"), max_sessions=10)
            if series:
                ad_hist = pd.DataFrame(series)
                st.metric("A/D Line tích lũy (10 phiên gần nhất đủ độ phủ)",
                          f'{int(ad_hist.iloc[-1]["ad_line"]):+,d}')
                if len(ad_hist) >= 2:
                    st.plotly_chart(
                        plot_daily_line(ad_hist, "ad_line", "A/D Line", "Số mã tích lũy"),
                        width="stretch",
                    )
                else:
                    st.info("Cần từ hai phiên đủ độ phủ để vẽ A/D Line.")
                st.caption("A/D Line cộng (mã tăng − mã giảm) tại quan sát cuối của mỗi phiên đủ độ phủ; "
                           "gốc bằng 0 trước phiên đầu trong tối đa 10 phiên đang giữ.")
            else:
                st.info("A/D Line: chưa có phiên đạt độ phủ sơ bộ.")
            if len(complete_hist) >= 2:
                current, previous = complete_hist.iloc[-1], complete_hist.iloc[-2]
                change = liquidity_change(current["total_value"], previous["total_value"])
                st.metric("Biến động giá trị giao dịch so với phiên trước",
                          "N/A" if change is None else f"{change:+.2f}%")
                st.caption(
                    f"So sánh quan sát cuối hai phiên đủ độ phủ "
                    f'{previous["trading_date"]} và {current["trading_date"]}; '
                    "không so giữa phiên với cuối phiên."
                )
            else:
                st.info("Biến động thanh khoản: cần hai phiên đủ độ phủ với giá trị hợp lệ.")
    except (sqlite3.Error, ValueError) as exc:
        st.warning(f"Không dựng được chỉ báo/lịch sử: {exc}")


def render_stocks_or_report(chosen_date: str, chosen_index: str,
                            df: pd.DataFrame, page: str,
                            raw_index_rows: list[dict] | None = None):
    """Both pages use exactly the same stored universe and stock snapshot logic."""
    if page == "stocks":
        st.subheader("Cổ phiếu thuộc VNINDEX / VN30 theo WebSocket")
        st.caption("Nguồn danh sách: NEO /stock/stockDetailByIndex. "
                   "VN30 là tập con của VNINDEX; một mã chỉ subscribe một lần.")
    try:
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
            st.caption("Đã lọc theo **VN30**.")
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
                selected_symbols = set(groups.loc[groups["in_vn30"] == 1, "symbol"].astype(str))
            elif group_choice == "VNINDEX ngoài VN30":
                selected_symbols = set(groups.loc[
                    (groups["in_vnindex"] == 1) & (groups["in_vn30"] == 0), "symbol"
                ].astype(str))
            else:
                selected_symbols = set(groups.loc[groups["in_vnindex"] == 1, "symbol"].astype(str))
            if universe_day != chosen_date:
                st.warning(
                    f"Danh sách thành phần gần nhất từ {universe_day}, "
                    f"không phải ngày {chosen_date}; số lượng chỉ mang tính tham khảo."
                )
            else:
                st.caption(f"Danh sách thành phần đã lưu ngày {universe_day} | Nguồn: {source}")
        else:
            st.warning("Chưa có danh sách thành phần đầy đủ được xác minh. "
                       "Chỉ hiển thị các mã WebSocket đã ghi, không khẳng định đủ toàn rổ.")

        stock_df = query("""
            WITH ranked AS (
              SELECT symbol, received_at, close_price, percent_price_change,
                     total_trading_volume, total_trading_value, foreign_net_value,
                     ROW_NUMBER() OVER (
                 PARTITION BY symbol ORDER BY received_at DESC, minute_bucket DESC
                     ) AS rk
              FROM ws_stock_snapshots WHERE observed_date = ?
            )
            SELECT symbol, received_at, close_price, percent_price_change,
                   total_trading_volume, total_trading_value, foreign_net_value
            FROM ranked WHERE rk=1 ORDER BY symbol
        """, (chosen_date,))
        # A ticker lookup covers ALL observed symbols, regardless of the
        # currently selected index-membership table filter.
        observed_stock_symbols = (
            stock_df["symbol"].astype(str).tolist() if not stock_df.empty else []
        )
        if selected_symbols is not None and not stock_df.empty:
            stock_df = stock_df[stock_df["symbol"].isin(selected_symbols)].copy()
        expected_count = len(selected_symbols) if selected_symbols is not None else None
        pdf_stock_rows = stock_df.to_dict("records") if not stock_df.empty else []

        if page == "stocks":
            if expected_count:
                st.metric("Số mã có dữ liệu / danh sách thành phần",
                          f"{len(stock_df):,} / {expected_count:,}")
                if len(stock_df) < expected_count:
                    st.info("Một số mã chưa phát bản tin hoặc không được cấp dữ liệu; "
                            "chưa thể khẳng định đã thu đủ toàn rổ.")
            elif known:
                st.metric("Số mã có dữ liệu", len(stock_df))
            else:
                st.metric("Số mã đang có bản ghi", len(stock_df))
            if stock_df.empty:
                st.info("Chưa có bản ghi cổ phiếu thuộc nhóm lọc trong ngày.")
            else:
                stock_df["percent_price_change"] = pd.to_numeric(
                    stock_df["percent_price_change"], errors="coerce"
                )
                stock_df["foreign_net_value"] = pd.to_numeric(
                    stock_df["foreign_net_value"], errors="coerce"
                )
                rank = st.radio(
                    "Sắp xếp bảng cổ phiếu",
                    ["Theo mã", "% thay đổi", "Giá trị ròng NĐTNN"], horizontal=True
                )
                if rank == "% thay đổi":
                    stock_df = stock_df.sort_values("percent_price_change", ascending=False)
                elif rank == "Giá trị ròng NĐTNN":
                    stock_df = stock_df.sort_values("foreign_net_value", ascending=False)
                shown = stock_df.rename(columns={
                    "symbol": "Mã", "received_at": "Lần nhận cuối",
                    "close_price": "Giá", "percent_price_change": "% thay đổi",
                    "total_trading_volume": "Tổng KL",
                    "total_trading_value": "Tổng GTGD tích lũy (đồng)",
                    "foreign_net_value": "GT ròng NĐTNN (đồng)"
                })
                st.dataframe(shown, hide_index=True, width="stretch")
                render_stock_distribution(
                    stock_df, group_choice,
                    normalise_theme(st.query_params.get("theme", "light")),
                    chosen_date=chosen_date,
                )
                st.download_button(
                    "Xuất bảng cổ phiếu CSV",
                    data=shown.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"vn_breadth_{group_choice}_{chosen_date}.csv",
                    mime="text/csv",
                )
            # Exactly ONE detailed research panel in the Stocks page.
            # The heatmap button populates its symbol BEFORE the panel
            # renders, while Telegram links and manual typing use this
            # same renderer (rather than creating a second chart).
            render_stock_lookup(
                query,chosen_date,chosen_index,df,observed_stock_symbols
            )
        else:
            st.subheader("Xuất báo cáo VN-Breadth từ dữ liệu đang xem")
            st.write(
                "Báo cáo PDF là bản ghi cố định của kết quả phân tích theo "
                "**ngày, chỉ số và nhóm cổ phiếu đang chọn**. Bạn có thể "
                "tải bản tin nhanh để chia sẻ, xem báo cáo chuyên sâu để "
                "kiểm chứng, hoặc phân tích riêng một mã đã có dữ liệu NEO."
            )
            st.caption(
                "Nội dung PDF sử dụng cùng các quy tắc với website: "
                "độ rộng, trạng thái đồng thuận/lệch pha, hậu kiểm theo mốc "
                "nguồn, xếp hạng chỉ trong tập cổ phiếu đã lưu và độ phủ dữ liệu. "
                "Không bao gồm MA Participation (chưa có đủ giá đóng cửa lịch sử). "
                "Không dùng dữ liệu giả hoặc coi cảnh báo là tín hiệu mua/bán."
            )
            from src.reports.pdf_sections import build_section_pdf, SECTION_TITLES
            report_options = {
                "Bản tin nhanh theo phiên (nên xem trước)": "brief",
                "Báo cáo phân tích chuyên sâu (toàn bộ)": "full",
                "Phân tích một mã cổ phiếu đã lưu": "ticker",
                "1. Nhận định tổng quan và độ rộng": "overview",
                "2. Diễn biến và chỉ báo nội phiên": "indicators",
                "3. Nhật ký cảnh báo lệch pha": "timeline",
                "4. Lịch sử nhiều phiên đã lưu": "history",
                "5. So sánh VNINDEX và VN30": "comparison",
                "6. Cổ phiếu và độ phủ dữ liệu": "stocks",
                "7. Bản đồ biến động, thanh khoản và khối ngoại": "distribution",
                "8. Hậu kiểm những đợt lệch pha": "events",
                "9. Kiểm tra chất lượng dữ liệu": "quality",
            }
            assert set(report_options.values()) == set(SECTION_TITLES)
            report_label = st.selectbox(
                "Bạn muốn lưu kết quả phân tích nào?",
                list(report_options), key="ws_report_section",
            )
            report_section = report_options[report_label]
            if report_section in ("history", "indicators","full"):
                st.caption(
                    "Phân tích nhiều phiên cần đủ các ngày có dữ liệu và đạt "
                    "độ phủ sơ bộ. Nếu thiếu, PDF sẽ nêu giới hạn thay vì "
                    "suy đoán kết quả."
                )
            selected_pdf_symbol = None
            if report_section in ("ticker", "full"):
                from src.analytics.ws_stock_insights import clean_stock_symbol
                pdf_symbols = sorted({
                    str(item.get("symbol") or "").upper()
                    for item in pdf_stock_rows
                    if clean_stock_symbol(item.get("symbol")) is not None
                })
                if not pdf_symbols:
                    st.info(
                        "Nhóm cổ phiếu/ngày đã chọn chưa có mã hợp lệ. "
                        "Phần phân tích theo mã sẽ báo rõ thiếu dữ liệu."
                    )
                else:
                    attach = (report_section == "ticker" or st.checkbox(
                        "Kèm phân tích một mã cổ phiếu trong báo cáo chuyên sâu",
                        value=False, key="ws_pdf_include_ticker",
                    ))
                    if attach:
                        selected_pdf_symbol = st.selectbox(
                            "Chọn mã cần đối chiếu với " + chosen_index,
                            pdf_symbols,
                            key="ws_pdf_ticker_" + chosen_date + "_"
                                + chosen_index + "_" + group_choice,
                        )
                        st.caption(
                            "Giá và % thay đổi của mã lấy từ bản tin NEO đã lưu; "
                            "so sánh với chỉ số dùng nguồn gần trước đó "
                            "không quá 5 phút, không nhìn trước dữ liệu."
                        )
            detail_stock_rows = []
            if selected_pdf_symbol:
                detail_df = query(
                    """SELECT symbol, observed_date, minute_bucket, received_at,
                              close_price, ref_price, percent_price_change,
                              total_trading_volume, total_trading_value,
                              foreign_net_value
                       FROM ws_stock_snapshots
                       WHERE observed_date=? AND symbol=?
                       ORDER BY minute_bucket, received_at""",
                    (chosen_date, selected_pdf_symbol),
                )
                detail_stock_rows = (
                    detail_df.to_dict("records") if not detail_df.empty else []
                )
            report_history_df = daily_close_rows(chosen_index)
            report_history = report_history_df.loc[
                report_history_df["trading_date"] <= chosen_date
            ].to_dict("records") if not report_history_df.empty else []
            catalog_info = {"expected": expected_count,
                            "as_of": universe_day, "source": source,
                            "group": group_choice}
            # Two-index observations for genuine paired-minute comparison
            # and separate source coverage. Read-only and date-bounded.
            comparison_df = query("""
                SELECT trading_date,index_code,minute_bucket,source_ts,received_at,
                       index_value,index_percent_change,advances,declines,no_change
                FROM ws_index_snapshots
                WHERE trading_date=? AND index_code IN ('VNINDEX','VN30')
                ORDER BY minute_bucket,index_code
            """, (chosen_date,))
            comparison_rows = comparison_df.to_dict("records") if not comparison_df.empty else []
            # Up to 10 retained dates for the chosen index; no look-ahead
            # beyond the report's selected historical date.
            events_df = query("""
                SELECT trading_date,index_code,minute_bucket,source_ts,received_at,
                       index_value,index_percent_change,advances,declines,no_change
                FROM ws_index_snapshots
                WHERE index_code=? AND trading_date IN (
                    SELECT trading_date FROM ws_index_snapshots
                    WHERE index_code=? AND trading_date<=?
                    GROUP BY trading_date ORDER BY trading_date DESC LIMIT 10
                ) ORDER BY minute_bucket
            """, (chosen_index, chosen_index, chosen_date))
            event_rows = events_df.to_dict("records") if not events_df.empty else []
            # Public authenticated demo, 2GB VPS: building a full PDF on
            # every 30-second fragment rerun wastes CPU and memory. Generate
            # only when the visitor explicitly asks, and invalidate old bytes
            # when their filters or the latest observed source point change.
            pdf_index_input = (
                raw_index_rows if raw_index_rows is not None
                else df.to_dict("records")
            )
            report_signature = (
                chosen_date, chosen_index, group_choice, report_section,
                selected_pdf_symbol,
                report_evidence_signature(
                    pdf_index_input, report_history, pdf_stock_rows,
                    comparison_rows, event_rows, detail_stock_rows,
                    [catalog_info],
                ),
            )
            ready = st.session_state.get("vb_report_pdf_ready")
            if ready is not None and ready[0] != report_signature:
                st.session_state.pop("vb_report_pdf_ready", None)
                ready = None
            if st.button(
                "🛠️ Tạo PDF từ dữ liệu đã chọn",
                key="ws_generate_pdf",
                type="primary",
            ):
                with st.spinner("Đang dựng PDF từ các bản tin đã lưu…"):
                    pdf_bytes = build_section_pdf(
                        section=report_section,
                        index_code=chosen_index, trading_date=chosen_date,
                        index_rows=pdf_index_input,
                        history_rows=report_history,
                        stock_rows=pdf_stock_rows, membership=catalog_info,
                        compare_rows=comparison_rows, event_rows=event_rows,
                        selected_symbol=selected_pdf_symbol,
                        stock_detail_rows=detail_stock_rows,
                    )
                st.session_state["vb_report_pdf_ready"] = (
                    report_signature, pdf_bytes
                )
                ready = st.session_state["vb_report_pdf_ready"]
            if ready is not None:
                # Different stock baskets must never silently download under
                # the same file name (browser's "(1)" is not a reliable label).
                stock_group_slug = {
                    "Toàn bộ VNINDEX": "VNINDEX_all",
                    "VNINDEX ngoài VN30": "VNINDEX_exVN30",
                    "Riêng VN30": "VN30",
                }.get(group_choice, "selected_group")
                tagged = report_section in ("full", "stocks", "distribution", "ticker")
                pdf_filename = (
                    f"VN_Breadth_{chosen_index}_{chosen_date}_{report_section}"
                    + (f"_{selected_pdf_symbol}"
                       if report_section == "ticker" and selected_pdf_symbol else "")
                    + (f"_{stock_group_slug}" if tagged else "") + ".pdf"
                )
                st.download_button(
                    "📄 Tải PDF: " + report_label,
                    data=ready[1],
                    file_name=pdf_filename,
                    mime="application/pdf",
                    key=f"ws_pdf_{chosen_date}_{chosen_index}_{group_choice}_{report_section}",
                )
            else:
                st.caption(
                    "Chọn loại báo cáo rồi bấm Tạo PDF. Hệ thống không tự "
                    "dựng lại PDF mỗi 30 giây khi trang làm mới, để giảm tải VPS."
                )
    except (sqlite3.Error, ValueError, RuntimeError, ImportError, OSError) as exc:
        st.error(f"Không chuẩn bị được dữ liệu cổ phiếu / báo cáo PDF: {exc}")


@st.fragment(run_every="30s")
def dashboard():
    """Render exactly the selected route, not all modules on one scrolling page."""
    requested = st.query_params.get("page", "home")
    # An old saved MA Participation link should lead to an existing analysis
    # page rather than a blank or stale historical-data feature.
    was_ma_link = requested == "participation"
    page = ("history" if was_ma_link else
            requested if requested in VALID_PAGES else "home")
    mode = normalise_theme(st.query_params.get("theme", "light"))
    render_header(page, mode)

    if page == "home":
        render_home_hero(mode)
        render_home_intro(mode)
        if DB_PATH.is_file():
            render_home_snapshot(query)
        else:
            st.info("Chưa có cơ sở dữ liệu thị trường. Bạn vẫn có thể tìm hiểu "
                    "mục đích của VN-Breadth và các tính năng phía dưới.")
        render_feature_cards(mode)
        render_telegram_teaser(mode)
        render_footer(mode)
        return

    render_page_intro(page)
    if was_ma_link:
        st.info("Mục MA Participation đã được bỏ khỏi website vì chưa có "
                "lịch sử giá đóng cửa theo ngày đủ để tính MA20/50/200. "
                "Bạn đang ở trang phân tích lịch sử dựa trên dữ liệu hiện có.")
    if page == "support":
        render_support_page()
        render_footer(mode)
        return
    if page == "telegram":
        render_telegram_page()
        render_footer(mode)
        return
    if page == "news":
        # Headlines are fetched from independent RSS sources; an absent or
        # invalid market SQLite file must not hide the news page.
        render_news_page()
        render_footer(mode)
        return
    if not DB_PATH.is_file():
        st.error(f"Không tìm thấy dữ liệu SQLite tại: {DB_PATH}")
        render_footer(mode)
        return

    try:
        daily = query(DAILY_COVERAGE_SQL)
    except sqlite3.Error as exc:
        st.error(f"Không đọc được bảng ws_index_snapshots: {exc}")
        render_footer(mode)
        return
    if daily.empty:
        st.info("Collector chưa lưu dữ liệu chỉ số. Kiểm tra nhật ký dịch vụ WebSocket.")
        render_footer(mode)
        return

    dates = daily["trading_date"].tolist()
    days_both = int((daily["indices"] >= 2).sum())

    # Both indices must independently pass the same proxy used by PDF quality.
    n_covered = int((daily["covered_indices"] >= 2).sum())

    if page == "quality":
        render_quality_hub(query, dates, mode)
        render_footer(mode)
        return

    st.caption(
        f"**{len(dates)} ngày đã lưu** · **{days_both} ngày có đủ hai chỉ số** · "
        f"**{n_covered} ngày đạt độ phủ sơ bộ** · "
        "Nguồn: VPBankS NEO → Avro → SQLite · Tự cập nhật mỗi 30 giây khi mở trang."
    )
    # Bot deep links may specify a known historical session/index. Apply
    # the selection only when the link target changes; otherwise leave the
    # visitor's subsequent Streamlit filter changes untouched.
    request_day=str(st.query_params.get("date",""))
    request_index=str(st.query_params.get("index","")).upper()
    if request_day in dates and request_index in ("VNINDEX","VN30"):
        target=(page,request_day,request_index)
        if st.session_state.get("vb_last_link_target")!=target:
            st.session_state["ws_date"]=request_day
            st.session_state["ws_index"]=request_index
            st.session_state["vb_last_link_target"]=target
    left, right = st.columns(2)
    with left:
        chosen_date = st.selectbox("Ngày giao dịch", dates, key="ws_date")
    with right:
        if page == "comparison":
            chosen_index = "VNINDEX"
            st.caption("Đang ghép dữ liệu hai chỉ số, không cần chọn riêng một rổ.")
        else:
            chosen_index = st.selectbox("Chỉ số", ["VNINDEX", "VN30"], key="ws_index")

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
        render_footer(mode)
        return
    if df.empty:
        st.warning(f"Không có bản ghi {chosen_index} cho ngày {chosen_date}.")
        render_footer(mode)
        return

    numeric_fields = [
        "index_value", "index_change", "index_percent_change",
        "advances", "declines", "no_change", "total_volume", "total_value",
    ]
    for field in numeric_fields:
        df[field] = pd.to_numeric(df[field], errors="coerce")
    df["plot_time"] = pd.to_datetime(df["minute_bucket"], errors="coerce", utc=True)
    df["plot_time"] = df["plot_time"].dt.tz_convert(TZ)
    if df["plot_time"].isna().all():
        st.error("Không đọc được định dạng minute_bucket; cần kiểm tra dữ liệu thời gian.")
        render_footer(mode)
        return
    denominator = df["advances"] + df["declines"]
    df["breadth_ratio"] = (df["advances"] / denominator.where(denominator != 0)) * 100
    df["ad_difference"] = df["advances"] - df["declines"]
    df["net_breadth"] = df.apply(
        lambda r: net_breadth(r["advances"], r["declines"], r["no_change"]), axis=1
    )
    raw_count = len(df)
    # The UI renders one qualified row per source minute. Preserve the
    # original saved records for PDF auditing; do not pass only deduplicated
    # UI rows and then misleadingly call them all stored records.
    raw_report_index_rows = df.to_dict("records") if page == "reports" else None
    df = pd.DataFrame(market_minutes(df.to_dict("records")))
    if df.empty:
        st.warning("Không có phút nguồn hợp lệ trong khung quan sát của phiên đã chọn.")
        render_footer(mode)
        return
    df = df.sort_values("plot_time")
    st.caption(
        f"Đối soát mẫu: {raw_count} bản ghi lưu trữ → {len(df)} phút nguồn hợp lệ; "
        f"{raw_count - len(df)} bản ghi ngoài khung hoặc trùng phút. "
        "Thống kê/biểu đồ nội phiên dùng cùng quy tắc với báo cáo PDF."
    )
    last = df.iloc[-1]
    render_source_update_status(last, chosen_date, chosen_index)

    # Only one content branch is evaluated and rendered for each route.
    if page == "overview":
        render_overview(df, last, chosen_date, chosen_index)
    elif page == "market":
        render_market(df, last)
    elif page in ("history", "indicators"):
        render_history_or_indicators(df, last, chosen_index, chosen_date, page)
    elif page in ("stocks", "reports"):
        render_stocks_or_report(
            chosen_date, chosen_index, df, page,
            raw_index_rows=raw_report_index_rows,
        )
    elif page == "comparison":
        render_comparison(query, chosen_date, mode)
    elif page == "events":
        render_event_validation(query, df, chosen_index, chosen_date, mode)
    elif page == "investigation":
        render_investigation(df, chosen_index)

    st.caption(
        "Nghiên cứu học thuật, không phải khuyến nghị đầu tư. "
        "Phiên thiếu dữ liệu được đánh dấu, không xem quan sát giữa phiên là đóng cửa. "
        "StockInfo dùng thời điểm máy nhận vì nguồn chưa cung cấp giờ nguồn."
    )
    render_footer(mode)


dashboard()
