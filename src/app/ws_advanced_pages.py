"""Read-only Streamlit components for the six advanced VN-Breadth features.

These functions never start/stop the collector or mutate SQLite.
They receive data frames or a read-only query callback from ws_dashboard.
"""
from __future__ import annotations

import math
import sqlite3
from collections import Counter
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics.ws_deep_analysis import (
    DIVERGENT, STATE_NAMES, compare_at_shared_minutes, event_followups,
    events_to_records, market_explanation, market_state, quality_by_index,
    stock_distribution, timeline_segments,
)
from src.analytics.ws_breadth_analysis import session_is_well_covered
from src.analytics.ws_product_features import line_points
from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_stock_insights import clean_stock_symbol
from src.analytics.ws_foreign_source import foreign_source_consistency
from src.analytics.ws_heatmap_pagination import (
    HEATMAP_PAGE_SIZE, heatmap_page_count, ordered_heatmap_items,
    slice_heatmap_page,
)
from src.app.ws_stock_lookup import select_stock_from_heatmap
from src.analytics.ws_coverage_sql import PER_INDEX_COVERAGE_SQL

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PURPLE = "#7E47A8"
ORANGE = "#FF792D"
COLORS = {
    "up_confirmed": "#7A3DA1",
    "down_confirmed": "#C54E68",
    "up_divergent": "#FF853A",
    "down_divergent": "#E4B14B",
    "neutral": "#8D8991",
    "unknown": "#D5C7DA",
}


def _colors(mode):
    if mode == "dark":
        return dict(bg="#281936", grid="#4B365C", fg="#F1E3F7",
                    highlight="#D6A2F2", line="#FFB483")
    return dict(bg="#FFFFFF", grid="#EDE4F1", fg="#493057",
                highlight="#6D308D", line="#EA7938")


def _layout(fig, mode, height=340, legend=True):
    palette = _colors(mode)
    fig.update_layout(
        height=height, paper_bgcolor=palette["bg"], plot_bgcolor=palette["bg"],
        font={"family":"Montserrat, Segoe UI, sans-serif", "color":palette["fg"]},
        margin={"l":18, "r":18, "t":30, "b":35},
        xaxis={"gridcolor":palette["grid"], "zerolinecolor":palette["grid"]},
        yaxis={"gridcolor":palette["grid"], "zerolinecolor":palette["grid"]},
        hovermode="closest", showlegend=legend,
        legend={"orientation":"h", "yanchor":"bottom", "y":1.02, "x":0},
    )
    return fig


def _fmt(x, digits=2, suffix=""):
    if x is None:
        return "N/A"
    try:
        f = float(x)
        return (f"{f:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".") + suffix
                if math.isfinite(f) else "N/A")
    except (ValueError, TypeError):
        return "N/A"


