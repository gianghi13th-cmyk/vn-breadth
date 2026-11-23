"""Status of the latest *persisted* source observation, not a socket heartbeat.

A fresh SQLite source timestamp implies recently saved market data, not proof
of an actively connected WebSocket or tick-by-tick exchange feed.
"""
from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def observation_phase(now):
    """Technical observation window, not an exchange holiday calendar."""
    clock = now.astimezone(TZ)
    t = clock.timetz().replace(tzinfo=None)
    if clock.weekday() >= 5:
        return "off_session"
    if time(8,55) <= t <= time(11,30) or time(13,0) <= t <= time(15,10):
        return "watching"
    if time(11,30) < t < time(13,0):
        return "lunch"
    return "off_session"


def _parsed_timestamp(value):
    try:
        parsed=datetime.fromisoformat(str(value))
        return parsed.astimezone(TZ) if parsed.tzinfo is not None else None
    except (ValueError,TypeError):
        return None


def source_freshness(row, now):
    """Classify persistence freshness safely; never say a socket is connected.

    lag_seconds measures clock difference between source event and query time.
    Source age of a minute-aggregated observation can be more than one minute.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    clock=now.astimezone(TZ)
    phase=observation_phase(clock)
    source=_parsed_timestamp(row.get("source_ts")) if row is not None else None
    if source is None and row is not None:
        source=_parsed_timestamp(row.get("minute_bucket"))
    if source is None:
        return {
            "phase":phase,"state":"missing","source":None,
            "lag_seconds":None,"title":"Chưa có bản tin hợp lệ",
            "detail":"Không thể xác định độ mới vì thiếu thời gian nguồn.",
        }
    lag=(clock-source).total_seconds()
    stamp=source.strftime("%d/%m/%Y %H:%M:%S")
    if lag < -60:
        state,title,detail=("invalid","Cần kiểm tra đồng hồ",
              "Giờ nguồn vượt giờ kiểm tra hơn 60 giây; chưa xác nhận độ mới.")
    elif phase == "watching" and lag <= 90 and source.date()==clock.date():
        state,title,detail=("fresh","Dữ liệu lưu mới cập nhật",
              "Đã nhận bản tin nguồn gần thời điểm kiểm tra; đây là độ mới "
              "của dữ liệu lưu, không xác nhận trạng thái kết nối WebSocket.")
    elif phase == "watching":
        if source.date()!=clock.date():
            state,title,detail=("stale","Chưa có dữ liệu của phiên đang xem",
                  "Nguồn gần nhất vẫn thuộc ngày trước; cần kiểm tra bộ thu thập.")
        else:
            state,title,detail=("stale","Bản tin đang chậm",
                  "Thời gian nguồn cách xa giờ kiểm tra; có thể nguồn, "
                  "đường truyền hoặc bộ thu thập đang chậm. Cần xem log WebSocket.")
    elif phase=="lunch":
        state,title,detail=("paused","Đang trong giờ nghỉ trưa",
              "Không kỳ vọng bản tin chỉ số liên tục trong khoảng nghỉ.")
    else:
        state,title,detail=("paused","Ngoài khung thu thập trong phiên",
              "Sau giờ giao dịch hoặc ngày nghỉ, dữ liệu mới nhất có thể "
              "vẫn là bản tin cuối phiên đã lưu; đây không tự nó là lỗi realtime.")
    return {
        "phase":phase,"state":state,"source":source,
        "lag_seconds":max(0,int(lag)),
        "title":title,"detail":detail,"source_label":stamp,
    }


def source_age_label(result):
    age=result.get("lag_seconds")
    if age is None:
        return "không tính được độ trễ"
    if age < 60:
        return f"{age} giây trước"
    if age < 3600:
        return f"{age//60} phút trước"
    return f"{age//3600} giờ {age%3600//60} phút trước"
