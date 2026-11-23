"""One-symbol stock lookup inside the existing VN-Breadth stock page.

Read-only SQLite with a validated exact symbol. The selected date and index
continue to be owned by ws_dashboard; this module never opens API credentials.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics.ws_stock_insights import (
    clean_stock_symbol, stock_story, format_vn_number,
)


def select_stock_from_heatmap(symbol, chosen_date):
    """Set the symbol for the ONE detail panel that renders below the map.

    No separate second analysis is rendered in the heatmap. Keep the URL
    deep-link in sync without discarding selected date/index/theme params.
    """
    code=clean_stock_symbol(symbol)
    if code is None:
        return False
    st.session_state[f"vb_stock_lookup_{chosen_date}"]=code
    st.session_state[f"vb_stock_requested_{chosen_date}"]=code
    st.query_params["symbol"]=code
    return True


def render_stock_lookup(query, chosen_date, chosen_index, index_df, available):
    symbols=sorted({
        str(code).strip().upper() for code in available
        if clean_stock_symbol(str(code)) is not None
    })
    st.markdown("---")
    st.markdown("### 🔎 Tra cứu và phân tích một mã cổ phiếu")
    st.write(
        "Nhập mã như **FPT, HPG, VCB** để xem bản tin mà VN-Breadth đã nhận "
        "qua NEO: giá, thay đổi so tham chiếu, thanh khoản, khối ngoại và "
        "biểu đồ trong phiên. Phần quan trọng là **đặt mã đó trong bối cảnh "
        "VNINDEX hoặc VN30**, chứ không chỉ đọc giá."
    )
    st.caption(
        f"Đang xem dữ liệu ngày {chosen_date}. Bộ thu thập hiện ghi theo những "
        "mã đã đăng ký và thực sự phát bản tin; đây không phải kho dữ liệu "
        "của mọi mã niêm yết. Dữ liệu có thể trễ hoặc thiếu."
    )
    requested=str(st.query_params.get("symbol") or "").strip().upper()
    if requested and not clean_stock_symbol(requested):
        st.warning("Mã trên liên kết không hợp lệ. Hãy nhập mã gồm 2–8 chữ/số.")
        requested=""
    # Do not run a random alphabetical ticker report for every new visitor.
    # The user selects a symbol, follows a validated URL or opens it from
    # the heatmap; all three actions are deliberate.
    default=requested or ""
    field_key=f"vb_stock_lookup_{chosen_date}"
    last_link_key=f"vb_stock_requested_{chosen_date}"
    if field_key not in st.session_state:
        st.session_state[field_key]=default
    if requested and requested != st.session_state.get(last_link_key):
        st.session_state[field_key]=requested
        st.session_state[last_link_key]=requested

    st.text_input(
        "Mã muốn tra cứu",
        key=field_key,
        max_chars=8,
        placeholder="Ví dụ: FPT",
        help="Nhập mã chứng khoán HOSE đã được NEO phát bản tin; không cần mã hóa API.",
    )
    code=clean_stock_symbol(st.session_state.get(field_key,""))
    if symbols:
        st.caption(
            "Một số mã có dữ liệu trong ngày: "
            +", ".join(symbols[:14])
            +(" …" if len(symbols)>14 else "")
            +f". Tổng cộng {len(symbols)} mã có bản tin."
        )
    if not code:
        st.info("Nhập mã gồm 2–8 ký tự hợp lệ để bắt đầu tra cứu.")
        return
    if code not in symbols:
        st.info(
            f"Chưa có bản tin của **{code}** trong ngày {chosen_date}. "
            "Điều đó KHÔNG có nghĩa cổ phiếu này ngừng giao dịch hoặc không tồn tại; "
            "chỉ có nghĩa VPS chưa lưu được dữ liệu của mã trong ngày đã chọn."
        )
        return

    render_stock_analysis(query,chosen_date,chosen_index,index_df,code)


def render_stock_analysis(query,chosen_date,chosen_index,index_df,code):
    """Single source-backed research renderer, invoked only by stock lookup.

    The heatmap updates the chosen symbol; it never renders another copy.
    """
    code=clean_stock_symbol(code)
    if code is None:
        st.warning("Mã cổ phiếu không hợp lệ.")
        return
    stock=query(
        """SELECT symbol, observed_date, minute_bucket, received_at,
                  close_price, price_change, percent_price_change,
                  ref_price, total_trading_volume, total_trading_value,
                  foreign_net_value
           FROM ws_stock_snapshots
           WHERE observed_date=? AND symbol=?
           ORDER BY minute_bucket, received_at""",
        (chosen_date,code)
    )
    if stock.empty:
        st.warning("Danh sách mã đã lưu nhưng hiện không đọc được bản tin tương ứng.")
        return
    result=stock_story(code, stock.to_dict("records"),
                       index_df.to_dict("records"), chosen_index)
    if not result["available"]:
        st.warning(result["message"])
        return

    latest=result["last"]
    price=result["price"]
    pct=result["change"]
    a,b,c,d=st.columns(4)
    a.metric("Giá NEO gần nhất (đồng/CP)",
             format_vn_number(price,0) if price is not None else "—")
    b.metric("So với tham chiếu",
             ('+' if pct>0 else '')+format_vn_number(pct,2)+'%'
             if pct is not None else "—")
    c.metric("Số mốc 5 phút có bản tin",result["observations"])
    d.metric("Giờ VPS nhận bản tin",result["received"].strftime("%H:%M:%S"))

    with st.container(border=True):
        st.markdown("#### Diễn biến giá được ghi nhận")
        figure=go.Figure()
        for i,segment in enumerate(result["plot_segments"]):
            figure.add_trace(go.Scatter(
                x=[t for t,_ in segment],
                y=[p for _,p in segment],
                mode="lines+markers",
                name="Giá ghi nhận" if i==0 else None,
                showlegend=(i==0),
                line=dict(color="#7553A5",width=2.5),
                marker=dict(color="#7553A5",size=6),
                hovertemplate="%{x|%d/%m %H:%M} · %{y:,.0f} đồng/CP<extra></extra>",
            ))
        figure.update_layout(
            height=350, margin=dict(l=30,r=25,t=18,b=35),
            paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(title="Khoảng 5 phút VPS lưu bản tin",showgrid=True),
            yaxis=dict(title="Giá NEO ghi nhận (đồng/CP)",showgrid=True),
            legend=dict(orientation="h",y=1.1),
        )
        st.plotly_chart(figure,use_container_width=True)
        st.caption(
            "Mỗi chấm là một bản tin được giữ lại trong khoảng 5 phút. "
            "Đường bị ngắt khi cách nhau trên 10 phút hoặc qua giờ nghỉ trưa; "
            "không nội suy giá trong các khoảng thiếu. "
            "Đây KHÔNG phải biểu đồ nến OHLC hoặc giá khớp từng giao dịch."
        )

    with st.container(border=True):
        st.markdown("#### 1. Cổ phiếu đang diễn biến ra sao?")
        st.write(result["snapshot"])
        st.markdown(f"#### 2. So với {chosen_index} tại mốc gần nhất")
        st.caption(
            f"Đây là so sánh theo thời điểm gần nhau trong dữ liệu đã lưu. "
            f"Không có nghĩa mã {code} bắt buộc thuộc rổ {chosen_index}, "
            "và cũng không chứng minh cổ phiếu sẽ tăng/giảm trong tương lai."
        )
        st.write(result["comparison"])
        st.markdown("#### 3. Thanh khoản và giao dịch khối ngoại")
        st.write(result["liquidity"])
        st.write(result["foreign_text"])
        st.markdown("#### 4. Nhìn lại các bản tin trong phiên")
        st.write(result["evolution"])

    st.markdown("#### Khi đọc các con số này, cần lưu ý")
    st.info(result["caveat"])
    st.caption(
        "Cách đọc phù hợp: giá và phần trăm thay đổi chỉ cho thấy tình trạng "
        "của mã tại các bản tin đã lưu. Đối chiếu với chỉ số giúp có thêm bối cảnh, "
        "nhưng không chứng minh mã sẽ tăng/giảm tiếp. "
        "Đây không phải khuyến nghị mua hoặc bán."
    )
