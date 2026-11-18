"""Vietnamese, source-attributed PDF analysis report from PERSISTED SQLite rows.

No API calls or DB writes. Never invent a full-session close when only a partial
intraday observation exists. Requires ReportLab and a system-installed Unicode TTF.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

VN = ZoneInfo('Asia/Ho_Chi_Minh')
BLUE = colors.HexColor('#005BAC')
DARK = colors.HexColor('#16324B')
LIGHT = colors.HexColor('#EAF4FF')
GREY = colors.HexColor('#66788A')
FONT_CANDIDATES = [
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    ('/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf', '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf'),
    ('/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf', '/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
]


def _fonts():
    for regular, bold in FONT_CANDIDATES:
        if Path(regular).is_file() and Path(bold).is_file():
            if 'VNBreadth' not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont('VNBreadth', regular))
                pdfmetrics.registerFont(TTFont('VNBreadthBold', bold))
                pdfmetrics.registerFontFamily('VNBreadth', normal='VNBreadth', bold='VNBreadthBold')
            return
    raise RuntimeError('Cần font Unicode trên VPS: sudo apt-get install fonts-dejavu-core')


def _float(x):
    try:
        if x is None:
            return None
        f = float(x)
        return f if -1e100 < f < 1e100 else None
    except (ValueError, TypeError):
        return None


def _num(value, places=2):
    f = _float(value)
    return 'Không có' if f is None else f'{f:,.{places}f}'


def _breadth(row):
    a = _float(row.get('advances'))
    d = _float(row.get('declines'))
    if a is None or d is None or a + d == 0:
        return None
    return a / (a + d) * 100


def _quality(rows, trading_date):
    if not rows:
        return False, 'Không có dữ liệu.'
    n = len(rows)
    first = str(rows[0].get('minute_bucket', ''))[11:16]
    last = str(rows[-1].get('minute_bucket', ''))[11:16]
    # One selected index => ~140+ observations required for basic full-day coverage.
    good = first <= '09:30' and last >= '14:45' and n >= 140
    desc = f'Ngày {trading_date}: {n} snapshot; từ {first} đến {last} (Asia/Ho_Chi_Minh).'
    if not good:
        desc += ' CHƯA xác nhận đủ phiên; có thể thiếu dữ liệu đầu/cuối hoặc khoảng trống.'
    else:
        desc += ' Độ phủ thời gian sơ bộ đạt; chưa phải kiểm định đầy đủ mọi phút.'
    return good, desc


def _chart(rows: list[dict], key: str, label: str) -> Drawing:
    width, height = 490, 155
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=colors.white, strokeColor=colors.HexColor('#E4EDF5')))
    d.add(String(14, height - 18, label, fontName='VNBreadthBold', fontSize=9, fillColor=DARK))
    coords = [(i, _float(r.get(key))) for i, r in enumerate(rows)]
    coords = [(i, v) for i, v in coords if v is not None]
    if len(coords) < 2:
        d.add(String(14, 65, 'Chưa đủ điểm dữ liệu để vẽ.', fontName='VNBreadth', fontSize=9, fillColor=GREY))
        return d
    ymin, ymax = min(v for _,v in coords), max(v for _,v in coords)
    if ymin == ymax:
        ymin -= 1
        ymax += 1
    pad = (ymax-ymin) * .12
    ymin -= pad
    ymax += pad
    x0, x1, y0, y1 = 48, width-15, 35, height-36
    for j in range(3):
        y = y0 + (y1-y0)*j/2
        d.add(Line(x0, y, x1, y, strokeColor=colors.HexColor('#E9EFF5')))
        d.add(String(5, y-3, _num(ymin+(ymax-ymin)*j/2, 1), fontSize=7.5,
                     fontName='VNBreadth', fillColor=GREY))
    max_index = len(rows)-1
    points = []
    for i, value in coords:
        x = x0 + (x1-x0)*(i/max_index)
        y = y0 + (y1-y0)*(value-ymin)/(ymax-ymin)
        points.extend([x, y])
    d.add(PolyLine(points, strokeColor=BLUE, strokeWidth=1.8))
    for i in (0, len(rows)-1):
        t = str(rows[i].get('minute_bucket',''))[11:16]
        x = x0 if i == 0 else x1-22
        d.add(String(x, 16, t, fontName='VNBreadth', fontSize=8, fillColor=GREY))
    return d


def _page(canvas, doc):
    canvas.saveState()
    w,h = doc.pagesize
    canvas.setStrokeColor(colors.HexColor('#E2EAF1'))
    canvas.line(17*mm, 16*mm, w-17*mm, 16*mm)
    canvas.setFont('VNBreadth', 8)
    canvas.setFillColor(GREY)
    canvas.drawString(18*mm, 11*mm, 'VN-Breadth | Nguồn VPBankS NEO Market Stream | Báo cáo học thuật')
    canvas.drawRightString(w-18*mm, 11*mm, f'Trang {doc.page}')
    canvas.restoreState()


def build_pdf_report(*, index_code: str, trading_date: str, index_rows: list[dict],
                     history_rows: list[dict], stock_rows: list[dict],
                     membership: dict | None = None) -> bytes:
    if index_code not in ('VNINDEX', 'VN30'):
        raise ValueError('Unsupported index code')
    if not index_rows:
        raise ValueError('Không có dữ liệu để tạo báo cáo')
    _fonts()
    rows = sorted(index_rows, key=lambda r: str(r.get('source_ts') or r.get('minute_bucket')))
    last = rows[-1]
    b = _breadth(last)
    a = _float(last.get('advances'))
    d = _float(last.get('declines'))
    diff = None if a is None or d is None else int(a-d)
    change = _float(last.get('index_percent_change'))
    aligned = 'Không đủ dữ liệu đánh giá.'
    if change is not None and diff is not None:
        if (change > 0 and diff < 0) or (change < 0 and diff > 0):
            aligned = 'LỆCH PHA TỨC THỜI: biến động chỉ số và chênh lệch tăng - giảm ngược hướng.'
        elif change == 0 or diff == 0:
            aligned = 'TRUNG TÍNH: không thể hiện đồng thuận hoặc lệch pha rõ.'
        else:
            aligned = 'ĐỒNG THUẬN TẠI THỜI ĐIỂM QUAN SÁT.'
    quality_ok, quality_desc = _quality(rows, trading_date)
    observed = datetime.now(VN).strftime('%d/%m/%Y %H:%M:%S')
    output = BytesIO()
    doc = BaseDocTemplate(output, pagesize=(210*mm, 297*mm),
                          leftMargin=17*mm,rightMargin=17*mm,topMargin=18*mm,bottomMargin=23*mm,
                          title=f'VN-Breadth {index_code} {trading_date}', author='VN-Breadth (academic research)')
    f = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, leftPadding=0,
              rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates(PageTemplate(id='normal',frames=[f],onPage=_page))
    sty = {
        'title':ParagraphStyle('titleVN',fontName='VNBreadthBold',fontSize=18,leading=24,textColor=DARK,spaceAfter=5),
        'subtitle':ParagraphStyle('subVN',fontName='VNBreadth',fontSize=9,leading=15,textColor=GREY,spaceAfter=13),
        'h':ParagraphStyle('hVN',fontName='VNBreadthBold',fontSize=11,leading=17,textColor=BLUE,spaceBefore=12,spaceAfter=6),
        'body':ParagraphStyle('bodyVN',fontName='VNBreadth',fontSize=8.6,leading=14,textColor=DARK,spaceAfter=6),
        'small':ParagraphStyle('smallVN',fontName='VNBreadth',fontSize=7.4,leading=12,textColor=GREY,spaceAfter=5),
        'table':ParagraphStyle('tableVN',fontName='VNBreadth',fontSize=7.5,leading=11,textColor=DARK),
        'th':ParagraphStyle('thVN',fontName='VNBreadthBold',fontSize=7.5,leading=11,textColor=colors.white),
    }
    P = lambda txt, kind='body': Paragraph(escape(str(txt)),sty[kind])
    story = [P('VN-BREADTH | BÁO CÁO PHÂN TÍCH', 'title'),
             P(f'{index_code} | Phiên dữ liệu {trading_date} | Xuất lúc {observed} (UTC+7)', 'subtitle'),
             P('01. Kết quả thị trường', 'h')]
    metrics = [
        ('Điểm chỉ số',_num(last.get('index_value'))),
        ('Biến động',_num(change)+'%' if change is not None else 'Không có'),
        ('Breadth Ratio',_num(b,1)+'%' if b is not None else 'Không có'),
        ('A - D',f'{diff:+,d}' if diff is not None else 'Không có'),
    ]
    tab = Table([[P(x,'small') for x,_ in metrics], [P(y,'h') for _,y in metrics]],
                colWidths=[doc.width/4]*4)
    tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('VALIGN',(0,0),(-1,-1),'MIDDLE'),
                            ('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),8),
                            ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story += [tab,Spacer(1,6),P(aligned),
              P(f'Chi tiết độ rộng: tăng {int(a) if a is not None else "N/A"}; giảm {int(d) if d is not None else "N/A"}; đứng giá {_num(last.get("no_change"),0)}.', 'small'),
              P('02. Diễn biến theo thời gian','h')]
    # reportlab graphics have fixed width: auto-scale to printable area.
    for key, title in [('index_value','Diễn biến điểm số'), ('breadth_ratio','Breadth Ratio (%)')]:
        plotrows = []
        for r in rows:
            item = dict(r)
            if key == 'breadth_ratio':
                item[key] = _breadth(r)
            plotrows.append(item)
        drawing = _chart(plotrows,key,title)
        drawing.scale(doc.width / 490, 1)
        drawing.width = doc.width
        story += [drawing,Spacer(1,8)]
    story += [P('03. Chất lượng và nguồn dữ liệu','h'),P(quality_desc),
              P(f'Mốc nguồn cuối cùng: {last.get("source_ts", "không rõ")}. Mốc nhận: {last.get("received_at", "không rõ")}.', 'small'),
              P('Dữ liệu chỉ số được lấy từ bản tin Avro schema 2 của VPBankS NEO Market Stream và lưu SQLite. Số liệu trong báo cáo là quan sát cuối cùng của khoảng thời gian thu thập, KHÔNG được mặc định là giá đóng cửa.', 'small'),
              P('04. So sánh qua các phiên đã lưu','h')]
    hist = sorted(history_rows,key=lambda x:str(x.get('trading_date','')))
    last_hist = hist[-10:]
    if len(hist) < 5:
        story.append(P(f'Chỉ có {len(hist)} ngày có dữ liệu được chọn: chưa đủ tối thiểu 5 phiên để kết luận phân kỳ đa phiên.'))
    else:
        valid = hist[-5:]
        p0,p1= valid[0],valid[-1]
        x0,x1 = _float(p0.get('index_value')),_float(p1.get('index_value'))
        b0,b1 = _breadth(p0),_breadth(p1)
        if None not in (x0,x1,b0,b1):
            dx,db=x1-x0,b1-b0
            opposite=(dx>0>db) or (dx<0<db)
            story.append(P(f'So sánh hai đầu 5 phiên có dữ liệu ({p0.get("trading_date")} - {p1.get("trading_date")}): chỉ số {dx:+.2f} điểm; Breadth Ratio {db:+.2f} điểm %. '+('Hai biến ngược chiều.' if opposite else 'Chưa thấy hai biến ngược chiều.')))
        story.append(P('Chú ý: đây là chênh lệch giữa hai đầu cửa sổ 5 ngày quan sát, không phải kiểm định thống kê; các ngày thiếu đầu/cuối phiên cần được đánh dấu.', 'small'))
    if last_hist:
        cells=[[P(x,'th') for x in ('Ngày','Điểm','Breadth (%)','Tăng','Giảm')]]
        for r in last_hist:
            cells.append([P(str(r.get('trading_date','')),'table'),P(_num(r.get('index_value')),'table'),
                          P(_num(_breadth(r),1),'table'),P(_num(r.get('advances'),0),'table'),
                          P(_num(r.get('declines'),0),'table')])
        t=Table(cells,colWidths=[doc.width*.24,doc.width*.19,doc.width*.19,doc.width*.19,doc.width*.19],repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),BLUE),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F5F8FA')]),
                               ('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),
                               ('LINEBELOW',(0,-1),(-1,-1),.4,colors.HexColor('#CFDCE8'))]))
        story.append(t)
    story += [P('05. Theo dõi cổ phiếu và độ bao phủ','h')]
    info=membership or {}
    total = info.get('expected')
    received = len(stock_rows)
    if isinstance(total,int) and total>0:
        story.append(P(f'Có quan sát cho {received}/{total} cổ phiếu trong nhóm lọc ở ngày {trading_date}. Số nhận được có thể nhỏ hơn số đăng ký do bản tin không phát, mất kết nối hoặc sự cố quyền truy cập.'))
    else:
        story.append(P(f'Có dữ liệu lưu cho {received} cổ phiếu. Chưa xác nhận được tổng số mã thành phần từ NEO tại thời điểm này.'))
    if info.get('as_of'):
        story.append(P(f'Danh sách thành phần: nguồn {info.get("source", "NEO")}, ngày {info["as_of"]}.', 'small'))
    if stock_rows:
        ranked = sorted(stock_rows,key=lambda r: _float(r.get('percent_price_change')) if _float(r.get('percent_price_change')) is not None else -999,reverse=True)
        cells=[[P(x,'th') for x in ('Mã','Giá','% thay đổi','GT ròng NĐTNN (tỷ đồng)')]]
        for r in ranked[:12]:
            net = _float(r.get('foreign_net_value'))
            cells.append([P(str(r.get('symbol','')),'table'),P(_num(r.get('close_price'),0),'table'),
                          P(_num(r.get('percent_price_change')),'table'),
                          P(_num(net/1e9 if net is not None else None),'table')])
        t=Table(cells,colWidths=[doc.width*.15,doc.width*.22,doc.width*.23,doc.width*.4],repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),BLUE),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F5F8FA')]),
                               ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.append(t)
    story += [P('06. Phương pháp và giới hạn','h'),
              P('Breadth Ratio = A / (A + D) x 100%; A - D = số mã tăng - số mã giảm. Mã đứng giá không tham gia mẫu số.'),
              P('Lệch pha tức thời: dấu của % thay đổi chỉ số so với tham chiếu trái dấu với A - D. Phân kỳ đa phiên chỉ là đối chiếu xu hướng quan sát, không hàm ý quan hệ nhân quả hay khuyến nghị mua bán.'),
              P('Dữ liệu cổ phiếu stockInfo hiện ghi thời điểm collector nhận, không có timestamp nguồn trong payload. Dữ liệu chỉ số schema 2 có ngày/giờ nguồn; cần kiểm tra độ phủ, ngày nghỉ và số mã thực nhận.'),
              P('Báo cáo tạo tự động phục vụ học tập, không phải khuyến nghị đầu tư. Nguồn: VPBankS NEO API /stock-stream/broker; ứng dụng VN-Breadth.','small')]
    doc.build(story)
    return output.getvalue()
