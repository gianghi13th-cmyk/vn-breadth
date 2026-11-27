"""Compact, evidence-based takeaways for VN-Breadth's public homepage.

Read only stored source observations; no forecasts, fabricated market prices,
historical close assumptions, or inferred index-weight contribution.
"""
from __future__ import annotations

from datetime import datetime

from src.analytics.ws_breadth_analysis import finite
from src.analytics.ws_product_features import market_minutes
from src.analytics.ws_editorial_insights import market_story

INDICES=("VNINDEX","VN30")


def _fmt(value,digits=2):
    n=finite(value)
    if n is None:
        return "chưa có dữ liệu"
    return f"{n:,.{digits}f}".replace(",","_").replace(".",",").replace("_",".")


def home_takeaway(rows, index_code):
    """One true last-snapshot status plus daily observation caveats."""
    if index_code not in INDICES:
        raise ValueError("Unsupported index")
    # Filter before collapsing rows by minute. VNINDEX and VN30 can
    # legitimately share a timestamp and must never overwrite one another.
    own=[row for row in rows if row.get("index_code")==index_code]
    filtered=market_minutes(own)
    if not filtered:
        return None
    last_day=str(filtered[-1].get("trading_date") or "")[:10]
    filtered=[r for r in filtered if str(r.get("trading_date") or "")==last_day]
    if not filtered:
        return None
    last=filtered[-1]
    story=market_story(filtered,index_code)
    src=last.get("source_ts") or last.get("minute_bucket")
    try:
        observed=datetime.fromisoformat(str(src))
        stamp=observed.strftime("%d/%m/%Y %H:%M")
    except (ValueError,TypeError):
        stamp=f"ngày {last_day}, giờ nguồn chưa rõ"
    change=finite(last.get("index_percent_change"))
    adv=finite(last.get("advances"))
    dec=finite(last.get("declines"))
    price=finite(last.get("index_value"))
    value=(_fmt(price,2)+" điểm" if price is not None else "chưa có điểm chỉ số")
    if change is None:
        change_line="Chưa có % biến động so với tham chiếu."
    else:
        side="tăng" if change>0 else "giảm" if change<0 else "đứng giá"
        change_line=f"{side} {_fmt(abs(change),2)}% so với tham chiếu."
    if (adv is not None and dec is not None and adv>=0 and dec>=0
            and adv.is_integer() and dec.is_integer()):
        spread=int(adv-dec)
        breadth_line=(
            f"{int(adv)} mã tăng, {int(dec)} mã giảm; "
            f"chênh lệch {spread:+d} mã."
        )
    else:
        breadth_line="Chưa đủ số mã tăng/giảm để đánh giá độ rộng."
    divergent=story["divergent_count"]
    episodes=story["episode_count"]
    observations=story["total"]
    observation_line=(
        f"Trong {observations} mốc nguồn đã lưu, "
        f"{story['classified_count']} mốc đủ điều kiện phân loại, "
        f"{story['unknown_count']} mốc chưa phân loại được: "
        f"{divergent} mốc lệch pha; {episodes} đợt lệch pha gồm từ "
        "2 bản tin liền nhau. Các con số này không biểu thị "
        "thời lượng liên tục của tín hiệu."
    )
    meaning={
        "up_confirmed":"Chỉ số tăng và số mã tăng nhiều hơn số mã giảm tại mốc cuối.",
        "down_confirmed":"Chỉ số giảm và số mã giảm nhiều hơn số mã tăng tại mốc cuối.",
        "up_divergent":"Chỉ số xanh nhưng mã giảm nhiều hơn: nhịp tăng chưa lan tỏa rộng.",
        "down_divergent":"Chỉ số đỏ nhưng mã tăng nhiều hơn: điểm số và độ rộng chưa đồng chiều.",
        "neutral":"Chỉ số hoặc chênh lệch tăng–giảm chưa thể hiện hướng nổi trội.",
        "unknown":"Chưa đủ số liệu để xác định trạng thái đồng thuận hay lệch pha.",
    }[story["state"]]
    return {
        "index":index_code,
        "day":last_day,
        "source_time":stamp,
        "value":value,
        "change":change_line,
        "label":story["label"],
        "breadth":breadth_line,
        "meaning":meaning,
        "observations":observation_line,
        "key_finding":story["key_finding"],
        "source_rows":observations,
    }
