"""Private, interactive VN-Breadth Telegram assistant.

Run with: python -m src.alerts.telegram_assistant (via optional systemd service).

Read-only market queries and bounded public RSS headlines. Uses Telegram long
polling (outbound HTTPS only), a separate tiny SQLite offset store and the
same analytical functions as the website. The existing scheduled one-way
Telegram notifier is entirely independent and remains enabled if configured.

No token, chat ID, message text or Telegram URL is written to service logs.
Never send trades, claim live connectivity, infer causality or invent prices.
"""
from __future__ import annotations

import json
from html import escape as html_escape
import logging
import os
import re
import signal
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from src.analytics.ws_breadth_analysis import ad_difference, finite
from src.analytics.ws_deep_analysis import STATE_NAMES, timeline_segments, DIVERGENT, market_state
from src.analytics.ws_product_features import market_health, market_minutes
from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_realtime_status import source_freshness, source_age_label, observation_phase
from src.alerts.telegram_chart import render_market_png, send_market_photo
from src.news.rss_context import fetch_headlines
from src.alerts.telegram_web_bridge import write_public_identity
from src.analytics.ws_stock_insights import clean_stock_symbol, stock_story
from src.alerts.telegram_access import public_private_message, RequestLimiter
from src.alerts.telegram_companion import (
    SubscriptionStore, preference_reply, explain_last_signal, short_brief,
    valid_chat,
)

ROOT = Path(__file__).resolve().parents[2]
DATA_DB = ROOT / "data" / "vn_breadth.db"
STATE_DB = ROOT / "data" / "telegram_assistant_state.db"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
LOG = logging.getLogger("vnbreadth_telegram_assistant")
TOKEN_RE = re.compile(r"\d+:[A-Za-z0-9_-]{12,}\Z")
CHAT_RE = re.compile(r"-?\d{4,20}\Z")
COMMANDS = (
    ("start", "Trợ lý theo dõi thị trường"),
    ("help", "Danh sách lệnh"),
    ("watch", "Đăng ký nhận cảnh báo theo chỉ số"),
    ("mute", "Tắt nhận cảnh báo theo chỉ số"),
    ("watchlist", "Xem các chỉ số đang theo dõi"),
    ("why", "Vì sao có cảnh báo lệch pha?"),
    ("brief", "Bản tin nhanh có giải thích"),
    ("stock", "Tra cứu một mã cổ phiếu ngay trong Telegram"),
    ("market", "Tóm tắt VNINDEX và VN30"),
    ("breadth", "Độ rộng thị trường và trạng thái"),
    ("alerts", "Các đợt lệch pha đã ghi nhận"),
    ("chart", "Biểu đồ chỉ số và độ rộng VNINDEX/VN30"),
    ("news", "Tiêu đề và nguồn tin RSS gần đây"),
    ("compare", "So sánh hai chỉ số theo phút chung"),
    ("quality", "Kiểm tra độ phủ dữ liệu nguồn"),
    ("status", "Ngày và giờ bản tin đã lưu"),
)
INDICES = ("VNINDEX", "VN30")

# Static Telegram HTML only: no external market text is ever formatted as HTML.
WELCOME = """🔔 <b>CHÀO MỪNG ĐẾN VN-BREADTH!</b>
<i>Market Companion · Trợ lý đọc độ rộng thị trường trong Telegram</i>

👋 Bạn có thể xem chỉ số, biểu đồ, nhận cảnh báo và tra cứu mã chứng khoán <b>ngay trong cuộc trò chuyện này</b>, không cần mở website.

📡 <b>NGUỒN DỮ LIỆU</b>
VN-Breadth nhận VPBankS NEO Market Stream qua WebSocket và lưu vào SQLite trên VPS. Bot chỉ đọc những bản tin thực sự đã lưu, không phải bảng giá trực tiếp.

🧭 <b>BẢNG LỆNH HỮU ÍCH</b>

🔔 <b>/watch VNINDEX</b> hoặc <b>/watch VN30</b>
Đăng ký cảnh báo lệch pha và bản tin tổng kết sau phiên khi có dữ liệu đủ điều kiện. Dùng <b>/watchlist</b> xem đăng ký, <b>/mute ALL</b> để tắt.

📝 <b>/brief VNINDEX</b> hoặc <b>/brief VN30</b>
Đọc nhanh chỉ số, độ rộng, diễn biến các mốc trong phiên và những điểm nên kiểm tra.

📈 <b>/chart VNINDEX</b> hoặc <b>/chart VN30</b>
Nhận ảnh biểu đồ điểm chỉ số và Breadth Ratio ngay trong Telegram, có ngắt đường khi thiếu mốc nguồn.

❓ <b>/why VNINDEX</b> hoặc <b>/why VN30</b>
Giải thích bằng chứng, ý nghĩa và giới hạn của đợt lệch pha gần nhất (nếu có).

🚨 <b>/alerts VNINDEX</b> hoặc <b>/alerts VN30</b>
Đọc lại các đợt lệch pha được ghi nhận, không nhầm với lịch sử thông báo đã gửi.

🔎 <b>/stock FPT</b> (hoặc HPG, VPB...)
Tra cứu giá nguồn ghi nhận, biến động, thanh khoản và bối cảnh chỉ số của một mã <b>nếu VPS đã lưu bản tin mã đó</b>.

📊 <b>TRA CỨU THÊM</b>
/breadth VNINDEX, /market, /compare, /quality, /status, /news. Dùng <b>/help</b> xem đầy đủ.

🔔 <b>CẢNH BÁO TỰ ĐỘNG</b>
Bạn chỉ nhận thông báo sau khi chủ động /watch. Không có dữ liệu hoặc tín hiệu đủ điều kiện thì không có cảnh báo mới.

⚠️ <b>GIỚI HẠN</b>
Dữ liệu có thể thiếu hoặc trễ; mốc nguồn cuối không mặc nhiên là giá đóng cửa. Nội dung chỉ để tham khảo, không phải khuyến nghị mua/bán.

👇 <b>THỬ NGAY:</b> /brief VNINDEX hoặc /chart VNINDEX."""


