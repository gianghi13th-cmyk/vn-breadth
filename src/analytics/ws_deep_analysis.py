"""Evidence-qualified VN-Breadth analytics for six advanced dashboard sections.

Pure functions: do not call NEO, SQLite, or Streamlit. Every derived number
comes from the caller's persisted observation rows. In particular, time spans
between observations are NOT assumed to be continuous signal duration.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, time, timedelta
from statistics import median

from src.analytics.ws_breadth_analysis import (
    breadth_ratio, finite, intraday_alignment, net_breadth,
    session_is_well_covered,
)

STATE_NAMES = {
    "up_confirmed": "Tăng đồng thuận",
    "down_confirmed": "Giảm đồng thuận",
    "up_divergent": "Chỉ số tăng, độ rộng âm",
    "down_divergent": "Chỉ số giảm, độ rộng dương",
    "neutral": "Trung tính / phân hóa",
    "unknown": "Thiếu dữ liệu",
}
DIVERGENT = {"up_divergent", "down_divergent"}

PRICE_BUCKETS = (
    "Giảm từ 3%", "Giảm 1–3%", "Giảm dưới 1%",
    "Đứng giá", "Tăng dưới 1%", "Tăng 1–3%", "Tăng từ 3%",
)


def _stamp(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return result if result.tzinfo is not None else None


def _row_stamp(row):
    # minute_bucket explicitly represents Vietnam local source time.
    return _stamp(row.get("minute_bucket"))


def _session(dt):
    """Market observation grouping, not a trading-hours certification."""
    if dt is None:
        return None
    clock = dt.timetz().replace(tzinfo=None)
    if time(8, 55) <= clock <= time(11, 30):
        return "morning"
    if time(13, 0) <= clock <= time(15, 10):
        return "afternoon"
    return None


def _valid_count(value):
    number = finite(value)
    return number if number is not None and number >= 0 and number.is_integer() else None


def market_state(row):
    """Sign-only classification; do not invent data-derived warning thresholds."""
    change = finite(row.get("index_percent_change"))
    a, d = _valid_count(row.get("advances")), _valid_count(row.get("declines"))
    if change is None or a is None or d is None:
        return "unknown"
    # With no advancing AND no declining stocks, breadth is absent;
    # do not count such observations as verified non-divergence.
    if a == 0 and d == 0:
        return "unknown"
    diff = a - d
    if not change or not diff:
        return "neutral"
    if change > 0 and diff > 0:
        return "up_confirmed"
    if change < 0 and diff < 0:
        return "down_confirmed"
    return "up_divergent" if change > 0 else "down_divergent"


def market_explanation(row, total_observations):
    """Human-readable explanation with evidence and explicit limitations."""
    state = market_state(row)
    a, d, n = (_valid_count(row.get(k))
               for k in ("advances", "declines", "no_change"))
    diff = a - d if a is not None and d is not None else None
    ratio = breadth_ratio(a, d)
    net = net_breadth(a, d, n)
    change = finite(row.get("index_percent_change"))
    if state == "unknown":
        statement = ("Thiếu một hoặc nhiều trường hợp lệ về biến động chỉ số hoặc số mã "
                     "tăng/giảm. Không phân loại trạng thái thị trường.")
    elif state == "up_confirmed":
        statement = ("Chỉ số tăng so tham chiếu và số mã tăng lớn hơn số mã giảm "
                     "tại cùng mốc quan sát. Đây là đồng thuận về CHIỀU, không "
                     "đo mức đóng góp theo trọng số của từng mã.")
    elif state == "down_confirmed":
        statement = ("Chỉ số giảm so tham chiếu và số mã giảm lớn hơn số mã tăng "
                     "tại cùng mốc. Sức ép giảm lan sang nhiều mã trong phạm vi "
                     "chỉ số; chưa khẳng định mức đóng góp theo vốn hóa.")
    elif state == "up_divergent":
        statement = ("Chỉ số tăng so tham chiếu nhưng số mã giảm nhiều hơn số mã "
                     "tăng. Tín hiệu lệch pha về chiều: mức tăng chỉ số chưa được "
                     "độ rộng ủng hộ tại thời điểm quan sát. Không phải dự báo đảo chiều.")
    elif state == "down_divergent":
        statement = ("Chỉ số giảm so tham chiếu nhưng số mã tăng lại nhiều hơn "
                     "số mã giảm. Tín hiệu lệch pha về chiều; cần dữ liệu trọng số "
                     "mới xác định được mã tác động lên điểm chỉ số.")
    else:
        statement = ("Số mã tăng/giảm cân bằng hoặc biến động chỉ số bằng 0. "
                     "A−D bằng 0 không bắt buộc điểm chỉ số đứng yên vì điểm chỉ số "
                     "phụ thuộc cách tính trọng số.")
    evidence = (
        f"Chỉ số so tham chiếu: {change:+.2f}%" if change is not None else
        "Biến động chỉ số: N/A"
    )
    if diff is not None:
        evidence += f" · Số mã tăng/giảm: {int(a)}/{int(d)} · A−D: {int(diff):+d}"
    if n is not None:
        evidence += f" · Đứng giá: {int(n)}"
    return {
        "state": state,
        "label": STATE_NAMES[state],
        "statement": statement,
        "evidence": evidence,
        "breadth_ratio": ratio,
        "net_breadth": net,
        "data_points": total_observations,
        "caveat": (
            "Đánh giá tại một bản tin chỉ số đã lưu, không phải tín hiệu giao dịch. "
            "Không có dữ liệu trọng số đóng góp và không mặc định quan sát cuối là "
            "giá đóng cửa được xác nhận."
        ),
    }


def _sorted_points(rows):
    # Deduplicate duplicate minute_bucket values, latest input wins.
    indexed = {}
    for row in rows:
        dt = _row_stamp(row)
        if dt is not None and _session(dt) is not None:
            indexed[dt] = dict(row)
    return [(dt, indexed[dt]) for dt in sorted(indexed)]


def timeline_segments(rows, max_gap_minutes=5):
    """Consecutive SOURCE observations with same status; split gaps and lunch.

    span_minutes = last source timestamp - first timestamp, NOT an estimate of
    actual event duration. A one-point event has span 0, never 'one minute'.
    """
    if max_gap_minutes < 1:
        raise ValueError("max_gap_minutes must be positive")
    result = []
    current = None
    for dt, row in _sorted_points(rows):
        state = market_state(row)
        previous = current
        contiguous = (
            previous is not None and previous["state"] == state
            and _session(previous["end_dt"]) == _session(dt)
            and 0 < (dt - previous["end_dt"]).total_seconds() / 60 <= max_gap_minutes
        )
        if not contiguous:
            current = {
                "state": state, "label": STATE_NAMES[state],
                "start_dt": dt, "end_dt": dt, "points": 1,
                "first_index": finite(row.get("index_value")),
                "last_index": finite(row.get("index_value")),
                "first_breadth": breadth_ratio(row.get("advances"), row.get("declines")),
            }
            result.append(current)
        else:
            current["end_dt"] = dt
            current["points"] += 1
            current["last_index"] = finite(row.get("index_value"))
    for event in result:
        event["span_minutes"] = round(
            (event["end_dt"] - event["start_dt"]).total_seconds() / 60, 2
        )
        event["start_time"] = event["start_dt"].strftime("%H:%M")
        event["end_time"] = event["end_dt"].strftime("%H:%M")
    return result


def events_to_records(segments, only_divergence=False):
    records = []
    for s in segments:
        if only_divergence and s["state"] not in DIVERGENT:
            continue
        records.append({
            "Bắt đầu": s["start_dt"].isoformat(timespec="minutes"),
            "Mốc cuối": s["end_dt"].isoformat(timespec="minutes"),
            "Trạng thái": s["label"], "Số mốc": s["points"],
            "Khoảng từ mốc đầu đến cuối (phút)": s["span_minutes"],
        })
    return records


def event_followups(rows, segments, horizon_minutes=15, tolerance_minutes=5):
    """Compare index *points* at event start vs next observed >= target time.

    Future points must be in the SAME session and no later than target +
    tolerance. The analysis is in-sample DESCRIPTIVE, not predictive accuracy.
    """
    if horizon_minutes < 1 or tolerance_minutes < 0:
        raise ValueError("Invalid analysis horizon/tolerance")
    points = _sorted_points(rows)
    result = []
    for segment in segments:
        if segment["state"] not in DIVERGENT:
            continue
        start = segment["start_dt"]
        base = segment["first_index"]
        target = start + timedelta(minutes=horizon_minutes)
        found = None
        if base is not None and _session(start) == _session(target):
            for dt, row in points:
                if dt < target:
                    continue
                if dt > target + timedelta(minutes=tolerance_minutes):
                    break
                if _session(dt) == _session(start):
                    observed = finite(row.get("index_value"))
                    if observed is not None:
                        found = (dt, observed)
                        break
        diff = found[1] - base if found is not None else None
        if diff is None:
            classification = "Chưa đủ quan sát tiếp theo"
        elif diff == 0:
            classification = "Đi ngang"
        elif (segment["state"] == "up_divergent" and diff < 0) or (
            segment["state"] == "down_divergent" and diff > 0
        ):
            classification = "Đi theo chiều độ rộng"
        else:
            classification = "Đi ngược chiều độ rộng"
        result.append({
            "Ngày": start.date().isoformat(),
            "Thời điểm phát hiện": start.strftime("%H:%M"),
            "Loại": segment["label"],
            "Số mốc liên tiếp": segment["points"],
            "Mốc kiểm chứng": found[0].strftime("%H:%M") if found else "N/A",
            "Thay đổi điểm chỉ số": round(diff, 4) if diff is not None else None,
            "Kết quả mô tả": classification,
            "observed": found is not None,
        })
    return result


def stock_distribution(rows):
    """Summarize *received* stock snapshots. Does not infer whole-market share."""
    items = []
    for row in rows:
        change = finite(row.get("percent_price_change"))
        item = dict(row)
        item["_change"] = change
        item["_value"] = finite(row.get("total_trading_value"))
        item["_foreign"] = finite(row.get("foreign_net_value"))
        items.append(item)
    values = [x["_change"] for x in items if x["_change"] is not None]
    bucket = Counter()
    for change in values:
        if change <= -3:
            bucket[PRICE_BUCKETS[0]] += 1
        elif change <= -1:
            bucket[PRICE_BUCKETS[1]] += 1
        elif change < 0:
            bucket[PRICE_BUCKETS[2]] += 1
        elif change == 0:
            bucket[PRICE_BUCKETS[3]] += 1
        elif change < 1:
            bucket[PRICE_BUCKETS[4]] += 1
        elif change < 3:
            bucket[PRICE_BUCKETS[5]] += 1
        else:
            bucket[PRICE_BUCKETS[6]] += 1
    foreigners = [x for x in items if x["_foreign"] is not None]
    available_values = [x for x in items if x["_value"] is not None and x["_value"] >= 0]
    def rank(rows, field, desc=True):
        return sorted(rows, key=lambda x: x[field], reverse=desc)[:10]
    return {
        "total": len(items),
        "valid_returns": len(values),
        "positive": sum(x > 0 for x in values),
        "negative": sum(x < 0 for x in values),
        "flat": sum(x == 0 for x in values),
        "median": median(values) if values else None,
        "bins": [(name, bucket[name]) for name in PRICE_BUCKETS],
        "gainers": rank([x for x in items if x["_change"] is not None and x["_change"] > 0], "_change"),
        "losers": rank([x for x in items if x["_change"] is not None and x["_change"] < 0], "_change", False),
        "liquid": rank(available_values, "_value"),
        "foreign_positive": rank([x for x in foreigners if x["_foreign"] > 0], "_foreign"),
        "foreign_negative": rank([x for x in foreigners if x["_foreign"] < 0], "_foreign", False),
        "foreign_count": len(foreigners),
        "foreign_total": sum(x["_foreign"] for x in foreigners) if foreigners else None,
        "items": items,
    }


def quality_by_index(rows, trading_date):
    """Per-index coverage proxy, temporal gaps and independent feed staleness."""
    grouped = {}
    for row in rows:
        if str(row.get("trading_date")) != trading_date:
            continue
        code = str(row.get("index_code") or "")
        if code in ("VNINDEX", "VN30"):
            grouped.setdefault(code, []).append(dict(row))
    result = []
    for code in ("VNINDEX", "VN30"):
        stored = grouped.get(code, [])
        points = _sorted_points(stored)
        # Raw rows can include noon repeats and duplicated source minutes.
        # The proxy counts only unique in-session minutes.
        excluded = len(stored) - len(points)
        if not points:
            result.append({"index_code": code, "snapshots": 0, "covered": False,
                           "stored_rows": len(stored), "excluded_rows": excluded,
                           "first": None, "last": None, "gap_count": 0,
                           "max_gap_minutes": None, "last_received": None})
            continue
        gaps = []
        for (dt1, _), (dt2, _) in zip(points, points[1:]):
            delta = (dt2 - dt1).total_seconds()/60
            if _session(dt1) == _session(dt2) and delta > 5:
                gaps.append(round(delta, 2))
        first, last = points[0][0], points[-1][0]
        valid = session_is_well_covered({
            "snapshot_count": len(points),
            "first_minute": first.isoformat(),
            "last_minute": last.isoformat(),
        })
        last_recv = max(
            (_stamp(x.get("received_at")) for _, x in points if _stamp(x.get("received_at"))),
            default=None,
        )
        result.append({
            "index_code": code, "snapshots": len(points),
            "stored_rows": len(stored), "excluded_rows": excluded,
            "first": first, "last": last, "covered": valid,
            "gap_count": len(gaps),
            "max_gap_minutes": max(gaps) if gaps else 0,
            "last_received": last_recv,
        })
    return result


def compare_at_shared_minutes(rows, start_time, end_time):
    """Join two indices on *identical source minute*, never forward-fill."""
    if start_time > end_time:
        raise ValueError("Invalid time range")
    mapping = {}
    # Here the key includes index_code: the same minute has TWO series.
    # _sorted_points() intentionally de-duplicates by minute for single-index
    # analyses and must not be used for this two-index join.
    for row in rows:
        dt = _row_stamp(row)
        if dt is None or _session(dt) is None:
            continue
        if not start_time <= dt.timetz().replace(tzinfo=None) <= end_time:
            continue
        code = str(row.get("index_code") or "")
        if code not in ("VNINDEX", "VN30"):
            continue
        data = {
            "minute_bucket": dt.isoformat(timespec="minutes"),
            "plot_time": dt, "index": code,
            "index_percent_change": finite(row.get("index_percent_change")),
            "breadth_ratio": breadth_ratio(row.get("advances"),row.get("declines")),
            "net_breadth": net_breadth(row.get("advances"),row.get("declines"),row.get("no_change")),
            "advances": _valid_count(row.get("advances")),
            "declines": _valid_count(row.get("declines")),
        }
        mapping.setdefault(dt, {})[code] = data
    paired = []
    for dt, group in sorted(mapping.items()):
        if {"VNINDEX","VN30"} <= group.keys():
            x, y = group["VNINDEX"], group["VN30"]
            paired.append({
                "minute_bucket": dt.isoformat(timespec="minutes"),
                "plot_time": dt,
                **{f"{name}_{k}": v for name, row in (("vnindex",x),("vn30",y))
                   for k,v in row.items() if k not in ("plot_time","minute_bucket","index")},
                "breadth_gap_pp": (
                    x["breadth_ratio"]-y["breadth_ratio"]
                    if x["breadth_ratio"] is not None and y["breadth_ratio"] is not None
                    else None
                ),
            })
    return paired
