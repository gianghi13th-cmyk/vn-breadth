"""VN-Breadth visual system: purple institutional design for Streamlit.

UI-only module. No external credentials, NEO calls, database writes or JS.
Every navigation link opens a real routed page; no placeholder menu actions.
"""
from __future__ import annotations

import streamlit as st
from urllib.parse import quote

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
.vb-topnav a.vb-active {
    border-bottom-color: #FF9E5C;
    color: #FFE0C8 !important;
}
.vb-topnav .vb-theme-link {
    display: inline-flex; align-items: center; gap: 7px;
    border: 1px solid #FFFFFF60; border-radius: 999px;
    padding: 9px 13px; white-space: nowrap;
}
.vb-topnav .vb-theme-link:hover {background: #FFFFFF19;}
@media (max-width: 1050px) {
    .vb-header {gap: 12px; padding: 14px clamp(16px, 3vw, 36px);}
    .vb-topnav {gap: 8px 14px;}
}
@media (max-width: 720px) {
    .vb-topnav {gap: 4px 13px;}
    .vb-topnav a {font-size: .77rem;}
}
 .vb-subnav {
    display: flex; flex-wrap: wrap; align-items: center;
    gap: 9px; padding: 11px clamp(20px, 4vw, 60px);
    border-bottom: 1px solid #E6DCEA;
    background: #FFFFFF;
}
.vb-subnav-kicker {
    color: #786780; font-size: .72rem; font-weight: 800;
    text-transform: uppercase; letter-spacing: .07em;
    margin-right: 16px; white-space: nowrap;
}
.vb-subnav a {
    color: #4B115F !important; font-weight: 700;
    font-size: .82rem; text-decoration: none !important;
    padding: 7px 13px; border: 1px solid transparent;
    border-radius: 99px; transition: background .15s, border-color .15s;
}
.vb-subnav a:hover, .vb-subnav a:focus-visible {
    color: #4B115F !important; background: #F4ECF8;
}
.vb-subnav a.vb-subnav-active {
    background: #EFE1F6; border-color: #D6B7E8;
    color: #4B115F !important;
}
@media (max-width: 720px) {
    .vb-subnav {gap: 5px; padding: 9px 16px;}
    .vb-subnav-kicker {width: 100%; margin-bottom: 2px;}
    .vb-subnav a {font-size: .76rem; padding: 7px 10px;}
}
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
    ("overview", "Thị trường"),
    ("history", "Phân tích"),
    ("stocks", "Cổ phiếu"),
    ("news", "Tin tức"),
    ("telegram", "Telegram"),
    ("events", "Kiểm chứng"),
    ("reports", "Báo cáo"),
)

# Main navigation groups. The original leaf routes remain valid deep links.
# Child links are real routes, so selecting a sub-page never renders the other
# sub-pages below it or loses the user's current light/dark theme.
NAV_CHILDREN = {
    "overview": (
        ("overview", "Tổng quan"),
        ("market", "Diễn biến"),
        ("indicators", "Chỉ báo"),
    ),
    "history": (
        ("history", "Lịch sử nhiều phiên"),
        ("comparison", "So sánh VNINDEX–VN30"),
    ),
    "events": (
        ("events", "Nhật ký tín hiệu"),
        ("investigation", "Điều tra lệch pha"),
        ("quality", "Chất lượng dữ liệu"),
    ),
}
PAGE_GROUP = {
    route: group
    for group, children in NAV_CHILDREN.items()
    for route, _ in children
}
VALID_PAGES = ({key for key, _ in PAGES}
               | set(PAGE_GROUP)
               | {"support"})

