"""November 29 final QA: truthful shared market prose and resilient Telegram.

All input values in this test are synthetic fixtures, never live market quotes.
No Telegram API, external RSS source or VPS is accessed.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from src.app.ws_product_pages import render_investigation
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from src.alerts.telegram_assistant import OffsetStore, handle_updates, market_message
from src.alerts.telegram_companion import SubscriptionStore
from src.alerts.telegram_notifier import run_once
from src.analytics.ws_editorial_insights import market_story
from src.data.ws_collector import init_db

TZ=ZoneInfo("Asia/Ho_Chi_Minh")
ADMIN="7890123456"
SUBSCRIBER="3456789012"
NOW=datetime(2026,11,27,9,3,tzinfo=TZ)


def row(hhmm, a=15, d=85, *, code="VNINDEX"):
    stamp=f"2026-11-27T{hhmm}+07:00"
    return {
        "trading_date":"2026-11-27", "index_code":code,
        "minute_bucket":stamp, "source_ts":stamp, "received_at":stamp,
        "index_value":1600.0, "index_percent_change":0.5,
        "advances":a, "declines":d, "no_change":10,
    }


class DeepAuditNov29Tests(TestCase):
    def test_breadth_decrease_uses_giam_xuong_not_len(self):
        rows=[row("09:00",80,20),row("09:01",20,80)]
        story=market_story(rows,"VNINDEX")
        self.assertIn("giảm từ 80,0% xuống 20,0%",story["session"])
        self.assertIn("-60,0 điểm phần trăm",story["session"])
        self.assertNotIn("80,0% lên 20,0%",story["session"])
        # The same shared explanation is used by the Telegram market command.
        bot=market_message(lambda *_args:("2026-11-27",rows,2),NOW)
        self.assertIn("giảm từ 80,0% xuống 20,0%",bot)

    def test_breadth_increase_or_flat_wording_is_natural(self):
        rising=market_story([row("09:00",20,80),row("09:01",80,20)],"VNINDEX")
        flat=market_story([row("09:00",50,50),row("09:01",50,50)],"VNINDEX")
        self.assertIn("tăng từ 20,0% lên 80,0%",rising["session"])
        self.assertIn("giữ nguyên ở mức 50,0%",flat["session"])
        self.assertNotIn("từ 50,0% lên 50,0%",flat["session"])

    def test_blocked_admin_does_not_suppress_opted_in_subscriber(self):
        with TemporaryDirectory() as temp:
            directory=Path(temp)
            source=directory/"index.db"
            ledger=directory/"ledger.db"
            subs=directory/"subs.db"
            with sqlite3.connect(source) as db:
                init_db(db)
                for record in [row("09:00"),row("09:01"),row("09:02")]:
                    db.execute(
                        """INSERT INTO ws_index_snapshots (
                            index_code,trading_date,minute_bucket,source_ts,
                            received_at,index_value,index_percent_change,
                            advances,declines,no_change,raw_json
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (record["index_code"],record["trading_date"],
                         record["minute_bucket"],record["source_ts"],
                         record["received_at"],record["index_value"],
                         record["index_percent_change"],record["advances"],
                         record["declines"],record["no_change"],"{}"),
                    )
                db.commit()
            preferences=SubscriptionStore(subs)
            preferences.enable(SUBSCRIBER,"VNINDEX")
            sent=[]
            def fake_send(_token,recipient,message):
                if recipient==ADMIN:
                    raise HTTPError("https://telegram.invalid/redacted",403,
                                    "blocked",{},None)
                sent.append((recipient,message))
                return True
            with patch.dict(os.environ,{
                "VNBREADTH_TELEGRAM_TOKEN":"FAKE_TOKEN_NOT_REAL",
                "VNBREADTH_TELEGRAM_CHAT_ID":ADMIN,
            }),patch("src.alerts.telegram_notifier.send_telegram",
                     side_effect=fake_send):
                first=run_once(now=NOW,source_db=source,
                               ledger_db=ledger,subscriber_db=subs)
                second=run_once(now=NOW,source_db=source,
                                ledger_db=ledger,subscriber_db=subs)
            self.assertIn("Đã gửi 1",first)
            self.assertIn("Đã gửi 0",second)
            self.assertEqual([chat for chat,_ in sent],[SUBSCRIBER])
            self.assertEqual(preferences.list_user(SUBSCRIBER),["VNINDEX"])

    def test_chart_failure_is_explained_in_same_private_chat(self):
        with TemporaryDirectory() as temp:
            store=OffsetStore(Path(temp)/"cursor.db")
            try:
                replies=[]
                incoming={
                    "update_id":1,
                    "message":{
                        "date":1795750000,
                        "text":"/chart VN30",
                        "chat":{"id":int(SUBSCRIBER),"type":"private"},
                        "from":{"id":int(SUBSCRIBER),"is_bot":False},
                    },
                }
                processed=handle_updates(
                    [incoming], cursor=store, allowed_chat_id=ADMIN,
                    send=lambda msg,*,recipient:
                        replies.append((recipient,msg)) or True,
                    reader=lambda code, now:("2026-11-27",[row("09:00",code=code)],1),
                    cache=None,now=NOW,public_mode=True,
                    send_chart=lambda code,*,recipient:None,
                )
                self.assertEqual(processed,1)
                self.assertEqual(store.get(),1)
                self.assertEqual(len(replies),2)
                self.assertTrue(all(chat==SUBSCRIBER for chat,_ in replies))
                self.assertIn("Chưa gửi được ảnh biểu đồ VN30",replies[-1][1])
                self.assertIn("/breadth VN30",replies[-1][1])
            finally:
                store.close()

    def test_investigation_one_point_is_not_called_auto_alert(self):
        st=MagicMock()
        st.selectbox.return_value=0
        st.button.return_value=False
        st.columns.side_effect=lambda n:[MagicMock() for _ in range(n)]
        with patch("src.app.ws_product_pages.st",st):
            render_investigation(pd.DataFrame([row("09:00")]),"VNINDEX")
        captions=[str(call.args[0]) for call in st.caption.call_args_list]
        self.assertTrue(any("mốc lệch pha đơn lẻ" in s for s in captions))
        self.assertTrue(any("không đủ điều kiện" in s for s in captions))

    def test_pdf_event_log_discloses_all_vs_visible_episode_counts(self):
        source=(Path(__file__).resolve().parents[1]
                /"src/reports/premium_report.py").read_text(encoding="utf-8")
        self.assertIn('min(8,len(reviews))',source)
        self.assertIn('các chỉ tiêu tổng hợp dùng toàn bộ mẫu',source)
        self.assertIn('Cụm lệch pha',source)
