"""VN-Breadth | PDF export aligned with the current website and Telegram companion.

Generates evidence-qualified Vietnamese analysis from stored VPBankS NEO rows.
No database connection, live fetch, predictions or simulated financial figures.
The illustration on the cover is decorative; every stated market figure is
computed from supplied index/history/stock observations.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from io import BytesIO
from statistics import median
from zoneinfo import ZoneInfo

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from src.analytics.ws_breadth_analysis import (
    cumulative_ad_series, intraday_alignment, liquidity_change,
    net_breadth, session_is_well_covered,
)
from src.analytics.ws_deep_analysis import (
    DIVERGENT, STATE_NAMES, compare_at_shared_minutes, event_followups,
    market_state, quality_by_index, stock_distribution,
    timeline_segments, _sorted_points, _row_stamp, _session,
)
from src.reports.pdf_report import _breadth, _float, _fonts, _num, _quality
from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_stock_insights import (
    clean_stock_symbol, stock_story,
    observed_stock_rows,
)

PURPLE = colors.HexColor("#4B115F")
DEEP = colors.HexColor("#301044")
INK = colors.HexColor("#292136")
VIOLET = colors.HexColor("#7A3CA1")
LAVENDER = colors.HexColor("#F4ECF8")
ORANGE = colors.HexColor("#FF792D")
PALE = colors.HexColor("#FAF7FC")
MUTED = colors.HexColor("#695D73")
RULE = colors.HexColor("#E8DEEE")
RED = colors.HexColor("#C34E64")
WHITE = colors.white
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
W, H = A4
LEFT = 19 * mm
RIGHT = 19 * mm
WIDTH = W - LEFT - RIGHT

SUBTITLES = {
    "full": "BÁO CÁO NGHIÊN CỨU CHUYÊN SÂU",
    "brief": "BẢN TIN PHÂN TÍCH THỊ TRƯỜNG",
    "ticker": "PHÂN TÍCH MÃ CỔ PHIẾU",
    "overview": "ĐÁNH GIÁ TỔNG QUAN THỊ TRƯỜNG",
    "indicators": "PHÂN TÍCH CHỈ BÁO VÀ ĐỘ RỘNG",
    "history": "SO SÁNH DIỄN BIẾN NHIỀU PHIÊN",
    "stocks": "PHÂN TÍCH CỔ PHIẾU VÀ ĐỘ PHỦ",
    "timeline": "TIMELINE CẢNH BÁO LỆCH PHA",
    "distribution": "PHÂN PHỐI VÀ DÒNG TIỀN CỔ PHIẾU",
    "comparison": "SO SÁNH VNINDEX VÀ VN30",
    "events": "NHẬT KÝ VÀ HẬU KIỂM TÍN HIỆU",
    "quality": "CHẤT LƯỢNG DỮ LIỆU CHUYÊN SÂU",
}


def _vn_number(value, places=2, signed=False):
    """Use the Vietnamese decimal/thousand notation shown on the web."""
    amount = _float(value)
    if amount is None:
        return "N/A"
    spec = f"+,.{places}f" if signed else f",.{places}f"
    return format(amount, spec).replace(",", "_").replace(".", ",").replace("_", ".")


def _fmt(x, places=2, suffix=""):
    return _vn_number(x, places) + suffix if _float(x) is not None else "N/A"


def _signed(x, places=2, suffix=""):
    return _vn_number(x, places, signed=True) + suffix if _float(x) is not None else "N/A"


def _pct_ratio(a, d):
    a, d = _float(a), _float(d)
    return None if a is None or d is None or a + d == 0 else 100 * a / (a + d)


def _observations(rows):
    return sorted(rows, key=lambda r: str(r.get("source_ts") or r.get("minute_bucket") or ""))


def _analysis_observations(rows):
    """Keep one real in-session source minute, excluding lunch and repeats.

    Raw saved observations are counted separately for the audit trail.  This
    prevents lunch-time repeats from biasing intraday breadth averages or
    being misread as active trading minutes.
    """
    return [row for _, row in _sorted_points(rows)]


def _valid_history(history, trading_date):
    ordered = sorted(
        (dict(r) for r in history if str(r.get("trading_date", "")) <= trading_date),
        key=lambda r: str(r.get("trading_date", "")),
    )[-10:]
    return ordered, [r for r in ordered if session_is_well_covered(r)]


def _styles():
    return {
        "section": ParagraphStyle("pr-section", fontName="VNBreadthBold",
            fontSize=16, leading=21, textColor=PURPLE, spaceAfter=7),
        "strap": ParagraphStyle("pr-strap", fontName="VNBreadthBold",
            fontSize=7.8, leading=11, textColor=ORANGE, spaceAfter=7),
        "lead": ParagraphStyle("pr-lead", fontName="VNBreadth",
            fontSize=9.6, leading=16, textColor=INK, spaceAfter=10),
        "body": ParagraphStyle("pr-body", fontName="VNBreadth",
            fontSize=8.7, leading=14.5, textColor=INK, spaceAfter=8),
        "small": ParagraphStyle("pr-small", fontName="VNBreadth",
            fontSize=7.8, leading=12.5, textColor=MUTED, spaceAfter=7),
        "h": ParagraphStyle("pr-h", fontName="VNBreadthBold",
            fontSize=10.3, leading=16, textColor=PURPLE, spaceBefore=8, spaceAfter=6),
        "label": ParagraphStyle("pr-label", fontName="VNBreadth",
            fontSize=7.5, leading=12, textColor=MUTED),
        "value": ParagraphStyle("pr-value", fontName="VNBreadthBold",
            fontSize=15, leading=20, textColor=PURPLE),
        "th": ParagraphStyle("pr-th", fontName="VNBreadthBold",
            fontSize=7.4, leading=10.5, textColor=WHITE),
        "cell": ParagraphStyle("pr-cell", fontName="VNBreadth",
            fontSize=7.4, leading=11.5, textColor=INK),
        "card": ParagraphStyle("pr-card", fontName="VNBreadth",
            fontSize=8.4, leading=14, textColor=INK),
    }


def _p(text, sty, kind="body"):
    return Paragraph(escape(str(text)), sty[kind])


def _section(story, sty, tag, title, intro=""):
    story += [_p(tag, sty, "strap"), _p(title, sty, "section")]
    if intro:
        story.append(_p(intro, sty, "lead"))


def _newpage(story):
    if story:
        story.append(PageBreak())


def _headline_cards(story, sty, metrics):
    widths = [WIDTH / len(metrics)] * len(metrics)
    top = [_p(label, sty, "label") for label, value in metrics]
    bottom = [_p(value, sty, "value") for label, value in metrics]
    t = Table([top, bottom], colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), WHITE),
        ("BOX", (0, 0), (-1, -1), .5, RULE),
        ("INNERGRID", (0, 0), (-1, -1), .3, RULE),
        ("LINEABOVE", (0, 0), (-1, 0), 2, VIOLET),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
        ("TOPPADDING", (0, 1), (-1, 1), 2),
    ]))
    story.extend([t, Spacer(1, 12)])


def _callout(story, sty, label, statement, accent=VIOLET):
    labelp = Paragraph(f'<font color="#4B115F"><b>{escape(str(label))}</b></font>',
                       sty["card"])
    textp = _p(statement, sty, "card")
    # One Table cell prevents a heading staying on the previous page while
    # its accompanying warning text spills alone to an almost empty next page.
    t = Table([[[labelp, Spacer(1, 3), textp]]],
              colWidths=[WIDTH], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LAVENDER),
        ("LINEBEFORE", (0, 0), (0, -1), 3, accent),
        ("LEFTPADDING", (0, 0), (-1, -1), 13),
        ("RIGHTPADDING", (0, 0), (-1, -1), 13),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.extend([KeepTogether([t, Spacer(1, 9)])])


def _table(story, sty, headers, data, proportions=None, cap=18,
           row_padding=7):
    if not data:
        story.append(_p("Không có bản ghi phù hợp để lập bảng.", sty, "small"))
        return
    lines = [[_p(h, sty, "th") for h in headers]]
    lines += [[_p("N/A" if value is None else value, sty, "cell") for value in row]
              for row in data[:cap]]
    proportions = proportions or [1.0 / len(headers)] * len(headers)
    tbl = Table(lines, colWidths=[WIDTH * x for x in proportions], repeatRows=1,
                hAlign="LEFT")
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), .3, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), row_padding),
        ("BOTTOMPADDING", (0, 0), (-1, -1), row_padding),
    ]))
    story.extend([tbl, Spacer(1, 12)])


def _chart_time_positions(rows, x0, x1, *, date_axis=False):
    """Real source-time x coordinates, not equally spaced saved row indices."""
    if date_axis:
        n = max(1, len(rows) - 1)
        return [x0 + (x1-x0)*i/n for i in range(len(rows))], None
    stamps = [_row_stamp(row) for row in rows]
    if not stamps or any(ts is None for ts in stamps):
        n = max(1, len(rows) - 1)
        return [x0 + (x1-x0)*i/n for i in range(len(rows))], None
    start = min(stamps)
    seconds = max(1.0, (max(stamps) - start).total_seconds())
    return [x0 + (x1-x0)*(ts-start).total_seconds()/seconds for ts in stamps], stamps


def _draw_source_line(graph, rows, coords, positions, stamps,
                      *, y0, y1, vmin, vmax, color, max_gap_minutes=5):
    """Split polylines across lunch, source gaps and missing values."""
    run = []
    last_i = None

    def flush():
        if len(run) >= 4:
            graph.add(PolyLine(run[:], strokeColor=color, strokeWidth=2.5))
        elif len(run) == 2:
            graph.add(Circle(run[0], run[1], 1.8,
                             fillColor=color, strokeColor=None))

    for i, value in coords:
        broken = last_i is not None and i != last_i + 1
        if stamps is not None and last_i is not None:
            step = (stamps[i]-stamps[last_i]).total_seconds()/60
            broken = broken or step > max_gap_minutes or _session(stamps[i]) != _session(stamps[last_i])
        if broken:
            flush()
            run = []
        run.extend([positions[i], y0 + (y1-y0)*(value-vmin)/(vmax-vmin)])
        last_i = i
    flush()


def _line_chart(story, sty, rows, key, label, color=VIOLET, date_axis=False,
                max_gap_minutes=5):
    w, h = WIDTH, 183
    drawing = Drawing(w, h)
    drawing.add(Rect(0, 0, w, h, fillColor=WHITE, strokeColor=RULE, strokeWidth=.8))
    drawing.add(Rect(0, h-4, w, 4, fillColor=color, strokeColor=None))
    drawing.add(String(15, h-24, label, fontName="VNBreadthBold",
                       fontSize=9.7, fillColor=PURPLE))
    coords = [(i, _float(r.get(key))) for i, r in enumerate(rows)
              if _float(r.get(key)) is not None]
    if len(coords) < 2:
        drawing.add(String(17, 76, "Chưa đủ hai quan sát hợp lệ để dựng đường biến động.",
                           fontName="VNBreadth", fontSize=8.3, fillColor=MUTED))
        story.extend([drawing, Spacer(1, 10)])
        return
    vmin, vmax = min(v for _, v in coords), max(v for _, v in coords)
    span = vmax-vmin
    pad = max(abs(span) * .13, .1 if abs(vmin) < 100 else 1)
    vmin -= pad
    vmax += pad
    if "BREADTH RATIO" in label:
        vmin, vmax = max(0, vmin), min(100, vmax)
    x0, x1, y0, y1 = 58, w - 18, 34, h - 46
    for j in range(4):
        y = y0 + (y1-y0) * j / 3
        val = vmin + (vmax-vmin) * j / 3
        drawing.add(Line(x0, y, x1, y, strokeColor=RULE, strokeWidth=.6))
        drawing.add(String(8, y-3, _fmt(val, 1),
                           fontName="VNBreadth", fontSize=7, fillColor=MUTED))
    xpositions, stamps = _chart_time_positions(rows, x0, x1, date_axis=date_axis)
    _draw_source_line(drawing, rows, coords, xpositions, stamps,
                      y0=y0, y1=y1, vmin=vmin, vmax=vmax, color=color,
                      max_gap_minutes=max_gap_minutes)
    for index, value in (coords[0], coords[-1]):
        x = xpositions[index]
        y = y0 + (y1-y0) * (value-vmin) / (vmax-vmin)
        drawing.add(Circle(x, y, 3, fillColor=ORANGE, strokeColor=WHITE, strokeWidth=1))
    labelkey = "trading_date" if date_axis else "minute_bucket"
    start = str(rows[0].get(labelkey, ""))
    end = str(rows[-1].get(labelkey, ""))
    if not date_axis:
        start, end = start[11:16], end[11:16]
    drawing.add(String(x0, 15, start, fontName="VNBreadth",
                       fontSize=7.5, fillColor=MUTED))
    drawing.add(String(x1-65, 15, end, fontName="VNBreadth",
                       fontSize=7.5, fillColor=MUTED))
    story.extend([drawing, Spacer(1, 10)])


def _breadth_bar(story, sty, a, d, flat):
    values = [_float(a), _float(d), _float(flat)]
    if any(v is None or v < 0 for v in values) or sum(values) == 0:
        story.append(_p("Cơ cấu tăng / giảm / đứng giá: thiếu dữ liệu hợp lệ.", sty, "small"))
        return
    total = sum(values)
    labels = ["Tăng", "Giảm", "Đứng giá"]
    palette = [VIOLET, RED, colors.HexColor("#A6A0AC")]
    drawing = Drawing(WIDTH, 70)
    drawing.add(String(0, 53, f"CƠ CẤU {int(total)} MÃ TẠI QUAN SÁT CUỐI",
                       fontName="VNBreadthBold", fontSize=8.8, fillColor=PURPLE))
    left, full_width = 0, WIDTH
    for v, color in zip(values, palette):
        length = full_width * v / total
        if length > 0:
            drawing.add(Rect(left, 29, length, 13, fillColor=color, strokeColor=WHITE, strokeWidth=.5))
        left += length
    widths = [0, WIDTH*.35, WIDTH*.67]
    for i, (value, label, color) in enumerate(zip(values, labels, palette)):
        drawing.add(Rect(widths[i], 6, 8, 8, fillColor=color, strokeColor=None))
        drawing.add(String(widths[i]+13, 5, f"{label}: {int(value)} ({_fmt(100*value/total,1)}%)",
                           fontName="VNBreadth", fontSize=7.4, fillColor=INK))
    story.extend([drawing, Spacer(1, 10)])


def _cover(canvas, doc, metadata):
    canvas.saveState()
    canvas.setFillColor(DEEP)
    canvas.rect(0, 0, W, H, fill=1, stroke=0)
    canvas.setFillColor(PURPLE)
    canvas.roundRect(15*mm, 20*mm, W-30*mm, H-40*mm, 15*mm, fill=1, stroke=0)
    canvas.setFillColor(colors.HexColor("#653078"))
    canvas.circle(W-15*mm, H-43*mm, 53*mm, fill=1, stroke=0)
    canvas.setFillColor(colors.HexColor("#7A3CA1"))
    canvas.circle(35*mm, 40*mm, 47*mm, fill=1, stroke=0)
    canvas.setFillColor(ORANGE)
    for i, height in enumerate((13, 24, 38)):
        canvas.roundRect(28*mm+i*5*mm, H-45*mm-height/2, 3.4*mm,
                         height, 2, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("VNBreadthBold", 19)
    canvas.drawString(50*mm, H-42*mm, "VN-BREADTH")
    canvas.setFont("VNBreadth", 8.2)
    canvas.drawString(50*mm, H-49*mm, "STOCK MARKET BREADTH ANALYTICS")
    canvas.setFillColor(colors.HexColor("#FFBE92"))
    canvas.setFont("VNBreadthBold", 9)
    canvas.drawString(28*mm, H-83*mm, metadata["tag"])
    canvas.setFillColor(WHITE)
    canvas.setFont("VNBreadthBold", 23)
    canvas.drawString(28*mm, H-99*mm, "BÁO CÁO PHÂN TÍCH")
    canvas.drawString(28*mm, H-111*mm,
                      "CỔ PHIẾU & THỊ TRƯỜNG" if metadata.get("kind") == "ticker"
                      else "ĐỘ RỘNG THỊ TRƯỜNG")
    canvas.setFont("VNBreadth", 11.8)
    canvas.setFillColor(colors.HexColor("#EEE0F7"))
    canvas.drawString(28*mm, H-128*mm, f'{metadata["code"]}   |   {metadata["date"]}')
    if metadata.get("group"):
        canvas.setFont("VNBreadth", 8.6)
        canvas.drawString(28*mm, H-136*mm,
                          "NHÓM CỔ PHIẾU: " + str(metadata["group"]).upper())
    canvas.setStrokeColor(colors.HexColor("#AB7CC1"))
    canvas.line(28*mm, H-143*mm, W-28*mm, H-143*mm)
    labels = metadata.get("cover_metrics") or [
        ("ĐIỂM CHỈ SỐ", metadata["index"]),
        ("SO VỚI THAM CHIẾU", metadata["change"]),
        ("BREADTH RATIO", metadata["breadth"]),
        ("CHÊNH LỆCH A - D", metadata["diff"]),
    ]
    for i, (label, value) in enumerate(labels):
        x = 28*mm+(i%2)*81*mm
        y = H-177*mm-(i//2)*40*mm
        canvas.setFillColor(colors.HexColor("#39164A"))
        canvas.roundRect(x, y, 74*mm, 32*mm, 8, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor("#D5BEDF"))
        canvas.setFont("VNBreadth", 7.4)
        canvas.drawString(x+7*mm, y+22*mm, label)
        canvas.setFillColor(WHITE)
        canvas.setFont("VNBreadthBold", 18)
        canvas.drawString(x+7*mm, y+9*mm, value)
    canvas.setFillColor(colors.HexColor("#E7C5F2"))
    canvas.setFont("VNBreadth", 8)
    canvas.drawString(28*mm, 43*mm, "Nguồn: VPBankS NEO Market Stream / Avro / SQLite")
    canvas.drawString(28*mm, 37*mm, "Chỉ sử dụng quan sát đã lưu. Không mặc định là giá đóng cửa.")
    canvas.setFillColor(colors.HexColor("#FFE0C4"))
    canvas.setFont("VNBreadth", 7)
    canvas.drawString(28*mm, 28*mm, "BÁO CÁO HỌC THUẬT  •  KHÔNG PHẢI KHUYẾN NGHỊ ĐẦU TƯ")
    canvas.restoreState()


def _interior(canvas, doc, metadata):
    canvas.saveState()
    canvas.setFillColor(PALE)
    canvas.rect(0, H-23*mm, W, 23*mm, stroke=0, fill=1)
    canvas.setFillColor(PURPLE)
    canvas.rect(0, H-23*mm, W, 2.4*mm, stroke=0, fill=1)
    canvas.setFont("VNBreadthBold", 10.5)
    canvas.setFillColor(PURPLE)
    canvas.drawString(LEFT, H-13*mm, "VN-BREADTH")
    canvas.setFont("VNBreadth", 7.3)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(W-RIGHT, H-13*mm, f'{metadata["code"]}   |   {metadata["date"]}')
    canvas.setStrokeColor(RULE)
    canvas.line(LEFT, 17*mm, W-RIGHT, 17*mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("VNBreadth", 7.2)
    canvas.drawString(LEFT, 11*mm, "VPBankS NEO Market Stream | Báo cáo nghiên cứu VN-Breadth")
    canvas.drawRightString(W-RIGHT, 11*mm, f'Trang {doc.page}')
    canvas.restoreState()


def _diagnostics(rows, last, trading_date):
    first = rows[0]
    last_value, first_value = _float(last.get("index_value")), _float(first.get("index_value"))
    points = None if first_value is None or last_value is None else last_value-first_value
    ratios = [_breadth(r) for r in rows]
    ratios = [x for x in ratios if x is not None]
    changes = [_float(r.get("index_value")) for r in rows]
    changes = [x for x in changes if x is not None]
    gaps = 0
    times = []
    for r in rows:
        try:
            times.append(datetime.fromisoformat(str(r.get("minute_bucket", ""))))
        except (TypeError, ValueError):
            pass
    for x, y in zip(times, times[1:]):
        same_side = (x.hour < 12 and y.hour < 12) or (x.hour >= 13 and y.hour >= 13)
        if same_side and (y-x).total_seconds() > 300:
            gaps += 1
    return {
        "first": first, "last": last,
        "point_delta": points,
        "observed_min": min(changes) if changes else None,
        "observed_max": max(changes) if changes else None,
        "breadth_min": min(ratios) if ratios else None,
        "breadth_max": max(ratios) if ratios else None,
        "breadth_mean": sum(ratios)/len(ratios) if ratios else None,
        "last_ratio": _breadth(last),
        "first_ratio": _breadth(first),
        "above_half": sum(x > 50 for x in ratios),
        "ratio_count": len(ratios),
        "large_gaps": gaps,
    }


def _executive(story, sty, context):
    rows, last = context["rows"], context["last"]
    diag = context["diag"]
    a, d, n = (_float(last.get(k)) for k in ("advances", "declines", "no_change"))
    diff = None if a is None or d is None else a-d
    index_change = _float(last.get("index_percent_change"))
    status, reason = intraday_alignment(index_change, a, d)
    _section(story, sty, "01  /  TÓM TẮT PHIÊN", "Nhận định điều hành",
             "VN-Breadth trả lời câu hỏi: khi chỉ số tăng hoặc giảm, "
             "số lượng cổ phiếu tăng/giảm có cùng chiều không? "
             "Phân tích từ dữ liệu NEO đã lưu, không phải khuyến nghị giao dịch.")
    _headline_cards(story, sty, [
        ("Điểm chỉ số", _fmt(last.get("index_value"))),
        ("Biến động", _signed(index_change, 2, "%")),
        ("Breadth Ratio", _fmt(diag["last_ratio"], 1, "%")),
        ("Net Breadth", _signed(net_breadth(a,d,n), 2, "%")),
    ])
    _breadth_bar(story, sty, a, d, n)
    editorial = market_story(rows, context["code"])
    _callout(story, sty, "TRẠNG THÁI: " + editorial["label"].upper(),
             editorial["meaning"],
             accent=ORANGE if status == "lech_pha" else VIOLET)
    story.append(_p(editorial["snapshot"], sty, "small"))
    story.append(_p("ĐIỂM ĐÁNG CHÚ Ý TRONG CẢ PHIÊN", sty, "h"))
    story.append(_p(editorial["key_finding"], sty, "small"))
    story.append(_p(editorial["coverage_note"], sty, "small"))
    story.append(_p(editorial["episodes"], sty, "small"))
    if a is not None and d is not None:
        story.append(_p(
            f"Với {int(a)} mã tăng và {int(d)} mã giảm, chênh lệch A - D "
            f"đạt {_signed(diff,0)} mã. Breadth Ratio {_fmt(diag['last_ratio'],1,'%')} "
            "chỉ đo tỷ trọng mã tăng trong các mã biến động giá (không tính mã đứng giá). "
            "Net Breadth bổ sung mã đứng giá vào mẫu số, vì vậy hai chỉ báo không đồng nhất.",
            sty,
        ))
    if index_change is not None:
        if index_change < 0 and diff is not None and diff < 0:
            conclusion = ("Chỉ số và số lượng mã biến động cùng chiều giảm tại thời điểm xét. "
                          "Đây là dấu hiệu đồng thuận ngắn hạn về mặt đếm mã, không chứng minh "
                          "toàn bộ cổ phiếu đóng góp giảm điểm như nhau.")
        elif index_change > 0 and diff is not None and diff > 0:
            conclusion = ("Chỉ số tăng đồng thời số mã tăng lớn hơn số mã giảm tại thời điểm xét. "
                          "Mức đồng thuận này chưa cho biết mức đóng góp theo tỷ trọng vốn hóa.")
        elif diff == 0:
            conclusion = ("Số mã tăng và giảm cân bằng nên A - D và Net Breadth bằng 0, "
                          "dù biến động chỉ số vẫn có thể khác 0 do phương pháp tính có trọng số.")
        else:
            conclusion = ("Quan hệ giữa chiều biến động chỉ số và chênh lệch tăng - giảm "
                          "cần được đánh giá theo quy tắc lệch pha và thời điểm quan sát.")
        story.append(_p(conclusion, sty))
    quality_ok, desc = _quality(rows, context["date"])
    _callout(story, sty,
             "KIỂM TRA PHẠM VI DỮ LIỆU",
             desc + (" Không mặc định quan sát cuối là giá đóng cửa." if quality_ok else
                     " Không suy luận trạng thái toàn phiên từ dữ liệu thiếu."),
             accent=VIOLET)
    # Do not append a redundant footnote after the final data-quality
    # callout: even one extra paragraph produces a nearly empty page
    # before the next chapter when the session has complete evidence.


def _quick_brief(story, sty, context):
    """Compact market brief using exactly the same rules as the website."""
    rows, last = context["rows"], context["last"]
    info = market_story(rows, context["code"])
    a, d = _float(last.get("advances")), _float(last.get("declines"))
    diff = a - d if a is not None and d is not None else None
    change = _float(last.get("index_percent_change"))
    headline = (
        "Chỉ số tăng, số mã tăng có chiếm ưu thế?" if change is not None and change > 0
        else "Chỉ số giảm, số mã giảm có chiếm ưu thế?" if change is not None and change < 0
        else "Chỉ số đi ngang hoặc thiếu biến động, độ rộng ra sao?"
    )
    # The brief is a shareable one-page analytical note after the cover.
    # Slightly tighter body spacing keeps a separate caveat page from
    # appearing while retaining the original market-story evidence.
    sty = dict(sty)
    sty["body"] = ParagraphStyle(
        "pr-brief-body", parent=sty["body"], fontSize=8.4,
        leading=12.7, spaceAfter=5,
    )
    sty["small"] = ParagraphStyle(
        "pr-brief-small", parent=sty["small"], fontSize=7.6,
        leading=11.4, spaceAfter=5,
    )
    sty["h"] = ParagraphStyle(
        "pr-brief-h", parent=sty["h"], spaceBefore=6, spaceAfter=4,
    )
    _section(
        story, sty, "01 / TÓM TẮT DỮ LIỆU ĐÃ LƯU", headline,
        "VN-Breadth đối chiếu biến động chỉ số với số mã tăng/giảm "
        "từ bản tin NEO đã lưu; không phải báo giá trực tiếp hay khuyến nghị.",
    )
    _headline_cards(story, sty, [
        ("Điểm chỉ số", _fmt(last.get("index_value"))),
        ("So với tham chiếu", _signed(last.get("index_percent_change"), 2, "%")),
        ("Tỷ lệ mã tăng", _fmt(_breadth(last), 1, "%")),
        ("A-D", _signed(diff, 0, " mã")),
    ])
    _callout(story, sty, "BẢN TIN CUỐI: " + info["label"], info["snapshot"])
    story.append(_p(info["meaning"], sty))
    story.append(_p("Điểm đáng chú ý của cả phiên", sty, "h"))
    story.append(_p(info["key_finding"], sty, "small"))
    story.append(_p(info["coverage_note"], sty, "small"))
    story.append(_p("Trong phiên đã lưu", sty, "h"))
    story.append(_p(info["session"], sty, "small"))
    story.append(_p(info["episodes"], sty, "small"))
    story.append(_p("Nên quan sát tiếp điều gì?", sty, "h"))
    story.append(_p(info["watch"], sty, "small"))
    source = last.get("source_ts") or last.get("minute_bucket") or "N/A"
    story.append(_p(
        f"Đối soát: {len(rows)} phút nguồn hợp lệ từ "
        f"{context['stored_count']} bản ghi đã lưu; mốc cuối {source}. "
        "Không tự lấp phút thiếu; mốc cuối chưa chắc là giá đóng cửa.",
        sty, "small",
    ))
    _callout(story, sty, "GIỚI HẠN CẦN BIẾT",
             info["caveat"], accent=ORANGE)


def _ticker_detail(story, sty, context):
    """Export the exact stock_story used by the web's single-stock view."""
    code = context.get("selected_symbol")
    records = context.get("stock_detail_rows") or []
    _section(
        story, sty, "PHẦN MỞ RỘNG / TRA CỨU CỔ PHIẾU",
        "Một cổ phiếu trong bối cảnh thị trường",
        "Số liệu chỉ từ những bản tin stockInfo NEO đã lưu. "
        "Giá khớp gần nhất không mặc nhiên là giá đóng cửa chính thức; "
        "các mốc 5 phút do VPS gom bản tin, không phải nến OHLC.",
    )
    if not code:
        _callout(story, sty, "CHƯA CHỌN MÃ",
                 "Vui lòng chọn mã thực sự có dữ liệu trên trang Báo cáo "
                 "trước khi xuất PDF phân tích một cổ phiếu.", accent=ORANGE)
        return
    result = stock_story(code, records, context["rows"], context["code"])
    if not result["available"]:
        _callout(story, sty, "CHƯA CÓ DỮ LIỆU " + code,
                 result["message"], accent=ORANGE)
        return
    _headline_cards(story, sty, [
        ("Mã cổ phiếu", code),
        ("Giá NEO gần nhất", _fmt(result["price"], 0) + " đ/CP"),
        ("% so tham chiếu", _signed(result["change"], 2, "%")),
        ("Mốc có bản tin", str(result["observations"])),
    ])
    story.append(_p("1. Giá và biến động ở bản tin cuối", sty, "h"))
    story.append(_p(result["snapshot"], sty))
    story.append(_p("2. So với " + context["code"], sty, "h"))
    story.append(_p(result["comparison"], sty))
    if result["observations"] >= 2:
        obs = observed_stock_rows(records, code)
        _line_chart(
            story, sty, obs, "close_price",
            "GIÁ NEO ĐÃ LƯU (ĐỒNG/CP) - KHÔNG PHẢI NẾN OHLC",
            VIOLET, max_gap_minutes=10,
        )
        story.append(_p(
            "Đồ thị ngắt đường khi cách nhau trên 10 phút hoặc qua nghỉ "
            "trưa, theo cùng cách hiển thị trên website.", sty, "small"))
    story.append(_p("3. Thanh khoản và giao dịch khối ngoại", sty, "h"))
    story.append(_p(result["liquidity"], sty))
    story.append(_p(result["foreign_text"], sty))
    # Keep the numbered heading and its evidence on the same page.
    # Previously the heading sat alone at the foot of a crowded page.
    story.append(KeepTogether([
        _p("4. Nhìn lại các mốc được ghi nhận", sty, "h"),
        _p(result["evolution"], sty),
    ]))
    _callout(story, sty, "GIỚI HẠN CỦA " + code,
             result["caveat"], accent=ORANGE)


