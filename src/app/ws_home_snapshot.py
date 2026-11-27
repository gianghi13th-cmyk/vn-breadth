"""Small, live-from-SQLite homepage market highlights; no mock quotes.

The public homepage remains meaningful without a database. Financial
summaries are descriptive of the latest *stored* trading date, not live
exchange snapshots or forecasts.
"""
from __future__ import annotations

import sqlite3

import streamlit as st

from src.analytics.ws_home_highlights import home_takeaway


def render_home_snapshot(query):
    """Summarize both indices on the latest day recorded in the local DB."""
    st.markdown("### Thị trường trong phiên gần nhất đã lưu")
    st.caption(
        "Các nhận xét dưới đây chỉ dựa trên bản tin VPBankS NEO đã thực sự lưu "
        "trong hệ thống. Không phải giá trực tiếp hay giá đóng cửa được xác nhận."
    )
    try:
        days=query(
            "SELECT MAX(trading_date) AS latest_day FROM ws_index_snapshots"
        )
        if days.empty or days.iloc[0]["latest_day"] is None:
            st.info(
                "Hệ thống chưa lưu được bản tin chỉ số. "
                "Bạn vẫn có thể xem hướng dẫn, phương pháp và cách sử dụng bên dưới."
            )
            return
        latest=str(days.iloc[0]["latest_day"])
        data=query(
            """SELECT trading_date,index_code,minute_bucket,source_ts,
                      received_at,index_value,index_percent_change,
                      advances,declines,no_change
               FROM ws_index_snapshots
               WHERE trading_date=? AND index_code IN ('VNINDEX','VN30')
               ORDER BY minute_bucket, index_code""",
            (latest,),
        )
        rows=data.to_dict("records") if not data.empty else []
        summaries=[home_takeaway(rows,code) for code in ("VNINDEX","VN30")]
    except (sqlite3.Error, KeyError, ValueError, TypeError):
        st.info(
            "Chưa thể đọc phần điểm nhấn của phiên gần nhất. "
            "Các trang chức năng vẫn có thể được sử dụng để kiểm tra dữ liệu."
        )
        return

    if not any(summaries):
        st.info("Ngày vừa chọn chưa có phút nguồn đủ hợp lệ để nhận xét.")
        return
    st.caption(
        f"Phiên có bản tin gần nhất: {latest}. "
        "Trạng thái tại mốc cuối không đại diện cho cả phiên và "
        "không khẳng định phiên đang giao dịch."
    )
    columns=st.columns(2)
    for container,code,summary in zip(columns,("VNINDEX","VN30"),summaries):
        with container:
            with st.container(border=True):
                if summary is None:
                    st.markdown(f"#### {code}")
                    st.warning("Chưa có bản tin hợp lệ cho chỉ số này.")
                    continue
                st.markdown(f"#### {code} · {summary['label']}")
                st.metric("Điểm tại bản tin cuối",summary["value"])
                st.write(summary["change"])
                st.write("**Độ rộng:** "+summary["breadth"])
                st.write(summary["meaning"])
                st.markdown("**Điểm đáng chú ý khi xem cả phiên**")
                st.write(summary["key_finding"])
                st.caption(f"Bản tin nguồn: {summary['source_time']}. "
                           f"{summary['source_rows']} phút có dữ liệu trong mẫu.")
                with st.expander("Trong phiên có gì đáng chú ý?"):
                    st.write(summary["observations"])
                    st.caption(
                        "Một đợt lệch pha là tập các bản tin cùng trạng thái "
                        "theo quy tắc của hệ thống; không bảo đảm liên tục "
                        "ở mọi giây và không phải tín hiệu mua/bán."
                    )
    st.markdown(
        "[**Xem phân tích chi tiết và biểu đồ**](?page=overview) "
        "· [**Kiểm tra các đợt lệch pha**](?page=events) "
        "· [**Xem chất lượng dữ liệu**](?page=quality)"
    )