BOT_DESCRIPTION = (
    "Trợ lý đồng hành VN-Breadth: chọn chỉ số để nhận cảnh báo lệch pha, "
    "giải thích bằng số liệu, xem bản tin và biểu đồ ngay trong Telegram. "
    "Dữ liệu NEO đã lưu; không dự báo, không khuyến nghị giao dịch."
)
BOT_SHORT_DESCRIPTION = (
    "Trợ lý canh độ rộng VNINDEX/VN30, nhắc lệch pha và giải thích tín hiệu."
)


def welcome_keyboard():
    """Useful Telegram-native two-column commands, no website dependence."""
    return {
        "keyboard": [
            ["/watch VNINDEX", "/watch VN30"],
            ["/why VNINDEX", "/why VN30"],
            ["/brief VNINDEX", "/brief VN30"],
            ["/chart VNINDEX", "/chart VN30"],
            ["/alerts VNINDEX", "/alerts VN30"],
            ["/watchlist", "/mute ALL"],
            ["/help", "/start"],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
        "input_field_placeholder": "/brief · /chart · /why · /stock FPT",
    }


def telegram_api(token, method, payload, *, timeout=36, opener=urlopen):
    """POST JSON to a fixed Telegram Bot API method, without URL logging."""
    if not TOKEN_RE.fullmatch(token or ""):
        raise ValueError("Telegram token không hợp lệ")
    if method not in ("getUpdates", "setMyCommands", "sendMessage",
                      "setMyDescription", "setMyShortDescription", "getMe"):
        raise ValueError("Unsupported Telegram method")
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener(request, timeout=timeout) as response:
        body = response.read(256_001)
    if len(body) > 256_000:
        raise ValueError("Telegram response too large")
    result = json.loads(body)
    if result.get("ok") is not True:
        # Avoid including raw API descriptions which might leak URL/token.
        raise RuntimeError("Telegram API response not OK")
    return result.get("result")


def send_assistant_message(token, chat_id, message, *, api=telegram_api):
    """Welcome gets Telegram-native buttons; all analytic replies stay plain text."""
    payload = {"chat_id": chat_id, "text": message[:3900]}
    if message.startswith(WELCOME):
        payload["parse_mode"] = "HTML"
        payload["reply_markup"] = welcome_keyboard()
    try:
        return bool(api(token, "sendMessage", payload, timeout=12))
    except HTTPError as exc:
        # The chat blocked the bot or its message can never be delivered.
        # A permanent 400/403 must not block every other user's update.
        if exc.code in (400, 403):
            return None
        raise


def read_index_rows(index_code, now=None, *, db_path=DATA_DB):
    """Latest stored session not after now, index code strictly allowlisted."""
    if index_code not in INDICES:
        raise ValueError("Invalid index")
    now = (now or datetime.now(TZ)).astimezone(TZ)
    if not Path(db_path).is_file():
        return None, [], 0
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True,
                                 timeout=5)) as con:
        con.row_factory = sqlite3.Row
        last_date = con.execute(
            "SELECT MAX(trading_date) FROM ws_index_snapshots "
            "WHERE index_code=? AND trading_date<=?",
            (index_code, now.date().isoformat()),
        ).fetchone()[0]
        if not last_date:
            return None, [], 0
        rows = [dict(r) for r in con.execute(
            """SELECT trading_date,index_code,minute_bucket,source_ts,received_at,
                      index_value,index_percent_change,advances,declines,no_change
               FROM ws_index_snapshots
               WHERE trading_date=? AND index_code=?
               ORDER BY minute_bucket,source_ts,received_at""",
            (last_date, index_code),
        )]
    # Align exactly with web/PDF source-minute treatment.
    result = market_minutes(rows)
    return last_date, result, len(rows)


def _number(value, digits=2, *, signed=False):
    v = finite(value)
    if v is None:
        return "N/A"
    return f"{v:+,.{digits}f}" if signed else f"{v:,.{digits}f}"


def _integer(value):
    val = finite(value)
    return str(int(val)) if val is not None and val >= 0 and val.is_integer() else "N/A"


def _source_line(date, point, rows, raw_count, now):
    if not point:
        return "Chưa có mốc quan sát hợp lệ."
    stamp = datetime.fromisoformat(str(point["minute_bucket"])).astimezone(TZ)
    stale = " (phiên trước)" if stamp.date() < now.date() else ""
    return (f"Nguồn: {stamp:%d/%m/%Y %H:%M}{stale} · "
            f"{len(rows)} phút hợp lệ / {raw_count} bản ghi lưu")


def _data_unavailable(code):
    return f"{code}: Chưa có quan sát nguồn hợp lệ trong dữ liệu đã lưu."


def market_message(reader, now):
    parts = ["VN-Breadth | Tổng quan thị trường từ dữ liệu đã lưu"]
    for code in INDICES:
        date, rows, raw_count = reader(code, now)
        if not rows:
            parts.append(_data_unavailable(code))
            continue
        row = rows[-1]
        health = market_health(rows)
        a = _integer(row.get("advances"))
        d = _integer(row.get("declines"))
        flat = _integer(row.get("no_change"))
        story = market_story(rows,code)
        parts.append(
            f"{code}: {_number(row.get('index_value'))} điểm | "
            f"{_number(row.get('index_percent_change'), signed=True)}%\n"
            f"Mã tăng/giảm/đứng: {a}/{d}/{flat}\n"
            f"Breadth: {_number(health['last_breadth'],1)}% | "
            f"A−D: {_number(ad_difference(row.get('advances'),row.get('declines')),0,signed=True)}\n"
            f"Trạng thái: {STATE_NAMES[health['last_state']]}\n"
            + _source_line(date, row, rows, raw_count, now) + "\n"
            + "NHẬN ĐỊNH: " + story["meaning"] + "\n"
            + "DIỄN BIẾN: " + story["session"]
        )
    parts.append("Lưu ý: điểm số và phân tích chỉ dựa trên bản tin NEO đã lưu, có thể trễ. "
                 "Đồng thuận hoặc lệch pha không phải tín hiệu mua/bán.")
    return "\n\n".join(parts)


