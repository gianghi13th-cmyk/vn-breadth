"""Telegram Market Companion: consent-based watch preferences + clear explanations.

Only users whose Telegram private chat matched sender ID may reach these
functions through the assistant. No passwords, usernames, token or
conversations are stored. A deliberately small opt-in cap protects the
academic VPS against mass push notification fan-out.
"""
from __future__ import annotations

import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from src.analytics.ws_breadth_analysis import finite
from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_product_features import investigate_events

ROOT=Path(__file__).resolve().parents[2]
SUBSCRIPTIONS_DB=ROOT/"data"/"telegram_subscriptions.db"
CODES=("VNINDEX","VN30")
CHAT_RE=re.compile(r"[1-9][0-9]{3,19}\Z")
MAX_SUBSCRIBERS=20


def valid_chat(chat_id):
    return isinstance(chat_id,str) and CHAT_RE.fullmatch(chat_id) is not None


class SubscriptionStore:
    """Per-user 2-index preferences; writes are short IMMEDIATE transactions."""
    def __init__(self, path=SUBSCRIPTIONS_DB):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path,timeout=8)) as con:
            con.execute("PRAGMA busy_timeout=8000")
            con.execute(
                """CREATE TABLE IF NOT EXISTS subscriptions (
                       chat_id TEXT NOT NULL,
                       index_code TEXT NOT NULL CHECK (index_code IN ('VNINDEX','VN30')),
                       created_at TEXT NOT NULL,
                       PRIMARY KEY(chat_id,index_code)
                   )"""
            )
            con.commit()
        os.chmod(self.path,0o600)

    def enable(self, chat_id, code, *, at=None):
        if not valid_chat(chat_id) or code not in CODES:
            raise ValueError("Invalid chat or index")
        timestamp=(at or datetime.now().astimezone()).isoformat()
        with closing(sqlite3.connect(self.path,timeout=8)) as con:
            con.execute("PRAGMA busy_timeout=8000")
            con.execute("BEGIN IMMEDIATE")
            exists=con.execute(
                "SELECT 1 FROM subscriptions WHERE chat_id=? AND index_code=?",
                (chat_id,code)
            ).fetchone()
            if exists:
                con.commit()
                return "already"
            active=con.execute(
                "SELECT COUNT(DISTINCT chat_id) FROM subscriptions"
            ).fetchone()[0]
            known=con.execute(
                "SELECT 1 FROM subscriptions WHERE chat_id=? LIMIT 1",
                (chat_id,)
            ).fetchone()
            if not known and active>=MAX_SUBSCRIBERS:
                con.commit()
                return "full"
            con.execute(
                "INSERT INTO subscriptions(chat_id,index_code,created_at) VALUES (?,?,?)",
                (chat_id,code,timestamp)
            )
            con.commit()
        return "added"

    def disable(self, chat_id, code=None):
        if not valid_chat(chat_id) or code not in (*CODES,None):
            raise ValueError("Invalid chat or index")
        with closing(sqlite3.connect(self.path,timeout=8)) as con:
            con.execute("PRAGMA busy_timeout=8000")
            if code is None:
                cur=con.execute("DELETE FROM subscriptions WHERE chat_id=?",(chat_id,))
            else:
                cur=con.execute(
                    "DELETE FROM subscriptions WHERE chat_id=? AND index_code=?",
                    (chat_id,code)
                )
            con.commit()
            return cur.rowcount

    def list_user(self,chat_id):
        if not valid_chat(chat_id):
            raise ValueError("Invalid chat")
        with closing(sqlite3.connect(self.path,timeout=8)) as con:
            return [
                r[0] for r in con.execute(
                    "SELECT index_code FROM subscriptions WHERE chat_id=? ORDER BY index_code",
                    (chat_id,)
                )
            ]

    def list_watchers(self,code):
        if code not in CODES:
            raise ValueError("Invalid index")
        with closing(sqlite3.connect(self.path,timeout=8)) as con:
            return [
                r[0] for r in con.execute(
                    "SELECT chat_id FROM subscriptions WHERE index_code=? ORDER BY created_at",
                    (code,)
                )
                if valid_chat(r[0])
            ]


