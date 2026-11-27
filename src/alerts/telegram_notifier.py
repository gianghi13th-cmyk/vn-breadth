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
from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_deep_analysis import STATE_NAMES, market_explanation
from src.alerts.telegram_companion import SubscriptionStore, SUBSCRIPTIONS_DB
from src.alerts.telegram_web_bridge import public_dashboard_link

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parents[2]
DATA_DB = ROOT / "data" / "vn_breadth.db"
LEDGER_DB = ROOT / "data" / "telegram_alerts.db"


def build_alert_message(index_code, event, latest_source, *,
                        latest_row=None, generated_at=None):
    """Explain the latest *recorded* divergence and give verification steps.

    The detection logic lives in investigate_events(); this is presentation
    only. Do not imply a source-minute signal is still live when read later.
    """
    started = event["start"]
    begin = started.strftime("%d/%m/%Y %H:%M")
    source_time = latest_source.strftime("%H:%M")
    is_up = event.get("state") == "up_divergent"
    observation = (
        "Chỉ số tăng so với tham chiếu nhưng số mã giảm nhiều hơn số mã "
        "tăng trong tập cổ phiếu có dữ liệu độ rộng."
        if is_up else
        "Chỉ số giảm so với tham chiếu nhưng số mã tăng nhiều hơn số mã "
        "giảm trong tập cổ phiếu có dữ liệu độ rộng."
    )
    meaning = (
        "Mức tăng điểm chỉ số chưa được đa số mã trong mẫu quan sát ủng hộ."
        if is_up else
        "Mức giảm điểm chỉ số chưa đi cùng chiều với số đông mã trong mẫu quan sát."
    )
    # Prefer evidence for the last source observation, not numbers that
    # describe only the first minute of an episode.
    snapshot = (
        market_explanation(latest_row, event["source_points"])
        if latest_row is not None else None
    )
    if snapshot is not None and snapshot["state"] == event.get("state"):
        evidence = snapshot["evidence"]
        ratio = snapshot["breadth_ratio"]
        ratio_text = (
            f"{ratio:.1f}".replace(".", ",") + "%"
            if ratio is not None else "chưa tính được"
        )
        evidence += ("\nTỷ lệ mã tăng trên tổng mã tăng và giảm: "
                     + ratio_text + " (không tính mã đứng giá).")
        evidence_label = f"BẰNG CHỨNG TẠI MỐC {source_time}"
    else:
        breadth = event.get("breadth_start")
        ratio_text = (
            f"{breadth:.1f}".replace(".", ",") + "%"
            if breadth is not None else "chưa tính được"
        )
        ad = event.get("ad_start")
        ad_text = f"{ad:+.0f} mã" if ad is not None else "chưa tính được"
        evidence = (
            f"A−D (mã tăng trừ mã giảm): {ad_text}.\n"
            f"Tỷ lệ mã tăng trên tổng mã tăng và giảm: {ratio_text} "
            "(không tính mã đứng giá)."
        )
        evidence_label = f"BẰNG CHỨNG Ở ĐẦU ĐỢT {started:%H:%M}"

    checked = (
        f" · Bot kiểm tra lúc {generated_at.astimezone(TZ):%H:%M}"
        if generated_at is not None and generated_at.tzinfo is not None else ""
    )
    destination = public_dashboard_link(
        os.environ.get("VNBREADTH_PUBLIC_WEB_URL", ""),
        "events", trading_date=started.date().isoformat(),
        index_code=index_code,
    )
    if destination:
        link = "\n🌐 Nhật ký và biểu đồ nguồn: " + destination
    else:
        link = (
            "\n🌐 /open " + index_code +
            " — hướng dẫn mở trang phân tích (cần website HTTPS công khai "
            "để có đường dẫn truy cập trực tiếp)."
        )
    return (
        f"🔔 VN-Breadth | CẢNH BÁO LỆCH PHA {index_code}\n"
        f"📅 Ghi nhận từ {begin} · Mốc nguồn mới nhất {source_time}"
        + checked + "\n"
        "📌 Trạng thái: ĐÃ GHI NHẬN trên dữ liệu lưu, không xác nhận "
        "vẫn còn lệch pha vào lúc bạn đọc.\n\n"
        "🔎 PHÁT HIỆN GÌ?\n"
        + observation + "\n"
        + meaning + "\n\n"
        f"📊 {evidence_label}\n"
        + evidence + "\n"
        f"Đợt gồm {event['source_points']} mốc nguồn từ "
        f"{started:%H:%M} đến {latest_source:%H:%M}. "
        "Khoảng giữa các mốc không chứng minh tín hiệu liên tục.\n\n"
        "🧭 BẠN NÊN KIỂM TRA GÌ TIẾP?\n"
        f"1. /chart {index_code} — xem điểm chỉ số và độ rộng "
        "trên biểu đồ có ngắt khoảng thiếu nguồn.\n"
        f"2. /why {index_code} — xem giải thích đợt lệch pha "
        "và các giới hạn dữ liệu.\n"
        "3. Đối chiếu mốc nguồn kế tiếp: A−D còn trái dấu với "
        "chiều chỉ số không? Nếu đã đổi trạng thái, "
        "không coi cảnh báo cũ vẫn đang hiệu lực.\n"
        + link + "\n\n"
        "⚠️ Đây là tín hiệu mô tả từ dữ liệu đã lưu, "
        "không dự báo đảo chiều và không phải khuyến nghị mua/bán."
    )