PAGE_INFO = {
    "overview": ("TỔNG QUAN THỊ TRƯỜNG", "Toàn cảnh thị trường", "Chỉ số, mức thay đổi, Breadth Ratio, số mã tăng trừ giảm và cảnh báo lệch pha từ dữ liệu đã lưu."),
    "market": ("DỮ LIỆU THEO PHÚT", "Diễn biến giao dịch", "Quan sát chỉ số, độ rộng, Net Breadth và số mã tăng – giảm theo thời gian. Di chuột để tra cứu và phát lại đồ thị."),
    "indicators": ("PHÂN TÍCH TÀI CHÍNH", "Các chỉ báo độ rộng", "Breadth Ratio, Net Breadth, đường A/D tích lũy và thay đổi giá trị giao dịch; chỉ so sánh phiên đáp ứng độ phủ."),
    "history": ("DỮ LIỆU NHIỀU PHIÊN", "Lịch sử và phân kỳ", "So sánh điểm chỉ số với độ rộng tại quan sát cuối của từng phiên. Cảnh báo khi chưa đủ số phiên đạt độ phủ."),
    "stocks": ("CỔ PHIẾU THÀNH PHẦN", "Tra cứu và phân tích cổ phiếu", "Tìm mã đã ghi qua NEO, xem giá, thanh khoản, khối ngoại, diễn biến trong phiên và đối chiếu với VNINDEX/VN30."),
    "news": ("TIN TỨC VÀ BỐI CẢNH", "Market News Context", "Tin RSS từ các nhà xuất bản, hiển thị theo thời gian công bố và dẫn nguồn gốc; không kết luận quan hệ nhân quả."),
    "investigation": ("TRUY XUẤT SỰ KIỆN", "Breadth Investigation", "Chọn một cụm mốc lệch pha đã lưu, xem bằng chứng và hậu kiểm. Mốc đơn lẻ chưa đủ điều kiện gửi cảnh báo Telegram."),
    "comparison": ("SO SÁNH HAI RỔ", "VNINDEX × VN30", "Đặt hai chỉ số trên cùng những mốc nguồn và khung giờ, đối chiếu % biến động, Breadth Ratio và mức chênh lệch độ rộng."),
    "events": ("KIỂM CHỨNG SỰ KIỆN", "Nhật ký tín hiệu & hậu kiểm", "Theo dõi các đợt lệch pha và phản ứng điểm chỉ số ở những mốc sau, chỉ trên dữ liệu quan sát thật và không tuyên bố khả năng dự báo."),
    "reports": ("BÁO CÁO NGHIÊN CỨU", "Xuất báo cáo PDF", "Lưu bản tin nhanh, báo cáo chuyên sâu hoặc phân tích một mã cổ phiếu dựa trên cùng dữ liệu và quy tắc tính như website."),
    "quality": ("KIỂM CHỨNG DỮ LIỆU", "Chất lượng thu thập", "Kiểm tra số ngày được lưu, mốc đầu/cuối và độ phủ thời gian. Độ phủ là đánh giá sơ bộ, không phải cam kết hoàn chỉnh."),
    "support": ("KẾT NỐI", "Liên hệ hỗ trợ", "Thông tin liên hệ của người phụ trách dự án VN-Breadth."),
    "telegram": ("TRỢ LÝ CANH THỊ TRƯỜNG", "VN-Breadth Market Companion", "Đăng ký cảnh báo VNINDEX/VN30, xem bản tin, biểu đồ và tra cứu mã ngay trong Telegram. Website là kênh nghiên cứu riêng."),
}



# Decorational SVG elements (vector line art). Not emojis or keyboard symbols.
ICON_PATHS = {
    "home": '<path d="m3 10 9-7 9 7"/><path d="M5 9v12h14V9"/><path d="M9 21v-7h6v7"/>',
    "overview": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/><path d="m13 16 2-3 2 1 2-4"/>',
    "market": '<path d="M3 17 9 11l4 3 8-9"/><path d="M16 5h5v5"/><path d="M3 21h18"/>',
    "indicators": '<path d="M4 19V5h16"/><path d="m7 14 4-4 3 3 5-7"/><circle cx="11" cy="10" r="1"/><circle cx="19" cy="6" r="1"/>',
    "history": '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 3v6h6"/><path d="M12 7v5l3 2"/>',
    "stocks": '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="7" cy="6" r="1.3"/><circle cx="14" cy="12" r="1.3"/><circle cx="10" cy="18" r="1.3"/>',
    "reports": '<path d="M6 2h9l5 5v15H6z"/><path d="M15 2v5h5"/><path d="M9 12h8M9 16h8"/>',
    "quality": '<path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z"/><path d="m9 12 2 2 4-4"/>',
    "support": '<path d="M4 14v-3a8 8 0 0 1 16 0v3"/><rect x="2" y="13" width="4" height="7" rx="2"/><rect x="18" y="13" width="4" height="7" rx="2"/><path d="M20 20c0 2-3 2-5 2h-2"/>',
    "comparison": '<path d="M3 6h18M3 18h18"/><path d="m8 3-4 3 4 3"/><path d="m16 15 4 3-4 3"/><circle cx="12" cy="12" r="2"/>',
    "events": '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M7 2v4M17 2v4M3 9h18"/><path d="m8 15 3 3 5-5"/>',
    "news": '<path d="M4 3h14v18H4zM7 7h8M7 11h8M7 15h5"/><path d="M18 7h3v12l-3 2"/>',
    "telegram": '<path d="m22 2-7 20-4-9-9-4 20-7Z"/><path d="M11 13 22 2"/>',
    "investigation": '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6M7 10h6M10 7v6"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M20 15.2A8.2 8.2 0 0 1 8.8 4a8.5 8.5 0 1 0 11.2 11.2Z"/>',
    "arrow": '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "phone": '<path d="M6.6 3h3L11 7l-2 2c1.5 2.8 3 4.3 5.9 5.9l2-2 4 1.4v3c0 1.1-.9 2-2 2C10 20.3 3.7 14 3.7 6c0-1.7 1.2-3 2.9-3Z"/>',
    "pin": '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.6"/>',
}

PAGE_ICONS = {
    "home": "home", "overview": "overview", "market": "market",
    "indicators": "indicators", "history": "history", "stocks": "stocks",
    "reports": "reports", "quality": "quality", "support": "support",
    "comparison": "comparison", "events": "events",
    "news": "news", "investigation": "investigation",
    "telegram": "telegram",
}


def icon_svg(name: str, size: int = 18) -> str:
    """Render a CSS-masked SVG element with no inline <svg> HTML.

    Streamlit sanitizes st.html and can silently drop inline SVG markup.
    CSS masks still use professionally drawn SVG vector paths, but the
    HTML sent to st.html contains only a plain safe <span>.
    """
    if name not in ICON_PATHS:
        raise KeyError(name)
    return (
        f'<span class="vb-icon vb-icon-{name} vb-icon-size-{int(size)}" '
        'aria-hidden="true"></span>'
    )