def render_market_insight(df, last, mode="light"):
    """Financially grounded, readable editorial analysis beside a state chart."""
    st.subheader("Phân tích diễn biến và sức khỏe thị trường")
    rows = df.to_dict("records")
    code = str(last.get("index_code","VNINDEX"))
    story = market_story(rows, code)
    insight = market_explanation(last.to_dict(),len(df))
    a, b = st.columns([1,2])
    with a:
        st.metric("Trạng thái tại bản tin gần nhất", story["label"])
        st.caption(insight["evidence"])
    with b:
        st.markdown("**Đọc nhanh thị trường**")
        st.write(story["snapshot"])
        if story["state"] in DIVERGENT:
            st.warning(story["meaning"])
        elif story["state"] == "unknown":
            st.error(story["meaning"])
        else:
            st.info(story["meaning"])

    st.markdown("#### Điểm đáng chú ý khi nhìn cả phiên")
    st.info(story["key_finding"])
    st.markdown("#### Diễn biến trong phiên: những gì dữ liệu thực sự cho thấy")
    st.write(story["session"])
    c1,c2,c3 = st.columns(3)
    c1.metric("Mốc lệch pha / mốc phân loại được",
              f'{story["divergent_count"]}/{story["classified_count"]}')
    c2.metric("Đợt lệch pha từ 2 bản tin", story["episode_count"])
    c3.metric("Khoảng thiếu trên 5 phút", story["gap_count"])
    st.caption(story["coverage_note"])
    st.caption("Các con số đếm theo phút có bản tin, không tự coi dữ liệu bị thiếu "
               "là thị trường đứng yên.")

    # The chart counts actual source observations; it never connects prices
    # across missing minutes or displays an invented health percentage.
    order = ("up_confirmed","down_confirmed","up_divergent",
             "down_divergent","neutral","unknown")
    values = [story["state_counts"].get(k,0) for k in order]
    fig = go.Figure(go.Bar(
        x=[STATE_NAMES[k] for k in order], y=values,
        marker_color=[COLORS[k] for k in order],
        text=[str(v) if v else "" for v in values],
        textposition="outside",
        hovertemplate="%{x}: %{y} mốc ghi nhận<extra></extra>",
    ))
    _layout(fig,mode,height=300,legend=False)
    fig.update_yaxes(title="Số mốc đã lưu",rangemode="tozero")
    fig.update_xaxes(title="",tickangle=-20)
    st.plotly_chart(fig,use_container_width=True)
    st.caption("Biểu đồ phân loại từng phút có dữ liệu: không phải biểu đồ thời lượng "
               "của tín hiệu hay đánh giá rủi ro được kiểm định.")

    with st.container(border=True):
        st.markdown("#### Những đợt chỉ số và số mã tăng/giảm đi ngược chiều")
        st.write(story["episodes"])
        st.caption("Ví dụ: 91 mốc trong khoảng 90 phút chỉ cho biết có 91 lần quan sát "
                   "cùng trạng thái; không thể khẳng định trạng thái kéo dài liên tục "
                   "suốt 90 phút nếu thiếu dữ liệu.")
    with st.container(border=True):
        st.markdown("#### Nhà đầu tư nên kiểm tra thêm điều gì?")
        st.write(story["watch"])
        st.caption("Đây là gợi ý cách đọc dữ liệu, không phải khuyến nghị giao dịch.")

    st.markdown("#### Mức độ tin cậy và giới hạn")
    st.caption(story["caveat"])
    with st.expander("Giải thích thuật ngữ bằng ví dụ và công thức"):
        st.markdown(
            "**Độ rộng thị trường (Breadth Ratio):** tỷ lệ số mã tăng trong "
            "nhóm cổ phiếu có thay đổi giá. Công thức = Mã tăng / "
            "(Mã tăng + Mã giảm) × 100%. Ví dụ 164 mã tăng, 136 mã giảm "
            "thì độ rộng bằng 54,7%; 68 mã đứng giá không nằm trong mẫu số.\\n\\n"
            "**Chênh lệch tăng–giảm (A−D):** số mã tăng trừ số mã giảm. "
            "164 − 136 = +28, tức nhiều hơn 28 mã tăng; không có nghĩa "
            "chỉ số tăng 28 điểm.\\n\\n"
            "**Lệch pha:** chỉ số xanh nhưng mã giảm nhiều hơn mã tăng, "
            "hoặc chỉ số đỏ trong khi mã tăng chiếm ưu thế. "
            "Chỉ là so sánh chiều ở một mốc nguồn.\\n\\n"
            "**Đồng thuận:** chỉ số tăng cùng với số mã tăng chiếm ưu thế, "
            "hoặc chỉ số giảm cùng với số mã giảm chiếm ưu thế. "
            "Các thuật ngữ này không phản ánh mức ảnh hưởng theo vốn hóa."
        )


def render_timeline(df, mode="light"):
    """2. Auditably reconstruct sign-only intraday states."""
    st.subheader("Timeline cảnh báo và nhật ký nội phiên")
    st.caption("Timeline dựa trên từng mốc nguồn đã lưu. Các mốc cách nhau quá 5 phút "
               "hoặc thuộc hai buổi giao dịch không được nối thành một đợt liên tục.")
    rows = df.to_dict("records")
    segments = timeline_segments(rows)
    if not segments:
        st.info("Không có mốc nguồn hợp lệ để dựng timeline.")
        return
    # The timeline contains unknown source points too. Do not count them as
    # "Mốc phân loại được" (PDF and editorial analysis exclude unknowns).
    counted = sum(s["points"] for s in segments if s["state"] != "unknown")
    mismatches = [s for s in segments if s["state"] in DIVERGENT]
    m1, m2, m3 = st.columns(3)
    m1.metric("Cụm mốc lệch pha (kể cả mốc đơn)", len(mismatches))
    m2.metric("Mốc lệch pha", sum(s["points"] for s in mismatches))
    m3.metric("Mốc phân loại được", counted)
    st.caption("Cụm chỉ có 1 mốc là một quan sát lệch pha đơn lẻ, không tự "
               "đủ điều kiện phát cảnh báo. Đợt cảnh báo trong nhận định điều hành "
               "yêu cầu ít nhất 2 mốc liền nhau. Khoảng từ mốc đầu đến cuối "
               "chỉ là độ trải giữa bản tin, không chứng minh tín hiệu liên tục.")
    fig = go.Figure()
    for state, label in STATE_NAMES.items():
        x = []
        for segment in segments:
            if segment["state"] != state:
                continue
            for r in rows:
                try:
                    dt = datetime.fromisoformat(str(r["minute_bucket"]))
                except (KeyError, TypeError, ValueError):
                    continue
                if segment["start_dt"] <= dt <= segment["end_dt"] and market_state(r) == state:
                    x.append(dt)
        if x:
            fig.add_trace(go.Scatter(
                x=x, y=[label]*len(x), mode="markers",
                name=label, marker={"size":7, "color":COLORS[state]},
                hovertemplate="%{x|%H:%M} · %{y}<extra></extra>",
            ))
    fig = _layout(fig, mode, height=375)
    fig.update_xaxes(title="Giờ nguồn (Việt Nam)", tickformat="%H:%M")
    fig.update_yaxes(title="",categoryorder="array",
                     categoryarray=list(STATE_NAMES.values())[::-1])
    st.plotly_chart(fig, use_container_width=True)
    if mismatches:
        log = pd.DataFrame(events_to_records(segments, only_divergence=True))
        st.dataframe(log, hide_index=True, width="stretch")
        st.download_button(
            "Xuất timeline lệch pha CSV",
            log.to_csv(index=False).encode("utf-8-sig"),
            file_name="vn_breadth_timeline.csv", mime="text/csv",
            key="download_timeline",
        )
    else:
        st.info("Chưa phát hiện lệch pha theo quy tắc so dấu trong các mốc đã lưu.")
    st.caption("Không có phút dữ liệu không được xem là phút không có lệch pha. "
               "Kết quả không cho biết độ mạnh hay khả năng dự báo của tín hiệu.")