def breadth_message(reader, now, code="VNINDEX"):
    date, rows, raw_count = reader(code, now)
    if not rows:
        return _data_unavailable(code)
    row = rows[-1]
    health = market_health(rows)
    story = market_story(rows,code)
    return (
        f"VN-Breadth | {code} · Độ rộng thị trường\n"
        f"Trạng thái mốc cuối: {STATE_NAMES[health['last_state']]}\n"
        f"Breadth Ratio: {_number(health['last_breadth'],1)}%\n"
        f"A−D: {_number(ad_difference(row.get('advances'),row.get('declines')),0,signed=True)} mã\n"
        f"Trung bình Breadth trong các mốc có dữ liệu: "
        f"{_number(health['mean_breadth'],1)}%\n"
        f"Mốc Breadth >50%: {health['above_half']}/{health['valid_breadth_minutes']}\n"
        f"Mốc lệch pha: {health['divergent_minutes']}/{health['eligible_minutes']}\n"
        f"{_source_line(date,row,rows,raw_count,now)}\n\n"
        "1. ĐỌC NHANH BẢN TIN\n" + story["snapshot"] + "\n\n"
        "2. HIỂU DIỄN BIẾN\n" + story["meaning"] + "\n\n"
        "3. NHÌN LẠI PHIÊN\n" + story["session"] + "\n\n"
        "4. LỆCH PHA ĐÁNG CHÚ Ý\n" + story["episodes"] + "\n\n"
        "5. CẦN XEM THÊM\n" + story["watch"] + "\n"
        "Số mốc không phải số phút liên tục; đây là thống kê mô tả, không dự báo."
    )


def alerts_message(reader, now, code="VNINDEX"):
    date, rows, raw_count = reader(code, now)
    if not rows:
        return _data_unavailable(code)
    episodes = [e for e in timeline_segments(rows)
                if e["state"] in DIVERGENT and e["points"] >= 2]
    header = f"VN-Breadth | {code} · Nhật ký lệch pha ({date})\n"
    if not episodes:
        details = "Không tìm thấy đợt lệch pha từ 2 mốc liên tiếp trong mẫu đã lưu."
    else:
        parts = []
        for e in episodes[-5:][::-1]:
            # Explain each actual episode in market language and evidence.
            movement = ""
            if e["first_index"] is not None and e["last_index"] is not None:
                delta = e["last_index"] - e["first_index"]
                movement = (f" Trong hai mốc đầu/cuối đợt, chỉ số "
                            f"thay đổi {delta:+.2f} điểm.")
            intro = (
                "Chỉ số vẫn trên tham chiếu nhưng mã giảm chiếm nhiều hơn; "
                "mức tăng chưa được đa số cổ phiếu ủng hộ."
                if e["state"] == "up_divergent" else
                "Chỉ số dưới tham chiếu nhưng mã tăng nhiều hơn mã giảm; "
                "điểm số chưa phản ánh cùng chiều với phần lớn mã."
            )
            first_ratio = e.get("first_breadth")
            opening = (f" Độ rộng đầu đợt {first_ratio:.1f}%."
                       if first_ratio is not None else "")
            parts.append(
                f"• {e['start_dt']:%H:%M}–{e['end_dt']:%H:%M}: "
                f"{e['label']} · {e['points']} mốc · "
                f"độ trải {e['span_minutes']:g} phút\n"
                f"  → {intro}{opening}{movement}"
            )
        details = f"Tổng {len(episodes)} đợt đạt điều kiện quan sát.\n" + "\n".join(parts)
    story=market_story(rows,code)
    return (
        header + details + "\n"
        + _source_line(date, rows[-1], rows, raw_count, now) + "\n\n"
        + "NHẬN ĐỊNH THỊ TRƯỜNG\n" + story["meaning"] + "\n\n"
        + "TỔNG HỢP TRONG PHIÊN\n" + story["session"] + "\n\n"
        + "GIẢI THÍCH CÁC ĐỢT LỆCH PHA\n" + story["episodes"] + "\n\n"
        + "NHÀ ĐẦU TƯ NÊN KIỂM TRA THÊM\n" + story["watch"] + "\n"
        "Nhật ký tín hiệu, không phải lịch sử thông báo đã gửi. "
        "Độ trải giữa hai mốc không chứng minh tín hiệu kéo dài liên tục."
    )


class NewsCache:
    """Limit external RSS fetches to at most once every 15 minutes per process."""
    def __init__(self, fetcher=fetch_headlines, ttl_seconds=900, clock=time.monotonic):
        self.fetcher = fetcher
        self.ttl = ttl_seconds
        self.clock = clock
        self._expires = 0.0
        self._value = ([], [])

    def get(self):
        instant = self.clock()
        if instant >= self._expires:
            value = self.fetcher()
            self._value = value
            self._expires = instant + self.ttl
        return self._value


def news_message(cache, term=""):
    items, errors = cache.get()
    needle = term.strip().casefold()
    filtered = [a for a in items if not needle or needle in a["title"].casefold()]
    parts = ["VN-Breadth | Tin tức từ RSS (không phải tín hiệu giao dịch)"]
    if not filtered:
        parts.append("Chưa có tiêu đề khớp từ những nguồn RSS hiện truy cập được.")
    else:
        for item in filtered[:5]:
            t = item["published_at"].astimezone(TZ)
            parts.append(f"• {item['title'][:180]}\n"
                         f"{item['source']} · {t:%d/%m %H:%M}\n{item['url']}")
    if errors:
        parts.append("Một số nguồn chưa phản hồi; kết quả có thể chưa đầy đủ.")
    parts.append("Chỉ dẫn tới bài gốc. Thời gian do nhà cung cấp RSS công bố; "
                 "tin gần tín hiệu không chứng minh nguyên nhân biến động.")
    return "\n\n".join(parts)