def vector_icon_css() -> str:
    """Encode designer SVG art as CSS masks, outside sanitized st.html."""
    css = [
        ".vb-icon {display:inline-block;flex:none;vertical-align:middle;"
        "width:18px;height:18px;background-color:currentColor;"
        "-webkit-mask-position:center;mask-position:center;"
        "-webkit-mask-repeat:no-repeat;mask-repeat:no-repeat;"
        "-webkit-mask-size:contain;mask-size:contain;}",
    ]
    for size in (16, 17, 18, 20, 25, 34):
        css.append(f".vb-icon-size-{size}{{width:{size}px;height:{size}px;}}")
    for name, paths in ICON_PATHS.items():
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'viewBox="0 0 24 24" fill="none" stroke="#000000" '
            'stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round">{paths}</svg>'
        )
        uri = "data:image/svg+xml," + quote(svg, safe="")
        css.append(
            f'.vb-icon-{name}{{-webkit-mask-image:url("{uri}");'
            f'mask-image:url("{uri}");}}'
        )
    return "\n".join(css)


def hero_chart_css() -> str:
    """Vector background for the conceptual hero chart, without inline SVG."""
    svg = """
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 430 230">
      <defs>
        <linearGradient id="a" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#FF9B60" stop-opacity=".28"/>
          <stop offset="1" stop-color="#FF9B60" stop-opacity="0"/>
        </linearGradient>
        <linearGradient id="b" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#E3C1FF" stop-opacity=".18"/>
          <stop offset="1" stop-color="#E3C1FF" stop-opacity="0"/>
        </linearGradient>
      </defs>
      <g stroke="#FFFFFF" stroke-opacity=".13" stroke-width="1">
        <path d="M12 30H417M12 75H417M12 120H417M12 165H417M12 210H417"/>
        <path d="M58 15V213M136 15V213M214 15V213M292 15V213M370 15V213"/>
      </g>
      <path d="M14 186L67 180 114 161 160 166 207 128 258 137 308 93 362 106 414 52V215H14Z" fill="url(#a)"/>
      <path d="M14 194L66 177 115 183 159 140 206 153 257 116 310 126 365 83 414 98V215H14Z" fill="url(#b)"/>
      <path d="M14 186L67 180 114 161 160 166 207 128 258 137 308 93 362 106 414 52"
            fill="none" stroke="#FFB17E" stroke-width="4.2" stroke-linejoin="round" stroke-linecap="round"/>
      <path d="M14 194L66 177 115 183 159 140 206 153 257 116 310 126 365 83 414 98"
            fill="none" stroke="#E3C1FF" stroke-width="3.1" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="414" cy="52" r="6" fill="#FFB17E" stroke="#FFFFFF" stroke-width="2"/>
      <circle cx="365" cy="83" r="4" fill="#E3C1FF"/>
    </svg>
    """
    uri = "data:image/svg+xml," + quote(" ".join(svg.split()), safe="")
    return f"""
    .vb-hero-visual .vb-illustration {{
        position:relative; display:block;
        width:100%; aspect-ratio:430 / 230; min-height:165px;
        background-image:url("{uri}");
        background-position:center; background-size:100% 100%;
        background-repeat:no-repeat;
        overflow:hidden;
        animation:vb-chart-arrive 1s ease-out both;
    }}
    .vb-hero-visual .vb-illustration::after {{
        content:""; position:absolute; inset:0;pointer-events:none;
        background:linear-gradient(105deg,transparent 38%,#FFFFFF16 50%,transparent 61%);
        transform:translateX(-120%);
        animation:vb-chart-scan 7s ease-in-out 1s infinite;
    }}
    .vb-chart-legend {{
        display:flex;flex-wrap:wrap;align-items:center;gap:16px;
        margin:7px 0 10px;font-size:.65rem;font-weight:700;color:#E4D4F1;
    }}
    .vb-chart-legend span {{display:inline-flex;align-items:center;gap:6px;}}
    .vb-chart-legend i {{
        display:inline-block;width:20px;height:3px;border-radius:3px;background:#FFB17E;
    }}
    .vb-chart-legend span:nth-child(2) i {{background:#E3C1FF;}}
    @keyframes vb-chart-arrive {{
        from {{opacity:0;transform:translateY(8px) scale(.985);}}
        to {{opacity:1;transform:translateY(0) scale(1);}}
    }}
    @keyframes vb-chart-scan {{
        0%,12% {{transform:translateX(-120%);}}
        55%,100% {{transform:translateX(120%);}}
    }}
    @media(prefers-reduced-motion:reduce){{
      .vb-hero-visual .vb-illustration,
      .vb-hero-visual .vb-illustration::after {{animation:none!important;}}
    }}
    """


def normalise_theme(value: str | None) -> str:
    return "dark" if value == "dark" else "light"


def page_url(page: str, theme: str) -> str:
    """Preserve Light/Dark mode between full-page Streamlit navigations."""
    return f"?page={page}&amp;theme={normalise_theme(theme)}"