def _intraday(story, sty, context):
    rows, diag = context["rows"], context["diag"]
    _section(story, sty, "02  /  DIỄN BIẾN NỘI PHIÊN", "Diễn biến nội phiên",
             "Hai đồ thị theo dữ liệu đã lưu: điểm chỉ số và Breadth Ratio được vẽ theo cùng thứ tự quan sát nhưng khác đơn vị trục tung.")
    _line_chart(story, sty, rows, "index_value", "ĐIỂM CHỈ SỐ QUA CÁC MỐC GHI NHẬN", VIOLET)
    breadthrows = [dict(r, breadth_ratio=_breadth(r)) for r in rows]
    _line_chart(story, sty, breadthrows, "breadth_ratio",
                "BREADTH RATIO (%) THEO THỜI GIAN", ORANGE)
    if diag["point_delta"] is not None:
        story.append(_p(
            f"Từ quan sát đầu đến quan sát cuối, chỉ số thay đổi "
            f"{_signed(diag['point_delta'])} điểm. Mức thay đổi này so với "
            "quan sát đầu trong cơ sở dữ liệu, KHÁC với phần trăm thay đổi "
            "so với giá tham chiếu hiển thị ở trang tổng quan.",
            sty,
        ))
    if None not in (diag["first_ratio"], diag["last_ratio"]):
        story.append(_p(
            f"Breadth Ratio đầu mẫu {_fmt(diag['first_ratio'],1,'%')}, "
            f"cuối mẫu {_fmt(diag['last_ratio'],1,'%')} "
            f"(thay đổi {_signed(diag['last_ratio']-diag['first_ratio'],1,' điểm phần trăm')}). "
            "Sự thay đổi phản ánh chuyển dịch trong số lượng mã tăng/giảm tại các mốc quan sát, "
            "không phải biến động lợi nhuận của danh mục đầu tư.",
            sty,
        ))
    story.append(_p(
        "Trục ngang biểu thị mốc thời gian từ dữ liệu nguồn. Khoảng nghỉ trưa và "
        "các khoảng không có quan sát không được nội suy thành giá hay Breadth Ratio mới.",
        sty, "small",
    ))


