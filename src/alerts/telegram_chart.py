"""Compact Telegram PNG charts from real stored VNINDEX/VN30 source minutes.

No external charting service or filesystem files. Gaps >5 minutes and session
breaks are NOT connected. Pillow is optional for the bot service: if missing,
text analytics continue and chart requests get an explanatory response.
"""
from __future__ import annotations

import io
import json
import math
import re
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.analytics.ws_breadth_analysis import breadth_ratio, finite
from src.analytics.ws_deep_analysis import DIVERGENT, _session, market_state
from src.analytics.ws_product_features import market_minutes


def _font(size):
    from PIL import ImageFont
    for name in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ):
        if Path(name).is_file():
            return ImageFont.truetype(name,size)
    return ImageFont.load_default()


def _valid_observations(rows):
    clean = []
    for row in market_minutes(rows):
        try:
            dt = datetime.fromisoformat(str(row["minute_bucket"]))
        except (KeyError,ValueError,TypeError):
            continue
        if _session(dt) is None:
            continue
        clean.append((
            dt,
            finite(row.get("index_percent_change")),
            breadth_ratio(row.get("advances"),row.get("declines")),
            market_state(row) in DIVERGENT,
        ))
    return clean


def render_market_png(rows, index_code):
    """Render two clear panels and explicit data-gaps; return PNG bytes or None."""
    if index_code not in ("VNINDEX","VN30"):
        raise ValueError("Unsupported chart index")
    items = _valid_observations(rows)
    if not items:
        return None
    from PIL import Image, ImageDraw

    W,H=1080,660
    bg="#FCFBFE"
    text="#33233D"
    muted="#71667D"
    purple="#7035A0"
    orange="#ED7A39"
    grid="#E6DDEB"
    img=Image.new("RGB",(W,H),bg)
    draw=ImageDraw.Draw(img)
    normal=_font(20)
    medium=_font(23)
    big=_font(29)
    draw.text((65,30),f"{index_code} | DIỄN BIẾN TRONG PHIÊN",font=big,fill=text)
    last=items[-1][0]
    draw.text((65,79),f"Ngày {last:%d/%m/%Y}  •  Bản tin cuối {last:%H:%M}  •  {len(items)} mốc",
              font=normal,fill=muted)

    x0,x1=95,1020
    # Trading-day x coordinate; the 11:30–13:00 lunch gap stays blank.
    origin=8*60+55
    finish=15*60+10
    def x(dt):
        return x0+(dt.hour*60+dt.minute-origin)/(finish-origin)*(x1-x0)
    def y(v,y0,y1,min_value,max_value):
        return y1-(v-min_value)/(max_value-min_value)*(y1-y0)
    def panel(label,metric,top,bottom,color,reference):
        values=[row[metric] for row in items if row[metric] is not None]
        if not values:
            return
        lo=min(min(values),reference)
        hi=max(max(values),reference)
        margin=max((hi-lo)*.13, .12 if metric==1 else 2.0)
        lo-=margin
        hi+=margin
        draw.text((95,top-36),label,font=medium,fill=color)
        for t in range(5):
            val=lo+(hi-lo)*t/4
            yy=y(val,top,bottom,lo,hi)
            draw.line((x0,yy,x1,yy),fill=grid,width=2)
            draw.text((13,yy-11),f"{val:.1f}%",font=normal,fill=muted)
        baseline=y(reference,top,bottom,lo,hi)
        for xx in range(x0,x1,14):
            draw.line((xx,baseline,min(xx+7,x1),baseline),fill="#998EA5",width=2)
        prev=None
        for item in items:
            dt,v=item[0],item[metric]
            if v is None:
                prev=None
                continue
            xx,yy=x(dt),y(v,top,bottom,lo,hi)
            if prev is not None:
                prev_dt,prev_xy=prev
                gap=(dt-prev_dt).total_seconds()/60
                if _session(prev_dt)==_session(dt) and 0<gap<=5:
                    draw.line((*prev_xy,xx,yy),fill=color,width=4)
            draw.ellipse((xx-2.7,yy-2.7,xx+2.7,yy+2.7),fill=color)
            prev=(dt,(xx,yy))
        last_valid=next((v for v in reversed(items) if v[metric] is not None),None)
        if last_valid is not None:
            msg=f"Cuối mẫu: {last_valid[metric]:+.2f}%" if metric==1 else f"Cuối mẫu: {last_valid[metric]:.1f}%"
            draw.text((790,top-35),msg,font=normal,fill=color)

    panel("CHỈ SỐ: % so với tham chiếu",1,170,320,purple,0)
    panel("ĐỘ RỘNG: % mã tăng (không tính đứng giá)",2,403,548,orange,50)

    for tick in ("09:00","10:00","11:00","13:00","14:00","15:00"):
        hh,mm=map(int,tick.split(":"))
        xx=x(datetime(last.year,last.month,last.day,hh,mm,tzinfo=last.tzinfo))
        draw.text((xx-27,560),tick,font=normal,fill=muted)
    draw.text((65,612),
              "Đường đứt đoạn khi thiếu dữ liệu >5 phút hoặc qua giờ nghỉ trưa.",
              font=normal,fill=muted)
    draw.text((65,637),"Nguồn: phút NEO đã lưu • Không phải bảng giá trực tiếp.",
              font=_font(16),fill=muted)
    output=io.BytesIO()
    img.save(output,format="PNG",optimize=True)
    return output.getvalue()


def send_market_photo(token, chat_id, index_code, png, *, opener=urlopen):
    """One small multipart request to Telegram sendPhoto; not exposed on web."""
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{12,}",token or ""):
        raise ValueError("Invalid Telegram token")
    if not re.fullmatch(r"-?\d{4,20}",str(chat_id)):
        raise ValueError("Invalid Telegram chat id")
    if index_code not in ("VNINDEX","VN30") or not png or len(png)>3_000_000:
        raise ValueError("Invalid Telegram chart")
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Not a PNG")
    boundary="vnbreadthmarketpng"
    def part(name,content,filename=None,content_type=None):
        heading=(f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="{name}"')
        if filename:
            heading+=f'; filename="{filename}"'
        heading+="\r\n"
        if content_type:
            heading+=f"Content-Type: {content_type}\r\n"
        return heading.encode("ascii")+b"\r\n"+content+b"\r\n"
    caption=(f"{index_code}: Biểu đồ chỉ số so tham chiếu và độ rộng theo mốc nguồn. "
             "Đoạn trống = thiếu dữ liệu; không phải khuyến nghị giao dịch.")
    payload=(
        part("chat_id",str(chat_id).encode("ascii"))
        +part("caption",caption.encode("utf-8"))
        +part("photo",png,filename=f"vnbreadth_{index_code}.png",content_type="image/png")
        +f"--{boundary}--\r\n".encode("ascii")
    )
    req=Request(
        f"https://api.telegram.org/bot{token}/sendPhoto",
        data=payload,
        headers={"Content-Type":f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with opener(req,timeout=20) as response:
            result=json.loads(response.read(64_001))
        return result.get("ok") is True
    except HTTPError as exc:
        if exc.code in (400,403):
            return None
        raise
