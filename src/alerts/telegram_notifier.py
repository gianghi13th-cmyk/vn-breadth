"""Optional, opt-in Telegram alerting from the *persisted* VN-Breadth data.

This module never starts a trading order or watches a live socket. Sending is
disabled until both environment secrets are configured and an operator enables
the systemd timer. A separate tiny SQLite ledger prevents repeated alerts.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, time, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from src.analytics.ws_product_features import investigate_events, market_health, market_minutes

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parents[2]
DATA_DB = ROOT / "data" / "vn_breadth.db"
LEDGER_DB = ROOT / "data" / "telegram_alerts.db"


def build_alert_message(index_code, event, latest_source):
    """Deterministic message with source timestamp and risk disclaimer."""
    start = event["start"].strftime("%d/%m/%Y %H:%M")
    breadth = event["breadth_start"]
    ratio = f"{breadth:.1f}%" if breadth is not None else "N/A"
    return (
        f"VN-Breadth | {index_code} | {event['label']}\n"
        f"Phát hiện: {start} (giờ Việt Nam)\n"
        f"Breadth khi phát hiện: {ratio}\n"
        f"Số mốc đã ghi nhận trong đợt: {event['source_points']}\n"
        f"Mốc nguồn mới nhất: {latest_source.strftime('%H:%M')}\n"
        "Phân loại theo dấu chỉ số và A−D, không phải tín hiệu mua/bán. "
        "Độ trải bản tin không đại diện cho thời gian tín hiệu liên tục."
    )


def build_daily_summary(index_code, health, day):
    mean = health["mean_breadth"]
    avg = f"{mean:.1f}%" if mean is not None else "N/A"
    return (
        f"VN-Breadth | Tóm tắt ngày {day} | {index_code}\n"
        f"Phút quan sát hợp lệ: {health['eligible_minutes']}\n"
        f"Breadth trung bình trong mẫu: {avg}\n"
        f"Mốc lệch pha: {health['divergent_minutes']}\n"
        "Chỉ từ dữ liệu đã lưu, không mặc định giá đóng cửa; "
        "không khuyến nghị đầu tư."
    )


def send_telegram(token, chat_id, message, *, timeout=7, opener=urlopen):
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{12,}", token or ""):
        raise ValueError("Invalid Telegram token format")
    if not re.fullmatch(r"-?\d{4,20}", chat_id or ""):
        raise ValueError("Invalid Telegram chat ID")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": message[:3900]}).encode("utf-8")
    req = Request(url, data=payload,
                  headers={"Content-Type": "application/json"},
                  method="POST")
    with opener(req, timeout=timeout) as response:
        result = json.loads(response.read(64_000))
    return bool(result.get("ok"))


def eligible_notifications(rows, index_code, now):
    """Only newly observed *current-day* events, plus one afternoon recap."""
    if now.tzinfo is None:
        raise ValueError("Use timezone-aware Vietnam local datetime")
    now = now.astimezone(TZ)
    day = now.date().isoformat()
    points = market_minutes(r for r in rows if r.get("trading_date") == day
                            and r.get("index_code") == index_code)
    if not points:
        return []
    latest = datetime.fromisoformat(str(points[-1]["minute_bucket"]))
    alerts = []
    clock = now.timetz().replace(tzinfo=None)
    if (time(9, 0) <= clock <= time(15, 10)
            and timedelta(0) <= now - latest <= timedelta(minutes=10)):
        events = investigate_events(points)
        if events:
            event = events[-1]
            if event["source_points"] >= 2 and event["end"] == latest:
                alerts.append((
                    f"event:{index_code}:{event['id']}",
                    build_alert_message(index_code, event, latest)
                ))
    if time(15, 15) <= clock <= time(16, 0):
        alerts.append((
            f"summary:{index_code}:{day}",
            build_daily_summary(index_code, market_health(points), day)
        ))
    return alerts


def run_once(*, now=None, source_db=DATA_DB, ledger_db=LEDGER_DB):
    token = os.environ.get("VNBREADTH_TELEGRAM_TOKEN", "")
    chat_id = os.environ.get("VNBREADTH_TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return "Telegram chưa cấu hình; không gửi."
    now = (now or datetime.now(TZ)).astimezone(TZ)
    if now.weekday() >= 5 or not Path(source_db).is_file():
        return "Ngoài ngày giao dịch hoặc chưa có dữ liệu."
    with closing(sqlite3.connect(f"file:{Path(source_db)}?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        rows = [dict(row) for row in con.execute(
            """SELECT trading_date,index_code,minute_bucket,source_ts,received_at,
                      index_value,index_percent_change,advances,declines,no_change
               FROM ws_index_snapshots WHERE trading_date=? AND index_code IN ('VNINDEX','VN30')
               ORDER BY minute_bucket""", (now.date().isoformat(),)
        )]
    notifications = []
    for code in ("VNINDEX", "VN30"):
        notifications.extend(eligible_notifications(rows, code, now))
    if not notifications:
        return "Không có thông báo mới đủ điều kiện."
    Path(ledger_db).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(ledger_db, timeout=10)) as ledger:
        ledger.execute("CREATE TABLE IF NOT EXISTS deliveries "
                       "(notice_key TEXT PRIMARY KEY, sent_at TEXT NOT NULL)")
        ledger.execute("DELETE FROM deliveries WHERE sent_at < ?",
                       ((now - timedelta(days=30)).isoformat(),))
        delivered = 0
        for key, message in notifications:
            if ledger.execute("SELECT 1 FROM deliveries WHERE notice_key=?", (key,)).fetchone():
                continue
            if send_telegram(token, chat_id, message):
                ledger.execute("INSERT OR IGNORE INTO deliveries VALUES (?, ?)",
                               (key, now.isoformat()))
                ledger.commit()
                delivered += 1
    return f"Đã gửi {delivered} thông báo Telegram."


if __name__ == "__main__":
    try:
        print(run_once())
    except Exception as error:
        # Do not print token-containing URLs (urllib errors can embed them).
        print(f"Gửi Telegram chưa thành công: {type(error).__name__}")
        raise SystemExit(1)