def render_stock_distribution(
    stock_df, group_name, mode="light", *, chosen_date="",
):
    """3. Real distributions, liquidity and foreign-flow views of received stocks."""
    st.subheader("Phân phối biến động cổ phiếu")
    stats = stock_distribution(stock_df.to_dict("records"))
    if not stats["total"]:
        st.info("Chưa có dữ liệu cổ phiếu trong nhóm đã chọn.")
        return
    a,b,c,d = st.columns(4)
    a.metric("Mã có bản tin", stats["total"])
    b.metric("Mã có % thay đổi hợp lệ", stats["valid_returns"])
    c.metric("Trung vị % thay đổi", _fmt(stats["median"],2,"%"))
    d.metric("Số mã tăng / giảm / đứng giá",
             f'{stats["positive"]} / {stats["negative"]} / {stats["flat"]}')
    st.caption(f"Số liệu chỉ phản ánh tập cổ phiếu thuộc nhóm {group_name} đã nhận bản tin "
               "trong phiên; không ngoại suy sang toàn bộ cổ phiếu thị trường.")
    st.markdown("#### Điểm nhấn cổ phiếu từ mẫu đã lưu")
    highlight_columns=st.columns(3)
    leaders=(
        ("Tăng mạnh nhất",stats["gainers"],"_change","%"),
        ("Giảm mạnh nhất",stats["losers"],"_change","%"),
        ("Giá trị giao dịch lớn nhất",stats["liquid"],"_value","tỷ đồng"),
    )
    for col,(label,leaders_rows,field,unit) in zip(highlight_columns,leaders):
        with col:
            if leaders_rows:
                leader=leaders_rows[0]
                code=str(leader.get("symbol") or "N/A")
                value=leader[field]
                if field=="_value":
                    number=f"{value/1_000_000_000:,.2f}".replace(",","_").replace(".",",").replace("_",".")
                    st.metric(label,code,number+" tỷ đồng (lũy kế)")
                else:
                    number=f"{value:+.2f}".replace(".",",")
                    st.metric(label,code,number+"% so tham chiếu")
            else:
                st.metric(label,"Chưa có dữ liệu")
    st.caption("Xếp hạng chỉ trong các mã đã nhận bản tin và thuộc nhóm đang lọc. "
               "Giá trị giao dịch là số lũy kế từ nguồn, không phải dòng tiền ròng "
               "hay xếp hạng toàn HOSE.")
    x = [i[0] for i in stats["bins"]]
    y = [i[1] for i in stats["bins"]]
    fig = go.Figure(go.Bar(
        x=x,y=y, marker_color=[
            "#C14C67","#CE7288","#E6A1AC","#A4A0AE",
            "#B18BCC","#8556AE","#653392",
        ], text=y, textposition="outside",
        hovertemplate="%{x}: %{y} mã<extra></extra>",
    ))
    _layout(fig,mode,height=335,legend=False)
    fig.update_yaxes(title="Số mã hợp lệ",rangemode="tozero")
    fig.update_xaxes(title="% thay đổi từ trường stockInfo")
    st.plotly_chart(fig, use_container_width=True)

    tab_a,tab_b,tab_c = st.tabs([
        "Bản đồ biến động", "Thanh khoản", "Dòng tiền ngoại"
    ])
    with tab_a:
        items=ordered_heatmap_items(stats["items"])
        if items:
            total_pages=heatmap_page_count(items)
            st.write(
                f"**{len(items)} mã có % biến động hợp lệ** trong nhóm "
                f"**{group_name}** và ngày đang chọn. Bản đồ chia "
                f"{total_pages} trang, mỗi trang nhiều nhất "
                f"{HEATMAP_PAGE_SIZE} mã. Không bỏ các mã biến động nhỏ."
            )
            if total_pages>1:
                page=st.selectbox(
                    "Chọn trang bản đồ nhiệt",
                    list(range(1,total_pages+1)),
                    format_func=lambda value: (
                        f"Trang {value}/{total_pages} — mã "
                        f"{(value-1)*HEATMAP_PAGE_SIZE+1}–"
                        f"{min(value*HEATMAP_PAGE_SIZE,len(items))}"
                    ),
                    key=f"ws_heatmap_page_{chosen_date}_{group_name}",
                )
            else:
                page=1
            limited=slice_heatmap_page(items,int(page))
            cols=9
            nrows=math.ceil(len(limited)/cols)
            labels,z=[],[]
            for row_index in range(nrows):
                chunk=limited[row_index*cols:(row_index+1)*cols]
                labels.append([
                    f"{str(item['symbol'])}<br>"
                    f"{item['_change']:+.2f}%".replace(".",",")
                    for item in chunk
                ]+[""]*(cols-len(chunk)))
                z.append([item["_change"] for item in chunk]+[None]*(cols-len(chunk)))
            figure=go.Figure(go.Heatmap(
                z=z,text=labels,xgap=4,ygap=4,zmid=0,
                colorscale=[[0,"#BF5067"],[.5,"#EFEAF2"],[1,"#6E4396"]],
                texttemplate="%{text}",
                hovertemplate="%{text}<extra></extra>",
                colorbar={"title":"% biến động"},
            ))
            _layout(figure,mode,height=max(265,nrows*56),legend=False)
            figure.update_xaxes(visible=False)
            figure.update_yaxes(visible=False,autorange="reversed")
            st.plotly_chart(figure,use_container_width=True)
            st.caption(
                "Xếp mã theo mức biến động tuyệt đối lớn nhất trước: tăng "
                "6,9% và giảm 6,9% đều đứng trên mã biến động 2%. "
                "Mỗi mã chỉ xuất hiện một lần, theo bản tin cuối đã lưu "
                "trong ngày. Các ô bằng nhau, không thể hiện vốn hóa "
                "hay mức đóng góp vào VNINDEX/VN30. Bạn có thể chuyển trang "
                "để xem toàn bộ mã hợp lệ trong tập đã thu."
            )
            # Searchable native selectbox contains every ticker in the
            # selected source sample, not just the current page's 72 tiles.
            options=sorted(item["symbol"] for item in items)
            selected=st.selectbox(
                "Chọn một mã bất kỳ trong toàn bộ danh sách đã lưu",
                options,
                key=f"ws_heatmap_lookup_{chosen_date}_{group_name}",
            )
            if st.button(
                f"Chọn {selected} để xem phân tích bên dưới",
                key=f"ws_heatmap_open_{chosen_date}_{group_name}",
                type="primary",
            ):
                if select_stock_from_heatmap(selected,chosen_date):
                    st.caption(
                        f"Đã chọn {selected}. Phần tra cứu và phân tích "
                        "duy nhất sẽ hiển thị ngay bên dưới bản đồ nhiệt. "
                        "Bạn cũng có thể nhập mã khác trong ô tra cứu."
                    )
        else:
            st.info(
                "Không có cổ phiếu nào có % biến động hợp lệ trong ngày "
                "và nhóm đang chọn, nên chưa thể dựng bản đồ nhiệt. "
                "Điều này không chứng minh cổ phiếu không giao dịch."
            )
    with tab_b:
        if stats["liquid"]:
            liquid = pd.DataFrame(stats["liquid"])
            liquid = liquid[["symbol","_value"]].rename(columns={
                "symbol":"Mã","_value":"Giá trị giao dịch tích lũy (đồng)"
            })
            st.dataframe(liquid,hide_index=True,width="stretch")
            lfig = go.Figure(go.Bar(
                x=liquid["Mã"],y=liquid["Giá trị giao dịch tích lũy (đồng)"]/1e9,
                marker_color=PURPLE,hovertemplate="%{x}: %{y:,.2f} tỷ<extra></extra>"
            ))
            _layout(lfig,mode,height=315,legend=False)
            lfig.update_yaxes(title="Tỷ đồng (giá trị tích lũy)")
            st.plotly_chart(lfig,use_container_width=True)
            st.caption("Xếp hạng theo total_trading_value tích lũy trong stockInfo "
                       "tại quan sát nhận cuối; không cộng chồng nhiều snapshot.")
        else:
            st.info("Bản ghi chưa có giá trị giao dịch hợp lệ.")
    with tab_c:
        st.metric("Mã có trường giá trị ròng NĐTNN hợp lệ",stats["foreign_count"])
        total_foreign=stats["foreign_total"]
        number=(f"{total_foreign/1e9:+,.2f}".replace(",","_")
                .replace(".",",").replace("_",".")
                if total_foreign is not None else None)
        st.metric("Giá trị ròng khối ngoại trong mẫu",
                  number+" tỷ đồng" if number is not None else "N/A")
        st.caption(
            "Giá trị cộng từ các mã đã có bản tin, KHÔNG phải số liệu toàn sàn. "
            "Đơn vị tỷ đồng tạm quy đổi từ foreignNetValue theo ví dụ "
            "stockInfo chính thức của NEO: số ròng = giá trị mua trừ giá trị bán. "
            "Tài liệu chưa ghi rõ đơn vị riêng trong bảng trường; "
            "cần đối chiếu payload thực tế. Không coi đây là vốn mới đổ vào thị trường. "
            "[Tài liệu NEO](https://neoinvest.vpbanks.com.vn/neo-openapi/docs/streaming/market-stream)."
        )
        if stats["foreign_count"]:
            left,right=st.columns(2)
            for col,heading,key in ((left,"Mua ròng","foreign_positive"),
                                     (right,"Bán ròng","foreign_negative")):
                with col:
                    st.write(f"**{heading} trong mẫu**")
                    frame=pd.DataFrame(stats[key])
                    if not frame.empty:
                        st.dataframe(frame[["symbol","_foreign"]].rename(columns={
                            "symbol":"Mã","_foreign":"Giá trị ròng (đồng)"
                        }),hide_index=True,width="stretch")
                    else:
                        st.info("Không có mã phù hợp trong mẫu.")
        else:
            st.info("Chưa có trường giá trị NĐTNN hợp lệ.")


