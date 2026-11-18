"""Pure, independently testable market-breadth calculations for VN-Breadth.

Index direction is versus its reference price for intraday mismatches.
Multi-session divergence is a descriptive comparison of the first/last
*recorded* sessions in an explicitly chosen window; not a trading signal.
"""

from __future__ import annotations

import math


def finite(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def breadth_ratio(advances, declines):
    a, d = finite(advances), finite(declines)
    if a is None or d is None or a < 0 or d < 0 or not (a + d):
        return None
    return 100.0 * a / (a + d)


def ad_difference(advances, declines):
    a, d = finite(advances), finite(declines)
    if a is None or d is None or a < 0 or d < 0:
        return None
    return int(a - d)


def intraday_alignment(percent_change, advances, declines):
    """Return (status, explanation) without pretending this is multi-day divergence."""
    percent = finite(percent_change)
    ad = ad_difference(advances, declines)
    if percent is None or ad is None:
        return "khong_du_du_lieu", "Không đủ dữ liệu để đối chiếu chỉ số và độ rộng."
    if percent > 0 and ad < 0:
        return "lech_pha", "Chỉ số tăng so với tham chiếu nhưng số mã giảm nhiều hơn số mã tăng."
    if percent < 0 and ad > 0:
        return "lech_pha", "Chỉ số giảm so với tham chiếu nhưng số mã tăng nhiều hơn số mã giảm."
    if percent == 0 or ad == 0:
        return "trung_tinh", "Chưa có tín hiệu đồng thuận hoặc lệch pha rõ tại thời điểm này."
    return "dong_thuan", "Hướng biến động chỉ số và chênh lệch tăng–giảm đang đồng thuận."


def multi_session_divergence(points, min_sessions=5):
    """points oldest-first: dicts with date, index_value, breadth_ratio.

    Report only when enough *distinct* session dates exist, and return a
    descriptive endpoint comparison; it is not a statistically significant test.
    """
    if min_sessions < 2:
        raise ValueError("min_sessions must be at least 2")
    by_date = {}
    for row in points:
        day = str(row.get("trading_date") or "")
        i = finite(row.get("index_value"))
        b = finite(row.get("breadth_ratio"))
        if day and i is not None and b is not None:
            by_date[day] = {"date": day, "index": i, "breadth": b}
    rows = [by_date[k] for k in sorted(by_date)]
    if len(rows) < min_sessions:
        return {
            "status": "chua_du_phien",
            "sessions": len(rows),
            "message": f"Cần ít nhất {min_sessions} phiên có dữ liệu hợp lệ để đánh giá phân kỳ theo thời gian.",
        }
    start, end = rows[-min_sessions], rows[-1]
    delta_index = end["index"] - start["index"]
    delta_breadth = end["breadth"] - start["breadth"]
    diverged = (delta_index > 0 > delta_breadth) or (delta_index < 0 < delta_breadth)
    return {
        "status": "phan_ky_diem_dau_cuoi" if diverged else "chua_thay_phan_ky_diem_dau_cuoi",
        "sessions": min_sessions,
        "from": start["date"],
        "to": end["date"],
        "delta_index": delta_index,
        "delta_breadth": delta_breadth,
        "message": ("Diễn biến chỉ số và Breadth Ratio ngược chiều giữa hai đầu cửa sổ."
                    if diverged else "Chưa phát hiện hai biến ngược chiều giữa hai đầu cửa sổ."),
    }


def net_breadth(advances, declines, unchanged):
    """(Advances - declines) / (advances + declines + unchanged) * 100.

    Unlike Breadth Ratio, unchanged names are included in the denominator.
    Missing or negative counts and a zero denominator yield None.
    """
    values = [finite(v) for v in (advances, declines, unchanged)]
    if any(v is None or v < 0 for v in values):
        return None
    total = sum(values)
    return 100.0 * (values[0] - values[1]) / total if total else None


def liquidity_change(current_total_value, previous_total_value):
    """Percentage change of FINAL cumulative traded VALUE vs prior complete day.

    Never compare a live intraday cumulative value with a previous full day.
    Caller must verify both session-coverage proxies and choose daily last rows.
    """
    current, previous = finite(current_total_value), finite(previous_total_value)
    if current is None or previous is None or current < 0 or previous <= 0:
        return None
    return 100.0 * (current - previous) / previous


def session_is_well_covered(row):
    """Conservative proxy for one index having near-full trading-session coverage.

    This is only a time/count heuristic, NOT a guarantee of completeness.
    Caller must supply first_minute, last_minute and snapshot_count.
    """
    try:
        count = int(row.get("snapshot_count", 0))
        first = str(row.get("first_minute") or "")[11:16]
        last = str(row.get("last_minute") or "")[11:16]
    except (TypeError, ValueError, OverflowError):
        return False
    return count >= 140 and bool(first) and first <= "09:30" and last >= "14:45"


def cumulative_ad_series(rows, max_sessions=10):
    """A-D line based ONLY on supplied full-session-coverage daily observations.

    Oldest-first result, rebased to zero immediately before the earliest retained
    complete session; not a lifetime index-wide A/D line. Missing days are NOT
    filled or fabricated. Rows require complete_session=True.
    """
    if max_sessions < 1:
        raise ValueError("max_sessions must be >= 1")
    by_day = {}
    for row in rows:
        if row.get("complete_session") is not True:
            continue
        day = str(row.get("trading_date") or "")
        diff = ad_difference(row.get("advances"), row.get("declines"))
        if day and diff is not None:
            by_day[day] = diff
    result = []
    running = 0
    for day in sorted(by_day)[-max_sessions:]:
        running += by_day[day]
        result.append({
            "trading_date": day, "ad_difference": by_day[day],
            "ad_line": running,
        })
    return result