ENHANCED_CSS = r"""
<style>
/* Purposeful animation: moving ambient light, chart draw and restrained lift. */
.vb-feature-grid { grid-template-columns:repeat(3,minmax(0,1fr)); }
@media(max-width:920px){ .vb-feature-grid {grid-template-columns:repeat(2,minmax(0,1fr));} }
@media(max-width:550px){ .vb-feature-grid {grid-template-columns:1fr;} }
.stApp {
    background-image:
      radial-gradient(circle at 10% 5%, rgba(119,57,156,.085), transparent 38%),
      radial-gradient(circle at 95% 25%, rgba(255,121,45,.055), transparent 31%);
    background-attachment: fixed;
}
.vb-header { position:relative; z-index:2; border-bottom:1px solid #A16EBB44; }
.vb-brand-bars { align-items:flex-end; }
.vb-brand-bars b { transition:height .25s ease, opacity .25s ease; }
.vb-brand:hover .vb-brand-bars b:nth-child(1) { height:19px; }
.vb-brand:hover .vb-brand-bars b:nth-child(2) { height:28px; }
.vb-brand:hover .vb-brand-bars b:nth-child(3) { height:23px; }
.vb-brand-name { font-weight:800; }
.vb-icon { flex:none; display:inline-block; vertical-align:middle; }
.vb-topnav { gap:clamp(5px,.6vw,13px); }
.vb-topnav a { display:inline-flex;align-items:center;gap:6px;white-space:nowrap; font-size:.76rem; }
.vb-topnav a .vb-icon { width:16px;height:16px;opacity:.92; }
.vb-theme-link {
    display:inline-flex; align-items:center; justify-content:center; gap:7px;
    background:#FFFFFF12; color:#fff !important; border:1px solid #FFFFFF4A;
    border-radius:999px; padding:9px 12px !important; margin-left:3px;
    font-size:.73rem !important; font-weight:800 !important;
    transition:background .25s,box-shadow .25s,transform .25s;
}
.vb-theme-link:hover { background:#FFFFFF24;transform:translateY(-2px);box-shadow:0 4px 16px #00000022; }
.vb-theme-link:focus-visible,.vb-topnav a:focus-visible { outline:2px solid #FFB780;outline-offset:3px; }
.vb-hero.vb-hero-plus {
    isolation:isolate;
    display:grid;
    grid-template-columns:minmax(0,1.12fr) minmax(0,.88fr);
    align-items:center;gap:clamp(25px,4vw,68px);
    text-align:left;
    padding:clamp(31px,4vw,61px) clamp(25px,4.4vw,70px);
    min-height:330px;
    border-radius:0 0 16px 16px;
    background:
      radial-gradient(circle at 80% 30%,#A85CC449,transparent 38%),
      linear-gradient(105deg,#320E48 4%,#55166D 54%,#39104C 100%);
}
.vb-hero.vb-hero-plus::before {
    animation:vb-grid-sweep 25s ease-in-out infinite alternate;
    opacity:.13;
}
.vb-hero.vb-hero-plus::after {
    width:260px;height:260px;
    bottom:-110px;right:20%;
    background:#D36FB4;opacity:.23;
    animation:vb-aura 8s ease-in-out infinite alternate;
}
.vb-hero-copy {position:relative;z-index:1;min-width:0;}
.vb-hero-plus .vb-page-kicker {
    display:inline-block;border:1px solid #FFFFFF42;border-radius:999px;
    background:#FFFFFF12;padding:7px 12px;font-size:.67rem;letter-spacing:.07em;
}
.vb-hero-plus h1 {
    max-width:700px !important;
    font-size:clamp(1.75rem,3vw,2.85rem) !important;
    line-height:1.22;margin:16px 0 !important;
}
.vb-hero-plus p {
    max-width:630px;color:#F2E4FC;
    font-size:clamp(.85rem,1.05vw,.98rem);line-height:1.75;
}
.vb-hero-actions {display:flex;flex-wrap:wrap;gap:12px;margin-top:24px;}
.vb-hero-cta {
    display:inline-flex;align-items:center;gap:9px;text-decoration:none !important;
    background:#FF792D;color:#fff !important;border:1px solid #FF792D;
    border-radius:9px;padding:11px 17px;font-size:.83rem;font-weight:800;
    box-shadow:0 8px 23px #FF792D22;transition:background .2s,transform .2s,box-shadow .2s;
}
.vb-hero-cta:hover {background:#E9631D;transform:translateY(-3px);box-shadow:0 9px 22px #FF792D4D;}
.vb-hero-cta-secondary {
    background:#FFFFFF0D;border-color:#FFFFFF69;box-shadow:none;
}
.vb-hero-cta-secondary:hover {background:#FFFFFF22;box-shadow:0 7px 16px #00000024;}
.vb-hero-features {display:flex;gap:8px;flex-wrap:wrap;margin-top:22px;}
.vb-hero-features span {
    color:#E9D8F2;background:#FFFFFF10;border:1px solid #FFFFFF1E;
    border-radius:99px;padding:6px 10px;font-size:.66rem;font-weight:700;
}
.vb-hero-visual {
    position:relative;min-width:0;overflow:hidden;
    background:linear-gradient(155deg,#FFFFFF18,#FFFFFF06);
    border:1px solid #FFFFFF40;border-radius:18px;
    padding:19px 20px 12px;
    box-shadow:0 18px 54px #10041D55,inset 0 1px 0 #FFFFFF2D;
    backdrop-filter:blur(5px);transform:rotate(-1.5deg);
    animation:vb-visual-float 7s ease-in-out infinite;
}
.vb-hero-visual-title {display:flex;gap:9px;align-items:center;font-size:.78rem;font-weight:800;color:#F9E7FE;}
.vb-hero-visual-dots {display:inline-flex;gap:5px;margin-left:auto;}
.vb-hero-visual-dots i {width:7px;height:7px;border-radius:50%;background:#FF9B67;opacity:.75;}
.vb-hero-visual-dots i:nth-child(2){background:#DEC8E9;}.vb-hero-visual-dots i:nth-child(3){background:#A985D4;}
.vb-hero-visual svg.vb-illustration {width:100%;height:auto;display:block;margin-top:10px;}
.vb-hero-chart-line {stroke-dasharray:680;stroke-dashoffset:680;animation:vb-chart-draw 2.8s .45s cubic-bezier(.17,.7,.31,1) forwards;}
.vb-hero-chart-line-alt {stroke-dasharray:680;stroke-dashoffset:680;animation:vb-chart-draw 3.2s .9s cubic-bezier(.17,.7,.31,1) forwards;}
.vb-hero-chart-point {animation:vb-aura 2.9s ease-in-out infinite alternate;transform-origin:center;}
.vb-hero-visual-bottom {display:flex;gap:9px;justify-content:space-between;align-items:center;flex-wrap:wrap;font-size:.65rem;color:#D9C9E6;}
.vb-hero-visual-caption {font-weight:800;letter-spacing:.05em;color:#FFC69D;}
.vb-feature-icon .vb-icon {width:34px;height:34px;stroke-width:1.7;}
.vb-feature-graphic {background:linear-gradient(130deg,#281139,#4C1A61);}
.vb-feature-graphic::after {
    position:absolute;content:"";width:120px;height:120px;border-radius:50%;
    top:-85px;left:60%;background:#B368D433;filter:blur(25px);
    transition:transform .3s ease,opacity .3s ease;
}
.vb-feature:hover .vb-feature-graphic::after {transform:translate(-30px,35px);opacity:1;}
.vb-support-item h3 {display:flex;gap:10px;align-items:center;}
.vb-support-item .vb-icon {width:19px;height:19px;}
@keyframes vb-chart-draw {to{stroke-dashoffset:0;}}
@keyframes vb-visual-float {0%,100%{transform:translateY(0) rotate(-1.5deg)}50%{transform:translateY(-7px) rotate(-.5deg)}}
@keyframes vb-aura {0%{opacity:.22;transform:scale(.96)}100%{opacity:.52;transform:scale(1.04)}}
@keyframes vb-grid-sweep {from{transform:translateX(-1%) skewY(-4deg) scale(1.17)}to{transform:translateX(3%) skewY(-4deg) scale(1.17)}}
@media(max-width:1120px){
  .vb-header {gap:11px;}
  .vb-brand {min-width:190px;}
  .vb-topnav a {font-size:.72rem;}
  .vb-topnav a .vb-icon {width:15px;height:15px;}
}
@media(max-width:900px){
  .vb-hero.vb-hero-plus {grid-template-columns:1fr;}
  .vb-hero-visual {max-width:630px;width:100%;margin:0 auto;}
  .vb-topnav {justify-content:flex-start;}
}
@media(max-width:530px){
  .vb-hero.vb-hero-plus {padding:25px 17px;gap:24px;}
  .vb-hero-visual {padding:13px 13px 7px;}
  .vb-hero-plus h1 {font-size:1.7rem!important;}
  .vb-theme-link {margin-left:0;}
}
@media(prefers-reduced-motion:reduce){
  .vb-hero.vb-hero-plus::before,.vb-hero.vb-hero-plus::after,
  .vb-hero-visual,.vb-hero-chart-line,.vb-hero-chart-line-alt,
  .vb-hero-chart-point {animation:none!important;}
  .vb-hero-chart-line,.vb-hero-chart-line-alt {stroke-dashoffset:0;}
}
</style>
"""