def render_quality_hub(query, chosen_dates, mode="light"):
    """4. Source-feed freshness and per-index data coverage, never fake socket state."""
    st.subheader("Trung tâm kiểm chứng dữ liệu")
    st.caption("Trạng thái này được suy ra từ SQLite chỉ đọc, KHÔNG phải kết nối trực tiếp "
               "đến tiến trình collector. Chỉ hệ thống vận hành VPS mới xác nhận được socket đang mở.")
    try:
        daily = query(PER_INDEX_COVERAGE_SQL)
    except sqlite3.Error as exc:
        st.error(f"Không thể truy vấn thống kê độ phủ: {exc}")
        return
    if daily.empty:
        st.warning("Chưa có dữ liệu để kiểm chứng.")
        return
    c1,c2,c3 = st.columns(3)
    total_days=int(daily["trading_date"].nunique())
    both_days=int((daily.groupby("trading_date")["index_code"].nunique()==2).sum())
    good = daily.apply(lambda r: session_is_well_covered({
        "snapshot_count": r["snapshots"],
        "first_minute": r["first_minute"],
        "last_minute": r["last_minute"],
    }), axis=1)
    daily=daily.assign(covered=good)
    dual_good=daily.groupby("trading_date")["covered"].agg(["sum","count"])
    fully=int(((dual_good["sum"]==2)&(dual_good["count"]==2)).sum())
    c1.metric("Ngày có bản ghi",total_days)
    c2.metric("Ngày đủ hai chỉ số",both_days)
    c3.metric("Ngày đạt proxy cả hai chỉ số",fully)
    daily["label"] = daily.apply(lambda r: (
        "Đạt độ phủ sơ bộ" if r["covered"] else "Chưa đạt / cần rà soát"
    ),axis=1)
    st.dataframe(daily.rename(columns={
        "trading_date":"Ngày","index_code":"Chỉ số",
        "snapshots":"Phút trong phiên","stored_rows":"Bản ghi lưu",
        "first_minute":"Nguồn đầu",
        "last_minute":"Nguồn cuối","last_received":"Lần máy nhận cuối",
        "label":"Đánh giá sơ bộ"
    }).drop(columns=["covered"]),hide_index=True,width="stretch")
    plot = go.Figure()
    for code,color in (("VNINDEX",PURPLE),("VN30",ORANGE)):
        sample=daily[daily["index_code"]==code].sort_values("trading_date")
        plot.add_trace(go.Bar(x=sample["trading_date"],y=sample["snapshots"],
                              name=code,marker_color=color))
    _layout(plot,mode,height=305)
    plot.update_layout(barmode="group")
    plot.update_yaxes(title="Số phút hợp lệ theo ngày và chỉ số")
    st.plotly_chart(plot,use_container_width=True)
    selected=st.selectbox("Kiểm tra chi tiết ngày",chosen_dates,key="quality_day")
    try:
        detail=query("""
            SELECT trading_date,index_code,minute_bucket,received_at,source_ts,
                   advances,declines,no_change,index_value,index_percent_change
            FROM ws_index_snapshots
            WHERE trading_date = ?
            ORDER BY minute_bucket,index_code
        """,(selected,))
    except sqlite3.Error as exc:
        st.error(f"Không đọc được dữ liệu theo phút: {exc}")
        return
    if detail.empty:
        st.info("Ngày này chưa có bản ghi chi tiết; dữ liệu đã được lưu tổng hợp hoặc thiếu.")
    else:
        quality=quality_by_index(detail.to_dict("records"),selected)
        st.subheader("Phân tích độ phủ và khoảng trống nội phiên")
        st.dataframe(pd.DataFrame([{
            "Chỉ số":q["index_code"],"Bản ghi lưu":q["stored_rows"],
            "Phút nguồn hợp lệ":q["snapshots"],
            "Ngoài khung/trùng":q["excluded_rows"],
            "Mốc đầu":q["first"].strftime("%H:%M") if q["first"] else "N/A",
            "Mốc cuối":q["last"].strftime("%H:%M") if q["last"] else "N/A",
            "Khoảng nguồn cách >5 phút":q["gap_count"],
            "Khoảng lớn nhất (phút)":q["max_gap_minutes"],
            "Đạt proxy": "Có" if q["covered"] else "Không",
            "Máy nhận cuối":q["last_received"].isoformat(timespec="seconds") if q["last_received"] else "N/A",
        } for q in quality]),hide_index=True,width="stretch")
    with st.expander("Đối soát số liệu mua/bán ròng nước ngoài từ bản tin NEO"):
        st.caption(
            "Đối soát tối đa 25 mã có bản tin gần nhất trong ngày được chọn. "
            "Kiểm tra foreignNetValue = foreignBuyValue − foreignSellValue "
            "trong raw_json nguồn đã lưu. Đây là kiểm tra phép tính và "
            "tính nhất quán của mẫu, KHÔNG chứng thực đơn vị tiền tệ "
            "hay số liệu toàn thị trường."
        )
        try:
            raw_foreign=query(
                """WITH last_stock AS (
                    SELECT symbol, raw_json, ROW_NUMBER() OVER (
                        PARTITION BY symbol ORDER BY received_at DESC,
                        minute_bucket DESC
                    ) AS seq
                    FROM ws_stock_snapshots WHERE observed_date=?
                )
                SELECT raw_json FROM last_stock WHERE seq=1
                ORDER BY symbol LIMIT 25""",
                (selected,),
            )
            evidence=foreign_source_consistency(
                raw_foreign.to_dict("records") if not raw_foreign.empty else []
            )
            a,b,c=st.columns(3)
            a.metric("Mã đã kiểm tra",evidence["sample_count"])
            b.metric("Phép tính khớp",evidence["matched"])
            c.metric("Không khớp",evidence["mismatched"])
            if evidence["mismatched"]:
                st.warning(
                    "Có bản tin có giá trị ròng khác giá trị mua trừ "
                    "giá trị bán. Cần kiểm tra nguồn trước khi dùng "
                    "các số này để diễn giải."
                )
            elif evidence["checked"]:
                st.success(
                    "Các bản tin có đủ ba trường trong mẫu đều "
                    "khớp về phép tính. Chưa thể kết luận đơn vị "
                    "tiền tệ hoặc độ phủ toàn thị trường."
                )
            else:
                st.info(
                    "Mẫu không có đủ ba trường mua, bán và mua/bán ròng "
                    "để kiểm tra phép tính; không tự suy ra tính đúng đắn."
                )
            if evidence["missing"]:
                st.caption(
                    f"{evidence['missing']} bản tin không có đủ trường "
                    "hoặc JSON nguồn hợp lệ để đối chiếu."
                )
        except sqlite3.Error:
            st.info(
                "Chưa đọc được bản tin stockInfo gốc để đối soát; "
                "việc hiển thị các chỉ số thị trường vẫn tiếp tục."
            )
    newest=daily.sort_values("last_received").iloc[-1]
    try:
        latest=datetime.fromisoformat(str(newest["last_received"]))
        age=(datetime.now(TZ)-latest.astimezone(TZ)).total_seconds()/60
        now=datetime.now(TZ)
        during=now.weekday()<5 and (
            time(9,0)<=now.time()<time(11,30)
            or time(13,0)<=now.time()<time(15,0)
        )
        if during:
            if age > 10:
                st.warning(f"Đã khoảng {age:.0f} phút từ bản tin cuối được lưu. "
                           "Có thể collector không có bản tin mới; cần kiểm tra dịch vụ trên VPS.")
            else:
                st.info(f"Có bản tin được lưu gần đây (~{max(age,0):.1f} phút). "
                        "Điều này chưa xác nhận WebSocket đang kết nối.")
        else:
            st.info("Hiện ngoài khung giao dịch tham chiếu. Không gán nhãn "
                    "collector mất kết nối chỉ vì bản tin đã cũ.")
    except (ValueError,TypeError):
        st.warning("Không phân tích được mốc thời gian máy nhận gần nhất.")
    st.caption("Proxy độ phủ theo từng chỉ số: ≥140 phút nguồn hợp lệ, mốc đầu ≤09:30, "
               "mốc cuối ≥14:45. Không phải chứng nhận đủ tất cả phút; "
               "đánh giá khoảng cách >5 phút chỉ trong cùng buổi, bỏ nghỉ trưa.")
    st.download_button("Xuất bảng chất lượng CSV",
                       daily.to_csv(index=False).encode("utf-8-sig"),
                       file_name="vn_breadth_data_quality.csv",
                       mime="text/csv",key="qa_csv")