def _indicators(story, sty, context):
    rows, diag = context["rows"], context["diag"]
    last = rows[-1]
    _section(story, sty, "03  /  CẤU TRÚC ĐỘ RỘNG", "Cấu trúc độ rộng & mức độ bền",
             "Phân tích các thành phần của độ rộng thị trường trên những bản tin thực sự đã được lưu; không dùng dữ liệu mã cổ phiếu để giả định lại chỉ số.")
    n = diag["ratio_count"]
    share = 100 * diag["above_half"] / n if n else None
    _headline_cards(story, sty, [
        ("Breadth thấp nhất", _fmt(diag["breadth_min"],1,"%")),
        ("Breadth cao nhất", _fmt(diag["breadth_max"],1,"%")),
        ("Breadth trung bình", _fmt(diag["breadth_mean"],1,"%")),
        ("Mốc Breadth >50%", _fmt(share,1,"%")),
    ])
    diff_rows = []
    for r in rows:
        a, d = _float(r.get("advances")), _float(r.get("declines"))
        diff_rows.append(dict(r, ad_delta=(a-d if a is not None and d is not None else None)))
    _line_chart(story, sty, diff_rows, "ad_delta", "A - D TRÊN CÁC MỐC QUAN SÁT", VIOLET)
    nb_rows = [dict(r, netbreadth=net_breadth(r.get("advances"),r.get("declines"),
                                             r.get("no_change"))) for r in rows]
    _line_chart(story, sty, nb_rows, "netbreadth",
                "NET BREADTH (%) NỘI PHIÊN", ORANGE)
    story.append(_p(
        f"Breadth Ratio dao động trong khoảng {_fmt(diag['breadth_min'],1,'%')} "
        f"đến {_fmt(diag['breadth_max'],1,'%')}. Trong {n} mốc có mẫu số hợp lệ, "
        f"{diag['above_half']} mốc ghi nhận số mã tăng nhiều hơn số mã giảm "
        f"({_fmt(share,1,'%')}). Tỷ trọng này được tính trên các bản tin đã lưu, "
        "không thể hiện tỷ lệ thời gian giao dịch thực nếu mẫu quan sát không đều.",
        sty,
    ))
    story.append(_p(
        "Nếu giá trị A - D đổi dấu trong phiên, mức độ lan tỏa của chiều tăng/giảm "
        "đã thay đổi ở những mốc được ghi nhận. Tuy nhiên chỉ báo dạng đếm mã "
        "không đo được mức thay đổi giá, vốn hóa hoặc thanh khoản riêng từng cổ phiếu.",
        sty, "small",
    ))