DARK_CSS = r"""
<style>
:root {
  color-scheme: dark;
  --vb-bg:#150B21; --vb-panel:#24152F;
  --vb-text:#F8F1FC;--vb-muted:#C8B8D4;--vb-border:#50375E;
}
.stApp {
    background:
      radial-gradient(circle at 9% 4%,#6F379D22,transparent 36%),
      radial-gradient(circle at 85% 42%,#EE773011,transparent 32%),
      #150B21 !important;
    color:var(--vb-text) !important;
}
[data-testid="stMainBlockContainer"] {color:var(--vb-text);}
[data-testid="stMarkdownContainer"] {color:var(--vb-text);}
[data-testid="stMarkdownContainer"] p {color:#D4C7DC;}
[data-testid="stCaptionContainer"] {color:#B9A7C7 !important;}
[data-testid="stCaptionContainer"] p {color:#B9A7C7 !important;}
.stApp h1,.stApp h2,.stApp h3 {color:#F1DDFD !important;}
.stApp .vb-hero h1,.stApp .vb-page-hero h1,.stApp .vb-footer h3 {color:#FFFFFF !important;}
[data-testid="stMetric"] {
  background:#281936 !important;border:1px solid #533B66!important;
  border-top:3px solid #B17AD5!important;box-shadow:0 5px 17px #00000027!important;
}
[data-testid="stMetricLabel"]{color:#DAC9E7!important;}
[data-testid="stMetricValue"]{color:#F5DEFF!important;}
[data-testid="stMetricDelta"]{color:#E7D5F2!important;}
[data-testid="stPlotlyChart"]{background:#251730!important;border-color:#50365B!important;}
[data-testid="stExpander"]{background:#281934!important;border-color:#4D375C!important;}
[data-testid="stDataFrame"]{background:#281934!important;border-color:#4D375C!important;}
[data-baseweb="select"]>div,[data-baseweb="input"]>div {
  background:#281A37!important;border-color:#63476F!important;color:#F3E9FA!important;
}
[data-baseweb="select"] [role="combobox"],
[data-baseweb="select"] span,
[data-baseweb="input"] input,
[data-testid="stSelectbox"] label,[data-testid="stRadio"] label,
[data-testid="stTextInput"] label {
  color:#F5EAFB!important;
}
[data-testid="stWidgetLabel"] {color:#F5EAFB!important;}
[data-testid="stAlert"] {border-color:#694D7B!important;}
.vb-page-hero {background:linear-gradient(115deg,#271035,#481C60 60%,#291139);}
.vb-home-intro p,.vb-home-step p {color:#CFBEDA!important;}
.vb-home-step,.vb-support-item,.vb-feature {
  background:#281A35!important;border-color:#50365F!important;color:#E9DDF1!important;
  box-shadow:0 5px 16px #00000025!important;
}
.vb-feature-title,.vb-home-step h3,.vb-support-item h3 {color:#F5E5FE!important;}
.vb-feature-desc,.vb-support-item p {color:#C9B6D7!important;}
.vb-support-item a {color:#E2BBFC!important;}
.vb-research-notice {background:#271932!important;color:#D7C5E4!important;border-color:#6E5180!important;}
.vb-research-notice strong {color:#F4E5FA;}
.vb-hero.vb-hero-plus {
  background:radial-gradient(circle at 80% 30%,#8A3AB344,transparent 40%),
             linear-gradient(110deg,#190C2B,#36124D 56%,#1D0B2D);
}
.vb-hero-visual {border-color:#B48ED052;background:linear-gradient(135deg,#FFFFFF18,#B4A1C008);}
.vb-footer,.vb-header {background:#260C3A;}
.vb-subnav {background:#291936!important;border-bottom-color:#5A436B!important;}
.vb-subnav-kicker {color:#C3A6D2!important;}
.vb-subnav a {color:#EADCF3!important;}
.vb-subnav a:hover,.vb-subnav a:focus-visible {background:#3C2950!important;color:#F8EEFF!important;}
.vb-subnav a.vb-subnav-active {
    background:#4F3069!important;border-color:#795A90!important;color:#FFE0C8!important;
}
.vb-footer p,.vb-footer a {color:#F2E6F9!important;}
.vb-home-cta {box-shadow:0 7px 17px #00000030;}
</style>
"""