def compare_message(reader, now):
    """Compare only actually paired source minutes on one stored session date."""
    left_date, left, left_raw = reader("VNINDEX", now)
    right_date, right, right_raw = reader("VN30", now)
    if not left or not right:
        return "VN-Breadth | /compare\nChưa có đủ quan sát hai chỉ số VNINDEX và VN30."
    if left_date != right_date:
        return (f"VN-Breadth | /compare\nHai rổ không cùng phiên đã lưu "
                f"({left_date} / {right_date}), nên không so sánh lệch ngày.")
    by_time = {r["minute_bucket"]: r for r in left}
    paired = [(stamp, by_time[stamp], r) for r in right
              for stamp in [r["minute_bucket"]] if stamp in by_time]
    if not paired:
        return (f"VN-Breadth | /compare · {left_date}\n"
                "Không có phút nguồn trùng nhau giữa VNINDEX và VN30; không nội suy.")
    stamp, a, b = paired[-1]
    def summary(code, item):
        return (
            f"{code}: {_number(item.get('index_percent_change'), signed=True)}% "
            f"so tham chiếu | Breadth "
            f"{_number(market_health([item])['last_breadth'], 1)}% | "
            f"A−D {_number(ad_difference(item.get('advances'),item.get('declines')),0,signed=True)}"
        )
    day = datetime.fromisoformat(stamp).astimezone(TZ)
    status = " (phiên trước)" if day.date() < now.date() else ""
    state_a, state_b = market_state(a), market_state(b)
    ratio_a = market_health([a])["last_breadth"]
    ratio_b = market_health([b])["last_breadth"]
    reading = (
        f"Ở cùng mốc {day:%H:%M}, VNINDEX: {STATE_NAMES[state_a]}; "
        f"VN30: {STATE_NAMES[state_b]}. "
    )
    if ratio_a is not None and ratio_b is not None:
        if ratio_a > ratio_b:
            reading += (
                f"Tỷ lệ mã tăng của VNINDEX cao hơn VN30 "
                f"{ratio_a-ratio_b:.1f} điểm phần trăm. "
            )
        elif ratio_a < ratio_b:
            reading += (
                f"Tỷ lệ mã tăng của VN30 cao hơn VNINDEX "
                f"{ratio_b-ratio_a:.1f} điểm phần trăm. "
            )
        else:
            reading += "Hai rổ có tỷ lệ mã tăng bằng nhau tại mốc này. "
    reading += (
        "Đây là so sánh mức lan tỏa giữa hai rổ cổ phiếu, "
        "không phải so sánh lợi nhuận, khuyến nghị hay sức mạnh dòng tiền."
    )
    return (
        "VN-Breadth | So sánh chỉ số cùng phút nguồn\n"
        + summary("VNINDEX", a) + "\n" + summary("VN30", b) + "\n"
        f"Mốc chung gần nhất: {day:%d/%m/%Y %H:%M}{status}\n"
        f"Phút quan sát được ghép cặp: {len(paired)} "
        f"(VNINDEX {len(left)} / VN30 {len(right)} phút nguồn riêng).\n\n"
        "PHÂN TÍCH SỰ KHÁC BIỆT\n" + reading + "\n\n"
        "Mức thay đổi % là so với tham chiếu của từng chỉ số, "
        "không phải chênh lệch hiệu suất giữa hai danh mục; "
        "không giả định hai phút chưa ghép có dữ liệu."
    )


def quality_message(reader, now):
    """Describe exact observed minutes and gaps, never infer socket health."""
    from src.analytics.ws_deep_analysis import _row_stamp, _session
    lines = ["VN-Breadth | Chất lượng quan sát đã lưu"]
    for code in INDICES:
        date, rows, raw_count = reader(code, now)
        if not rows:
            lines.append(_data_unavailable(code))
            continue
        stamps = [_row_stamp(row) for row in rows]
        gap_count = sum(
            prev is not None and cur is not None
            and _session(prev) == _session(cur)
            and (cur-prev).total_seconds() > 300
            for prev, cur in zip(stamps, stamps[1:])
        )
        invalid = max(0, raw_count - len(rows))
        lines.append(
            f"{code} · {date}\n"
            f"Phút nguồn hợp lệ: {len(rows)} | Tổng bản ghi: {raw_count}\n"
            f"Ngoài khung hoặc lặp phút: {invalid}\n"
            f"Khoảng cách giữa 2 mốc cùng buổi >5 phút: {gap_count}\n"
            f"Mốc đầu/cuối: {stamps[0]:%H:%M}–{stamps[-1]:%H:%M}\n"
            "Giải thích: bản tin có khoảng trống không đồng nghĩa thị trường "
            "đứng yên trong khoảng đó. Khi phân tích độ rộng, VN-Breadth chỉ "
            "dùng các phút thật sự ghi nhận và không tự điền giá thiếu."
        )
    lines.append(
        "Đây là số bản ghi quan sát, không phải kiểm định đầy đủ "
        "giờ khớp lệnh hoặc trạng thái WebSocket đang kết nối."
    )
    return "\n\n".join(lines)


def status_message(reader, now):
    """Explain real-time collection vs freshness of saved data, including off-hours."""
    now=now.astimezone(TZ)
    phase=observation_phase(now)
    phase_name={
        "watching":"Đang trong khung quan sát thị trường",
        "lunch":"Giờ nghỉ trưa",
        "off_session":"Ngoài khung quan sát thị trường",
    }[phase]
    parts=[
        "VN-Breadth | Kiểm tra dữ liệu thị trường gần nhất",
        f"Kiểm tra lúc {now:%d/%m/%Y %H:%M} (giờ Việt Nam). "
        f"Trạng thái theo giờ: {phase_name}.",
    ]
    for code in INDICES:
        date, rows, raw = reader(code, now)
        if not rows:
            parts.append(f"{code}: Chưa có dữ liệu nguồn hợp lệ trong SQLite.")
            continue
        last=rows[-1]
        status=source_freshness(last,now)
        parts.append(
            f"{code}: {status['title']}\n"
            f"Bản tin nguồn gần nhất: {status['source_label']}; "
            f"{source_age_label(status)}.\n"
            f"{len(rows)} phút nguồn hợp lệ / {raw} bản ghi đã lưu.\n"
            +status["detail"]
        )
    parts.append(
        "CÁCH HỆ THỐNG CẬP NHẬT: nguồn NEO truyền qua WebSocket đến "
        "bộ thu thập trên VPS; dữ liệu được ghi vào SQLite khoảng 10 giây/lần. "
        "Khi bạn gõ lệnh, bot đọc dữ liệu mới nhất đã lưu. "
        "Bot không khẳng định kết nối nguồn vẫn đang hoạt động."
    )
    parts.append(
        "LƯU Ý: bản tin mới trong SQLite không phải bằng chứng kết nối "
        "WebSocket còn hoạt động; đây không phải server uptime. "
        "Quản trị viên kiểm tra: systemctl status vn-breadth-ws.service "
        "và journalctl -u vn-breadth-ws.service. "
        "Ngoài giờ giao dịch không kỳ vọng có giá mới liên tục."
    )
    return "\n\n".join(parts)


