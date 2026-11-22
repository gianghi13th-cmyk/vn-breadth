"""VN-Breadth visual system: purple institutional design for Streamlit.

UI-only module. No external credentials, NEO calls, database writes or JS.
Every navigation link opens a real routed page; no placeholder menu actions.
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

/* Multi-page navigation, readable page intros, and purposeful motion */
.vb-topnav a { transition: color .18s ease, border-color .18s ease, transform .18s ease; }
.vb-topnav a:hover { color: #FFD1AE !important; transform: translateY(-1px); }
.vb-topnav a.vb-active {
    color: #FFC69D !important; border-bottom-color: #FF792D;
    font-weight: 800 !important;
}
.vb-header { animation: vb-fade-in .4s both; }
.vb-feature { animation: vb-rise .48s backwards; }
.vb-feature:nth-child(2) { animation-delay: .07s; }
.vb-feature:nth-child(3) { animation-delay: .14s; }
.vb-feature:nth-child(4) { animation-delay: .21s; }
.vb-feature:hover .vb-feature-icon { transform: scale(1.13) rotate(-3deg); }
.vb-feature-icon { display: inline-block; transition: transform .25s ease; }
.vb-hero { animation: vb-fade-in .7s both; }
.vb-hero h1, .vb-hero p { animation: vb-rise .65s both; }
.vb-hero p { animation-delay: .13s; }
.vb-page-hero {
    background: linear-gradient(115deg, #45115F 0%, #61217D 56%, #351042 100%);
    color: white; padding: 30px clamp(20px, 4vw, 55px);
    margin: 0 0 24px; border-radius: 0 0 13px 13px;
    border-bottom: 4px solid #FF792D;
    animation: vb-rise .4s both;
}
.vb-page-kicker { font-size: .72rem; font-weight: 800; letter-spacing: .12em; color: #FFD1B0; margin-bottom: 9px; }
.vb-page-hero h1 { color: white !important; font-size: clamp(1.55rem, 2.4vw, 2.1rem) !important; margin: 0 0 8px; }
.vb-page-hero p { margin: 0; max-width: 910px; color: #F6EBF8; font-size: .87rem; }
.vb-home-intro { padding: 30px 4px 4px; animation: vb-rise .5s both; }
.vb-home-intro h2 { font-size: clamp(1.3rem,2.1vw,1.85rem) !important; margin: 0 0 10px; }
.vb-home-intro p { color: #574F60; font-size: .91rem; max-width: 950px; }
.vb-home-steps { display:grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap:15px; margin: 16px 0 28px; }
.vb-home-step { background:white; border-radius:11px; padding:19px; border:1px solid #EDE4F0; box-shadow:0 3px 11px #4B115F0A; transition:transform .22s,box-shadow .22s; }
.vb-home-step:hover { transform: translateY(-4px); box-shadow:0 8px 20px #4B115F1C; }
.vb-step-number { font-size: .72rem; font-weight:800; color:#D9621F; letter-spacing:.1em; }
.vb-home-step h3 { font-size: .95rem !important; margin: 6px 0; }
.vb-home-step p { font-size:.78rem; margin:0; color:#65576A; }
.vb-home-cta {
    display:inline-flex; align-items:center; gap:9px; text-decoration:none !important;
    background:#FF792D; color:white !important; border-radius:9px;
    padding:13px 21px; font-size:.89rem; font-weight:800; 
    box-shadow:0 5px 15px #FF792D39; transition:transform .22s,background .22s,box-shadow .22s;
}
.vb-home-cta:hover, .vb-home-cta:focus-visible { transform:translateY(-3px); background:#E8661E; box-shadow:0 8px 22px #FF792D48; }
.vb-research-notice { background:#FFFFFF; border:1px solid #E8DCEE; border-left:4px solid #7A409B; padding:15px 18px; border-radius:9px; color:#584E65; font-size:.8rem; line-height:1.65; margin: 14px 0; }
.vb-support-list { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin: 20px 0 32px; }
.vb-support-item { padding:24px 18px; background:white; border:1px solid #E9DEED; border-radius:11px; box-shadow:0 3px 13px #4B115F0B; overflow-wrap:anywhere; }
.vb-support-item h3 { font-size:1.02rem !important; margin:0 0 14px; }
.vb-support-item a { color:#572078 !important; font-weight:700; }
.vb-support-item p { font-size:.84rem; color:#5E5367; }
[data-testid="stMetric"] { animation:vb-rise .45s both; transition:transform .22s,box-shadow .22s; }
[data-testid="stMetric"]:hover { transform:translateY(-3px); box-shadow:0 10px 21px #4B115F17; }
[data-testid="stPlotlyChart"] { animation:vb-fade-in .5s both; transition:box-shadow .25s; }
[data-testid="stPlotlyChart"]:hover { box-shadow:0 8px 26px #4B115F1C; }
[data-testid="stDownloadButton"] button { transition:transform .2s,box-shadow .2s !important; }
[data-testid="stDownloadButton"] button:hover { transform:translateY(-2px); box-shadow:0 7px 16px #FF792D44; }
@keyframes vb-rise { from { opacity:0; transform:translateY(13px); } to {opacity:1;transform:translateY(0);} }
@keyframes vb-fade-in { from {opacity:0;} to {opacity:1;} }
@media(max-width:950px) { .vb-home-steps,.vb-support-list {grid-template-columns:1fr;} }
@media(prefers-reduced-motion:reduce) {
  .vb-header,.vb-feature,.vb-hero,.vb-hero h1,.vb-hero p,.vb-page-hero,.vb-home-intro,
  [data-testid="stMetric"],[data-testid="stPlotlyChart"] { animation:none !important; }
  *,*::before,*::after { transition-duration:0.01ms !important; animation-duration:0.01ms !important; }
}
</style>
"""