def setup_theme(mode: str = "light"):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(ENHANCED_CSS.replace("</style>", vector_icon_css() + "\n" + hero_chart_css() + "\n</style>"), unsafe_allow_html=True)
    if normalise_theme(mode) == "dark":
        st.markdown(DARK_CSS, unsafe_allow_html=True)


def render_html(markup: str):
    """Render trusted project HTML directly, without Markdown parsing.

    st.html was added in Streamlit 1.33 (the project requires >=1.35).
    Markdown HTML block heuristics were exposing the 2nd–4th homepage cards
    as literal <a> source code. st.html uses sanitized HTML, not Markdown.
    """
    st.html(markup)


def render_header(page: str = "home", mode: str = "light"):
    """Six-item top navigation with contextual, real child-page links."""
    mode = normalise_theme(mode)
    active_group = PAGE_GROUP.get(page, page)
    links = "".join(
        '<a href="{href}" target="_self" class="{cls}" {current}>'
        '{icon}<span>{label}</span></a>'.format(
            href=page_url(key, mode),
            cls="vb-active" if key == active_group else "",
            current=(
                'aria-current="page"' if key == page else
                'aria-current="location"' if key == active_group else ""
            ),
            icon=icon_svg(PAGE_ICONS[key], 16),
            label=label,
        )
        for key, label in PAGES
    )
    next_mode = "dark" if mode == "light" else "light"
    theme_icon = icon_svg("moon" if next_mode == "dark" else "sun", 17)
    theme_label = "Chế độ tối" if next_mode == "dark" else "Chế độ sáng"
    switch = (
        f'<a class="vb-theme-link" target="_self" '
        f'href="{page_url(page, next_mode)}" role="button" '
        f'aria-label="Chuyển sang {theme_label.lower()}" '
        f'title="{theme_label}">{theme_icon}<span>{theme_label}</span></a>'
    )
    subnav = ""
    if active_group in NAV_CHILDREN:
        group_label = dict(PAGES)[active_group]
        child_links = "".join(
            '<a href="{href}" target="_self" class="{cls}" {current}>'
            '{label}</a>'.format(
                href=page_url(key, mode),
                cls="vb-subnav-active" if key == page else "",
                current='aria-current="page"' if key == page else "",
                label=label,
            )
            for key, label in NAV_CHILDREN[active_group]
        )
        subnav = (
            f'<nav class="vb-subnav" aria-label="Chức năng trong {group_label}">'
            f'<span class="vb-subnav-kicker">{group_label}</span>'
            f'{child_links}</nav>'
        )
    render_html(
        f"""
        <div class="vb-header">
          <div class="vb-brand">
            <div class="vb-brand-bars" aria-hidden="true"><b></b><b></b><b></b></div>
            <div><div class="vb-brand-name">VN-Breadth</div>
            <div class="vb-brand-sub">STOCK MARKET BREADTH ANALYTICS</div></div>
          </div>
          <nav class="vb-topnav" aria-label="Các nhóm chức năng VN-Breadth">
            {links}
            {switch}
          </nav>
        </div>
        {subnav}
        """
    )