def website_message():
    """Legacy /website alias: explain bot-native access, never emit a web URL."""
    return (
        "📲 VN-Breadth không yêu cầu website công khai để tra cứu.\n"
        "Dùng /brief VNINDEX hoặc /brief VN30 để đọc nhanh; "
        "/chart VNINDEX hoặc /chart VN30 để nhận biểu đồ; "
        "/stock FPT để xem cổ phiếu đã lưu; /quality để xem độ phủ dữ liệu."
    )


def bot_analysis_menu(code):
    """An /open compatibility response that stays entirely within Telegram."""
    if code not in INDICES:
        return "Cách dùng: /open VNINDEX hoặc /open VN30."
    return (
        f"📲 VN-Breadth | PHÂN TÍCH {code} TRONG TELEGRAM\n"
        "Không cần địa chỉ website công khai. Chọn một lệnh:\n\n"
        f"📈 /chart {code} — ảnh biểu đồ chỉ số và độ rộng\n"
        f"📝 /brief {code} — diễn giải phiên gần nhất đã lưu\n"
        f"📊 /breadth {code} — A−D, Breadth Ratio và số mốc hợp lệ\n"
        f"🚨 /alerts {code} — nhật ký những đợt lệch pha\n"
        f"❓ /why {code} — bằng chứng và ý nghĩa lệch pha\n"
        "🔍 /quality — kiểm tra mốc nguồn và khoảng thiếu\n"
        "🔎 /stock FPT — phân tích cổ phiếu được VPS lưu."
    )


def read_stock_rows(symbol, now=None, *, db_path=DATA_DB):
    """Read bounded, latest available stock day and SAME-day index context.

    Only one validated symbol; no arbitrary SQL, API request, or data writes.
    """
    symbol = clean_stock_symbol(symbol)
    if symbol is None:
        raise ValueError("Invalid stock code")
    now = (now or datetime.now(TZ)).astimezone(TZ)
    if not Path(db_path).is_file():
        return None, [], []
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True,
                                 timeout=5)) as con:
        con.row_factory = sqlite3.Row
        try:
            selected = con.execute(
                "SELECT MAX(observed_date) FROM ws_stock_snapshots "
                "WHERE symbol=? AND observed_date<=?",
                (symbol, now.date().isoformat()),
            ).fetchone()
            day = selected[0] if selected else None
            if not day:
                return None, [], []
            stock = [dict(row) for row in con.execute(
                """SELECT symbol, observed_date, minute_bucket, received_at,
                          close_price, ref_price, percent_price_change,
                          total_trading_volume, total_trading_value,
                          foreign_net_value
                   FROM ws_stock_snapshots
                   WHERE symbol=? AND observed_date=?
                   ORDER BY minute_bucket DESC, received_at DESC LIMIT 160""",
                (symbol, day),
            )]
            index = [dict(row) for row in con.execute(
                """SELECT trading_date,index_code,minute_bucket,source_ts,
                          received_at,index_value,index_percent_change,
                          advances,declines,no_change
                   FROM ws_index_snapshots
                   WHERE index_code='VNINDEX' AND trading_date=?
                   ORDER BY minute_bucket DESC LIMIT 360""",
                (day,),
            )]
        except sqlite3.OperationalError:
            # Minimal/older installations may not have stock tables yet.
            return None, [], []
    return day, stock[::-1], index[::-1]


def stock_message(symbol, now, *, db_path=DATA_DB):
    """Actual Telegram-native stock explanation from stored NEO observations."""
    code = clean_stock_symbol(symbol)
    if code is None:
        return "Cách dùng: /stock FPT hoặc /stock HPG. Chỉ nhập một mã."
    day, stock, index = read_stock_rows(code, now, db_path=db_path)
    if not stock:
        return (
            f"🔎 VN-Breadth | {code}\n"
            "Chưa có bản tin hợp lệ của mã này trong dữ liệu đang lưu. "
            "Điều đó không có nghĩa mã không giao dịch hoặc không tồn tại. "
            "Bot không tự lấy giá từ nguồn khác hay bịa giá để thay thế."
        )
    story = stock_story(code, stock, index, "VNINDEX")
    if not story["available"]:
        return f"🔎 VN-Breadth | {code}\n" + story["message"]
    date_text = datetime.fromisoformat(day).strftime("%d/%m/%Y")
    older = " (phiên trước)" if day != now.astimezone(TZ).date().isoformat() else ""
    return (
        f"🔎 VN-BREADTH · CỔ PHIẾU {code}\n"
        f"📅 Phiên có bản tin gần nhất: {date_text}{older}\n"
        "ĐỌC NHANH GIÁ NGUỒN\n" + story["snapshot"] + "\n\n"
        "SO SÁNH VỚI VNINDEX\n" + story["comparison"] + "\n\n"
        "THANH KHOẢN\n" + story["liquidity"] + "\n\n"
        "KHỐI NGOẠI (NẾU CÓ)\n" + story["foreign_text"] + "\n\n"
        "DIỄN BIẾN MẪU ĐÃ LƯU\n" + story["evolution"] + "\n\n"
        "PHẠM VI & GIỚI HẠN\n" + story["caveat"] + "\n\n"
        "Dữ liệu chỉ đọc từ SQLite, không đặt lệnh, "
        "không phải khuyến nghị mua/bán."
    )