PAGES = (
    ("home", "Trang chủ"),
    ("overview", "Tổng quan"),
    ("market", "Diễn biến"),
    ("indicators", "Chỉ báo"),
    ("history", "Lịch sử"),
    ("stocks", "Cổ phiếu"),
    ("reports", "Báo cáo PDF"),
    ("quality", "Chất lượng"),
    ("support", "Hỗ trợ"),
)

PAGE_INFO = {
    "overview": ("TỔNG QUAN THỊ TRƯỜNG", "Toàn cảnh thị trường", "Chỉ số, mức thay đổi, Breadth Ratio, số mã tăng trừ giảm và cảnh báo lệch pha từ dữ liệu đã lưu."),
    "market": ("DỮ LIỆU THEO PHÚT", "Diễn biến giao dịch", "Quan sát chỉ số, độ rộng, Net Breadth và số mã tăng – giảm theo thời gian. Di chuột để tra cứu và phát lại đồ thị."),
    "indicators": ("PHÂN TÍCH TÀI CHÍNH", "Các chỉ báo độ rộng", "Breadth Ratio, Net Breadth, đường A/D tích lũy và thay đổi giá trị giao dịch; chỉ so sánh phiên đáp ứng độ phủ."),
    "history": ("DỮ LIỆU NHIỀU PHIÊN", "Lịch sử và phân kỳ", "So sánh điểm chỉ số với độ rộng tại quan sát cuối của từng phiên. Cảnh báo khi chưa đủ số phiên đạt độ phủ."),
    "stocks": ("CỔ PHIẾU THÀNH PHẦN", "Danh sách cổ phiếu", "Tra cứu các mã có dữ liệu WebSocket, lọc theo rổ đã lưu, sắp xếp và tải bảng CSV."),
    "reports": ("BÁO CÁO NGHIÊN CỨU", "Xuất báo cáo PDF", "Tải báo cáo tổng hợp hoặc từng phần, sử dụng đúng dữ liệu ngày/chỉ số đang được chọn."),
    "quality": ("KIỂM CHỨNG DỮ LIỆU", "Chất lượng thu thập", "Kiểm tra số ngày được lưu, mốc đầu/cuối và độ phủ thời gian. Độ phủ là đánh giá sơ bộ, không phải cam kết hoàn chỉnh."),
    "support": ("KẾT NỐI", "Liên hệ hỗ trợ", "Thông tin liên hệ của người phụ trách dự án VN-Breadth."),
}


def setup_theme():
    st.markdown(CSS, unsafe_allow_html=True)


