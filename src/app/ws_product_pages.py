"""Focused, read-only product screens. All financial evidence is source-derived."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from src.analytics.history_input import read_daily_price_csv
from src.analytics.ws_product_features import (
    investigate_events, ma_participation, market_health,
)
from src.news.rss_context import contextual_headlines, fetch_headlines

ROOT = Path(__file__).resolve().parents[2]


@st.cache_data(ttl=900, show_spinner=False)
def recent_news():
    """Bounded HTTPS RSS requests, shared for all viewers for fifteen minutes."""
    return fetch_headlines()


def render_health_card(df):
    health = market_health(df.to_dict("records"))
    st.subheader("Market Breadth Health · Sức khỏe độ rộng")
    a, b, c, d = st.columns(4)
    a.metric("Breadth trung bình", (
        f"{health['mean_breadth']:.1f}%"
        if health["mean_breadth"] is not None else "N/A"
    ))
    b.metric("Mốc Breadth >50%", f"{health['above_half']}/{health['valid_breadth_minutes']}")
    c.metric("Mốc lệch pha", str(health["divergent_minutes"]))
    d.metric("Mốc thiếu phân loại", str(health["unknown_minutes"]))
    st.info(health["status"] + ". Đây là nhận xét mô tả, không phải điểm sức khỏe được kiểm định.")
    st.caption("Mẫu số chỉ gồm phút nguồn duy nhất trong khung quan sát; tỷ lệ mốc "
               "không phải tỷ lệ thời gian giao dịch. Không đưa ra mức rủi ro/mua bán.")


def _headline_link(item):
    title = item["title"]
    st.write(title)
    st.caption(f"{item['source']} · {item['published_at'].strftime('%d/%m/%Y %H:%M')} "
               "(giờ Việt Nam)")
    st.link_button("Xem bài trên trang gốc", item["url"])


def render_investigation(df, index_code):
    st.subheader("Breadth Investigation · Điều tra sự kiện lệch pha")
    events = investigate_events(df.to_dict("records"))
    if not events:
        st.info("Không có đợt lệch pha trong các phút thực sự được ghi nhận của phiên này.")
        return
    labels = [
        f"{e['start'].strftime('%H:%M')}–{e['end'].strftime('%H:%M')} · {e['label']}"
        for e in events
    ]
    choice = st.selectbox("Chọn đợt lệch pha cần kiểm tra", range(len(events)),
                          format_func=lambda k: labels[k], key="investigate_event")
    event = events[choice]
    a, b, c = st.columns(3)
    a.metric("Số mốc trong đợt", event["source_points"])
    b.metric("Độ trải giữa hai mốc", f"{event['span_minutes']:.0f} phút")
    c.metric("Breadth lúc bắt đầu", (
        f"{event['breadth_start']:.1f}%" if event["breadth_start"] is not None else "N/A"
    ))
    st.warning(f"{event['label']}: tại thời điểm {event['start'].strftime('%H:%M')}, "
               "dấu biến động chỉ số khác dấu chênh lệch mã tăng - giảm.")
    st.caption(
        f"Mốc nguồn: {event['source_ts'] or 'N/A'} · Máy nhận: {event['received_at'] or 'N/A'} "
        "· Không suy ra đóng góp vốn hóa hay thời gian cảnh báo liên tục."
    )
    checks = [
        {
            "Sau": f"{h} phút",
            "Quan sát tại": f["checked_at"],
            "Thay đổi điểm": f["index_delta"],
            "Đối chiếu mô tả": f["description"],
        }
        for h, f in event["followups"].items()
    ]
    st.subheader("Hậu kiểm trên quan sát thật")
    st.dataframe(pd.DataFrame(checks), hide_index=True, width="stretch")
    st.caption("Hậu kiểm chỉ tra cứu quan sát +10/+15/+30 phút (dung sai +5), "
               "không nội suy, không qua giờ nghỉ trưa và không phải xác suất dự báo.")
    st.download_button(
        "Tải bằng chứng sự kiện (CSV)",
        pd.DataFrame(checks).to_csv(index=False).encode("utf-8-sig"),
        file_name=f"vn_breadth_investigation_{index_code}_{event['start'].date()}.csv",
        mime="text/csv",
    )
    with st.expander("Tin tức được xuất bản gần thời điểm phát hiện"):
        st.caption("Tin trùng thời gian KHÔNG chứng minh nguyên nhân biến động. "
                   "RSS chỉ cung cấp các tin gần đây, không phải kho lưu trữ lịch sử.")
        if st.button("Tra RSS gần sự kiện", key="investigate_news"):
            articles, errors = recent_news()
            relevant = contextual_headlines(articles, event["start"])
            if errors:
                st.caption("Một số nguồn RSS chưa phản hồi: " + "; ".join(errors))
            if relevant:
                for article in relevant:
                    st.caption(article["relative_time"])
                    _headline_link(article)
            else:
                st.info("Chưa có tin RSS còn truy xuất được quanh thời điểm sự kiện.")


def render_news_page():
    st.subheader("Market News Context · Tin tức thị trường")
    st.caption("Tin từ VnExpress, Vietstock, CafeF, VnEconomy và BNEWS/TTXVN. "
               "Chỉ đọc tiêu đề, thời gian đăng, tên báo và link bài gốc; "
               "không sao chép nội dung bài báo về VPS. "
               "Nguồn chưa kết nối được sẽ được thông báo riêng. "
               "Dữ liệu tin được lưu tạm tối đa 15 phút.")
    articles, errors = recent_news()
    if errors:
        st.warning("Một số nguồn RSS không phản hồi: " + "; ".join(errors))
    if not articles:
        st.info("Chưa lấy được dữ liệu RSS. Các phân tích chứng khoán vẫn hoạt động bình thường.")
        return
    sources = ["Tất cả"] + sorted({r["source"] for r in articles})
    picked = st.selectbox("Nguồn tin", sources, key="news_source")
    phrase = st.text_input("Tìm tiêu đề hoặc mã cổ phiếu", max_chars=40, key="news_search")
    shown = [
        row for row in articles
        if (picked == "Tất cả" or row["source"] == picked)
        and (not phrase or phrase.casefold() in row["title"].casefold())
    ][:30]
    st.caption(f"{len(shown)} tin phù hợp từ các RSS đang có. "
               "Thời gian xuất bản do nhà cung cấp RSS cung cấp.")
    for item in shown:
        _headline_link(item)
        st.divider()
    st.caption("VN-Breadth không xác nhận độ đúng của tin, không xếp hạng tác động "
               "và không suy luận quan hệ nhân quả giữa tin và giá.")


def render_ma_participation(selected_date):
    st.subheader("MA Participation · Độ rộng theo đường trung bình")
    st.caption("Chỉ tính khi có dữ liệu giá đóng cửa lịch sử thực, đủ 20/50/200 "
               "phiên riêng biệt cho từng mã. Không giả định thành phần VNINDEX/VN30.")
    source = os.environ.get("VNBREADTH_HISTORY_CSV", str(ROOT / "data" / "history_prices.csv"))
    prices, error = read_daily_price_csv(source)
    if error:
        st.info(error)
        st.code("trading_date,symbol,close_price,sector\n"
                "2026-11-20,FPT,<giá đóng cửa thực>,<ngành thực>", language="text")
        st.caption("Mẫu trên là định dạng cột, KHÔNG phải dữ liệu giá. "
                   "Cần nạp CSV từ nguồn dữ liệu được phép sử dụng.")
        return
    stats = ma_participation(prices, as_of=selected_date)
    a, b, c = st.columns(3)
    for widget, w in zip((a, b, c), (20, 50, 200)):
        value = stats["windows"][w]
        widget.metric(f"Cổ phiếu trên MA{w}",
                      f"{value['percentage']:.1f}%" if value["percentage"] is not None else "N/A",
                      help=f"Đủ {w} phiên: {value['eligible']} mã; thiếu: {value['missing']}")
    if not stats["stocks"]:
        st.warning("Không có quan sát lịch sử hợp lệ đến ngày đã chọn.")
        return
    summary = []
    for symbol, rows in stats["sector_participation"].items():
        summary.append({"Ngành": symbol,
                        "Số mã đủ MA20": rows["eligible"],
                        "% trên MA20": rows["percentage"]})
    if summary:
        st.subheader("Phân ngành từ CSV")
        st.dataframe(pd.DataFrame(summary), hide_index=True, width="stretch")
    st.subheader("Chi tiết theo mã")
    st.dataframe(pd.DataFrame(stats["stocks"]), hide_index=True, width="stretch")
    st.caption(stats["caveat"])