def _history(story, sty, context):
    hist, complete = context["history"], context["complete"]
    _section(story, sty, "05  /  LỊCH SỬ NHIỀU PHIÊN", "Lịch sử và đánh giá phân kỳ",
             "Đối chiếu tối đa 10 ngày đã lưu; chỉ những phiên đạt tiêu chí độ phủ sơ bộ mới tham gia đánh giá xu hướng qua nhiều phiên.")
    _headline_cards(story, sty, [
        ("Ngày được lưu", str(len(hist))),
        ("Đạt độ phủ", str(len(complete))),
        ("Mục tiêu tối thiểu", "5 phiên"),
        ("Cửa sổ A/D", "10 phiên"),
    ])
    _table(story, sty, ["Ngày", "Điểm", "Breadth (%)", "A - D", "Độ phủ"],
           [
               (r.get("trading_date","N/A"), _fmt(r.get("index_value")),
                _fmt(_breadth(r),1),
                _signed((_float(r.get("advances"))-_float(r.get("declines")))
                        if None not in (_float(r.get("advances")),_float(r.get("declines")))
                        else None,0),
                "Đạt sơ bộ" if session_is_well_covered(r) else "Thiếu")
               for r in hist
           ], proportions=[.20,.20,.18,.18,.24], cap=10,
           row_padding=4)
    if len(complete) >= 5:
        start, end = complete[-5], complete[-1]
        x0,x1 = _float(start.get("index_value")),_float(end.get("index_value"))
        b0,b1 = _breadth(start),_breadth(end)
        if None not in (x0,x1,b0,b1):
            dx,db = x1-x0,b1-b0
            opp=(dx>0>db) or (dx<0<db)
            _callout(story, sty, "SO SÁNH HAI ĐẦU 5 PHIÊN",
                     f"Từ {start.get('trading_date')} đến {end.get('trading_date')}, "
                     f"chỉ số {_signed(dx)} điểm; Breadth Ratio {_signed(db,2,' điểm phần trăm')}. "
                     + ("Hai biến ngược hướng theo tiêu chí mô tả." if opp else
                        "Chưa quan sát thấy hai biến ngược hướng theo tiêu chí mô tả."))
        else:
            _callout(story, sty, "THIẾU ĐẦU VÀO",
                     "Cửa sổ đủ 5 phiên nhưng thiếu giá trị hợp lệ ở một đầu quan sát.")
    else:
        _callout(story, sty, "CHƯA ĐỦ BẰNG CHỨNG",
                 f"Mới có {len(complete)}/5 phiên đạt độ phủ sơ bộ. "
                 "Báo cáo không kết luận phân kỳ đa phiên hoặc tự điền ngày thiếu.", accent=ORANGE)
    adline = cumulative_ad_series(
        [dict(r, complete_session=True) for r in complete], max_sessions=10,
    )
    if len(adline) >= 2:
        _line_chart(story, sty, adline, "ad_line",
                    "A/D LINE TÍCH LŨY (CHỈ CÁC PHIÊN ĐỦ ĐỘ PHỦ)", VIOLET, date_axis=True)
    elif len(adline) == 1:
        _callout(story, sty, "CHƯA ĐỦ PHIÊN VẼ A/D LINE",
                 "Mới có một phiên đạt độ phủ sơ bộ; ghi nhận giá trị tích lũy "
                 "nhưng không tạo biểu đồ đường chỉ có một điểm.")
    if adline:
        story.append(_p(
            f"A/D Line hiện có {_signed(adline[-1]['ad_line'],0)} "
            f"sau {len(adline)} phiên đủ độ phủ trong cửa sổ lưu trữ. "
            "Đường cộng (mã tăng - mã giảm) từng phiên và được đặt gốc 0 trước ngày đầu "
            "của cửa sổ, không phải chuỗi A/D toàn lịch sử thị trường.",
            sty, "small",
        ))
    if len(complete) >= 2:
        x = liquidity_change(complete[-1].get("total_value"), complete[-2].get("total_value"))
        story.append(_p(
            "Giá trị giao dịch cuối hai phiên đủ độ phủ gần nhất: "
            + _signed(x,2,"%") + "; không phải dự báo thanh khoản.",
            sty, "small",
        ))
    else:
        story.append(_p("Biến động giá trị giao dịch qua phiên: N/A vì chưa đủ "
                        "hai ngày đạt độ phủ thời gian sơ bộ.", sty, "small"))


