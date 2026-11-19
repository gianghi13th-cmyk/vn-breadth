"""Focused, printable PDF analysis reports selected from the VN-Breadth dashboard.

These are optional user-facing market reports, NOT the university final essay.
All figures are from persisted observations; there are no API calls or DB writes.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle,
)

from src.analytics.ws_breadth_analysis import (
    cumulative_ad_series, intraday_alignment, liquidity_change,
    net_breadth, session_is_well_covered,
)
from src.reports.pdf_report import (
    BLUE, DARK, GREY, LIGHT, VN, _breadth, _chart, _float, _fonts, _num, _page,
    _quality, build_pdf_report,
)

SECTION_TITLES = {
    "full": "Báo cáo tổng hợp",
    "overview": "Tổng quan thị trường và cảnh báo",
    "indicators": "Chỉ báo tài chính và độ rộng",
    "history": "Phân tích nhiều phiên (tối đa 10)",
    "stocks": "Cổ phiếu và chất lượng dữ liệu",
}


def _style():
    return {
        "title": ParagraphStyle("sectionTitle", fontName="VNBreadthBold",
            fontSize=17, leading=24, textColor=DARK, spaceAfter=6),
        "subtitle": ParagraphStyle("sectionSubtitle", fontName="VNBreadth",
            fontSize=8, leading=13, textColor=GREY, spaceAfter=12),
        "heading": ParagraphStyle("sectionHeading", fontName="VNBreadthBold",
            fontSize=11, leading=16, textColor=BLUE, spaceBefore=12, spaceAfter=7),
        "body": ParagraphStyle("sectionBody", fontName="VNBreadth",
            fontSize=9, leading=14, textColor=DARK, spaceAfter=7),
        "small": ParagraphStyle("sectionSmall", fontName="VNBreadth",
            fontSize=7.8, leading=12, textColor=GREY, spaceAfter=5),
        "cell": ParagraphStyle("sectionCell", fontName="VNBreadth",
            fontSize=8, leading=12, textColor=DARK),
        "head": ParagraphStyle("sectionHeadCell", fontName="VNBreadthBold",
            fontSize=7.8, leading=11, textColor=colors.white),
    }


def build_section_pdf(*, section: str, index_code: str, trading_date: str,
                      index_rows: list[dict], history_rows: list[dict],
                      stock_rows: list[dict], membership: dict | None = None) -> bytes:
    """Build a full report or just one self-contained, source-qualified section."""
    if section not in SECTION_TITLES:
        raise ValueError("Unknown report section")
    if index_code not in ("VNINDEX", "VN30"):
        raise ValueError("Unsupported index")
    if not index_rows:
        raise ValueError("Chưa có quan sát chỉ số để lập báo cáo")
    if section == "full":
        return build_pdf_report(
            index_code=index_code, trading_date=trading_date,
            index_rows=index_rows, history_rows=history_rows,
            stock_rows=stock_rows, membership=membership,
        )

    _fonts()
    rows = sorted(index_rows, key=lambda r: str(r.get("source_ts") or r.get("minute_bucket") or ""))
    last = rows[-1]
    history = sorted(
        (r for r in history_rows if str(r.get("trading_date", "")) <= trading_date),
        key=lambda r: str(r.get("trading_date", ""))
    )[-10:]
    complete = [r for r in history if session_is_well_covered(r)]
    info = membership or {}

    output = BytesIO()
    doc = BaseDocTemplate(output, pagesize=(210 * mm, 297 * mm),
                          leftMargin=17 * mm, rightMargin=17 * mm,
                          topMargin=18 * mm, bottomMargin=23 * mm,
                          title=f"VN-Breadth {SECTION_TITLES[section]} {trading_date}",
                          author="VN-Breadth academic research")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height,
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates(PageTemplate(id="report", frames=[frame], onPage=_page))
    styles = _style()

    def p(value, kind="body"):
        return Paragraph(escape(str(value)), styles[kind])

    def heading(value):
        story.append(p(value, "heading"))

    def table(columns, data, widths=None, limit=20):
        lines = [[p(x, "head") for x in columns]]
        lines += [[p("N/A" if x is None else x, "cell") for x in r]
                  for r in data[:limit]]
        if len(lines) == 1:
            story.append(p("Không có dữ liệu phù hợp.", "small"))
            return
        t = Table(lines, colWidths=widths or [doc.width / len(columns)] * len(columns),
                  repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BLUE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#F4F8FC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, -1), (-1, -1), .3, colors.HexColor("#C9D8E5")),
        ]))
        story.append(t)
        story.append(Spacer(1, 5))

    def chart(series, key, title):
        drawing = _chart(series, key, title)
        drawing.scale(doc.width / 490, 1)
        drawing.width = doc.width
        story.extend([drawing, Spacer(1, 7)])

    story = [
        p("VN-BREADTH | " + SECTION_TITLES[section].upper(), "title"),
        p(f"{index_code} | Ngày dữ liệu {trading_date} | Tạo lúc "
          f"{datetime.now(VN).strftime('%d/%m/%Y %H:%M')} (UTC+7)", "subtitle"),
        p("Nguồn: VPBankS NEO Market Stream -> Avro -> SQLite. "
          "Số liệu là quan sát cuối cùng đã lưu, không mặc định là giá đóng cửa.", "small"),
    ]

    if section == "overview":
        heading("01. Trạng thái thị trường")
        a, d = _float(last.get("advances")), _float(last.get("declines"))
        ad = int(a - d) if a is not None and d is not None else None
        nb = net_breadth(last.get("advances"), last.get("declines"), last.get("no_change"))
        table(["Chỉ tiêu", "Quan sát cuối"], [
            ("Điểm chỉ số", _num(last.get("index_value"))),
            ("% thay đổi so tham chiếu", _num(last.get("index_percent_change")) + "%"),
            ("Breadth Ratio", _num(_breadth(last)) + "%"),
            ("Net Breadth", _num(nb) + "%"),
            ("A - D", f"{ad:+,d}" if ad is not None else "N/A"),
            ("Giá trị giao dịch tích lũy (tỷ đồng)",
             _num((_float(last.get("total_value")) or 0) / 1e9)
             if _float(last.get("total_value")) is not None else "N/A"),
        ], widths=[doc.width * .63, doc.width * .37])
        status, reason = intraday_alignment(
            last.get("index_percent_change"), last.get("advances"), last.get("declines")
        )
        heading("02. Giải thích tín hiệu")
        story.append(p(reason))
        story.append(p(f"Trạng thái quy tắc: {status}. Đây là đối chiếu tức thời, "
                       "không phải dự báo và không cấu thành khuyến nghị mua/bán."))
        heading("03. Độ tin cậy dữ liệu")
        good, quality = _quality(rows, trading_date)
        story.append(p(quality))
        story.append(p("Mốc nguồn: " + str(last.get("source_ts") or "Không có") +
                       ". Mốc nhận: " + str(last.get("received_at") or "Không có"), "small"))

    elif section == "indicators":
        heading("01. Công thức và kết quả hiện tại")
        b = _breadth(last)
        nb = net_breadth(last.get("advances"), last.get("declines"), last.get("no_change"))
        a, d = _float(last.get("advances")), _float(last.get("declines"))
        diff = int(a - d) if a is not None and d is not None else None
        table(["Chỉ báo", "Giá trị"], [
            ("Breadth Ratio (%)", _num(b) + "%" if b is not None else "N/A"),
            ("Net Breadth (%)", _num(nb) + "%" if nb is not None else "N/A"),
            ("A - D", f"{diff:+,d}" if diff is not None else "N/A"),
        ])
        story.append(p("Breadth Ratio = A/(A+D) x 100%; Net Breadth = "
                       "(A-D)/(A+D+N) x 100%, trong đó N là số mã đứng giá. "
                       "Các trường hợp mẫu số bằng 0 được hiển thị N/A."))
        heading("02. Biểu đồ nội ngày")
        chart(rows, "index_value", "Diễn biến điểm chỉ số")
        chart([dict(r, breadth_ratio=_breadth(r)) for r in rows],
              "breadth_ratio", "Breadth Ratio nội ngày")
        heading("03. Chỉ báo qua nhiều phiên đủ độ phủ")
        adline = cumulative_ad_series(
            [dict(r, complete_session=True) for r in complete], max_sessions=10
        )
        if adline:
            story.append(p(f"A/D Line: {adline[-1]['ad_line']:+,d}, lũy kế qua "
                           f"{len(adline)} phiên đủ độ phủ; đặt gốc 0 trước phiên đầu."))
        else:
            story.append(p("A/D Line: chưa có phiên đủ độ phủ sơ bộ."))
        if len(complete) >= 2:
            lc = liquidity_change(complete[-1].get("total_value"),
                                  complete[-2].get("total_value"))
            story.append(p("Biến động giá trị giao dịch so phiên trước: " +
                           (_num(lc) + "%" if lc is not None else "N/A") +
                           ". Chỉ so sánh hai quan sát cuối của phiên đủ độ phủ."))
        else:
            story.append(p("Biến động thanh khoản: chưa đủ hai phiên đủ độ phủ."))
        story.append(p("Đủ độ phủ sơ bộ: >=140 snapshot/chỉ số, đầu không muộn "
                       "hơn 09:30 và cuối không sớm hơn 14:45. Không bảo đảm "
                       "mọi phút đều đầy đủ.", "small"))

    elif section == "history":
        heading("01. Chuỗi phiên quan sát gần nhất")
        table(["Ngày", "Điểm", "Breadth (%)", "A - D", "Độ phủ"], [
            (r.get("trading_date"), _num(r.get("index_value")),
             _num(_breadth(r), 1),
             (f"{int(float(r['advances']) - float(r['declines'])):+,d}"
              if _float(r.get("advances")) is not None
              and _float(r.get("declines")) is not None else "N/A"),
             "Sơ bộ đạt" if session_is_well_covered(r) else "Thiếu")
            for r in history
        ], widths=[doc.width * .22, doc.width * .18, doc.width * .2,
                    doc.width * .15, doc.width * .25], limit=10)
        heading("02. Kiểm chứng đối chiếu 5 phiên")
        if len(complete) >= 5:
            start, end = complete[-5], complete[-1]
            v0, v1 = _float(start.get("index_value")), _float(end.get("index_value"))
            b0, b1 = _breadth(start), _breadth(end)
            if None not in (v0, v1, b0, b1):
                dv, db = v1 - v0, b1 - b0
                reverse = (dv > 0 > db) or (dv < 0 < db)
                story.append(p(f"Từ {start['trading_date']} đến {end['trading_date']}: "
                               f"chỉ số {dv:+.2f} điểm, Breadth Ratio {db:+.2f} điểm %. "
                               + ("Hai biến ngược hướng." if reverse
                                  else "Không phát hiện hai biến ngược hướng.")))
            else:
                story.append(p("Các điểm cuối còn thiếu số liệu hợp lệ."))
        else:
            story.append(p(f"Hiện chỉ có {len(complete)}/5 phiên đạt độ phủ sơ bộ. "
                           "Chưa đưa ra kết luận phân kỳ 5 phiên."))
        story.append(p("Đây là so sánh hai đầu cửa sổ, không phải kiểm định thống kê "
                       "hay mô hình dự báo. Không suy diễn quan hệ nhân quả.", "small"))

    elif section == "stocks":
        heading("01. Danh sách và độ bao phủ cổ phiếu")
        expected = info.get("expected")
        actual = len(stock_rows)
        if isinstance(expected, int) and expected > 0:
            story.append(p(f"Có quan sát cho {actual}/{expected} cổ phiếu của nhóm "
                           f"được chọn. Những mã không phát bản tin sẽ không có bản ghi."))
        else:
            story.append(p(f"Có {actual} mã có bản ghi; chưa xác định được "
                           "tổng danh sách chính thức cho ngày chọn."))
        if info.get("as_of"):
            story.append(p(f"Danh sách thành phần từ {info.get('source', 'NEO')}, "
                           f"ngày {info.get('as_of')}.", "small"))
        heading("02. Bảng cổ phiếu có dữ liệu")
        ranked = sorted(stock_rows,
                        key=lambda r: _float(r.get("percent_price_change"))
                        if _float(r.get("percent_price_change")) is not None else -999,
                        reverse=True)
        table(["Mã", "Giá gần nhất", "% thay đổi", "NĐTNN ròng (tỷ đồng)"], [
            (r.get("symbol"), _num(r.get("close_price"), 0),
             _num(r.get("percent_price_change")),
             _num(_float(r.get("foreign_net_value")) / 1e9)
             if _float(r.get("foreign_net_value")) is not None else "N/A")
            for r in ranked
        ], widths=[doc.width * .17, doc.width * .24,
                    doc.width * .23, doc.width * .36], limit=25)
        heading("03. Dữ liệu và giới hạn")
        story.append(p(f"Chỉ số: {len(rows)} snapshot ở ngày {trading_date}. "
                       f"Lần đầu: {rows[0].get('minute_bucket', 'N/A')}; "
                       f"lần cuối: {rows[-1].get('minute_bucket', 'N/A')}."))
        story.append(p("Bản tin stockInfo dùng thời điểm máy nhận; không suy ra giờ "
                       "khớp lệnh chính xác nếu nguồn thiếu timestamp. "
                       "Mã chưa có dữ liệu không đồng nghĩa không có giao dịch."))

    story.append(Spacer(1, 8))
    story.append(p("Báo cáo tự động phục vụ nghiên cứu học thuật; "
                   "không phải khuyến nghị đầu tư hay báo cáo kết quả dự báo.", "small"))
    doc.build(story)
    return output.getvalue()