def preference_reply(command,argument,recipient,store):
    """Only callable after Telegram private-chat authentication."""
    if not valid_chat(recipient):
        raise ValueError("Unauthenticated Telegram chat")
    code=argument.strip().upper()
    if command=="watch":
        if code not in CODES:
            return "Cách dùng: /watch VNINDEX hoặc /watch VN30."
        result=store.enable(recipient,code)
        if result=="full":
            return (
                "Số người đăng ký cảnh báo thử nghiệm đã đạt giới hạn. "
                "Bạn vẫn có thể dùng /why và /brief để tra cứu chủ động."
            )
        if result=="already":
            return f"Bạn đã đăng ký theo dõi {code}. Gõ /watchlist để xem lựa chọn."
        return (
            f"✅ Đã đăng ký theo dõi {code} trong chat riêng của bạn. "
            "Bot sẽ chủ động gửi cảnh báo lệch pha đủ điều kiện và "
            "bản tin cuối phiên nếu hệ thống thu thập được dữ liệu và "
            "bộ gửi thông báo đang hoạt động. Không có tín hiệu thì sẽ không có "
            "cảnh báo. Muốn hủy: /mute "+code+"."
        )
    if command=="mute":
        if code not in (*CODES,"ALL",""):
            return "Cách dùng: /mute VNINDEX, /mute VN30 hoặc /mute ALL."
        removed=store.disable(recipient,None if code in ("ALL","") else code)
        if removed:
            return "Đã tắt "+("toàn bộ" if code in ("ALL","") else code)+" thông báo tự động cho chat của bạn."
        return "Bạn không có đăng ký tương ứng; không có thông báo nào cần tắt."
    if command=="watchlist":
        if code:
            return "Cách dùng: /watchlist (không thêm mã)."
        chosen=store.list_user(recipient)
        if not chosen:
            return "Bạn chưa đăng ký thông báo. Gõ /watch VNINDEX hoặc /watch VN30 để bật."
        return (
            "🔔 Bạn đang theo dõi: "+", ".join(chosen)+
            ". Cảnh báo tự động chỉ gửi khi có dữ liệu đủ điều kiện, "
            "không gửi giá từng phút. Tắt bằng /mute VNINDEX, /mute VN30 hoặc /mute ALL."
        )
    raise ValueError("Unsupported preference command")