def render_comparison(query, chosen_date, mode="light"):
    """5. Shared-minute VNINDEX versus VN30, time-window selection."""
    st.subheader("So sánh VNINDEX và VN30 cùng thời điểm")
    st.caption("VN30 là tập con của VNINDEX. Hai chỉ số có thang điểm khác nhau "
               "nên web so sánh % thay đổi so tham chiếu và Breadth Ratio, "
               "KHÔNG đặt điểm chỉ số thô lên cùng trục.")
    presets={"Toàn phiên":(time(9,0),time(15,10)),
             "Buổi sáng":(time(9,0),time(11,30)),
             "Buổi chiều":(time(13,0),time(15,10))}
    selected=st.radio("Khung giờ so sánh",
                      [*presets,"Tùy chỉnh"],horizontal=True,key="compare_preset")
    if selected=="Tùy chỉnh":
        start,end=st.slider(
            "Khoảng giờ nguồn (UTC+7)",
            min_value=time(9,0),max_value=time(15,10),
            value=(time(9,0),time(15,10)),
            step=timedelta(minutes=5),key="compare_hours",
        )
    else:
        start,end=presets[selected]
    try:
        both=query("""
            SELECT trading_date,index_code,minute_bucket,index_value,
                   index_percent_change,advances,declines,no_change
            FROM ws_index_snapshots WHERE trading_date=?
            ORDER BY minute_bucket,index_code
        """,(chosen_date,))
    except sqlite3.Error as exc:
        st.error(f"Không thể truy vấn dữ liệu so sánh: {exc}")
        return
    paired=compare_at_shared_minutes(both.to_dict("records"),start,end)
    if not paired:
        st.warning("Không có phút nguồn nào mà CẢ HAI chỉ số đều có dữ liệu "
                   "trong khung giờ đã chọn. Không tự nội suy số liệu.")
        return
    pairs=pd.DataFrame(paired)
    last=pairs.iloc[-1]
    q1,q2,q3=st.columns(3)
    q1.metric("Phút ghép cặp hợp lệ",len(pairs))
    q2.metric("Chênh Breadth Ratio cuối (VNINDEX−VN30)",
              _fmt(last["breadth_gap_pp"],2," điểm %"))
    q3.metric("Mốc cuối được đối chiếu",
              last["plot_time"].strftime("%H:%M"))
    # Same source-minute gap rules as the market and PDF charts: missing
    # observations and the lunch break must not be connected with a line.
    paired_records = pairs.to_dict("records")
    for fields,title,unit in (
        (("vnindex_index_percent_change","vn30_index_percent_change"),
         "% thay đổi so tham chiếu", "%"),
        (("vnindex_breadth_ratio","vn30_breadth_ratio"),
         "Breadth Ratio của hai chỉ số", "%"),
    ):
        st.write(f"**{title}**")
        fig=go.Figure()
        for code,field,color in (("VNINDEX",fields[0],PURPLE),
                                 ("VN30",fields[1],ORANGE)):
            xs,ys = line_points(paired_records,field,max_gap_minutes=5)
            fig.add_trace(go.Scatter(x=xs,y=ys,connectgaps=False,
                name=code,mode="lines+markers",
                line={"color":color,"width":2.8},marker={"size":4},
                hovertemplate="%{x|%H:%M} · %{y:.2f}"+unit+"<extra>"+code+"</extra>"))
        _layout(fig,mode,height=340)
        fig.update_xaxes(title="Cùng mốc nguồn (UTC+7)",tickformat="%H:%M")
        fig.update_yaxes(title=unit)
        st.plotly_chart(fig,use_container_width=True)
    st.caption("Chênh lệch Breadth Ratio là hiệu giữa hai tỷ lệ (% điểm), "
               "không phải chênh lệch lợi suất đầu tư. Chỉ những phút nguồn "
               "trùng nhau mới tham gia; VN30 nằm trong VNINDEX nên hai rổ không độc lập.")
    shown=pairs[["minute_bucket","vnindex_index_percent_change",
                 "vn30_index_percent_change","vnindex_breadth_ratio",
                 "vn30_breadth_ratio","breadth_gap_pp"]]
    st.dataframe(shown.iloc[::-1],hide_index=True,width="stretch")
    st.download_button("Xuất so sánh CSV",
                       shown.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"vn_breadth_compare_{chosen_date}.csv",
                       mime="text/csv",key="compare_csv")


