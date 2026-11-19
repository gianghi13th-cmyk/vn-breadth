"""VN-Breadth visual system: purple institutional design for Streamlit.

UI-only module. No external credentials, NEO calls, database writes or JS.
Every navigation link below has a real corresponding section on the dashboard.
"""
from __future__ import annotations

import streamlit as st

PURPLE = "#51146B"
PURPLE_DARK = "#3C0C53"
PURPLE_MID = "#6E2A91"
ORANGE = "#FF792D"
BG = "#F9F7FB"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700;800&display=swap');
:root {
    --vb-purple: #51146B;
    --vb-deep: #3C0C53;
    --vb-light: #F4ECF8;
    --vb-orange: #FF792D;
    --vb-ink: #272036;
    --vb-muted: #6C6576;
    --vb-stroke: #E7DDEE;
}
html, body, [class*="css"], [data-testid="stApp"], button, input, select, textarea {
    font-family: 'Montserrat', 'Be Vietnam Pro', 'Segoe UI', sans-serif !important;
}
.stApp {
    background: #F9F7FB;
    color: #272036;
}
header[data-testid="stHeader"] { background: transparent; height: 0; }
[data-testid="stToolbar"] { display: none; }
[data-testid="stMainBlockContainer"] {
    max-width: 1500px;
    padding-top: 0.25rem;
    padding-bottom: 1.5rem;
}
[data-testid="stMarkdownContainer"] p { line-height: 1.65; }
h1, h2, h3 {
    color: #4E1269 !important;
    font-family: 'Montserrat', 'Be Vietnam Pro', 'Segoe UI', sans-serif !important;
    font-weight: 750 !important;
    letter-spacing: -.025em;
}
h1 { font-size: clamp(1.5rem, 2.35vw, 2.15rem) !important; }
h2 { font-size: clamp(1.25rem, 1.8vw, 1.65rem) !important; }
h3 { font-size: clamp(1.1rem, 1.5vw, 1.4rem) !important; }
[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #EDE4F0;
    border-top: 3px solid #6E2A91;
    border-radius: 11px;
    padding: 16px 18px !important;
    box-shadow: 0 3px 13px rgba(59, 18, 76, .065);
    min-height: 112px;
}
[data-testid="stMetricLabel"] { color: #584A64 !important; font-weight: 600; }
[data-testid="stMetricValue"] { color: #43165C !important; font-weight: 750; }
[data-testid="stSelectbox"] label,
[data-testid="stRadio"] label,
[data-testid="stTextInput"] label { color: #4B235A !important; font-weight: 650; }
[data-baseweb="select"] > div,
[data-baseweb="input"] > div {
    background: #FFFFFF !important;
    border-color: #DCCBE6 !important;
    border-radius: 9px !important;
}
[data-testid="stDataFrame"] {
    border: 1px solid #E9DEED;
    border-radius: 11px;
    overflow: hidden;
}
[data-testid="stExpander"] {
    border: 1px solid #E9DEED;
    background: #FFFFFF;
    border-radius: 11px;
}
[data-testid="stAlert"] { border-radius: 10px; }
[data-testid="stPlotlyChart"] {
    border: 1px solid #EFE6F2;
    background: white;
    border-radius: 12px;
    padding: 7px;
    box-shadow: 0 2px 10px rgba(64, 29, 78, .04);
}
[data-testid="stDownloadButton"] button,
[data-testid="stButton"] button[kind="primary"] {
    background: #FF792D !important;
    color: white !important;
    border: 0 !important;
    border-radius: 9px !important;
    padding: .55rem 1.15rem !important;
    font-weight: 750 !important;
    box-shadow: 0 4px 11px rgba(255, 121, 45, .18);
}
[data-testid="stDownloadButton"] button:hover,
[data-testid="stButton"] button[kind="primary"]:hover {
    background: #EA651A !important;
}
[data-testid="stRadio"] [role="radiogroup"] { gap: .65rem; }
[data-testid="stRadio"] input:checked + div { background-color: #6E2A91 !important; }
.vb-header {
    width: 100%;
    min-height: 76px;
    background: #4B115F;
    display: flex;
    flex-wrap: wrap;
    gap: 20px;
    align-items: center;
    justify-content: space-between;
    padding: 15px clamp(20px, 4vw, 60px);
    color: #fff;
    border-radius: 0;
    box-shadow: 0 2px 7px rgba(27, 10, 35, .15);
}
.vb-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 220px;
}
.vb-brand-bars { display: flex; align-items: end; height: 31px; gap: 4px; }
.vb-brand-bars b { display: block; width: 8px; background: #FF792D; border-radius: 2px 2px 0 0; }
.vb-brand-bars b:nth-child(1) { height: 13px; }
.vb-brand-bars b:nth-child(2) { height: 21px; }
.vb-brand-bars b:nth-child(3) { height: 30px; }
.vb-brand-name { font-weight: 800; font-size: 1.3rem; letter-spacing: -.04em; line-height: 1.15; }
.vb-brand-sub { font-size: .57rem; opacity: .87; margin-top: 4px; letter-spacing: .035em; }
.vb-topnav { display: flex; flex-wrap: wrap; gap: clamp(7px, 1.1vw, 21px); align-items: center; }
.vb-topnav a {
    color: #FFFFFF !important; font-size: .82rem; font-weight: 600;
    text-decoration: none !important; padding: 7px 3px;
    border-bottom: 2px solid transparent;
}
.vb-topnav a:hover, .vb-topnav a:focus-visible { border-bottom-color: #FF792D; }
.vb-subnav {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 28px;
    padding: 12px clamp(20px, 4vw, 60px);
    border-bottom: 3px solid #EDE4F0;
    background: #FFFFFF;
    align-items: center;
}
.vb-subnav a {
    color: #4B115F !important; font-weight: 750;
    font-size: .81rem; text-decoration: none !important;
    padding: 5px 0;
}
.vb-subnav a:hover, .vb-subnav a:focus-visible { color: #D95A18 !important; }
.vb-hero {
    position: relative;
    min-height: 192px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
    padding: 34px 18px;
    isolation: isolate;
    overflow: hidden;
    color: #fff;
    background:
        linear-gradient(94deg, rgba(49, 8, 70, .95), rgba(85, 27, 112, .90), rgba(45, 14, 79, .95)),
        repeating-linear-gradient(90deg, transparent 0 54px, #FFFFFF1A 55px 56px),
        #43135F;
}
.vb-hero::before {
    position: absolute; content: "";
    inset: 0; z-index: -1; opacity: .14;
    background: repeating-linear-gradient(0deg, transparent 0 29px, #FFFFFF6B 30px 31px);
    transform: skewY(-4deg) scale(1.15);
}
.vb-hero::after {
    position: absolute; content: "";
    width: 60%; height: 65%; bottom: -70%; right: 4%; z-index: -1;
    background: #A963C2; filter: blur(70px); opacity: .26;
}
.vb-hero h1 {
    color: white !important; max-width: 920px;
    font-size: clamp(1.55rem, 2.8vw, 2.45rem) !important;
    line-height: 1.22;
    margin: 0 0 10px;
    font-weight: 800 !important;
}
.vb-hero p {
    max-width: 780px; color: #F9ECFF; margin: 0;
    font-weight: 500; font-size: .91rem; line-height: 1.65;
}
.vb-feature-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin: 22px 0 26px;
}
.vb-feature {
    display: block;
    background: white;
    padding: 0;
    border-radius: 11px;
    overflow: hidden;
    border: 1px solid #EDE4F0;
    text-decoration: none !important;
    box-shadow: 0 3px 12px rgba(64, 18, 82, .09);
    transition: box-shadow .15s, transform .15s;
}
.vb-feature:hover, .vb-feature:focus-visible {
    transform: translateY(-2px);
    box-shadow: 0 8px 22px rgba(64, 18, 82, .13);
}
.vb-feature-graphic {
    height: 85px; position: relative; overflow: hidden;
    background: #301342;
    display: flex; align-items: center; justify-content: center;
}
.vb-feature-graphic::before {
    content: ""; position: absolute; inset: 0; opacity: .3;
    background: repeating-linear-gradient(0deg, #FFFFFF24 0 1px, transparent 1px 19px),
                repeating-linear-gradient(90deg, #FFFFFF20 0 1px, transparent 1px 26px);
}
.vb-feature-icon {
    color: #FFC187; font-size: 2rem; font-weight: 750; position: relative;
    line-height: 1.2;
}
.vb-feature-body { padding: 14px 15px 16px; }
.vb-feature-title { font-size: .91rem; font-weight: 800; color: #4D1563; margin-bottom: 6px; }
.vb-feature-desc { color: #605968; font-size: .74rem; line-height: 1.6; }
.vb-section-anchor { height: 1px; scroll-margin-top: 18px; }
.vb-section-tag {
    color: #51146B;
    font-size: .76rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: .06em;
    margin: 20px 0 4px;
    border-left: 4px solid #FF792D;
    padding-left: 11px;
}
.vb-small-pill {
    display: inline-block; font-size: .75rem; font-weight: 700;
    color: #5E256F; background: #F4ECF8;
    border: 1px solid #E5D4EE; border-radius: 999px;
    padding: 5px 12px; margin: 6px 0 13px;
}
.vb-footer {
    margin: 36px 0 0;
    padding: 32px clamp(20px, 4vw, 60px);
    background: #4B115F;
    color: #FFFFFF;
    display: grid; grid-template-columns: 1.4fr 1fr 1.2fr;
    gap: 28px; border-radius: 0;
}
.vb-footer * { color: #FFFFFF; }
.vb-footer h3 { color: #FFFFFF !important; font-size: 1rem !important; margin: 4px 0 13px; }
.vb-footer p { color: #F2E8F5; font-size: .81rem; line-height: 1.8; margin: 4px 0; }
.vb-footer a { color: #FFFFFF !important; text-decoration: underline !important; text-underline-offset: 3px; }
.vb-footer a:hover { color: #FFC39C !important; }
.vb-footer-brand { font-size: 1.7rem; font-weight: 800; margin-bottom: 7px; }
.vb-footer-meta { margin-top: 21px !important; font-size: .71rem !important; opacity: .79; }
@media (max-width: 980px) {
    .vb-topnav { gap: 7px 14px; }
    .vb-feature-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .vb-footer { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 650px) {
    .vb-header { gap: 12px; padding: 15px; }
    .vb-subnav { padding: 12px 15px; gap: 6px 16px; }
    .vb-topnav a, .vb-subnav a { font-size: .73rem; }
    .vb-hero { min-height: 168px; padding: 24px 12px; }
    .vb-feature-grid { grid-template-columns: 1fr 1fr; gap: 9px; }
    .vb-feature-graphic { height: 56px; }
    .vb-feature-icon { font-size: 1.45rem; }
    .vb-feature-body { padding: 12px 10px; }
    .vb-feature-title { font-size: .8rem; }
    .vb-feature-desc { font-size: .71rem; }
    .vb-footer { grid-template-columns: 1fr; padding: 24px 18px; gap: 12px; }
    [data-testid="stMainBlockContainer"] { padding-left: .9rem; padding-right: .9rem; }
}
</style>
"""


def setup_theme():
    st.markdown(CSS, unsafe_allow_html=True)


def render_header():
    # These are working same-page links, not features without a backend.
    st.markdown(
        """
        <div class="vb-header">
          <div class="vb-brand">
            <div class="vb-brand-bars" aria-hidden="true"><b></b><b></b><b></b></div>
            <div><div class="vb-brand-name">VN-Breadth</div>
            <div class="vb-brand-sub">STOCK MARKET BREADTH ANALYTICS</div></div>
          </div>
          <nav class="vb-topnav" aria-label="Điều hướng chính">
            <a href="#vn-tong-quan">Tổng quan</a>
            <a href="#vn-du-lieu">Dữ liệu thời gian thực</a>
            <a href="#vn-chi-bao">Chỉ báo tài chính</a>
            <a href="#vn-lich-su">Lịch sử 10 phiên</a>
            <a href="#vn-co-phieu">Cổ phiếu</a>
            <a href="#vn-pdf">Báo cáo PDF</a>
            <a href="#vn-ho-tro">Hỗ trợ</a>
          </nav>
        </div>
        <div class="vb-subnav">
          <a href="#vn-tong-quan">Tổng quan thị trường</a>
          <a href="#vn-du-lieu">Biểu đồ chỉ số</a>
          <a href="#vn-do-rong">Độ rộng thị trường</a>
          <a href="#vn-chi-bao">Phân tích nhiều phiên</a>
          <a href="#vn-chat-luong">Chất lượng dữ liệu</a>
          <a href="#vn-co-phieu">Rổ cổ phiếu</a>
          <a href="#vn-pdf">Tải báo cáo</a>
        </div>
        <section class="vb-hero" aria-label="Giới thiệu VN-Breadth">
          <h1>VN-Breadth | Phân tích độ rộng thị trường</h1>
          <p>Dữ liệu chứng khoán Việt Nam từ VPBankS NEO WebSocket, lưu trữ SQLite,
          phân tích độ rộng và lệch pha, theo dõi tối đa 10 phiên và xuất PDF theo từng phần.</p>
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_feature_cards():
    # Links target real dashboard sections. No hypothetical integrations.
    st.markdown(
        """
        <nav class="vb-feature-grid" aria-label="Khám phá chức năng">
          <a href="#vn-tong-quan" class="vb-feature">
            <div class="vb-feature-graphic"><span class="vb-feature-icon">▥</span></div>
            <div class="vb-feature-body">
              <div class="vb-feature-title">TỔNG QUAN THỊ TRƯỜNG</div>
              <div class="vb-feature-desc">Điểm chỉ số, chênh lệch tăng giảm và trạng thái lệch pha.</div>
            </div>
          </a>
          <a href="#vn-chi-bao" class="vb-feature">
            <div class="vb-feature-graphic"><span class="vb-feature-icon">∑</span></div>
            <div class="vb-feature-body">
              <div class="vb-feature-title">CHỈ BÁO TÀI CHÍNH</div>
              <div class="vb-feature-desc">Breadth Ratio, Net Breadth, A/D Line và thanh khoản.</div>
            </div>
          </a>
          <a href="#vn-lich-su" class="vb-feature">
            <div class="vb-feature-graphic"><span class="vb-feature-icon">↗</span></div>
            <div class="vb-feature-body">
              <div class="vb-feature-title">LỊCH SỬ NHIỀU PHIÊN</div>
              <div class="vb-feature-desc">So sánh độ rộng với VNINDEX hoặc VN30 trong 5–10 phiên.</div>
            </div>
          </a>
          <a href="#vn-co-phieu" class="vb-feature">
            <div class="vb-feature-graphic"><span class="vb-feature-icon">▤</span></div>
            <div class="vb-feature-body">
              <div class="vb-feature-title">CỔ PHIẾU THEO RỔ</div>
              <div class="vb-feature-desc">Danh sách cổ phiếu nhận được, bộ lọc và xuất dữ liệu CSV.</div>
            </div>
          </a>
        </nav>
        """,
        unsafe_allow_html=True,
    )


def section_anchor(section_id: str, label: str = ""):
    """A real HTML anchor for the actual functional section below."""
    if label:
        st.markdown(
            f'<div id="{section_id}" class="vb-section-anchor"></div>'
            f'<div class="vb-section-tag">{label}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(f'<div id="{section_id}" class="vb-section-anchor"></div>',
                    unsafe_allow_html=True)


def render_footer():
    st.markdown(
        """
        <footer id="vn-ho-tro" class="vb-footer">
          <div>
            <div class="vb-footer-brand">▥ VN-Breadth</div>
            <p>Hệ thống phân tích độ rộng thị trường chứng khoán Việt Nam.</p>
            <p>Đồ án nghiên cứu tài chính; không phải khuyến nghị đầu tư.</p>
            <p class="vb-footer-meta">Nguồn dữ liệu: VPBankS NEO API · Thời gian: Asia/Ho_Chi_Minh</p>
          </div>
          <div>
            <h3>Chức năng</h3>
            <p><a href="#vn-tong-quan">Tổng quan thị trường</a></p>
            <p><a href="#vn-chi-bao">Chỉ báo và phân kỳ</a></p>
            <p><a href="#vn-co-phieu">Danh sách cổ phiếu</a></p>
            <p><a href="#vn-pdf">Xuất báo cáo PDF</a></p>
          </div>
          <div>
            <h3>Liên hệ hỗ trợ · Ms. Nghi</h3>
            <p>Email: <a href="mailto:nghivhgk24414h@st.uel.edu.vn">nghivhgk24414h@st.uel.edu.vn</a></p>
            <p>Điện thoại: <a href="tel:+84886364653">0886364653</a></p>
            <p>Địa chỉ: 669 Đỗ Mười, Khu phố 13,<br>
               phường Linh Xuân, TP. Hồ Chí Minh</p>
          </div>
        </footer>
        """,
        unsafe_allow_html=True,
    )
