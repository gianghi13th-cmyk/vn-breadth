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
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from src.analytics.ws_product_features import investigate_events, market_health, market_minutes
from src.analytics.ws_deep_analysis import STATE_NAMES
from src.alerts.telegram_companion import SubscriptionStore, SUBSCRIPTIONS_DB
from src.alerts.telegram_web_bridge import public_dashboard_link

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parents[2]
DATA_DB = ROOT / "data" / "vn_breadth.db"
LEDGER_DB = ROOT / "data" / "telegram_alerts.db"


def build_alert_message(index_code, event, latest_source):
    """Evidence-backed alert + one useful next action, not a trading signal."""
    started=event["start"]
    begin=started.strftime("%d/%m/%Y %H:%M")
    breadth=event.get("breadth_start")
    ratio=(f"{breadth:.1f}".replace(".",",")+"%"
           if breadth is not None else "chưa rõ")
    ad=event.get("ad_start")
    ad_text=f"{ad:+.0f} mã" if ad is not None else "chưa rõ"
    reading=(
        "Chỉ số đang tăng so tham chiếu nhưng số mã giảm nhiều hơn mã tăng: "
        "sắc xanh của chỉ số chưa được số đông cổ phiếu ủng hộ."
        if event.get("state")=="up_divergent" else
        "Chỉ số đang giảm so tham chiếu nhưng số mã tăng nhiều hơn mã giảm: "
        "độ rộng và điểm chỉ số chưa cùng chiều."
    )
    destination=public_dashboard_link(
        os.environ.get("VNBREADTH_PUBLIC_WEB_URL",""),
        "events",trading_date=started.date().isoformat(),index_code=index_code,
    )
    link=(
        "\n🌐 Kiểm chứng biểu đồ và mốc nguồn: "+destination
        if destination else
        "\n🌐 Muốn xem biểu đồ chi tiết: /open "+index_code+
        " (chỉ mở trực tiếp khi website có HTTPS công khai)."
    )
    return (
        f"🔔 VN-Breadth | Cảnh báo lệch pha {index_code}\n"
        f"Phát hiện từ {begin} (giờ Việt Nam).\n\n"
        "ĐIỀU ĐÁNG CHÚ Ý\n"+reading+"\n\n"
        "DỮ LIỆU KHI BẮT ĐẦU ĐỢT\n"
        f"Chênh lệch số mã tăng–giảm (A−D): {ad_text}.\n"
        f"Tỷ lệ mã tăng (không tính đứng giá): {ratio}.\n"
        f"Số mốc nguồn thuộc đợt: {event['source_points']}. "
        f"Mốc nguồn gần nhất: {latest_source:%H:%M}.\n\n"
        "TẠI SAO CẦN CHÚ Ý?\n"
        "Điểm chỉ số không phải lúc nào cũng cho biết phần lớn cổ phiếu "
        "đang tăng hay giảm. Nhưng đây chỉ là mô tả hai chiều dữ liệu, "
        "không dự báo đảo chiều. Các mốc không chứng minh tín hiệu liên tục.\n\n"
        f"❓ Giải thích kỹ và giới hạn: /why {index_code}"
        +link+"\n"
        "Không phải khuyến nghị mua/bán."
    )


def build_daily_summary(index_code, health, day):
    """One concise recap; do not infer a closing auction or full-day coverage."""
    mean=health["mean_breadth"]
    avg=(f"{mean:.1f}".replace(".",",")+"%"
         if mean is not None else "không có dữ liệu")
    state=STATE_NAMES.get(health.get("last_state"),"chưa xác định")
    url=public_dashboard_link(
        os.environ.get("VNBREADTH_PUBLIC_WEB_URL",""),
        "overview",trading_date=day,index_code=index_code,
    )
    link=("\n🌐 Xem đầy đủ biểu đồ: "+url if url else
          "\n🌐 Xem chi tiết: /open "+index_code)
    return (
        f"📝 VN-Breadth | Bản tin sau phiên {day} | {index_code}\n"
        "Dữ liệu cuối mẫu: "+state+".\n"
        f"Có {health['eligible_minutes']} phút nguồn hợp lệ trong mẫu lưu; "
        f"tỷ lệ mã tăng trung bình trên các mốc tính được: {avg}.\n"
        f"Phát hiện {health['divergent_minutes']} mốc có độ rộng "
        "và điểm chỉ số trái chiều.\n"
        "Đây là các bản tin hệ thống đã thu thập, không mặc định đủ "
        "mọi phút trong phiên và không xác nhận giá đóng cửa chính thức."
        +link+"\nKhông phải khuyến nghị giao dịch."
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


def run_once(*, now=None, source_db=DATA_DB, ledger_db=LEDGER_DB,
             subscriber_db=SUBSCRIPTIONS_DB):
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
        ledger.execute("PRAGMA busy_timeout=8000")
        ledger.execute("CREATE TABLE IF NOT EXISTS deliveries "
                       "(notice_key TEXT PRIMARY KEY, sent_at TEXT NOT NULL)")
        ledger.execute(
            "CREATE TABLE IF NOT EXISTS companion_deliveries "
            "(notice_key TEXT NOT NULL, chat_id TEXT NOT NULL, "
            "sent_at TEXT NOT NULL, PRIMARY KEY(notice_key, chat_id))"
        )
        cutoff=(now-timedelta(days=30)).isoformat()
        ledger.execute("DELETE FROM deliveries WHERE sent_at < ?",(cutoff,))
        ledger.execute("DELETE FROM companion_deliveries WHERE sent_at < ?",(cutoff,))
        delivered = 0
        watchers = (SubscriptionStore(subscriber_db)
                    if Path(subscriber_db).is_file() else None)
        for key, message in notifications:
            index_code=key.split(":",2)[1]
            # Keep the original admin's one-way notifications exactly once.
            admin_done=ledger.execute(
                "SELECT 1 FROM deliveries WHERE notice_key=?",(key,)
            ).fetchone()
            if not admin_done and send_telegram(token, chat_id, message):
                ledger.execute(
                    "INSERT OR IGNORE INTO deliveries VALUES (?, ?)",
                    (key,now.isoformat())
                )
                ledger.commit()
                delivered += 1
            # Other users receive nothing unless THEY explicitly sent /watch
            # from their own direct private Telegram chat. Every recipient has
            # its own dedupe key; no cross-chat message routing.
            if watchers is None:
                continue
            for watcher_id in watchers.list_watchers(index_code):
                if watcher_id==chat_id:
                    continue
                exists=ledger.execute(
                    "SELECT 1 FROM companion_deliveries "
                    "WHERE notice_key=? AND chat_id=?",
                    (key,watcher_id)
                ).fetchone()
                if exists:
                    continue
                try:
                    sent=send_telegram(token,watcher_id,message)
                except HTTPError as exc:
                    if exc.code in (400,403):
                        # Blocked bot or invalid chat: stop future pushes.
                        watchers.disable(watcher_id)
                    # Transient network/429 errors retry on a later timer run.
                    continue
                except (OSError,ValueError,TimeoutError):
                    continue
                if sent:
                    ledger.execute(
                        "INSERT OR IGNORE INTO companion_deliveries VALUES (?,?,?)",
                        (key,watcher_id,now.isoformat())
                    )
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