def render_event_validation(query, df, chosen_index, chosen_date, mode="light"):
    """6. Explicit descriptive event log and post-event data audit."""
    st.subheader("Nhật ký tín hiệu và kiểm chứng mô tả")
    st.caption("Lần xuất hiện đầu của mỗi đợt lệch pha là mốc phát hiện. "
               "Web đối chiếu điểm chỉ số với quan sát nguồn sau +10/+15/+30 phút. "
               "Không so giờ nghỉ trưa, không nội suy và không tính mốc tương lai chưa có.")
    scope=st.radio("Phạm vi dữ liệu",["Phiên đang chọn","Tối đa 10 phiên lưu chi tiết"],
                   horizontal=True,key="events_scope")
    horizon=st.selectbox("Mốc quan sát sau phát hiện (phút)",[10,15,30],
                         index=1,key="events_horizon")
    if scope=="Phiên đang chọn":
        rows=df.to_dict("records")
    else:
        try:
            extended=query("""
                SELECT trading_date,index_code,minute_bucket,index_value,
                       index_percent_change,advances,declines,no_change
                FROM ws_index_snapshots
                WHERE index_code=? AND trading_date IN (
                    SELECT trading_date FROM ws_index_snapshots
                    WHERE index_code=? AND trading_date<=?
                    GROUP BY trading_date ORDER BY trading_date DESC LIMIT 10
                ) ORDER BY minute_bucket
            """,(chosen_index,chosen_index,chosen_date))
            rows=extended.to_dict("records")
        except sqlite3.Error as exc:
            st.error(f"Không thể truy vấn lịch sử sự kiện: {exc}")
            return
    segments=timeline_segments(rows)
    alerts=[s for s in segments if s["state"] in DIVERGENT]
    reviewed=event_followups(rows,segments,horizon_minutes=horizon,tolerance_minutes=5)
    evaluated=[x for x in reviewed if x["observed"]]
    followed=sum(x["Kết quả mô tả"]=="Đi theo chiều độ rộng" for x in evaluated)
    m1,m2,m3,m4=st.columns(4)
    m1.metric("Cụm mốc lệch pha (gồm cả mốc đơn)",len(alerts))
    m2.metric("Đợt có mốc hậu kiểm",len(evaluated))
    m3.metric("Đi cùng chiều độ rộng",followed)
    m4.metric("Thiếu mốc hậu kiểm",len(alerts)-len(evaluated))
    if not alerts:
        st.info("Không có đợt lệch pha trong những quan sát đã lưu thuộc phạm vi này.")
        return
    st.caption("Phạm vi này thống kê cả cụm chỉ có 1 mốc lệch pha; "
               "không đồng nghĩa tất cả đã kích hoạt thông báo Telegram. "
               "‘Đi cùng chiều độ rộng’ nghĩa là điểm chỉ số biến động từ mốc phát "
               "hiện theo chiều của A−D trong khoảng quan sát sau; không phải dự báo đúng.")
    table=pd.DataFrame([{k:v for k,v in item.items() if k!="observed"} for item in reviewed])
    st.dataframe(table,hide_index=True,width="stretch")
    st.download_button("Xuất nhật ký kiểm chứng CSV",
                       table.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"vn_breadth_events_{chosen_index}_{chosen_date}.csv",
                       mime="text/csv",key="events_csv")
    if evaluated:
        counts=Counter(x["Kết quả mô tả"] for x in evaluated)
        fig=go.Figure(go.Bar(
            x=list(counts),y=list(counts.values()),
            marker_color=[PURPLE if "Đi theo" in x else ORANGE for x in counts],
            text=list(counts.values()),textposition="outside"
        ))
        _layout(fig,mode,height=285,legend=False)
        fig.update_yaxes(title="Số sự kiện có quan sát",rangemode="tozero")
        st.plotly_chart(fig,use_container_width=True)
    if len(evaluated)<5:
        st.warning("Mẫu hậu kiểm còn ít (dưới 5 sự kiện có quan sát tiếp theo). "
                   "Chỉ mô tả từng trường hợp, không đánh giá hiệu quả tín hiệu.")
    else:
        st.info("Tỷ lệ đợt có biến động điểm đi cùng chiều độ rộng trong mẫu có "
                f"quan sát tiếp theo: {followed}/{len(evaluated)} "
                f"({100*followed/len(evaluated):.1f}%). "
                "Đây là thống kê mô tả trong mẫu, KHÔNG phải độ chính xác dự báo "
                "hay đánh giá ngoài mẫu.")
    st.caption("Không sử dụng quan sát sau mốc được chọn để tạo tín hiệu quá khứ "
               "(tránh nhìn trước); kiểm chứng chỉ đọc dữ liệu xảy ra SAU phát hiện. "
               "Cần nhiều phiên và thiết kế ngoài mẫu trước khi phát biểu về khả năng dự báo.")