def build_daily_summary(index_code, health, day, *, rows=None):
    """Actionable post-session reader guide, not a trade alert or closing price.

    Reuse the website's evidence-based story. An optional row list keeps this
    helper compatible with older offline callers that have only aggregate
    health metrics; never synthesize index points in that fallback.
    """
    points=market_minutes(rows or [])
    evidence=market_story(points,index_code) if points else None
    state=STATE_NAMES.get(health.get("last_state"),"chưa xác định")
    mean=health.get("mean_breadth")
    avg=(f"{mean:.1f}".replace(".",",")+"%"
         if mean is not None else "chưa tính được")
    valid=int(health.get("valid_breadth_minutes") or 0)
    total=int(health.get("eligible_minutes") or 0)
    divergent=int(health.get("divergent_minutes") or 0)
    url=public_dashboard_link(
        os.environ.get("VNBREADTH_PUBLIC_WEB_URL",""),
        "overview",trading_date=day,index_code=index_code,
    )
    link=(
        "\n🌐 Mở website để xem biểu đồ và kiểm chứng nguồn: "+url
        if url else
        "\n🌐 Xem biểu đồ trên website: /open "+index_code
    )
    try:
        day_text=datetime.fromisoformat(day).strftime("%d/%m/%Y")
    except (TypeError,ValueError):
        day_text=day

    if evidence is None:
        observation=f"Mốc cuối được phân loại: {state}."
        interpretation=(
            "Chưa có dãy bản tin chi tiết trong đầu vào của thông báo, "
            "nên không đủ căn cứ diễn giải các nhịp trong phiên."
        )
        session="Chưa có các mốc nguồn riêng lẻ để đối chiếu diễn biến."
    else:
        observation=evidence["snapshot"]
        interpretation=evidence["meaning"]
        session=evidence["key_finding"]

    if divergent:
        followup=(
            f"Đã phát hiện {divergent} mốc chỉ số và độ rộng trái chiều "
            "trong số các bản tin được phân loại. Hãy mở nhật ký lệch pha "
            "để xem xảy ra lúc nào và khoảng dữ liệu nào bị thiếu; "
            "đây không phải tín hiệu dự báo giá."
        )
    else:
        followup=(
            "Chưa phát hiện mốc lệch pha trong các bản tin đủ điều kiện. "
            "Đây không có nghĩa mọi phút đều được thu thập, "
            "hoặc thị trường không có rủi ro. "
            "Bạn vẫn nên xem độ rộng thay đổi ra sao trong phiên."
        )
    return (
        f"🧭 VN-Breadth | TỔNG KẾT DỮ LIỆU SAU PHIÊN\n"
        f"📅 {day_text} · {index_code}\n\n"
        "🎯 BẢN TIN NÀY GIÚP GÌ CHO BẠN?\n"
        "Kiểm tra xem chiều biến động của chỉ số có được số đông cổ phiếu "
        "ủng hộ hay không; nhận biết khi điểm chỉ số và độ rộng trái chiều; "
        "biết điều gì cần xem kỹ hơn trên website.\n\n"
        "📍 MỐC NGUỒN GẦN NHẤT\n"
        +observation+"\n\n"
        "🧠 Ý NGHĨA ĐỐI VỚI NGƯỜI THEO DÕI\n"
        +interpretation+"\n\n"
        "📊 NHÌN LẠI CÁC MỐC TRONG PHIÊN\n"
        +session+"\n"
        +f"Có {total} phút nguồn hợp lệ; trong {valid} mốc tính được "
        f"độ rộng, tỷ lệ mã tăng trung bình là {avg}. Đây là "
        "trung bình tỷ lệ tăng tại từng mốc, KHÔNG phải tỷ lệ cổ phiếu "
        "tăng liên tục suốt ngày.\n\n"
        "🔎 ĐIỀU ĐÁNG KIỂM TRA TIẾP\n"
        +followup+"\n\n"
        f"❓ Muốn biết lý do cảnh báo: /why {index_code}\n"
        +link+"\n\n"
        "⚠️ Chỉ mô tả bản tin đã lưu, có thể thiếu phút nguồn; "
        "không xác nhận giá đóng cửa chính thức hoặc kết nối realtime, "
        "không phải khuyến nghị mua/bán."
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
                    build_alert_message(
                        index_code, event, latest,
                        latest_row=points[-1], generated_at=now,
                    )
                ))
    if time(15, 15) <= clock <= time(16, 0):
        alerts.append((
            f"summary:{index_code}:{day}",
            build_daily_summary(index_code, market_health(points), day,
                                rows=points)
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