def explain_last_signal(reader,now,code):
    """Explain a *recorded* divergence, not invent causality or 'live' signals."""
    if code not in CODES:
        return "Cách dùng: /why VNINDEX hoặc /why VN30."
    date,rows,raw=reader(code,now)
    if not rows:
        return f"{code}: chưa có bản tin đủ điều kiện để giải thích cảnh báo."
    events=[e for e in investigate_events(rows)
            if e.get("source_points",0)>=2]
    story=market_story(rows,code)
    if not events:
        return (
            f"🔎 Giải thích {code} · Phiên {date}\n\n"
            "Chưa ghi nhận đợt lệch pha có từ hai mốc nguồn liên tiếp "
            "trong dữ liệu đã lưu. Điều này không chứng minh toàn phiên "
            "chắc chắn không có lệch pha.\n\n"
            "Đọc nhanh: "+story["snapshot"]+"\n"
            f"Gõ /chart {code} để nhận biểu đồ hoặc /quality để xem độ phủ dữ liệu."
        )
    event=events[-1]
    beginning=event["start"]
    ending=event["end"]
    direction=(
        "Chỉ số xanh so tham chiếu nhưng số mã giảm nhiều hơn số mã tăng."
        if event["state"]=="up_divergent" else
        "Chỉ số đỏ so tham chiếu nhưng số mã tăng nhiều hơn số mã giảm."
    )
    ad=finite(event.get("ad_start"))
    breadth=finite(event.get("breadth_start"))
    breadth_text=(f"{breadth:.1f}".replace(".",",")
                  if breadth is not None else None)
    evidence=(
        f"Chênh lệch mã tăng trừ mã giảm (A−D) ở đầu đợt: "
        f"{ad:+.0f} mã; tỷ lệ mã tăng: {breadth_text}%."
        if ad is not None and breadth_text is not None else
        "Đợt này chưa đủ trường dữ liệu để nêu A−D hoặc tỷ lệ mã tăng."
    )
    last_time=datetime.fromisoformat(str(rows[-1].get("minute_bucket")))
    freshness=(
        "Đây là một đợt trước đó trong phiên, không phải tín hiệu đang diễn ra."
        if ending!=last_time else
        "Đợt gần nhất kết thúc tại mốc nguồn cuối trong mẫu; "
        "chưa có nghĩa tín hiệu vẫn còn tại thời điểm bạn đọc."
    )
    return (
        f"🚨 TẠI SAO BOT GHI NHẬN LỆCH PHA {code}?\n"
        f"Phiên {date} · {beginning:%H:%M}–{ending:%H:%M}\n\n"
        "1. ĐIỀU ĐÃ XẢY RA\n"+direction+"\n\n"
        "2. BẰNG CHỨNG\n"+evidence+"\n"
        f"Có {event['source_points']} bản tin thuộc đợt. Khoảng cách giữa "
        f"mốc đầu và cuối {event['span_minutes']:g} phút, "
        "không phải thời gian tín hiệu tồn tại liên tục.\n\n"
        "3. ĐIỀU KHÔNG NÊN KẾT LUẬN\n"
        "Không thể xác định mã nào 'kéo chỉ số', tiền vào/ra bao nhiêu "
        "hay thị trường sắp đảo chiều chỉ từ các số trên.\n\n"
        "4. TRẠNG THÁI QUAN SÁT HIỆN CÓ\n"
        +freshness+"\n"+story["snapshot"]+"\n\n"
        f"Gõ /chart {code} để đối chiếu biểu đồ, /alerts {code} "
        "để xem lịch sử đợt và /quality để xem những khoảng thiếu dữ liệu."
    )


def short_brief(reader,now,code):
    if code not in CODES:
        return "Cách dùng: /brief VNINDEX hoặc /brief VN30."
    date,rows,raw=reader(code,now)
    if not rows:
        return f"{code}: chưa có dữ liệu để làm bản tin."
    story=market_story(rows,code)
    return (
        f"📝 VN-BREADTH · ĐỌC NHANH {code} · {date}\n\n"
        "BẢN TIN GẦN NHẤT\n"+story["snapshot"]+"\n\n"
        "Ý NGHĨA\n"+story["meaning"]+"\n\n"
        "ĐIỂM ĐÁNG CHÚ Ý KHI NHÌN CẢ PHIÊN\n"
        +story["key_finding"]+"\n"
        +f"{story['divergent_count']}/{story['classified_count']} mốc "
        "được phân loại có lệch pha; "
        +f"{story['episode_count']} đợt từ hai bản tin trở lên. "
        "Đếm theo bản tin nguồn, không phải thời lượng tín hiệu.\n"
        +story["coverage_note"]+"\n\n"
        "BẠN CÓ THỂ LÀM GÌ TIẾP?\n"
        +("Trong mẫu có mốc lệch pha: hãy mở /alerts "+code+
          " để xem đợt nào xảy ra, rồi /why "+code+
          " để hiểu bằng chứng và giới hạn.\n"
          if story["divergent_count"] else
          "Chưa thấy lệch pha ở các mốc phân loại được: hãy đối chiếu "
          "độ rộng từ đầu đến cuối mẫu và kiểm tra mốc chưa đủ dữ liệu.\n")
        +f"📊 /breadth {code} — xem độ rộng và số mốc hợp lệ.\n"
        +f"❓ /why {code} — giải thích đợt gần nhất (nếu có).\n"
        +f"📈 /chart {code} — nhận biểu đồ ngay trong Telegram.\n"
        +"🧩 /quality — kiểm tra mốc thiếu trong dữ liệu.\n"
        +"📋 /watchlist — xem đăng ký thông báo.\n\n"
        "Bot giúp phát hiện điểm cần tìm hiểu từ dữ liệu đã lưu; "
        "không thay thế việc tự kiểm chứng dữ liệu và "
        "không phải khuyến nghị mua/bán."
    )