def render_html(markup: str):
    """Render HTML as one block, never as indented Markdown code fences."""
    st.markdown(" ".join(line.strip() for line in markup.splitlines()),
                unsafe_allow_html=True)


def render_header(page: str = "home"):
    """Full-page navigation using real query routes; not in-page scroll links."""
    links = "".join(
        '<a href="?page={key}" target="_self" class="{cls}" {current}>{label}</a>'.format(
            key=key,
            cls="vb-active" if key == page else "",
            current='aria-current="page"' if key == page else "",
            label=label,
        )
        for key, label in PAGES
    )
    render_html(
        f"""
        <div class="vb-header">
          <div class="vb-brand">
            <div class="vb-brand-bars" aria-hidden="true"><b></b><b></b><b></b></div>
            <div><div class="vb-brand-name">VN-Breadth</div>
            <div class="vb-brand-sub">STOCK MARKET BREADTH ANALYTICS</div></div>
          </div>
          <nav class="vb-topnav" aria-label="Các trang của VN-Breadth">
            {links}
          </nav>
        </div>
        """
    )


def render_home_hero():
    render_html(
        """
        <section class="vb-hero" aria-label="VN-Breadth là gì?">
          <div class="vb-page-kicker">NỀN TẢNG NGHIÊN CỨU THỊ TRƯỜNG CHỨNG KHOÁN VIỆT NAM</div>
          <h1>Thấy nhiều hơn một con số VNINDEX</h1>
          <p>VN-Breadth là website phân tích <strong>độ rộng thị trường chứng khoán</strong>:
          không chỉ theo dõi điểm chỉ số mà còn quan sát bao nhiêu mã đang tăng,
          giảm, đứng giá và liệu diễn biến chỉ số có đồng thuận với phần lớn cổ phiếu hay không.</p>
        </section>
        """
    )


def render_feature_cards():
    features = [
        ("overview", "▥", "TỔNG QUAN THỊ TRƯỜNG", "Điểm chỉ số, Breadth Ratio và cảnh báo lệch pha."),
        ("market", "↗", "DIỄN BIẾN THEO PHÚT", "Biểu đồ tương tác có thể phát lại và tra cứu dữ liệu."),
        ("indicators", "∑", "CHỈ BÁO TÀI CHÍNH", "Net Breadth, A/D Line và thay đổi thanh khoản."),
        ("stocks", "▤", "DANH SÁCH CỔ PHIẾU", "Rổ VNINDEX/VN30, bảng lọc và xuất CSV."),
    ]
    cards = "".join(
        f"""
        <a href="?page={key}" target="_self" class="vb-feature">
          <div class="vb-feature-graphic"><span class="vb-feature-icon">{icon}</span></div>
          <div class="vb-feature-body">
            <div class="vb-feature-title">{title}</div>
            <div class="vb-feature-desc">{desc}</div>
          </div>
        </a>
        """
        for key, icon, title, desc in features
    )
    # Markdown treats HTML lines indented by 4+ spaces as code blocks.
    # The cards are generated from a multiline template: compact them first,
    # otherwise the second/third card may appear as raw <a> and <div> text.
    cards_html = f'<nav class="vb-feature-grid" aria-label="Chức năng đã hoạt động">{cards}</nav>'
    st.markdown(" ".join(line.strip() for line in cards_html.splitlines()),
                unsafe_allow_html=True)