def render_home_hero(mode: str = "light"):
    """Explain the real investor problem immediately, without mock price claims."""
    overview=page_url("overview",mode)
    stocks=page_url("stocks",mode)
    render_html(
        f"""
        <section class="vb-hero vb-hero-plus" aria-label="VN-Breadth giải quyết vấn đề gì">
          <div class="vb-hero-copy">
            <div class="vb-page-kicker">GÓC NHÌN ĐỘ RỘNG THỊ TRƯỜNG VIỆT NAM</div>
            <h1>VNINDEX xanh, nhưng nhiều cổ phiếu vẫn đỏ?</h1>
            <p>Một chỉ số tăng điểm không có nghĩa phần lớn cổ phiếu cùng tăng.
            <strong>VN-Breadth giúp bạn nhìn rõ điều đó</strong>: xem số mã tăng,
            giảm, nhận biết khi chỉ số và độ rộng đi ngược chiều,
            rồi kiểm tra diễn biến thực tế ở những bản tin tiếp theo.</p>
            <div class="vb-hero-actions">
              <a class="vb-hero-cta" target="_self" href="{overview}">
                Xem sức khỏe thị trường {icon_svg("arrow",17)}
              </a>
              <a class="vb-hero-cta vb-hero-cta-secondary" target="_self" href="{stocks}">
                {icon_svg("stocks",16)} Tra cứu cổ phiếu
              </a>
            </div>
            <div class="vb-hero-features">
              <span>VNINDEX và VN30</span>
              <span>Dữ liệu VPBankS NEO đã lưu</span>
              <span>Giải thích và kiểm chứng cảnh báo</span>
            </div>
          </div>
          <div class="vb-hero-visual" aria-label="Hình minh họa chỉ số và độ rộng khác nhau">
            <div class="vb-hero-visual-title">
              {icon_svg("market",18)} Điểm chỉ số &amp; độ rộng
              <span class="vb-hero-visual-dots" aria-hidden="true"><i></i><i></i><i></i></span>
            </div>
            <div class="vb-illustration" role="img"
                 aria-label="Hai đường đi khác nhau minh họa khái niệm, không phải dữ liệu thị trường"></div>
            <div class="vb-chart-legend" aria-hidden="true">
              <span><i></i> Diễn biến chỉ số</span>
              <span><i></i> Số mã tăng/giảm</span>
            </div>
            <div class="vb-hero-visual-bottom">
              <span class="vb-hero-visual-caption">MINH HỌA KHÁI NIỆM</span>
              <span>Không phải báo giá thực tế</span>
            </div>
          </div>
        </section>
        """
    )


def render_feature_cards(mode: str = "light"):
    """Navigation describes real tasks, not obscure financial acronyms."""
    features=[
        ("overview","THỊ TRƯỜNG ĐANG RA SAO?",
         "Xem trạng thái VNINDEX/VN30, số mã tăng giảm và lời giải thích bằng số liệu."),
        ("stocks","TÌM MỘT MÃ CỔ PHIẾU",
         "Tra cứu giá đã lưu, diễn biến, thanh khoản và so sánh với chỉ số."),
        ("market","DIỄN BIẾN TRONG PHIÊN",
         "Xem biểu đồ chỉ số, độ rộng và những khoảng không có dữ liệu."),
        ("events","SAU CẢNH BÁO THÌ SAO?",
         "Kiểm tra chỉ số thay đổi thế nào sau một đợt lệch pha đã ghi nhận."),
        ("investigation","VÌ SAO XUẤT HIỆN LỆCH PHA?",
         "Xem mốc phát hiện, dữ liệu chứng minh và kết quả hậu kiểm từng đợt."),
        ("comparison","VNINDEX KHÁC VN30 THẾ NÀO?",
         "Đối chiếu hai chỉ số ở các mốc nguồn tương ứng, không so số liệu lệch giờ."),
        ("quality","DỮ LIỆU CÓ ĐÁNG TIN KHÔNG?",
         "Kiểm tra ngày đã lưu, thời gian cập nhật và các khoảng trống thu thập."),
        ("reports","LƯU VÀ CHIA SẺ BÁO CÁO",
         "Tải bản tin nhanh, kết quả kiểm chứng hoặc báo cáo riêng một mã cổ phiếu."),
    ]
    cards="".join(
        f"""
        <a href="{page_url(key,mode)}" target="_self" class="vb-feature">
          <div class="vb-feature-graphic">
            <span class="vb-feature-icon">{icon_svg(key,34)}</span>
          </div>
          <div class="vb-feature-body">
            <div class="vb-feature-title">{title}</div>
            <div class="vb-feature-desc">{desc}</div>
          </div>
        </a>
        """
        for key,title,desc in features
    )
    render_html(
        '<div class="vb-section-tag">KHÁM PHÁ NHỮNG CHỨC NĂNG ĐANG CÓ</div>'
        '<h2>Chọn điều bạn muốn tìm hiểu</h2>'
        f'<nav class="vb-feature-grid" aria-label="Các công cụ VN-Breadth">{cards}</nav>'
    )


