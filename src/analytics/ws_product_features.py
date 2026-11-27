"""Explainable market-breadth features built only from actual stored observations.

No forecasting, scores, network, database access or trading decisions.
The same source-minute filtering is reused by the dashboard and PDF.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean

from src.analytics.ws_breadth_analysis import breadth_ratio, finite
from src.analytics.ws_deep_analysis import (
    DIVERGENT, _row_stamp, _session, _sorted_points, _valid_count,
    event_followups, market_state, timeline_segments,
)


def market_minutes(rows):
    """One last stored observation per valid source minute, sorted chronologically."""
    return [dict(row) for _, row in _sorted_points(rows)]


def line_points(rows, field, max_gap_minutes=5):
    """Time positions and explicit breaks; never interpolate missing market data.

    Returns (x, y) lists. An inserted (None,None) prevents Plotly from drawing
    across lunch or a source gap above the allowed five minutes.
    """
    if max_gap_minutes < 1:
        raise ValueError("max_gap_minutes must be positive")
    xs, ys = [], []
    previous = None
    for row in market_minutes(rows):
        dt = _row_stamp(row)
        if previous is not None:
            diff = (dt - previous).total_seconds() / 60
            if _session(previous) != _session(dt) or diff > max_gap_minutes:
                xs.append(None)
                ys.append(None)
        xs.append(dt)
        ys.append(finite(row.get(field)))
        previous = dt
    return xs, ys


def market_health(rows):
    """Describe breadth without inventing an unvalidated numerical 'health score'."""
    points = market_minutes(rows)
    valid = [breadth_ratio(_valid_count(r.get("advances")),
                           _valid_count(r.get("declines"))) for r in points]
    valid = [x for x in valid if x is not None]
    states = Counter(market_state(r) for r in points)
    last = points[-1] if points else None
    return {
        "eligible_minutes": len(points),
        "valid_breadth_minutes": len(valid),
        "last_state": market_state(last) if last else "unknown",
        "last_breadth": breadth_ratio(_valid_count(last.get("advances")),
                                      _valid_count(last.get("declines"))) if last else None,
        "mean_breadth": mean(valid) if valid else None,
        "above_half": sum(x > 50 for x in valid),
        "divergent_minutes": sum(states[s] for s in DIVERGENT),
        "unknown_minutes": states["unknown"],
        "classified_minutes": len(points)-states["unknown"],
        "status": (
            "Chưa đủ dữ liệu để diễn giải"
            if last is None or states["unknown"] == len(points) else
            "Độ rộng tại các mốc tính được gần nhất thiên về tăng" if valid and valid[-1] > 50 else
            "Độ rộng tại các mốc tính được gần nhất thiên về giảm" if valid and valid[-1] < 50 else
            "Cân bằng hoặc chưa xác định"
        ),
    }


def investigate_events(rows, horizons=(10, 15, 30), tolerance_minutes=5):
    """Events with transparent after-event evidence, never prediction accuracy."""
    points = market_minutes(rows)
    segments = [s for s in timeline_segments(points) if s["state"] in DIVERGENT]
    records = []
    for segment in segments:
        start = segment["start_dt"]
        start_record = next(
            (row for row in points if _row_stamp(row) == start), None
        )
        findings = {}
        for horizon in horizons:
            checked = event_followups(
                points, [segment], horizon_minutes=horizon,
                tolerance_minutes=tolerance_minutes
            )[0]
            findings[horizon] = {
                "checked_at": checked["Mốc kiểm chứng"],
                "index_delta": checked["Thay đổi điểm chỉ số"],
                "description": checked["Kết quả mô tả"],
                "observed": checked["observed"],
            }
        records.append({
            "id": f"{start.isoformat()}:{segment['state']}",
            "start": start,
            "end": segment["end_dt"],
            "state": segment["state"],
            "label": segment["label"],
            "source_points": segment["points"],
            "span_minutes": segment["span_minutes"],
            "first_index": segment["first_index"],
            "breadth_start": (
                breadth_ratio(start_record.get("advances"), start_record.get("declines"))
                if start_record else None
            ),
            "ad_start": (
                finite(start_record.get("advances")) - finite(start_record.get("declines"))
                if start_record and finite(start_record.get("advances")) is not None
                and finite(start_record.get("declines")) is not None else None
            ),
            "source_ts": start_record.get("source_ts") if start_record else None,
            "received_at": start_record.get("received_at") if start_record else None,
            "followups": findings,
        })
    return records


def ma_participation(daily_prices, windows=(20, 50, 200), as_of=None):
    """Stock MA participation from *supplied historical daily close prices*.

    Strictly requires >= window DISTINCT dated real closes per symbol.
    No sample data, price downloads or assumed membership/sector classification.
    """
    if not windows or any(not isinstance(w, int) or w < 2 for w in windows):
        raise ValueError("Moving-average windows must be integers >= 2")
    histories = defaultdict(dict)
    sectors = {}
    for row in daily_prices:
        symbol = str(row.get("symbol") or "").strip().upper()
        day = str(row.get("trading_date") or "")
        price = finite(row.get("close_price"))
        if not symbol or not day or price is None or price <= 0:
            continue
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            continue
        if as_of and day > as_of:
            continue
        histories[symbol][day] = price
        if row.get("sector"):
            sectors[symbol] = str(row["sector"]).strip()[:80]
    counts = {}
    by_stock = []
    for symbol in sorted(histories):
        history = sorted(histories[symbol].items())
        latest_day, last_price = history[-1]
        as_of_observed = as_of is None or latest_day == as_of
        record = {
            "symbol": symbol,
            "last_date": latest_day,
            "last_close": last_price,
            "observations": len(history),
            "sector": sectors.get(symbol),
            "observed_on_selected_date": as_of_observed,
        }
        for w in windows:
            value = (mean(p for _, p in history[-w:])
                     if as_of_observed and len(history) >= w else None)
            record[f"ma{w}"] = value
            record[f"above_ma{w}"] = last_price > value if value is not None else None
        by_stock.append(record)
    for w in windows:
        eligible = [r for r in by_stock if r[f"above_ma{w}"] is not None]
        above = sum(bool(r[f"above_ma{w}"]) for r in eligible)
        counts[w] = {
            "eligible": len(eligible),
            "above": above,
            "percentage": 100 * above / len(eligible) if eligible else None,
            "missing": len(by_stock) - len(eligible),
        }
    sectors_breakdown = {}
    for sector in sorted(set(r["sector"] for r in by_stock if r["sector"])):
        group = [r for r in by_stock if r["sector"] == sector]
        w = windows[0]
        valid = [r for r in group if r[f"above_ma{w}"] is not None]
        sectors_breakdown[sector] = {
            "eligible": len(valid),
            "above": sum(bool(r[f"above_ma{w}"]) for r in valid),
            "percentage": (
                100 * sum(bool(r[f"above_ma{w}"]) for r in valid) / len(valid)
                if valid else None
            ),
        }
    return {
        "stocks": by_stock,
        "windows": counts,
        "sector_participation": sectors_breakdown,
        "as_of": as_of,
        "caveat": (
            "Chỉ tính dữ liệu giá đóng cửa được cung cấp theo mã và ngày. "
            "Không tự coi đây là toàn bộ VNINDEX/VN30. Phân ngành và thành phần rổ "
            "phụ thuộc nguồn dữ liệu; không có đủ lịch sử thì không tính MA."
        ),
    }