def render_home_intro():
    render_html(
        """
        <section class="vb-home-intro">
          <div class="vb-section-tag">GIỚI THIỆU DỰ ÁN</div>
          <h2>VN-Breadth dùng để làm gì?</h2>
          <p>Với dữ liệu WebSocket từ VPBankS NEO được giải mã Avro và lưu ở SQLite,
          website giúp người nghiên cứu theo dõi mức độ tham gia của các cổ phiếu
          vào xu hướng thị trường. Dữ liệu chỉ số, cổ phiếu và số liệu tích lũy
          được thể hiện bằng biểu đồ, bảng lọc và báo cáo PDF có thể tải về.</p>
          <p>Điểm quan trọng: <strong>chỉ số tăng không nhất thiết nghĩa là
          phần lớn cổ phiếu tăng</strong>. VN-Breadth giúp người xem đối chiếu hai chiều
          thông tin đó, đồng thời hiển thị cảnh báo khi chưa đủ dữ liệu để kết luận.</p>
        </section>
        <div class="vb-home-steps">
          <div class="vb-home-step">
            <span class="vb-step-number">01 · THU THẬP</span>
            <h3>Nhận và lưu dữ liệu</h3>
            <p>NEO WebSocket → Avro → SQLite; dữ liệu đã lưu được web đọc ở chế độ chỉ đọc.</p>
          </div>
          <div class="vb-home-step">
            <span class="vb-step-number">02 · PHÂN TÍCH</span>
            <h3>Đánh giá độ rộng</h3>
            <p>Đối chiếu điểm chỉ số, mã tăng – giảm, Breadth Ratio và các chuỗi đủ độ phủ.</p>
          </div>
          <div class="vb-home-step">
            <span class="vb-step-number">03 · KHAI THÁC</span>
            <h3>Tra cứu và báo cáo</h3>
            <p>Chọn phiên và rổ, đọc biểu đồ tương tác, xuất CSV hoặc PDF thực tế.</p>
          </div>
        </div>
        <a class="vb-home-cta" href="?page=overview" target="_self">Khám phá dữ liệu thị trường&nbsp; →</a>
        <div class="vb-research-notice">
          <strong>Thông tin minh bạch:</strong> VN-Breadth là đồ án nghiên cứu học thuật,
          không đưa ra khuyến nghị đầu tư. Dữ liệu chỉ phản ánh những phiên và mã thực sự
          đã thu thập; thời điểm ngoài giờ giao dịch không có nghĩa là feed đang phát bản tin mới.
        </div>
        """
    )


def render_page_intro(page: str):
    kicker, title, desc = PAGE_INFO[page]
    render_html(
        f"""
        <section class="vb-page-hero">
          <div class="vb-page-kicker">{kicker}</div>
          <h1>{title}</h1>
          <p>{desc}</p>
        </section>
        """
    )


def render_support_page():
    render_html(
        """
        <div class="vb-support-list">
          <div class="vb-support-item">
            <h3>✉ Email · Ms. Nghi</h3>
            <p><a href="mailto:nghivhgk24414h@st.uel.edu.vn">nghivhgk24414h@st.uel.edu.vn</a></p>
            <p>Liên hệ qua email để trao đổi về dự án hoặc phản hồi lỗi website.</p>
          </div>
          <div class="vb-support-item">
            <h3>☎ Điện thoại</h3>
            <p><a href="tel:+84886364653">0886364653</a></p>
            <p>Nhấn vào số trên thiết bị hỗ trợ gọi điện.</p>
          </div>
          <div class="vb-support-item">
            <h3>⌖ Địa chỉ</h3>
            <p>669 Đỗ Mười, Khu phố 13,<br>
            phường Linh Xuân, TP. Hồ Chí Minh</p>
          </div>
        </div>
        """
    )


def render_footer():
    nav = "".join(
        f'<p><a href="?page={key}" target="_self">{label}</a></p>'
        for key, label in (("home", "Trang chủ"), ("overview", "Tổng quan"),
                           ("indicators", "Chỉ báo"), ("stocks", "Cổ phiếu"),
                           ("reports", "Báo cáo PDF"))
    )
    render_html(
        f"""
        <footer class="vb-footer">
          <div>
            <div class="vb-footer-brand">▥ VN-Breadth</div>
            <p>Phân tích độ rộng thị trường chứng khoán Việt Nam.</p>
            <p>Đồ án học thuật · Không phải khuyến nghị đầu tư.</p>
            <p class="vb-footer-meta">Nguồn: VPBankS NEO API · Múi giờ: Việt Nam</p>
          </div>
          <div>
            <h3>Khám phá website</h3>
            {nav}
          </div>
          <div>
            <h3>Liên hệ hỗ trợ · Ms. Nghi</h3>
            <p>Email: <a href="mailto:nghivhgk24414h@st.uel.edu.vn">nghivhgk24414h@st.uel.edu.vn</a></p>
            <p>Điện thoại: <a href="tel:+84886364653">0886364653</a></p>
            <p>Địa chỉ: 669 Đỗ Mười, Khu phố 13,<br>
               phường Linh Xuân, TP. Hồ Chí Minh</p>
          </div>
        </footer>
        """
    )
