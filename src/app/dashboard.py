
import sqlite3
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# =====================================
# 1. CAU HINH TRANG
# =====================================

st.set_page_config(
    page_title="VN-Breadth",
    page_icon="📊",
    layout="wide"
)

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "vn_breadth.db"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

st.title("📊 VN-Breadth")
st.caption(
    "He thong phan tich do rong va lech pha "
    "thi truong chung khoan Viet Nam"
)

st.info(
    "Du lieu tu VPBankS NEO API, "
    "duoc luu trong SQLite. "
    "Phien ban hien tai chua co WebSocket real-time."
)


# =====================================
# 2. DOC DATABASE
# =====================================

def read_database(query, params=None):
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            query,
            conn,
            params=params or ()
        )


if not DB_PATH.exists():
    st.error("Chua tim thay database VN-Breadth.")
    st.stop()


market_df = read_database("""
    SELECT *
    FROM market_observations
    ORDER BY collected_at DESC, id DESC
""")

stocks_df = read_database("""
    SELECT *
    FROM stock_observations
    ORDER BY collected_at DESC, id DESC
""")

if market_df.empty:
    st.warning("Chua co du lieu thi truong.")
    st.stop()

# Moi chi so chi giu ban ghi moi nhat
latest_market = market_df.drop_duplicates(
    subset=["index_code"],
    keep="first"
).copy()

if not stocks_df.empty:
    latest_stocks = stocks_df.drop_duplicates(
        subset=["symbol"],
        keep="first"
    ).copy()
else:
    latest_stocks = pd.DataFrame()


# =====================================
# 3. BO LOC
# =====================================

st.sidebar.header("Bo loc phan tich")

index_codes = sorted(
    latest_market["index_code"].tolist()
)

default_index = (
    index_codes.index("VNINDEX")
    if "VNINDEX" in index_codes
    else 0
)

selected_index = st.sidebar.selectbox(
    "Chon chi so",
    index_codes,
    index=default_index
)

if st.sidebar.button("Lam moi du lieu"):
    st.rerun()

st.sidebar.divider()

st.sidebar.caption(
    "Nut Lam moi chi doc lai SQLite. "
    "No khong goi NEO API."
)


# =====================================
# 4. TINH CHI BAO
# =====================================

selected = latest_market[
    latest_market["index_code"] == selected_index
].iloc[0]

index_value = selected["index_value"]
index_change = selected["percent_change"]
advances = selected["advances"]
declines = selected["declines"]

valid_breadth = (
    pd.notna(advances)
    and pd.notna(declines)
    and advances >= 0
    and declines >= 0
    and advances + declines > 0
    and float(advances).is_integer()
    and float(declines).is_integer()
)

breadth_ratio = None
ad_difference = None

if valid_breadth:
    advances = int(advances)
    declines = int(declines)

    breadth_ratio = (
        advances / (advances + declines) * 100
    )

    ad_difference = advances - declines


# =====================================
# 5. THONG TIN THOI GIAN
# =====================================

st.subheader("Tong quan thi truong")

st.caption(
    f"Chi so: {selected_index} | "
    f"Thu thap luc: {selected['collected_at']}"
)

if pd.isna(selected["source_date"]):
    st.warning(
        "API chi so chua xac nhan ngay giao dich. "
        "Ngay quan sat la ngay VPS thu thap, "
        "khong phai ngay phien da duoc kiem chung."
    )

try:
    collected_at = datetime.fromisoformat(
        selected["collected_at"]
    )

    if collected_at.tzinfo is None:
        st.warning(
            "Thoi gian thu thap chua co mui gio."
        )
    else:
        hours_old = (
            datetime.now(VN_TZ)
            - collected_at.astimezone(VN_TZ)
        ).total_seconds() / 3600

        if hours_old > 1:
            st.warning(
                "Du lieu da duoc thu thap hon "
                "1 gio truoc. Khong nen coi "
                "day la gia hien tai."
            )

except (ValueError, TypeError):
    st.warning("Khong doc duoc thoi gian cap nhat.")


# =====================================
# 6. KPI
# =====================================

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        label=f"Diem {selected_index}",
        value=f"{index_value:,.2f}",
        delta=(
            f"{index_change:+.2f}%"
            if pd.notna(index_change)
            else None
        )
    )

with col2:
    st.metric(
        label="Breadth Ratio",
        value=(
            f"{breadth_ratio:.2f}%"
            if breadth_ratio is not None
            else "N/A"
        )
    )

with col3:
    st.metric(
        label="A-D Difference",
        value=(
            f"{ad_difference:+d}"
            if ad_difference is not None
            else "N/A"
        )
    )