def render_home_intro(mode: str = "light"):
    """User-first explanation with careful financial and data limitations."""
    render_html(
        f"""
        <section class="vb-home-intro" aria-label="Mục đích của VN-Breadth">
          <div class="vb-section-tag">TẠI SAO CÓ VN-BREADTH?</div>
          <h2>Đừng chỉ nhìn VNINDEX tăng hay giảm</h2>
          <p>Khi VNINDEX xanh, bạn dễ nghĩ thị trường đang tích cực.
          Nhưng nếu số cổ phiếu giảm lại nhiều hơn số cổ phiếu tăng,
          mức tăng đó <strong>chưa lan tỏa tới đa số mã</strong>.
          VN-Breadth được xây dựng để giúp nhà đầu tư cá nhân và người học
          tài chính nhận ra sự khác biệt này bằng dữ liệu có thể kiểm tra lại.</p>
          <div class="vb-research-notice">
            <strong>Ví dụ cách đọc:</strong> Chỉ số tăng so với tham chiếu
            nhưng số mã giảm nhiều hơn số mã tăng. Hệ thống gọi đó là
            <strong>lệch pha</strong> — một hiện tượng cần quan sát thêm,
            <strong>không phải lệnh bán hay dự báo giá sẽ giảm</strong>.
          </div>
          <div class="vb-section-tag">WEBSITE GIÚP BẠN LÀM GÌ?</div>
          <h2>Từ câu hỏi thị trường đến bằng chứng cụ thể</h2>
        </section>
        <div class="vb-home-steps">
          <div class="vb-home-step">
            <span class="vb-step-number">01 · HIỂU THỊ TRƯỜNG</span>
            <h3>Chỉ số có được nhiều cổ phiếu ủng hộ?</h3>
            <p>Xem VNINDEX, VN30, số mã tăng/giảm, độ rộng và trạng thái
            đồng thuận hay lệch pha tại từng mốc đã lưu.</p>
          </div>
          <div class="vb-home-step">
            <span class="vb-step-number">02 · XEM TỪNG CỔ PHIẾU</span>
            <h3>Mã bạn quan tâm khác thị trường ra sao?</h3>
            <p>Tra cứu mã NEO đã ghi nhận, biểu đồ giá, thanh khoản,
            khối ngoại và đối chiếu mức biến động với chỉ số.</p>
          </div>
          <div class="vb-home-step">
            <span class="vb-step-number">03 · KIỂM CHỨNG &amp; THEO DÕI</span>
            <h3>Sau một cảnh báo, chuyện gì đã xảy ra?</h3>
            <p>Đối chiếu những bản tin sau sự kiện, kiểm tra dữ liệu thiếu,
            xuất báo cáo; có thể dùng Telegram để đăng ký nhận cảnh báo.</p>
          </div>
        </div>
        <div class="vb-research-notice">
          <strong>Dữ liệu và giới hạn:</strong> Nguồn chính là các bản tin
          VPBankS NEO đã được bộ thu thập lưu lại. Website không khẳng định
          có đủ mọi cổ phiếu, mọi phút giao dịch hoặc báo giá trực tiếp.
          Các nhận định mang tính mô tả và hỗ trợ tìm hiểu thị trường,
          không phải khuyến nghị mua/bán.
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
        f"""
        <div class="vb-support-list">
          <div class="vb-support-item">
            <h3>{icon_svg("mail", 20)} Email · Ms. Nghi</h3>
            <p><a href="mailto:nghivhgk24414h@st.uel.edu.vn">nghivhgk24414h@st.uel.edu.vn</a></p>
            <p>Liên hệ qua email để trao đổi về dự án hoặc phản hồi lỗi website.</p>
          </div>
          <div class="vb-support-item">
            <h3>{icon_svg("phone", 20)} Điện thoại</h3>
            <p><a href="tel:+84886364653">0886364653</a></p>
            <p>Nhấn vào số trên thiết bị hỗ trợ gọi điện.</p>
          </div>
          <div class="vb-support-item">
            <h3>{icon_svg("pin", 20)} Địa chỉ</h3>
            <p>669 Đỗ Mười, Khu phố 13,<br>
            phường Linh Xuân, TP. Hồ Chí Minh</p>
          </div>
        </div>
        """
    )


def render_footer(mode: str = "light"):
    nav = "".join(
        f'<p><a href="{page_url(key, mode)}" target="_self">{label}</a></p>'
        for key, label in ((*PAGES, ("support", "Hỗ trợ")))
    )
    render_html(
        f"""
        <footer class="vb-footer">
          <div>
            <div class="vb-footer-brand">{icon_svg("market", 25)} VN-Breadth</div>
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