def _stocks(story, sty, context):
    stock_rows, membership = context["stocks"], context["membership"]
    _section(story, sty, "07  /  CỔ PHIẾU THÀNH PHẦN", "Cổ phiếu và độ bao phủ",
             "Dữ liệu thành phần chỉ bao gồm các cổ phiếu có bản tin thực sự được lưu và thuộc nhóm lọc đã chọn trên website.")
    expected = membership.get("expected")
    total = len(stock_rows)
    usable = [(r, _float(r.get("percent_price_change"))) for r in stock_rows]
    usable = [(r, x) for r, x in usable if x is not None]
    positive = sum(x > 0 for _,x in usable)
    negative = sum(x < 0 for _,x in usable)
    unchanged = sum(x == 0 for _,x in usable)
    complete_count = len(usable)
    cov = (100*total/expected if isinstance(expected,int) and expected>0 else None)
    _headline_cards(story, sty, [
        ("Mã có bản tin", str(total)),
        ("Mức bao phủ", _fmt(cov,1,"%")),
        ("Mã có % biến động", str(complete_count)),
        ("Trung vị biến động", _signed(median([x for _,x in usable]),2,"%")
            if usable else "N/A"),
    ])
    if isinstance(expected,int) and expected>0:
        story.append(_p(
            f"Dữ liệu cho thấy {total}/{expected} mã thuộc tập được lựa chọn "
            f"có quan sát ({_fmt(cov,1,'%')}). "
            "Tỷ lệ này đo khả năng nhận bản tin của collector theo danh sách thành phần, "
            "không phải tỷ lệ toàn bộ cổ phiếu được giao dịch trong ngày.", sty
        ))
    else:
        story.append(_p(
            "Chưa có kích thước tập thành phần đã xác minh cho thời điểm này; "
            "không tính tỷ lệ bao phủ thị trường chỉ từ số mã nhận được.", sty,
        ))
    story.append(_p(
        f"Trong {complete_count} mã có trường % thay đổi hợp lệ: "
        f"{positive} mã tăng, {negative} mã giảm, {unchanged} mã không đổi. "
        "Phân bố này thuộc tập con có bản tin stockInfo, không thay thế "
        "số mã tăng/giảm trong bản tin chỉ số NEO.", sty,
    ))
    if membership.get("as_of"):
        story.append(_p(
            f"Danh sách thành phần dùng để lọc: {membership.get('source') or 'NEO'}, "
            f"ngày {membership.get('as_of')}. Nếu khác ngày dữ liệu, "
            "cần tránh khẳng định chắc chắn quy mô của tập thành phần trong phiên.", sty,"small",
        ))
    ranked = sorted((pair for pair in usable if pair[1] > 0), key=lambda x:x[1], reverse=True)
    story.append(_p("Các cổ phiếu tăng mạnh nhất trong mẫu đã lưu", sty, "h"))
    _table(story, sty, ["Mã", "Giá gần nhất", "Biến động (%)", "NĐTNN ròng (tỷ đồng)"],
           [(r.get("symbol","N/A"),_fmt(r.get("close_price"),0),
             _signed(v,2),
             _signed(_float(r.get("foreign_net_value"))/1e9,2)
             if _float(r.get("foreign_net_value")) is not None else "N/A")
            for r,v in ranked[:5]],
           [.16,.28,.25,.31], cap=5)
    story.append(_p("Các cổ phiếu giảm mạnh nhất trong mẫu đã lưu", sty, "h"))
    _table(story, sty, ["Mã", "Giá gần nhất", "Biến động (%)", "NĐTNN ròng (tỷ đồng)"],
           [(r.get("symbol","N/A"),_fmt(r.get("close_price"),0),
             _signed(v,2),
             _signed(_float(r.get("foreign_net_value"))/1e9,2)
             if _float(r.get("foreign_net_value")) is not None else "N/A")
            for r,v in sorted((pair for pair in usable if pair[1] < 0),key=lambda x:x[1])[:5]],
           [.16,.28,.25,.31], cap=5)
    story.append(_p(
        "Đây chỉ là quan sát cuối được nhận của từng mã, không phải bảng xếp hạng "
        "toàn thị trường. Mốc nhận stockInfo không đồng nghĩa với thời điểm khớp lệnh; "
        "các trường giá trị nhà đầu tư nước ngoài cần được hiểu theo payload nguồn.",
        sty, "small",
    ))


# Features introduced alongside the advanced Streamlit dashboard.
# The PDF uses the SAME pure analysis functions as the website.


def _mini_histogram(story, sty, bins):
    """Small, labeled distribution chart: count of valid stock observations."""
    labels = ["≤-3%", "-3→-1", "-1→0", "0%", "0→1", "1→3", "≥3%"]
    palette = [RED, RED, colors.HexColor("#D98DA1"), colors.HexColor("#A6A0AC"),
               colors.HexColor("#B894D5"), VIOLET, PURPLE]
    drawing = Drawing(WIDTH, 157)
    drawing.add(Rect(0, 0, WIDTH, 157, strokeColor=RULE, fillColor=WHITE))
    drawing.add(Rect(0, 154, WIDTH, 3, strokeColor=None, fillColor=VIOLET))
    drawing.add(String(12, 139, "PHÂN PHỐI % THAY ĐỔI CỦA CỔ PHIẾU ĐÃ NHẬN",
                       fontName="VNBreadthBold", fontSize=9.2, fillColor=PURPLE))
    maximum = max([count for _,count in bins] + [1])
    start = 49
    plot_width = WIDTH-62
    step = plot_width/7
    for i, (_, count) in enumerate(bins):
        bar_height = 87*count/maximum
        x = start+i*step+step*.19
        width = step*.62
        if count:
            drawing.add(Rect(x, 30, width, bar_height, strokeColor=None,
                             fillColor=palette[i]))
        drawing.add(String(x+width/2, 32+bar_height, str(count),
                           fontName="VNBreadthBold", fontSize=7,
                           fillColor=INK, textAnchor="middle"))
        drawing.add(String(x+width/2, 13, labels[i],
                           fontName="VNBreadth", fontSize=7,
                           fillColor=MUTED, textAnchor="middle"))
    story.extend([drawing, Spacer(1, 11)])