DEEP_START = {
    "market": ("TÓM TẮT THỊ TRƯỜNG", lambda reader, cache, now:market_message(reader, now)),
    "breadth": ("ĐỘ RỘNG VNINDEX", lambda reader, cache, now:breadth_message(reader,now)),
    "breadth_vn30": ("ĐỘ RỘNG VN30", lambda reader,cache,now:breadth_message(reader,now,"VN30")),
    "alerts": ("NHẬT KÝ LỆCH PHA", lambda reader,cache,now:alerts_message(reader,now)),
    "alerts_vn30": ("LỆCH PHA VN30", lambda reader,cache,now:alerts_message(reader,now,"VN30")),
    "chart": ("BIỂU ĐỒ VNINDEX", lambda reader,cache,now:
              "Bot sẽ gửi biểu đồ VNINDEX theo mốc nguồn được lưu."),
    "chart_vn30": ("BIỂU ĐỒ VN30", lambda reader,cache,now:
                   "Bot sẽ gửi biểu đồ VN30 theo mốc nguồn được lưu."),
    "news": ("TIN RSS MỚI", lambda reader,cache,now:news_message(cache)),
    "compare": ("SO SÁNH HAI RỔ", lambda reader,cache,now:compare_message(reader,now)),
    "quality": ("CHẤT LƯỢNG DỮ LIỆU", lambda reader,cache,now:quality_message(reader,now)),
    "status": ("MỐC DỮ LIỆU", lambda reader,cache,now:status_message(reader,now)),
    "help": ("DANH SÁCH LỆNH", lambda reader,cache,now:HELP),
    "why_vnindex": ("GIẢI THÍCH LỆCH PHA VNINDEX",
                    lambda reader,cache,now:explain_last_signal(reader,now,"VNINDEX")),
    "why_vn30": ("GIẢI THÍCH LỆCH PHA VN30",
                 lambda reader,cache,now:explain_last_signal(reader,now,"VN30")),
    "brief_vnindex": ("BẢN TIN NHANH VNINDEX",
                      lambda reader,cache,now:short_brief(reader,now,"VNINDEX")),
    "brief_vn30": ("BẢN TIN NHANH VN30",
                   lambda reader,cache,now:short_brief(reader,now,"VN30")),
    "open_vnindex": ("PHÂN TÍCH VNINDEX TRONG BOT",
                    lambda reader,cache,now:bot_analysis_menu("VNINDEX")),
    "open_vn30": ("PHÂN TÍCH VN30 TRONG BOT",
                  lambda reader,cache,now:bot_analysis_menu("VN30")),
}