# =====================================
# 7. PHAN TICH LECH PHA
# =====================================

st.subheader("Danh gia do rong thi truong")

if breadth_ratio is None:
    st.warning("Khong du du lieu de tinh do rong.")

else:
    if breadth_ratio > 50:
        st.success("So ma tang dang chiem uu the.")
    elif breadth_ratio < 50:
        st.warning("So ma giam dang chiem uu the.")
    else:
        st.info("So ma tang va giam dang can bang.")

    if pd.isna(index_change):
        st.info("Chua du du lieu bien dong chi so.")

    elif index_change > 0 and ad_difference < 0:
        st.error(
            "CANH BAO LECH PHA: Chi so tang "
            "nhung so ma giam chiem uu the."
        )

    elif index_change < 0 and ad_difference > 0:
        st.error(
            "CANH BAO LECH PHA: Chi so giam "
            "nhung so ma tang chiem uu the."
        )

    else:
        st.info(
            "Chua phat hien lech pha "
            "theo quy tac tai mot thoi diem."
        )


# =====================================
# 8. HAI DANG BIEU DO
# =====================================

st.subheader("Truc quan hoa thi truong")

chart1, chart2 = st.columns(2)

with chart1:
    st.markdown("**So ma tang va giam**")

    if valid_breadth:
        fig = go.Figure()

        fig.add_trace(
            go.Bar(
                x=["Tang", "Giam"],
                y=[advances, declines],
                text=[advances, declines],
                textposition="auto"
            )
        )

        fig.update_layout(
            yaxis_title="So luong co phieu",
            height=340
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )
    else:
        st.info("Chua co du lieu de ve bieu do.")

with chart2:
    st.markdown("**Co cau do rong thi truong**")

    if valid_breadth:
        fig = go.Figure(
            data=[
                go.Pie(
                    labels=["Tang", "Giam"],
                    values=[advances, declines],
                    hole=0.55
                )
            ]
        )

        fig.update_layout(height=340)

        st.plotly_chart(
            fig,
            use_container_width=True
        )
    else:
        st.info("Chua co du lieu de ve bieu do.")


# =====================================
# 9. SO SANH CAC CHI SO
# =====================================

st.subheader("So sanh cac chi so thi truong")

display_market = latest_market[
    [
        "index_code",
        "index_value",
        "percent_change",
        "advances",
        "declines",
        "collected_at"
    ]
].copy()

display_market.columns = [
    "Chi so",
    "Diem",
    "Bien dong (%)",
    "Ma tang",
    "Ma giam",
    "Thu thap luc"
]

st.dataframe(
    display_market,
    use_container_width=True,
    hide_index=True
)


# =====================================
# 10. DU LIEU CO PHIEU
# =====================================

st.subheader("Co phieu theo doi")

if latest_stocks.empty:
    st.info("Chua co du lieu co phieu.")

else:
    stock_codes = sorted(
        latest_stocks["symbol"].tolist()
    )

    selected_stocks = st.multiselect(
        "Chon co phieu",
        options=stock_codes,
        default=stock_codes
    )

    filtered_stocks = latest_stocks[
        latest_stocks["symbol"].isin(
            selected_stocks
        )
    ].copy()

    if filtered_stocks.empty:
        st.info("Chua chon co phieu.")
    else:
        st.dataframe(
            filtered_stocks[
                [
                    "symbol",
                    "market_code",
                    "trading_date",
                    "close_price",
                    "percent_change",
                    "trading_volume",
                    "trading_value"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )


# =====================================
# 11. PHUONG PHAP VA GIOI HAN
# =====================================

with st.expander("Phuong phap tinh va gioi han"):
    st.markdown("""
    **Breadth Ratio**

    BR = A / (A + D) × 100%

    **Advance-Decline Difference**

    AD = A - D

    Trong do:
    - A: So ma tang gia.
    - D: So ma giam gia.
    - Khong tinh ma dung gia trong mau so.

    **Canh bao lech pha:**
    - Chi so tang nhung AD am.
    - Chi so giam nhung AD duong.

    **Gioi han:**
    - Chi la phan tich tai mot thoi diem.
    - Chua xac nhan phan ky qua nhieu phien.
    - Chua co luong WebSocket real-time.
    - Du lieu co the cham so voi thi truong.
    - Khong phai khuyen nghi mua hoac ban.
    """)

st.divider()

st.caption(
    "VN-Breadth | Nguon: VPBankS NEO API "
    "| Python + SQLite + Streamlit"
)
