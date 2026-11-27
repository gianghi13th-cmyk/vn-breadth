"""Đọc dữ liệu từng mã từ NEO mà không suy đoán khi dữ liệu thiếu.

The stockInfo stream has a server field named closePrice, documented as
"Giá đóng cửa / khớp gần nhất". A 5-minute bucket is the collector's
storage grouping, NOT a provider source clock or a guaranteed 5m OHLC bar.
No interpolation, fill-forward, causal attribution or prediction.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from src.analytics.ws_breadth_analysis import finite
from src.analytics.ws_deep_analysis import _session

SYMBOL_RE = re.compile(r"[A-Z][A-Z0-9]{1,7}\Z")
MAX_INDEX_LAG = timedelta(minutes=5)


def clean_stock_symbol(symbol):
    if not isinstance(symbol, str):
        return None
    cleaned = symbol.strip().upper()
    return cleaned if SYMBOL_RE.fullmatch(cleaned) else None


def time_vn(value):
    try:
        dt = datetime.fromisoformat(str(value))
        if dt.tzinfo is None:
            return None
        return dt
    except (ValueError, TypeError, OverflowError):
        return None


def observed_stock_rows(rows, symbol=None):
    """Last received observation per collector bucket, chronological."""
    expected = clean_stock_symbol(symbol) if symbol is not None else None
    unique = {}
    for row in rows:
        code = clean_stock_symbol(row.get("symbol"))
        if not code or (expected is not None and expected != code):
            continue
        dt = time_vn(row.get("received_at"))
        bucket = time_vn(row.get("minute_bucket"))
        price = finite(row.get("close_price"))
        if dt is None or bucket is None or price is None or price <= 0:
            continue
        if dt.date()!=bucket.date() or _session(bucket) is None:
            continue
        key = (code,bucket)
        old = unique.get(key)
        if old is None or dt >= time_vn(old.get("received_at")):
            unique[key] = dict(row)
    return sorted(unique.values(),
                  key=lambda r: (time_vn(r["minute_bucket"]),time_vn(r["received_at"])))


def stock_plot_segments(rows, *, max_gap_minutes=10):
    """Observed 5-minute price buckets; breaks over gaps and lunch."""
    observations=observed_stock_rows(rows)
    segments=[]
    active=[]
    previous=None
    for row in observations:
        dt=time_vn(row["minute_bucket"])
        if previous is not None:
            gap=(dt-previous).total_seconds()/60
            if _session(previous)!=_session(dt) or gap>max_gap_minutes or gap<=0:
                if active:
                    segments.append(active)
                active=[]
        active.append((dt,finite(row["close_price"])))
        previous=dt
    if active:
        segments.append(active)
    return segments


def matching_index(stock_row, index_rows, expected_index=None):
    """Last source <= stock reception, <=5m old, strictly from chosen index."""
    if expected_index is not None and expected_index not in ("VNINDEX","VN30"):
        raise ValueError("Invalid comparison index")
    stock_time=time_vn(stock_row.get("received_at"))
    if stock_time is None:
        return None,None
    candidates=[]
    for row in index_rows:
        if expected_index is not None and row.get("index_code")!=expected_index:
            continue
        dt=time_vn(row.get("source_ts") or row.get("minute_bucket"))
        change=finite(row.get("index_percent_change"))
        if dt is None or change is None:
            continue
        if (dt.date()==stock_time.date() and _session(dt)==_session(stock_time)
                and timedelta(0)<=stock_time-dt<=MAX_INDEX_LAG):
            candidates.append((dt,row))
    if not candidates:
        return None,None
    dt,row=max(candidates,key=lambda v:v[0])
    return row,int((stock_time-dt).total_seconds())


def format_vn_number(value,decimals=2):
    val=finite(value)
    return (f"{val:,.{decimals}f}".replace(",","_").replace(".",",").replace("_",".")
            if val is not None else "chưa có")


def _amount(value):
    val=finite(value)
    if val is None:
        return "chưa có dữ liệu"
    if abs(val)>=1_000_000_000:
        return f"{format_vn_number(val/1_000_000_000,2)} tỷ đồng"
    if abs(val)>=1_000_000:
        return f"{format_vn_number(val/1_000_000,2)} triệu đồng"
    return f"{format_vn_number(val,0)} đồng"


def stock_story(symbol, stock_rows, index_rows, index_code):
    """Five-part grounded explanation for Streamlit, not investment advice."""
    code=clean_stock_symbol(symbol)
    if code is None or index_code not in ("VNINDEX","VN30"):
        raise ValueError("Invalid stock or index")
    obs=observed_stock_rows(stock_rows,code)
    if not obs:
        return {"available":False, "symbol":code,
                "message":("Chưa ghi nhận được bản tin hợp lệ của mã này trong ngày "
                           "đang chọn. VN-Breadth chỉ phân tích những mã đã thực sự "
                           "nhận qua NEO; không tự lấy giá từ nguồn khác để thay thế.")}
    latest=obs[-1]
    price=finite(latest.get("close_price"))
    ref=finite(latest.get("ref_price"))
    change=finite(latest.get("percent_price_change"))
    volume=finite(latest.get("total_trading_volume"))
    turnover=finite(latest.get("total_trading_value"))
    foreign=finite(latest.get("foreign_net_value"))
    received=time_vn(latest.get("received_at"))
    first_time=time_vn(obs[0].get("received_at"))
    index_row,lag=matching_index(latest,index_rows,index_code)
    index_change=finite(index_row.get("index_percent_change")) if index_row else None
    price_label=f"{format_vn_number(price,0)} đồng/CP"
    movement=(
        f"{'tăng' if change>0 else 'giảm' if change<0 else 'đứng giá'} "
        f"{format_vn_number(abs(change),2)}% so với tham chiếu"
        if change is not None else
        "chưa đủ số liệu để xác định mức tăng/giảm so tham chiếu"
    )
    snapshot=(f"Ở lần nhận bản tin gần nhất lúc {received:%H:%M:%S}, "
              f"{code} có mức giá nguồn ghi nhận {price_label}; {movement}. "
              "Trường closePrice của NEO có thể là giá khớp gần nhất trong phiên, "
              "không mặc nhiên là giá đóng cửa chính thức.")
    if ref is not None and ref>0:
        snapshot += f" Giá tham chiếu trong bản tin: {format_vn_number(ref,0)} đồng/CP."
        if change is not None:
            calculated=(price/ref-1)*100
            if abs(calculated-change)>0.25:
                snapshot+=(
                    " Lưu ý: mức phần trăm nguồn ghi nhận khác đáng kể với "
                    "mức tính từ giá và giá tham chiếu ở bản tin này. "
                    "Có thể các trường dữ liệu cập nhật không đồng thời; "
                    "cần kiểm tra bản tin gốc trước khi diễn giải."
                )
    if index_change is not None and change is not None:
        diff=change-index_change
        comparison=(
            f"Mốc gần nhất của {index_code} đã lưu cách lúc nhận bản tin {lag} giây "
            f"(không phải hai giao dịch diễn ra chính xác cùng lúc). "
            f"{code} {movement}, trong khi {index_code} "
            f"{'tăng' if index_change>0 else 'giảm' if index_change<0 else 'đứng giá'} "
            f"{format_vn_number(abs(index_change),2)}%. "
            f"Chênh lệch mức biến động là {'+' if diff>0 else ''}{format_vn_number(diff,2)} "
            "điểm phần trăm. Đây chỉ là so sánh hai mức thay đổi so tham chiếu, "
            "không phải mức sinh lời vượt trội đã kiểm định."
        )
    else:
        comparison=(f"Chưa có bản tin {index_code} đủ gần thời điểm nhận dữ liệu "
                    "của mã để so sánh một cách công bằng. Hệ thống không ghép "
                    "với điểm chỉ số của tương lai hay một phút quá xa.")
    liquidity=(
        f"Đến lần nhận bản tin này, NEO ghi nhận tổng khối lượng giao dịch lũy kế "
        f"{format_vn_number(volume,0)} cổ phiếu và tổng giá trị giao dịch lũy kế "
        f"{_amount(turnover)}. Các giá trị này tăng tích lũy trong ngày, "
        "không phải lượng tiền vừa chảy vào ở riêng bản tin cuối."
        if volume is not None and volume>=0 and turnover is not None and turnover>=0
        else "Dữ liệu khối lượng/giá trị giao dịch chưa đầy đủ; không đánh giá lực mua bán."
    )
    if foreign is not None:
        foreign_text=(
            f"Giá trị giao dịch ròng của nhà đầu tư nước ngoài trong dữ liệu "
            f"nguồn là {_amount(abs(foreign))} "
            f"({'mua ròng' if foreign>0 else 'bán ròng' if foreign<0 else 'cân bằng'}). "
            "Đây là giá trị lũy kế theo nguồn, không đủ để giải thích nguyên nhân "
            "biến động giá của cổ phiếu."
        )
    else:
        foreign_text="Chưa có dữ liệu giá trị mua/bán ròng của khối ngoại."
    if len(obs)>1:
        first=finite(obs[0]["close_price"])
        delta=price-first
        evolution=(
            f"Có {len(obs)} mốc ghi nhận trong những khoảng 5 phút do bộ thu thập "
            f"gom dữ liệu, từ {first_time:%H:%M} đến {received:%H:%M}. "
            f"Giá từ {format_vn_number(first,0)} "
            f"{'tăng lên' if delta>0 else 'giảm xuống' if delta<0 else 'giữ ở mức'} "
            f"{format_vn_number(price,0)} đồng/CP, chênh lệch "
            f"{'+' if delta>0 else ''}{format_vn_number(delta,0)} đồng/CP giữa hai quan sát. "
            "Đây không phải giá mở cửa đến đóng cửa và không bao gồm mọi lần khớp lệnh."
        )
    else:
        evolution=("Mới có một mốc nhận dữ liệu của mã này; chưa đủ để nhận định "
                   "diễn biến nội phiên. Biểu đồ sẽ chỉ có một điểm.")
    missing=0
    for prev,nxt in zip(obs,obs[1:]):
        a,b=time_vn(prev["minute_bucket"]),time_vn(nxt["minute_bucket"])
        if _session(a)==_session(b) and (b-a).total_seconds()>600:
            missing+=1
    caveat=(
        f"Nhóm mã đang phân tích chỉ gồm những mã mà NEO WebSocket đã phát và "
        f"bộ thu thập thực sự lưu. Có {len(obs)} mốc 5 phút có bản tin, "
        f"{missing} khoảng trống trên 10 phút trong cùng buổi. "
        "Giờ trên đồ thị là khoảng thời gian do VPS gom bản tin, không phải "
        "dấu thời gian khớp lệnh do sở giao dịch cung cấp. "
        "Không suy đoán thanh khoản trung bình, xu hướng giá hoặc cơ hội mua/bán "
        "từ những đoạn dữ liệu bị thiếu."
    )
    return {
        "available":True, "symbol":code, "last":latest, "observations":len(obs),
        "price":price, "change":change, "volume":volume, "turnover":turnover,
        "foreign":foreign, "received":received,
        "snapshot":snapshot, "comparison":comparison,
        "liquidity":liquidity,"foreign_text":foreign_text,
        "evolution":evolution,"caveat":caveat,
        "gap_count":missing, "plot_segments":stock_plot_segments(obs),
    }