def welcome_with_context(target, reader, cache, now):
    """Welcome + safe meaningful excerpt, fitting Telegram's HTML limit."""
    if target not in DEEP_START:
        return WELCOME
    label, generate = DEEP_START[target]
    header = f"\n\n📍 <b>THÔNG TIN BẠN ĐÃ CHỌN: {label}</b>\n"
    budget = 3800 - len(WELCOME) - len(header)
    if budget < 40:
        return WELCOME
    raw = generate(reader, cache, now)[:1200]
    snippet = html_escape(raw)
    # Re-escape from the original string at each step so HTML entities are
    # never cut in half (especially headlines containing '<' and '&').
    while len(snippet) > budget and raw:
        raw = raw[:-max(1, min(80, len(raw)//5))]
        snippet = html_escape(raw)
    return WELCOME + header + snippet if snippet else WELCOME


HELP = (
    "VN-Breadth · Trợ lý đọc thị trường trong Telegram\n\n"
    "🔔 /watch VNINDEX | /watch VN30 — bật cảnh báo theo chỉ số\n"
    "🔕 /mute VNINDEX | /mute VN30 | /mute ALL — tắt cảnh báo\n"
    "📋 /watchlist — xem đăng ký của bạn\n"
    "📝 /brief VNINDEX | /brief VN30 — bản tin giải thích thị trường\n"
    "📈 /chart VNINDEX | /chart VN30 — nhận ảnh biểu đồ\n"
    "📊 /breadth VNINDEX | /breadth VN30 — thống kê độ rộng\n"
    "🚨 /alerts VNINDEX | /alerts VN30 — đợt lệch pha ghi nhận\n"
    "❓ /why VNINDEX | /why VN30 — lý do và giới hạn lệch pha\n"
    "🔎 /stock FPT — phân tích một mã đã lưu ngay tại bot\n"
    "🌏 /market — xem nhanh cả hai chỉ số\n"
    "🔁 /compare — so sánh VNINDEX và VN30 ở phút nguồn chung\n"
    "🧩 /quality — độ phủ và khoảng thiếu dữ liệu\n"
    "🕒 /status — giờ bản tin nguồn gần nhất\n"
    "📰 /news — tin RSS có nguồn\n"
    "ℹ️ /help — xem toàn bộ lệnh\n\n"
    "Người mới chỉ được gửi cảnh báo sau khi chủ động /watch. "
    "Không cần website công khai. Mọi số liệu từ NEO đã lưu có thể "
    "thiếu/trễ và không phải khuyến nghị giao dịch."
)




def command_response(text, reader, cache, now):
    """Validate fixed commands; never build SQL or HTTP requests from user input."""
    text = (text or "").strip()[:100]
    match = re.fullmatch(r"/([a-z_]+)(?:@[A-Za-z0-9_]+)?(?:\s+(.+))?",
                         text, re.IGNORECASE | re.DOTALL)
    if not match:
        return "Mình chỉ nhận các lệnh bắt đầu bằng /. Gửi /help để xem hướng dẫn."
    command, args = match.group(1).lower(), (match.group(2) or "").strip()
    if command == "start":
        return welcome_with_context(args.lower(), reader, cache, now)
    if command == "help":
        return HELP
    if command == "market":
        return HELP if args else market_message(reader, now)
    if command in ("watch","mute","watchlist"):
        return (
            "Lệnh thay đổi đăng ký được xử lý riêng cho chính chat Telegram "
            "của bạn. Hãy gửi /watch VNINDEX, /watch VN30, /mute ALL "
            "hoặc /watchlist trực tiếp trong chat."
        )
    if command in ("why","brief","open"):
        code=args.upper() if args else "VNINDEX"
        if code not in INDICES:
            return f"Cách dùng: /{command} VNINDEX hoặc /{command} VN30."
        if command=="why":
            return explain_last_signal(reader,now,code)
        if command=="brief":
            return short_brief(reader,now,code)
        return bot_analysis_menu(code)
    if command=="stock":
        return stock_message(args,now)
    if command in ("breadth", "alerts", "chart"):
        code = args.upper() if args else "VNINDEX"
        if code not in INDICES:
            return f"Cú pháp: /{command} VNINDEX hoặc /{command} VN30"
        if command == "chart":
            date, rows, raw_count = reader(code,now)
            return (
                f"VN-Breadth | Biểu đồ {code}\n"
                + (_source_line(date,rows[-1],rows,raw_count,now)
                   if rows else _data_unavailable(code)) + "\n"
                "Nếu có đủ dữ liệu và thư viện vẽ ảnh, biểu đồ hai phần sẽ được "
                "gửi ngay sau tin nhắn này. Đường bị ngắt khi cách nguồn >5 phút."
            )
        return (breadth_message(reader, now, code)
                if command == "breadth" else alerts_message(reader, now, code))
    if command in ("compare", "quality", "status", "website"):
        if args:
            return f"Cú pháp: /{command} (không có tham số)"
        return {
            "compare": lambda: compare_message(reader, now),
            "quality": lambda: quality_message(reader, now),
            "status": lambda: status_message(reader, now),
            "website": website_message,
        }[command]()
    if command == "news":
        if len(args) > 40:
            return "Từ khóa quá dài (tối đa 40 ký tự). Ví dụ: /news ngân hàng"
        return news_message(cache, args)
    return "Không có lệnh này. Gửi /help để xem các lệnh đang hỗ trợ."


def authorized_message(update, allowed_chat_id):
    """Only a private message FROM the authorized account is eligible."""
    msg = update.get("message")
    if not isinstance(msg, dict):
        return None
    chat, sender = msg.get("chat") or {}, msg.get("from") or {}
    if (chat.get("type") != "private"
            or str(chat.get("id")) != allowed_chat_id
            or str(sender.get("id")) != allowed_chat_id):
        return None
    content = msg.get("text")
    return content if isinstance(content, str) else None


class OffsetStore:
    """Durable SQLite cursor, separate from market storage and alert ledger."""
    def __init__(self, path=STATE_DB):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=8)
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS bot_cursor "
            "(id INTEGER PRIMARY KEY CHECK (id=1), last_update_id INTEGER NOT NULL)"
        )
        self.connection.commit()

    def get(self):
        row = self.connection.execute(
            "SELECT last_update_id FROM bot_cursor WHERE id=1"
        ).fetchone()
        return int(row[0]) if row else -1

    def save(self, update_id):
        self.connection.execute(
            "INSERT INTO bot_cursor(id,last_update_id) VALUES(1,?) "
            "ON CONFLICT(id) DO UPDATE SET last_update_id="
            "MAX(last_update_id,excluded.last_update_id)",
            (int(update_id),),
        )
        self.connection.commit()

    def close(self):
        self.connection.close()


def handle_updates(updates, *, cursor, allowed_chat_id, send, reader,
                   cache, now=None, first_started_at=None, public_mode=False,
                   limiter=None, send_chart=None, subscriptions=None):
    """Acknowledge only processed updates; public replies go to their own chat.

    Public sender validation is separate from legacy authorized_message so
    existing private-mode behavior and tests remain compatible.
    """
    now = (now or datetime.now(TZ)).astimezone(TZ)
    count = 0
    valid_updates = (u for u in updates
                     if isinstance(u, dict) and type(u.get("update_id")) is int)
    for update in sorted(valid_updates, key=lambda u: u["update_id"]):
        update_id = update["update_id"]
        if update_id <= cursor.get():
            continue
        msg = update.get("message") or {}
        # Fresh deployments drop old /start and /hello messages rather than
        # replaying a long backlog. On restart cursor prevents duplicate replies.
        is_old = (first_started_at is not None
                  and isinstance(msg.get("date"), int)
                  and msg["date"] < first_started_at - 120)
        route = None
        if not is_old:
            if public_mode:
                route = public_private_message(update)
            else:
                command = authorized_message(update, allowed_chat_id)
                if command is not None:
                    route = (allowed_chat_id, command)
        if route is not None:
            recipient, command = route
            if public_mode and limiter is not None and not limiter.allow(recipient):
                # Do not send a flood of rate-limit replies to an abusive chat.
                cursor.save(update_id)
                continue
            try:
                opts = re.fullmatch(
                    r"/(watch|mute|watchlist)(?:@[A-Za-z0-9_]+)?"
                    r"(?:\s+([A-Za-z0-9]+))?",
                    command.strip(), re.IGNORECASE,
                )
                from_site = re.fullmatch(
                    r"/start(?:@[A-Za-z0-9_]+)?\s+(watch_vnindex|watch_vn30)",
                    command.strip(), re.IGNORECASE,
                )
                if subscriptions is not None and opts:
                    response=preference_reply(
                        opts.group(1).lower(),opts.group(2) or "",
                        recipient,subscriptions
                    )
                elif subscriptions is not None and from_site:
                    selected=("VNINDEX" if from_site.group(1).lower()
                              =="watch_vnindex" else "VN30")
                    response=WELCOME+"\n\n<b>ĐĂNG KÝ TỪ WEBSITE</b>\n"+html_escape(
                        preference_reply("watch",selected,recipient,subscriptions)
                    )
                else:
                    response = command_response(command, reader, cache, now)
            except Exception as exc:
                LOG.warning("Không xử lý được lệnh do dữ liệu: %s",
                            type(exc).__name__)
                response = ("VN-Breadth chưa truy vấn được dữ liệu lúc này. "
                            "Bạn thử lại sau nhé; không có số liệu nào được ước đoán.")
            delivered = (send(response, recipient=recipient)
                         if public_mode else send(response))
            if delivered is False:
                # Temporary Telegram failure: retry same update on next poll.
                break
            if delivered is True:
                count += 1
                # Best-effort chart is additional to the substantive text.
                # Failed photo uploads never erase a successful text response.
                if send_chart is not None:
                    match = re.fullmatch(
                        r"/chart(?:@[A-Za-z0-9_]+)?"
                        r"(?:\s+(VNINDEX|VN30))?",
                        command.strip(),re.IGNORECASE,
                    )
                    deep_target = re.fullmatch(
                        r"/start(?:@[A-Za-z0-9_]+)?\s+(chart|chart_vn30)",
                        command.strip(),re.IGNORECASE,
                    )
                    if match:
                        codes = ((match.group(1) or "VNINDEX").upper(),)
                    elif deep_target:
                        codes = ("VN30" if deep_target.group(1).lower()
                                 == "chart_vn30" else "VNINDEX",)
                    else:
                        codes = ()
                    for code in codes:
                        try:
                            photo_sent=send_chart(code,recipient=recipient)
                        except Exception as exc:
                            LOG.warning("Telegram chart tạm lỗi: %s",
                                        type(exc).__name__)
                            photo_sent=None
                        if photo_sent is not True:
                            # Chart upload is best-effort, but the user needs
                            # an explanation instead of a silent missing photo.
                            fallback=(
                                f"Chưa gửi được ảnh biểu đồ {code} lúc này. "
                                "Có thể thiếu bản tin hợp lệ, thư viện vẽ ảnh "
                                "hoặc Telegram đang lỗi tải ảnh. "
                                f"Bạn vẫn có thể dùng /breadth {code}, "
                                f"/brief {code} hoặc /quality để xem số liệu."
                            )
                            try:
                                if public_mode:
                                    send(fallback,recipient=recipient)
                                else:
                                    send(fallback)
                            except Exception as exc:
                                LOG.warning("Telegram chart fallback tạm lỗi: %s",
                                            type(exc).__name__)
            # Permanent 400/403 response => acknowledge and continue to others.
        cursor.save(update_id)
    return count


def poll_forever(*, source_db=DATA_DB, state_db=STATE_DB, stop=None):
    """Only an explicitly enabled systemd service should invoke this loop."""
    token = os.environ.get("VNBREADTH_TELEGRAM_TOKEN", "")
    chat_id = os.environ.get("VNBREADTH_TELEGRAM_CHAT_ID", "")
    if not TOKEN_RE.fullmatch(token) or not CHAT_RE.fullmatch(chat_id):
        raise ValueError("Cần cấu hình token/chat ID hợp lệ trong VPS.")
    mode = os.environ.get("VNBREADTH_TELEGRAM_ACCESS_MODE", "public").strip().lower()
    if mode not in ("public", "private"):
        raise ValueError("VNBREADTH_TELEGRAM_ACCESS_MODE phải là public hoặc private.")
    is_public = mode == "public"
    stop = stop or threading.Event()
    cache = NewsCache()
    limiter = RequestLimiter() if is_public else None
    subscriptions = SubscriptionStore()
    started_at = int(time.time())
    store = OffsetStore(state_db)
    initial = store.get() < 0

    def reader(code, now):
        return read_index_rows(code, now, db_path=source_db)

    def send(message, *, recipient=None):
        # In public mode the requester MUST provide an explicit chat target.
        # No fallback to the admin's configured ID is allowed.
        if is_public:
            if recipient is None:
                raise ValueError("Missing recipient in public mode")
            return send_assistant_message(token, recipient, message)
        return send_assistant_message(token, chat_id, message)

    def send_chart(code, *, recipient):
        # Public chats MUST use exactly the authenticated sender's chat ID.
        target = recipient if is_public else chat_id
        date, rows, raw_count = reader(code,datetime.now(TZ))
        if not rows:
            return None
        try:
            png = render_market_png(rows,code)
        except ImportError:
            LOG.warning("Không có Pillow để vẽ biểu đồ Telegram.")
            return None
        if png is not None:
            return send_market_photo(token,target,code,png)
        return None

    try:
        try:
            telegram_api(
                token, "setMyCommands",
                {"commands": [
                    {"command": c, "description": description}
                    for c, description in COMMANDS
                ], "scope": {"type": "all_private_chats"}}, timeout=12
            )
        except Exception as exc:
            LOG.warning("Không đăng ký được menu lệnh: %s", type(exc).__name__)
        # Telegram getMe returns the bot's public username, never its token.
        # Publish only this safe identifier for website deep links.
        try:
            profile = telegram_api(token, "getMe", {}, timeout=12)
            username = write_public_identity(profile)
            LOG.info("Đã công bố liên kết bot công khai lên metadata website.")
        except Exception as exc:
            LOG.warning("Chưa tự đồng bộ được tên bot với web: %s",
                        type(exc).__name__)
        # Public bot preview and command list are informational only.
        # Profile setup failure must never prevent answering /start.
        for method, payload in (
            ("setMyDescription", {"description": BOT_DESCRIPTION}),
            ("setMyShortDescription", {"short_description": BOT_SHORT_DESCRIPTION}),
        ):
            try:
                telegram_api(token, method, payload, timeout=12)
            except Exception as exc:
                LOG.warning("Không cập nhật được giới thiệu bot (%s): %s",
                            method, type(exc).__name__)
        LOG.info("Telegram assistant đã khởi động: chế độ %s, chat riêng, "
                 "không phát tán token hay chat ID.", mode)
        while not stop.is_set():
            try:
                updates = telegram_api(
                    token, "getUpdates",
                    {
                        "offset": store.get() + 1,
                        "limit": 20,
                        "timeout": 25,
                        "allowed_updates": ["message"],
                    },
                    timeout=35,
                )
                if not isinstance(updates, list):
                    raise ValueError("Invalid Telegram getUpdates response")
                processed = handle_updates(
                    updates, cursor=store, allowed_chat_id=chat_id,
                    send=send, reader=reader, cache=cache,
                    first_started_at=started_at if initial else None,
                    public_mode=is_public, limiter=limiter,
                    send_chart=send_chart, subscriptions=subscriptions,
                )
                # Never log message text, chat ID or credentials.
                if processed:
                    LOG.info("Đã trả lời %d lệnh hợp lệ.", processed)
                # Keep startup age guard across batches of a long backlog.
            except Exception as exc:
                LOG.warning("Telegram polling tạm lỗi: %s", type(exc).__name__)
                stop.wait(5)
    finally:
        store.close()
        LOG.info("Telegram assistant đã dừng.")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    try:
        poll_forever(stop=stop)
    except Exception as exc:
        LOG.error("Không thể khởi động Telegram assistant: %s", type(exc).__name__)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