def _timeline_strip(story, sty, rows):
    """Each colored cell is an *observed snapshot*, not an elapsed minute."""
    states = [market_state(row) for row in rows]
    if not states:
        story.append(_p("Chưa có bản tin hợp lệ để vẽ dải quan sát.", sty, "small"))
        return
    shades = {
        "up_confirmed": VIOLET,
        "down_confirmed": RED,
        "up_divergent": ORANGE,
        "down_divergent": colors.HexColor("#E1B154"),
        "neutral": colors.HexColor("#96909D"),
        "unknown": colors.HexColor("#E6DEE9"),
    }
    chart = Drawing(WIDTH, 103)
    chart.add(String(0, 90, "DẢI TRẠNG THÁI THEO TỪNG BẢN TIN ĐÃ LƯU",
                     fontName="VNBreadthBold", fontSize=9.4, fillColor=PURPLE))
    n=len(states)
    for i, state in enumerate(states):
        x = WIDTH*i/n
        chart.add(Rect(x, 56, max(WIDTH/n+.12, .5), 17,
                       fillColor=shades[state], strokeColor=None))
    if rows:
        chart.add(String(0, 41, str(rows[0].get("minute_bucket",""))[11:16],
                         fontName="VNBreadth",fontSize=7.5,fillColor=MUTED))
        chart.add(String(WIDTH-38, 41, str(rows[-1].get("minute_bucket",""))[11:16],
                         fontName="VNBreadth",fontSize=7.5,fillColor=MUTED))
    legend = [
        ("Tăng đồng thuận", VIOLET), ("Giảm đồng thuận", RED),
        ("Lệch pha tăng", ORANGE), ("Lệch pha giảm", colors.HexColor("#E1B154")),
        ("Trung tính", colors.HexColor("#96909D")),
        ("Chưa phân loại", colors.HexColor("#E6DEE9")),
    ]
    for i, (name, color) in enumerate(legend):
        x = i % 3 * WIDTH/3
        y = 22 - (i//3)*16
        chart.add(Rect(x, y, 8, 8, strokeColor=None, fillColor=color))
        chart.add(String(x+12, y, name, fontName="VNBreadth",
                         fontSize=7.1, fillColor=INK))
    story.extend([chart,Spacer(1,8)])


def _timeline(story, sty, context):
    rows=context["rows"]
    segments=timeline_segments(rows)
    signals=[s for s in segments if s["state"] in DIVERGENT]
    known=[s for s in segments if s["state"]!="unknown"]
    count_signals=sum(s["points"] for s in signals)
    _section(story,sty,"04  /  NHẬT KÝ LỆCH PHA",
             "Dòng thời gian cảnh báo lệch pha",
             "Các trạng thái được phân loại theo dấu biến động chỉ số và chênh lệch số mã tăng - giảm; không suy đoán phút không có bản tin.")
    _headline_cards(story,sty,[
        ("Bản tin đã lưu",str(len(rows))),
        ("Đợt lệch pha",str(len(signals))),
        ("Mốc lệch pha",str(count_signals)),
        ("Mốc phân loại được",str(sum(s["points"] for s in known))),
    ])
    _timeline_strip(story,sty,rows)
    if not signals:
        _callout(story,sty,"KHÔNG GHI NHẬN LỆCH PHA",
                 "Không có bản tin lệch pha theo quy tắc so dấu trong những quan sát nguồn đã lưu. "
                 "Điều này không xác nhận toàn phiên không có lệch pha.")
    else:
        _callout(story,sty,"CÁCH ĐỌC",
                 f"Tìm thấy {len(signals)} đợt và {count_signals} bản tin lệch pha. "
                 "Mỗi đợt chỉ nối những bản tin cùng trạng thái, cách nhau tối đa 5 phút "
                 "và không vượt qua giờ nghỉ trưa. Đây không phải tổng thời lượng thật.",
                 accent=ORANGE)
        recent=signals[-9:]
        _table(story,sty,
               ["Bắt đầu","Mốc cuối","Loại trạng thái","Số mốc","Độ trải (phút)"],
               [(x["start_dt"].strftime("%H:%M"),
                 x["end_dt"].strftime("%H:%M"),
                 x["label"],str(x["points"]),_fmt(x["span_minutes"],0))
                for x in recent],
               [.14,.14,.40,.13,.19],cap=9)
    story.append(_p(
        "Độ trải là chênh lệch thời gian giữa bản tin đầu và cuối của một đợt. "
        "Một bản tin đơn lẻ có độ trải 0 phút; một khoảng mất dữ liệu không được "
        "quy thành thời gian có tín hiệu. Lệch pha không phải khuyến nghị mua/bán.",
        sty,"small"))


def _two_series_chart(story,sty,pairs,key_a,key_b,label,unit):
    """Two index series at strictly shared source minutes; no forward filling."""
    valid=[r for r in pairs if _float(r.get(key_a)) is not None
           and _float(r.get(key_b)) is not None]
    if len(valid)<2:
        story.append(_p("Chưa đủ hai phút chung có dữ liệu hợp lệ để dựng biểu đồ "
                        + label.lower()+".",sty,"small"))
        return
    width,height=WIDTH,183
    graph=Drawing(width,height)
    graph.add(Rect(0,0,width,height,strokeColor=RULE,fillColor=WHITE))
    graph.add(Rect(0,height-4,width,4,strokeColor=None,fillColor=VIOLET))
    graph.add(String(13,height-24,label,fontName="VNBreadthBold",
                     fontSize=9.2,fillColor=PURPLE))
    low=min(min(r[key_a],r[key_b]) for r in valid)
    high=max(max(r[key_a],r[key_b]) for r in valid)
    pad=max(.12*(high-low),.1)
    low-=pad
    high+=pad
    if "BREADTH RATIO" in label:
        low, high = max(0, low), min(100, high)
    x0,y0,x1,y1=53,34,width-18,height-45
    for step in range(4):
        y=y0+(y1-y0)*step/3
        graph.add(Line(x0,y,x1,y,strokeColor=RULE,strokeWidth=.5))
        graph.add(String(6,y-3,_fmt(low+(high-low)*step/3,1),
                         fontName="VNBreadth",fontSize=7,fillColor=MUTED))
    positions, stamps = _chart_time_positions(valid, x0, x1)
    for field, color in ((key_a, VIOLET), (key_b, ORANGE)):
        coords = [(i, _float(r[field])) for i,r in enumerate(valid)]
        _draw_source_line(graph, valid, coords, positions, stamps,
                          y0=y0, y1=y1, vmin=low, vmax=high, color=color)
    graph.add(String(x0,14,str(valid[0]["minute_bucket"])[11:16],
                     fontName="VNBreadth",fontSize=7,fillColor=MUTED))
    graph.add(String(x1-37,14,str(valid[-1]["minute_bucket"])[11:16],
                     fontName="VNBreadth",fontSize=7,fillColor=MUTED))
    graph.add(String(width-166,height-24,"VNINDEX",fontName="VNBreadth",
                     fontSize=7,fillColor=VIOLET))
    graph.add(String(width-95,height-24,"VN30",fontName="VNBreadth",
                     fontSize=7,fillColor=ORANGE))
    story.extend([graph,Spacer(1,10)])


def _comparison(story,sty,context):
    from datetime import time
    _section(story,sty,"06  /  SO SÁNH HAI CHỈ SỐ",
             "So sánh VNINDEX và VN30",
             "Đối chiếu hai chỉ số tại phút nguồn trùng nhau. Vì mức điểm VNINDEX và VN30 "
             "khác thang đo, báo cáo so sánh % biến động so tham chiếu và Breadth Ratio.")
    rows=context["compare_rows"]
    pairs=compare_at_shared_minutes(rows,time(9,0),time(15,10))
    if not pairs:
        _callout(story,sty,"CHƯA CÓ PHÚT GHÉP CẶP",
                 "Báo cáo chưa nhận đủ dữ liệu nguồn của VNINDEX và VN30 tại cùng phút. "
                 "Không nội suy hay thay giá trị chỉ số còn thiếu.",accent=ORANGE)
        return
    last=pairs[-1]
    _headline_cards(story,sty,[
        ("Phút nguồn chung",str(len(pairs))),
        ("% đổi VNINDEX",_signed(last.get("vnindex_index_percent_change"),2,"%")),
        ("% đổi VN30",_signed(last.get("vn30_index_percent_change"),2,"%")),
        ("Chênh Breadth",_signed(last.get("breadth_gap_pp"),2," đ.%")),
    ])
    _two_series_chart(story,sty,pairs,
                      "vnindex_index_percent_change","vn30_index_percent_change",
                      "% BIẾN ĐỘNG SO THAM CHIẾU", "%")
    _two_series_chart(story,sty,pairs,
                      "vnindex_breadth_ratio","vn30_breadth_ratio",
                      "BREADTH RATIO (%) TẠI PHÚT NGUỒN CHUNG", "%")
    gap=_float(last.get("breadth_gap_pp"))
    if gap is not None:
        conclusion=("độ rộng VNINDEX cao hơn VN30"
                    if gap>0 else "độ rộng VN30 cao hơn VNINDEX"
                    if gap<0 else "hai độ rộng bằng nhau")
        story.append(_p(
            f"Tại mốc chung cuối {str(last['minute_bucket'])[11:16]}, "
            f"{conclusion} {_fmt(abs(gap),2,' điểm phần trăm')}. "
            "Đây là so sánh số mã tăng trong phạm vi mỗi rổ, không phải hiệu suất "
            "đầu tư hoặc bằng chứng nhóm vốn hóa lớn gây ra biến động chỉ số.",
            sty))
    story.append(_p(
        "VN30 là tập con của VNINDEX nên hai mẫu không độc lập. Chỉ phút có "
        "cả hai bản tin được dùng; phút thiếu ở một rổ được loại, không "
        "forward-fill. Biến động so tham chiếu khác thay đổi giữa đầu/cuối mẫu.",
        sty,"small"))



def _pdf_stock_heatmap(story, sty, stock_items):
    """Compact, labeled view matching web's equal-size, unweighted heatmap."""
    observed = [
        r for r in stock_items if r.get("_change") is not None
        and clean_stock_symbol(str(r.get("symbol") or "")) is not None
    ]
    observed.sort(
        key=lambda r: (abs(r["_change"]), str(r.get("symbol",""))),
        reverse=True,
    )
    top = observed[:24]
    if not top:
        story.append(_p(
            "Không có % biến động hợp lệ để dựng bản đồ các mã đã lưu.",
            sty, "small",
        ))
        return
    columns = 8
    width = WIDTH / columns
    height = 39
    lines = (len(top) + columns - 1) // columns
    canvas_height = height * lines + 28
    picture = Drawing(WIDTH, canvas_height)
    picture.add(String(
        0, canvas_height - 9, "BẢN ĐỒ BIẾN ĐỘNG: CÁC MÃ NỔI BẬT TRONG MẪU",
        fontName="VNBreadthBold", fontSize=8.5, fillColor=PURPLE,
    ))
    for i, row in enumerate(top):
        x = (i % columns) * width
        y = canvas_height - 18 - ((i // columns) + 1) * height
        change = row["_change"]
        shade = VIOLET if change > 0 else RED if change < 0 else MUTED
        picture.add(Rect(
            x + 1, y + 2, width - 3, height - 4,
            fillColor=shade, strokeColor=WHITE, strokeWidth=.5,
        ))
        picture.add(String(
            x + width / 2, y + 23, row["symbol"],
            fontName="VNBreadthBold", fontSize=7.5,
            fillColor=WHITE, textAnchor="middle",
        ))
        picture.add(String(
            x + width / 2, y + 8, _signed(change, 1, "%"),
            fontName="VNBreadth", fontSize=7.1,
            fillColor=WHITE, textAnchor="middle",
        ))
    story.extend([picture, Spacer(1, 6)])
    story.append(_p(
        "Ô màu bằng nhau; chọn tối đa 24 mã có biến động tuyệt đối "
        "lớn trong tập đã lưu. Màu tím: mã tăng; đỏ: mã giảm. "
        "Không phản ánh vốn hóa, tỷ trọng hay toàn bộ cổ phiếu HOSE.",
        sty, "small",
    ))


def _pdf_liquidity_bars(story, sty, money):
    """Source-only cumulative turnover bars, no impression of cash inflows."""
    usable=[r for r in money if _float(r.get("_value")) is not None and r["_value"]>=0]
    if not usable:
        return
    height=32*len(usable)+32
    graph=Drawing(WIDTH,height)
    graph.add(String(
        0,height-10,"GIÁ TRỊ GIAO DỊCH TÍCH LŨY (TỶ ĐỒNG)",
        fontName="VNBreadthBold",fontSize=8.7,fillColor=PURPLE,
    ))
    upper=max(1,max(r["_value"] for r in usable))
    for i,r in enumerate(usable):
        y=height-42-i*32
        code=str(r.get("symbol") or "")
        value=r["_value"]/1_000_000_000
        graph.add(String(0,y+2,code,fontName="VNBreadthBold",
                         fontSize=8.2,fillColor=INK))
        graph.add(Rect(65,y,330,11,fillColor=PALE,strokeColor=None))
        if r["_value"]>0:
            graph.add(Rect(65,y,330*r["_value"]/upper,11,
                           fillColor=VIOLET,strokeColor=None))
        graph.add(String(408,y+1,_fmt(value,2),
                         fontName="VNBreadth",fontSize=8,fillColor=PURPLE))
    story.extend([graph,Spacer(1,8)])


def _distribution(story,sty,context):
    stats=stock_distribution(context["stocks"])
    _section(story,sty,"08  /  PHÂN PHỐI CỔ PHIẾU",
             "Phân phối biến động, thanh khoản & dòng tiền",
             "Phân tích tập cổ phiếu có bản tin stockInfo, không đánh đồng mẫu được ghi "
             "nhận với toàn thị trường.")
    if not stats["total"]:
        _callout(story,sty,"CHƯA CÓ BẢN TIN CỔ PHIẾU",
                 "Ngày và nhóm đã chọn chưa có stockInfo. Không có cơ sở "
                 "để đánh giá phân phối giá, thanh khoản hoặc dòng tiền ngoại.",
                 accent=ORANGE)
        return
    _headline_cards(story,sty,[
        ("Mã có bản tin",str(stats["total"])),
        ("Mã có % đổi",str(stats["valid_returns"])),
        ("Mã tăng / giảm",f'{stats["positive"]} / {stats["negative"]}'),
        ("Trung vị % đổi",_signed(stats["median"],2,"%")),
    ])
    _mini_histogram(story,sty,stats["bins"])
    _pdf_stock_heatmap(story,sty,stats["items"])
    # Same observed-sample highlights as the Streamlit Stocks page.
    leaders = (
        ("Tăng mạnh nhất", stats["gainers"]),
        ("Giảm mạnh nhất", stats["losers"]),
    )
    for name, items in leaders:
        if items:
            item = items[0]
            story.append(_p(
                f"{name} trong mẫu: {item['symbol']} "
                f"({_signed(item['_change'],2,'%')} so tham chiếu).",
                sty, "small",
            ))
    if stats["liquid"]:
        leader = stats["liquid"][0]
        story.append(_p(
            f"Giá trị giao dịch lũy kế cao nhất trong mẫu: "
            f"{leader['symbol']}, {_fmt(leader['_value']/1e9,2)} tỷ đồng.",
            sty, "small",
        ))
    if stats["valid_returns"]:
        negative_pct=100*stats["negative"]/stats["valid_returns"]
        story.append(_p(
            f"Trong {stats['valid_returns']} mã có dữ liệu % thay đổi hợp lệ, "
            f"{stats['negative']} mã giảm ({_fmt(negative_pct,1)}%), "
            f"{stats['positive']} mã tăng và {stats['flat']} mã đứng giá. "
            "Trung vị phản ánh vị trí giữa của phân phối mẫu, không phải mức thay "
            "đổi của chỉ số có trọng số.",
            sty))
    else:
        story.append(_p("Không có trường % biến động hợp lệ để mô tả phân phối.",
                        sty,"small"))
    money=stats["liquid"][:3]
    # Explicitly separate the tall distribution visualization from the
    # liquidity tables on busy sessions. A dedicated second chapter page
    # is more usable than two orphan rows and a warning on a blank page.
    if len(stats["items"]) >= 12 and money:
        story.append(PageBreak())
        _section(
            story,sty,"08B  /  THANH KHOẢN VÀ KHỐI NGOẠI",
            "Thanh khoản và giao dịch nước ngoài",
            "Xếp hạng chỉ trong các mã stockInfo thuộc nhóm đang chọn "
            "và có bản tin hợp lệ. Giá trị giao dịch là số tích lũy "
            "đến thời điểm bản tin cuối của từng mã.",
        )
    else:
        story.append(_p("Thanh khoản và nhà đầu tư nước ngoài",sty,"h"))
    if money:
        _pdf_liquidity_bars(story,sty,money)
        _table(
            story,sty,["Mã","Giá trị (tỷ đồng)"],
            [(r.get("symbol","N/A"),_fmt(r["_value"]/1e9,2))
             for r in money],
            [.32,.68],cap=3,row_padding=5,
        )
    else:
        story.append(_p("Chưa có giá trị giao dịch đủ điều kiện xếp hạng.",
                        sty,"small"))
    story.append(_p(
        "Giá trị giao dịch tích lũy cho biết quy mô giao dịch đã ghi nhận, "
        "không đo số tiền mua ròng, không cho biết cổ phiếu nào kéo điểm "
        "chỉ số và không phải tổng cộng các bản tin 5 phút.", sty,"small"))
    story.append(_p("Mua/bán ròng nhà đầu tư nước ngoài (theo nguồn NEO)",
                    sty,"h"))
    buys=stats["foreign_positive"][:2]
    sells=stats["foreign_negative"][:2]
    paired=[]
    for i in range(max(len(buys),len(sells))):
        buy=buys[i] if i<len(buys) else None
        sell=sells[i] if i<len(sells) else None
        paired.append((
            buy.get("symbol","") if buy else "—",
            _signed(buy["_foreign"]/1e9,2) if buy else "N/A",
            sell.get("symbol","") if sell else "—",
            _signed(sell["_foreign"]/1e9,2) if sell else "N/A",
        ))
    _table(story,sty,["Mua ròng","Tỷ đồng","Bán ròng","Tỷ đồng"],paired,
           [.25,.25,.25,.25],cap=2,row_padding=5)
    story.append(_p(
        "Giá trị giao dịch của mã là trường tích lũy tại snapshot cuối nhận được, "
        "không phải tổng cộng các bản tin theo phút. Đơn vị tỷ đồng của "
        "foreignNetValue được quy đổi sang tỷ đồng theo cách biểu diễn "
        "giá trị trong ví dụ stockInfo của tài liệu NEO: giá trị ròng "
        "bằng giá trị mua trừ giá trị bán. Bảng mô tả trường chưa ghi "
        "riêng đơn vị; phải đối chiếu payload thực tế khi sử dụng. "
        "Các số chỉ thuộc tập mã đã thu thập, không phải tiền ròng toàn sàn.",
        sty,"small"))


def _quality_deep(story,sty,context):
    _section(story,sty,"10  /  CHẤT LƯỢNG DỮ LIỆU",
             "Trung tâm chất lượng dữ liệu",
             "Kiểm tra từng chỉ số riêng biệt, khoảng trống nguồn và mốc nhận. "
             "Đánh giá độ phủ là proxy kỹ thuật, không xác nhận socket trực tuyến.")
    q=quality_by_index(context["compare_rows"],context["date"])
    both=sum(bool(item["covered"]) for item in q)
    last_receipts=[x["last_received"] for x in q if x["last_received"]]
    _headline_cards(story,sty,[
        ("VNINDEX proxy", "Đạt" if q[0]["covered"] else "Chưa đạt"),
        ("VN30 proxy", "Đạt" if q[1]["covered"] else "Chưa đạt"),
        ("Chỉ số đạt proxy",f"{both}/2"),
        ("Phiên đang xét",context["date"][5:]),
    ])
    _table(story,sty,
           ["Chỉ số","Phút phiên","Nguồn đầu","Nguồn cuối","Gap >5p","Độ phủ"],
           [(r["index_code"],str(r["snapshots"]),
             r["first"].strftime("%H:%M") if r["first"] else "N/A",
             r["last"].strftime("%H:%M") if r["last"] else "N/A",
             str(r["gap_count"]),
             "Đạt sơ bộ" if r["covered"] else "Chưa đạt")
            for r in q],
           [.17,.17,.16,.16,.13,.21],cap=2)
    for r in q:
        if r["stored_rows"]:
            story.append(_p(
                f"{r['index_code']}: đã lưu {r['stored_rows']} bản ghi; "
                f"{r['snapshots']} phút duy nhất trong khung quan sát, "
                f"{r['excluded_rows']} bản ghi ngoài khung hoặc trùng phút bị loại. "
                f"Số gap trên 5 phút trong cùng buổi: {r['gap_count']}; "
                f"gap dài nhất {_fmt(r['max_gap_minutes'],0,' phút')}. "
                "Không xem khoảng nghỉ trưa là thời gian giao dịch.",
                sty))
    if last_receipts:
        latest=max(last_receipts)
        story.append(_p(
            "Thời điểm máy nhận mới nhất trong dữ liệu phiên: "
            +latest.isoformat(timespec="seconds")+". "
            "Đây là bằng chứng về thời điểm đã lưu; không có khả năng xác nhận "
            "hiện tại tiến trình collector vẫn kết nối WebSocket.",
            sty))
    state="Cả hai chỉ số đạt độ phủ thời gian sơ bộ." if both==2 else (
        "Ít nhất một chỉ số chưa đạt proxy, hoặc chưa có dữ liệu. "
        "Nên giới hạn phân tích ghép cặp và thận trọng với kết luận toàn phiên."
    )
    _callout(story,sty,"KẾT LUẬN KIỂM TOÁN",state,
             accent=VIOLET if both==2 else ORANGE)
    story.append(_p(
        "Tiêu chí mỗi chỉ số: tối thiểu 140 snapshot, mốc đầu ≤09:30, mốc cuối "
        "≥14:45. Đây là kiểm tra độ phủ sơ bộ, không thay thế đối soát bản tin gốc "
        "hoặc xác minh dịch vụ bằng systemctl/journalctl trên VPS.",
        sty,"small"))


def _event_audit(story,sty,context):
    _section(story,sty,"09  /  KIỂM CHỨNG CẢNH BÁO",
             "Nhật ký tín hiệu & hậu kiểm",
             "Đo phản ứng điểm chỉ số sau mốc phát hiện lệch pha trên các phiên đã lưu, "
             "không công bố xác suất thành công hay khả năng dự báo ngoài mẫu.")
    rows=context["event_rows"] or context["rows"]
    segments=timeline_segments(rows)
    alert_segments=[x for x in segments if x["state"] in DIVERGENT]
    reviews=event_followups(rows,segments,horizon_minutes=15,tolerance_minutes=5)
    valid=[x for x in reviews if x["observed"]]
    follow=sum(x["Kết quả mô tả"]=="Đi theo chiều độ rộng" for x in valid)
    dates=len(set(str(r.get("trading_date") or str(r.get("minute_bucket",""))[:10])
                  for r in rows))
    _headline_cards(story,sty,[
        ("Ngày có dữ liệu",str(dates)),
        ("Cụm lệch pha",str(len(alert_segments))),
        ("Có mốc hậu kiểm",str(len(valid))),
        ("Thiếu hậu kiểm",str(len(reviews)-len(valid))),
    ])
    if not alert_segments:
        _callout(story,sty,"CHƯA CÓ TÍN HIỆU TRONG MẪU",
                 "Không ghi nhận đợt lệch pha trong dữ liệu được cung cấp "
                 "cho cửa sổ này; không suy rộng sang những phút/phiên không được lưu.")
        return
    # Include the explanation before the intentionally capped table. Counts
    # and follow-up ratio refer to ALL episodes, not only its eight visible rows.
    story.append(_p(
        f"Bảng hiển thị {min(8,len(reviews))}/{len(reviews)} cụm lệch pha gần nhất; "
        "các chỉ tiêu tổng hợp dùng toàn bộ mẫu. Cụm 1 mốc chỉ là quan sát; "
        "Telegram chỉ xét cảnh báo khi có ít nhất 2 mốc nguồn liên tiếp.",
        sty,"small",
    ))
    _table(story,sty,["Ngày","Giờ","Trạng thái","Sau 15p","Thay đổi điểm"],
           [(r["Ngày"],r["Thời điểm phát hiện"],r["Loại"],
             r["Mốc kiểm chứng"],_signed(r["Thay đổi điểm chỉ số"],2))
            for r in reviews[-8:]],
           [.20,.12,.35,.16,.17],cap=8)
    if valid:
        _callout(story,sty,"HẬU KIỂM MÔ TẢ",
                 f"Trong {len(valid)} cụm có quan sát sau 15 phút (+ tối đa 5 phút dung sai), "
                 f"{follow} đợt có điểm chỉ số thay đổi cùng chiều của A−D "
                 f"({_fmt(100*follow/len(valid),1)}% trong mẫu hậu kiểm). "
                 "Đây là tỷ lệ mô tả có điều kiện, KHÔNG phải độ chính xác dự báo.")
    else:
        _callout(story,sty,"CHƯA ĐỦ MỐC HẬU KIỂM",
                 "Không có quan sát nguồn sau điểm phát hiện ở khoảng thời gian "
                 "quy định. Không đánh giá tín hiệu là đúng hay sai.",accent=ORANGE)
    story.append(_p(
        "Quy trình: phân loại tại mốc phát hiện (không dùng dữ liệu tương lai), "
        "sau đó tìm bản tin nguồn đầu tiên trong khoảng +15 đến +20 phút "
        "trong CÙNG buổi giao dịch. Không lấy quan sát sau nghỉ trưa, không "
        "nội suy mức điểm và không tự động đánh giá giao dịch.",
        sty,"small"))
    if len(valid)<5:
        story.append(_p(
            "CẢNH BÁO: dưới 5 đợt đủ dữ liệu hậu kiểm. Mẫu quá nhỏ để "
            "đưa ra kết luận về độ tin cậy của cảnh báo.",
            sty,"small"))


def _method(story, sty, context):
    rows, diag, last = context["rows"],context["diag"],context["last"]
    good, q_desc = _quality(rows, context["date"])
    _section(story, sty, "11  /  PHƯƠNG PHÁP & ĐỐI SOÁT",
             "Phương pháp, giới hạn & truy xuất",
             "Kết luận chỉ dùng quan sát đã lưu. Các chương trước được tính cùng "
             "bộ quy tắc với website, không thực hiện backtest dự báo.")
    _headline_cards(story, sty, [
        ("Phút trong phiên", str(len(rows))),
        ("Mốc đầu", str(rows[0].get("minute_bucket",""))[11:16] or "N/A"),
        ("Mốc cuối", str(last.get("minute_bucket",""))[11:16] or "N/A"),
        ("Gap nguồn >5p", str(diag["large_gaps"])),
    ])
    story.append(_p(
        f"Đối soát mẫu: {context['stored_count']} bản ghi chỉ số đã lưu; "
        f"{len(rows)} phút nguồn duy nhất trong khung quan sát; "
        f"{context['excluded_count']} bản ghi ngoài khung hoặc trùng phút không được "
        "đưa vào chỉ báo nội phiên. Khung quan sát dùng cho kiểm toán: "
        "08:55–11:30 và 13:00–15:10 (giờ Việt Nam); đây không phải xác nhận giờ khớp lệnh.",
        sty, "small"))
    _table(story, sty, ["Trường kiểm toán", "Nguồn / cách tính"],
           [
             ("Mốc nguồn cuối", last.get("source_ts") or "N/A"),
             ("Mốc máy nhận", last.get("received_at") or "N/A"),
             ("Dòng thu thập", "VPBankS NEO Market Stream → Avro → SQLite"),
             ("Breadth Ratio", "A / (A + D) × 100%; chỉ tính mã tăng và giảm"),
             ("A−D / Net Breadth",
              "A−D = A − D; Net Breadth = (A − D) / (A + D + N) × 100%"),
             ("Lệch pha", "Dấu % thay đổi chỉ số ngược dấu A−D tại một mốc"),
             ("Độ phủ sơ bộ", "≥140 snapshot/chỉ số; đầu ≤09:30; cuối ≥14:45"),
           ], proportions=[.31,.69], cap=7, row_padding=4)
    group = context.get("membership", {}).get("group")
    if group:
        story.append(_p(
            f"Nhóm cổ phiếu: {group}. Xếp hạng chỉ tính các mã được NEO "
            "ghi nhận, không đại diện cho toàn bộ thị trường.", sty, "small",
        ))
    story.append(_p(
        "Website: tra cứu, biểu đồ và hậu kiểm. Telegram: cảnh báo theo đăng ký "
        "và giải thích nhanh. PDF: lưu kết quả theo ngày và mốc nguồn, "
        "không phải báo giá trực tiếp. Chức năng MA Participation đã bỏ "
        "do chưa đủ 20/50/200 phiên giá đóng cửa thật của từng mã.",
        sty, "small",
    ))
    story.append(_p("Quy tắc đọc kết quả", sty, "h"))
    story.append(_p(
        "1. Trạng thái thị trường chỉ so chiều biến động chỉ số với số mã tăng/giảm; "
        "không đo đóng góp theo vốn hóa.", sty, "small"))
    story.append(_p(
        "2. Timeline ngắt khi cách bản tin trên 5 phút hoặc qua giờ nghỉ trưa; "
        "độ trải không chứng minh tín hiệu liên tục.",sty,"small"))
    story.append(_p(
        "3. So sánh VNINDEX–VN30 chỉ dùng phút chung; hậu kiểm chỉ dùng "
        "dữ liệu đã ghi nhận sau tín hiệu, không nội suy.", sty,"small"))
    story.append(_p(
        "4. Chỉ phân tích phân kỳ khi đủ 5 phiên đạt độ phủ sơ bộ; tỷ lệ "
        "hậu kiểm trong mẫu không phải xác suất thắng.",sty,"small"))
    _callout(story, sty, "GIỚI HẠN SỬ DỤNG",
             "Snapshot cuối chưa chắc là giá đóng cửa chính thức. Mã thiếu bản tin "
             "không đồng nghĩa mã không giao dịch. Proxy độ phủ chưa kiểm định mọi "
             "phút và không xác nhận socket đang mở. Không phải khuyến nghị đầu tư.",
             accent=ORANGE)


def build_premium_pdf_report(*, section, index_code, trading_date,
                             index_rows, history_rows, stock_rows, membership=None,
                             compare_rows=None, event_rows=None,
                             selected_symbol=None, stock_detail_rows=None):
    """Return branded PDF bytes for the full report or a selected section."""
    if section not in SUBTITLES:
        raise ValueError("Unknown report section")
    if index_code not in ("VNINDEX","VN30"):
        raise ValueError("Unsupported index")
    if not index_rows:
        raise ValueError("Chưa có quan sát chỉ số để lập báo cáo")
    if selected_symbol is not None and clean_stock_symbol(selected_symbol) != selected_symbol:
        raise ValueError("Invalid selected stock symbol")
    _fonts()
    # Match exactly the day and index chosen by the website, even if a caller
    # accidentally supplies mixed-index records. Legacy callers without an
    # index_code/trading_date field still work.
    eligible_rows = [
        r for r in index_rows
        if r.get("index_code", index_code) == index_code
        and str(r.get("trading_date") or str(r.get("minute_bucket",""))[:10]) == trading_date
    ]
    stored_rows = _observations(eligible_rows)
    rows = _analysis_observations(stored_rows)
    if not rows:
        raise ValueError("Không có phút quan sát hợp lệ trong khung phiên để lập báo cáo")
    history, complete = _valid_history(history_rows, trading_date)
    last = rows[-1]
    diag = _diagnostics(rows,last,trading_date)
    diff = (int(_float(last.get("advances"))-_float(last.get("declines")))
            if None not in (_float(last.get("advances")),_float(last.get("declines")))
            else None)
    chosen_stock_rows = [
        row for row in (stock_detail_rows or [])
        if (selected_symbol is not None
            and row.get("symbol") == selected_symbol
            and str(row.get("observed_date") or
                    str(row.get("minute_bucket",""))[:10]) == trading_date)
    ]
    cover_data = {
        "code": (f"{selected_symbol} / {index_code}"
                 if section == "ticker" and selected_symbol else index_code),
        "date": trading_date, "kind": section,
        "tag": SUBTITLES[section],
        # The same index/date can yield different stock universes; readers
        # must know the selected group without waiting for the last page.
        "group": ((membership or {}).get("group")
                  if section in ("full", "stocks", "distribution", "ticker")
                  else None),
        "index": _fmt(last.get("index_value")),
        "change": _signed(last.get("index_percent_change"),2,"%"),
        "breadth": _fmt(_breadth(last),1,"%"),
        "diff": f"{diff:+,d}" if diff is not None else "N/A",
    }
    if section == "ticker":
        if selected_symbol:
            summary = stock_story(selected_symbol, chosen_stock_rows, rows, index_code)
            cover_data["cover_metrics"] = [
                ("MÃ CỔ PHIẾU", selected_symbol),
                ("GIÁ NEO GẦN NHẤT",
                 _fmt(summary["price"],0) if summary["available"] else "N/A"),
                ("% SO THAM CHIẾU",
                 _signed(summary["change"],2,"%") if summary["available"] else "N/A"),
                ("MỐC CỔ PHIẾU CÓ BẢN TIN",
                 str(summary["observations"]) if summary["available"] else "0"),
            ]
        else:
            cover_data["cover_metrics"] = [
                ("MÃ CỔ PHIẾU", "N/A"),
                ("GIÁ NEO GẦN NHẤT", "N/A"),
                ("% SO THAM CHIẾU", "N/A"),
                ("MỐC CỔ PHIẾU CÓ BẢN TIN", "0"),
            ]
    context = {
        "rows":rows,"last":last,"date":trading_date,"code":index_code,
        "history":history,
        "complete":complete,"stocks":stock_rows,"membership":membership or {},
        "diag":diag,
        "stored_count":len(stored_rows),
        "excluded_count":len(stored_rows)-len(rows),
        "compare_rows": list(compare_rows or []),
        "event_rows": list(event_rows or []),
        "selected_symbol": selected_symbol,
        "stock_detail_rows": chosen_stock_rows,
    }
    stream = BytesIO()
    doc = SimpleDocTemplate(
        stream, pagesize=A4, leftMargin=LEFT,rightMargin=RIGHT,
        topMargin=30*mm,bottomMargin=22*mm,
        title=f"VN-Breadth | {SUBTITLES[section]} | {index_code} | {trading_date}",
        author="VN-Breadth - academic market breadth research",
        subject="Evidence-qualified market breadth analysis",
    )
    sty = _styles()
    story = [Spacer(1, 1), PageBreak()]
    steps = []
    if section == "brief":
        steps.append(_quick_brief)
    if section in ("full", "overview"):
        steps.append(_executive)
    if section in ("full", "indicators"):
        steps.extend((_intraday, _indicators))
    if section in ("full", "timeline"):
        steps.append(_timeline)
    if section in ("full", "history"):
        steps.append(_history)
    if section in ("full", "comparison"):
        steps.append(_comparison)
    if section in ("full", "stocks"):
        steps.append(_stocks)
    if section in ("full", "distribution"):
        steps.append(_distribution)
    if section in ("full", "events"):
        steps.append(_event_audit)
    if section in ("full", "quality"):
        steps.append(_quality_deep)
    if section == "ticker" or (section == "full" and selected_symbol):
        steps.append(_ticker_detail)
    if section != "brief":
        steps.append(_method)
    for i, step in enumerate(steps):
        if i:
            story.append(PageBreak())
        step(story,sty,context)
    doc.build(
        story,
        onFirstPage=lambda canvas, d:_cover(canvas,d,cover_data),
        onLaterPages=lambda canvas,d:_interior(canvas,d,cover_data),
    )
    return stream.getvalue()
